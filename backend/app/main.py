import os
import sqlite3
import uuid
import threading
import time
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

load_dotenv()
APP_DIR = os.path.dirname(__file__)
DB_PATH = os.getenv("DAWAISAATHI_DB", os.path.join(APP_DIR, "dawaisaathi.db"))
TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
CALLE_BASE_URL = os.getenv("CALLE_BASE_URL", "https://api.heycall-e.com").rstrip("/")

app = FastAPI(title="DawaiSaathi API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

scheduler_thread = None
scheduler_stop = threading.Event()


def db():
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS reminders (
            id TEXT PRIMARY KEY, patient_name TEXT NOT NULL, phone TEXT NOT NULL,
            medicine_name TEXT NOT NULL, instruction TEXT NOT NULL,
            reminder_time TEXT NOT NULL, language TEXT NOT NULL,
            consent INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1,
            last_call_date TEXT, last_call_id TEXT, last_status TEXT DEFAULT 'scheduled',
            last_summary TEXT, created_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS calls (
            id TEXT PRIMARY KEY, reminder_id TEXT NOT NULL, calle_call_id TEXT,
            call_date TEXT NOT NULL, status TEXT NOT NULL, summary TEXT,
            created_at TEXT NOT NULL
        )""")


class ExtractRequest(BaseModel):
    transcript: str = Field(min_length=3, max_length=3000)
    language: str = Field(default="en", pattern="^(en|ta|hi)$")

class MedicineExtraction(BaseModel):
    medicine_name: Optional[str] = None
    strength: Optional[str] = None
    quantity_per_dose: Optional[str] = None
    frequency: Optional[str] = None
    timing: Optional[str] = None
    duration: Optional[str] = None
    missing_fields: list[str] = []
    requires_confirmation: bool = True
    mode: str = "gemini"

class ReminderCreate(BaseModel):
    patient_name: str = Field(min_length=1, max_length=80)
    phone: str = Field(min_length=8, max_length=20)
    medicine_name: str = Field(min_length=1, max_length=120)
    instruction: str = Field(min_length=1, max_length=240)
    reminder_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    language: str = Field(default="en", pattern="^(en|ta|hi)$")
    consent: bool

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        cleaned = value.replace(" ", "").replace("-", "")
        if not cleaned.startswith("+") or not cleaned[1:].isdigit() or not 8 <= len(cleaned[1:]) <= 15:
            raise ValueError("Use international E.164 format, e.g. +919876543210")
        return cleaned


SYSTEM_PROMPT = """
You extract ONLY medicine instructions explicitly stated in the user's transcript.
This is a transcription-structuring task, NOT medical advice. Never infer, recommend,
calculate, normalize into a different dose, or fill missing details. Preserve wording.
If a field is ambiguous or absent, return null and include its key in missing_fields.
"""


def calle_language(language: str) -> str:
    return {"en": "English", "ta": "Tamil", "hi": "Hindi"}[language]


def build_call_task(reminder: dict, language: str) -> str:
    return (
        f"Make one outbound medicine reminder call in {language}. Identify yourself as an AI assistant "
        f"calling on behalf of DawaiSaathi. First ask, 'Am I speaking with {reminder['patient_name']}?' "
        "Do not disclose any medicine or health information until the person confirms their identity. "
        f"After confirmation, say this reminder is for {reminder['medicine_name']}, at the patient's "
        f"confirmed daily reminder time of {reminder['reminder_time']} {TIMEZONE}. Repeat only this "
        f"saved instruction, without changing or interpreting it: {reminder['instruction']}. Ask: "
        '"Have you taken the medicine scheduled for this reminder?" Do not recommend, prescribe, '
        "calculate, change, or advise on medicine or doses. If the person says they are not the patient, "
        "do not reveal medicine details. If they ask not to receive calls, apologise and end the call. "
        "End politely without pressure. Return outcome as taken only if they confirm taking it, not_taken "
        "if they clearly say they have not, wrong_person if identity is not confirmed, do_not_call if "
        "they opt out, no_answer if nobody responds, and other if the outcome is unclear. Provide a brief "
        "factual summary; use an empty summary if no useful information was obtained."
    )


def calle_rejection_status(response: httpx.Response) -> str:
    status = f"CALL-E rejected the request (HTTP {response.status_code})"
    try:
        body = response.json()
    except ValueError:
        return status

    error = body.get("error") if isinstance(body, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    if not isinstance(code, str) or not re.fullmatch(r"[a-z0-9_]{1,60}", code):
        return status

    messages = {
        "input_incomplete": "CALL-E needs more information in the call instructions",
        "unsupported_region": "CALL-E does not support the destination region",
        "unsupported_language": "CALL-E does not support the requested language",
        "result_schema_invalid": "CALL-E rejected the structured result schema",
    }
    detail = messages.get(code, "CALL-E rejected the call request")
    if response.status_code == 422:
        return f"{detail} ({code}); no call was placed."
    return f"{detail} ({code}; HTTP {response.status_code})."


def run_outbound_call(reminder_id: str, force: bool = False):
    """Place one authorized reminder call; idempotency prevents duplicate daily calls."""
    api_key = os.getenv("CALLE_API_KEY")
    if not api_key:
        with db() as conn:
            conn.execute("UPDATE reminders SET last_status=? WHERE id=?", ("missing_api_key", reminder_id))
        return

    today = datetime.now(ZoneInfo(TIMEZONE)).date().isoformat()
    with db() as conn:
        row = conn.execute("SELECT * FROM reminders WHERE id=? AND active=1 AND consent=1", (reminder_id,)).fetchone()
        if not row:
            return
        if not force and row["last_call_date"] == today:
            return
        reminder = dict(row)
        call_record_id = str(uuid.uuid4())
        conn.execute("UPDATE reminders SET last_call_date=?, last_status=?, last_call_id=NULL WHERE id=?", (today, "calling", reminder_id))
        conn.execute("INSERT INTO calls(id,reminder_id,call_date,status,created_at) VALUES(?,?,?,?,?)",
                     (call_record_id, reminder_id, today, "submitting", datetime.now(ZoneInfo(TIMEZONE)).isoformat()))

    lang = calle_language(reminder["language"])
    task = build_call_task(reminder, lang)
    payload = {
        "task": task,
        "phone": reminder["phone"],
        "result_schema": {
            "type": "object", "additionalProperties": False,
            "required": ["outcome", "summary"],
            "properties": {
                "outcome": {"type": "string", "enum": ["taken", "not_taken", "wrong_person", "no_answer", "do_not_call", "other"]},
                "summary": {"type": "string"}
            }
        },
        "metadata": {"workflow_run_id": f"dawaisaathi-{reminder_id}-{today}"}
    }
    idem = f"dawaisaathi-{reminder_id}-{today}" + ("-manual-" + call_record_id if force else "")
    try:
        response = httpx.post(
            f"{CALLE_BASE_URL}/v2/calls", json=payload,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "Idempotency-Key": idem},
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()
        calle_id = result.get("id") or result.get("call_id")
        with db() as conn:
            conn.execute("UPDATE calls SET calle_call_id=?,status=? WHERE id=?", (calle_id, result.get("status", "accepted"), call_record_id))
            conn.execute("UPDATE reminders SET last_call_id=?,last_status=? WHERE id=?", (calle_id, result.get("status", "accepted"), reminder_id))
    except httpx.HTTPStatusError as exc:
        message = calle_rejection_status(exc.response)
        with db() as conn:
            conn.execute("UPDATE calls SET status=? WHERE id=?", (message, call_record_id))
            conn.execute("UPDATE reminders SET last_status=? WHERE id=?", (message, reminder_id))
    except httpx.RequestError as exc:
        print(f"CALL-E request failed: {type(exc).__name__}")
        message = "Could not confirm CALL-E submission due to a network error. Check call history before retrying."
        with db() as conn:
            conn.execute("UPDATE calls SET status=? WHERE id=?", (message, call_record_id))
            conn.execute("UPDATE reminders SET last_status=? WHERE id=?", (message, reminder_id))
    except Exception as exc:
        print(f"CALL-E call submission failed: {type(exc).__name__}")
        message = "CALL-E call submission failed due to an internal error."
        with db() as conn:
            conn.execute("UPDATE calls SET status=? WHERE id=?", (message, call_record_id))
            conn.execute("UPDATE reminders SET last_status=? WHERE id=?", (message, reminder_id))


def scheduler_loop():
    """Lightweight daily scheduler; SQLite remains the source of truth across restarts."""
    while not scheduler_stop.is_set():
        now = datetime.now(ZoneInfo(TIMEZONE))
        today = now.date().isoformat()
        clock = now.strftime("%H:%M")
        with db() as conn:
            due = conn.execute(
                "SELECT id FROM reminders WHERE active=1 AND consent=1 AND reminder_time=? AND (last_call_date IS NULL OR last_call_date<>?)",
                (clock, today),
            ).fetchall()
        for row in due:
            run_outbound_call(row["id"])
        scheduler_stop.wait(20)


@app.on_event("startup")
def startup():
    global scheduler_thread
    init_db()
    scheduler_stop.clear()
    scheduler_thread = threading.Thread(target=scheduler_loop, name="dawaisaathi-reminders", daemon=True)
    scheduler_thread.start()

@app.on_event("shutdown")
def shutdown():
    scheduler_stop.set()

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "DawaiSaathi", "calling_provider": "CALL-E", "outbound_only": True,
            "calle_configured": bool(os.getenv("CALLE_API_KEY")), "timezone": TIMEZONE}

@app.post("/api/extract", response_model=MedicineExtraction)
def extract(req: ExtractRequest):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return MedicineExtraction(missing_fields=["medicine_name", "strength", "quantity_per_dose", "frequency", "timing"], mode="demo")
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=f"{SYSTEM_PROMPT}\nLanguage: {req.language}\nTranscript: {req.transcript}",
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=MedicineExtraction, temperature=0),
        )
        parsed = MedicineExtraction.model_validate_json(response.text)
        parsed.mode = "gemini"
        parsed.requires_confirmation = True
        return parsed
    except Exception:
        return MedicineExtraction(missing_fields=["medicine_name", "strength", "quantity_per_dose", "frequency", "timing"], mode="demo")

@app.get("/api/reminders")
def list_reminders():
    with db() as conn:
        rows = conn.execute("SELECT * FROM reminders ORDER BY reminder_time").fetchall()
    return [dict(row) | {"consent": bool(row["consent"]), "active": bool(row["active"])} for row in rows]

@app.post("/api/reminders")
def create_reminder(req: ReminderCreate):
    if not req.consent:
        raise HTTPException(400, "Patient consent is required before scheduling calls.")
    reminder_id = str(uuid.uuid4())
    item = req.model_dump() | {"id": reminder_id, "active": True, "created_at": datetime.now(ZoneInfo(TIMEZONE)).isoformat()}
    with db() as conn:
        conn.execute("""INSERT INTO reminders(id,patient_name,phone,medicine_name,instruction,reminder_time,language,consent,active,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)""", (reminder_id, req.patient_name, req.phone, req.medicine_name, req.instruction,
            req.reminder_time, req.language, 1, 1, item["created_at"]))
    return {"id": reminder_id, "status": "scheduled", "reminder_time": req.reminder_time, "timezone": TIMEZONE,
            "provider": "CALL-E", "calle_configured": bool(os.getenv("CALLE_API_KEY"))}

@app.post("/api/reminders/{reminder_id}/call")
def call_now(reminder_id: str):
    with db() as conn:
        row = conn.execute("SELECT * FROM reminders WHERE id=? AND active=1 AND consent=1", (reminder_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Active, consented reminder not found.")
    if not os.getenv("CALLE_API_KEY"):
        raise HTTPException(503, "CALL-E is not configured. Add CALLE_API_KEY to backend/.env.")
    run_outbound_call(reminder_id, force=True)
    with db() as conn:
        latest = conn.execute("SELECT last_status,last_call_id FROM reminders WHERE id=?", (reminder_id,)).fetchone()
    return {"status": latest["last_status"], "call_id": latest["last_call_id"]}

@app.delete("/api/reminders/{reminder_id}")
def delete_reminder(reminder_id: str):
    with db() as conn:
        result = conn.execute("UPDATE reminders SET active=0,last_status='cancelled' WHERE id=?", (reminder_id,))
    if result.rowcount == 0:
        raise HTTPException(404, "Reminder not found")
    return {"status": "cancelled"}

@app.get("/api/calls")
def list_calls():
    with db() as conn:
        rows = conn.execute("""SELECT calls.*, reminders.patient_name, reminders.medicine_name
            FROM calls LEFT JOIN reminders ON reminders.id=calls.reminder_id ORDER BY calls.created_at DESC LIMIT 100""").fetchall()
    return [dict(row) for row in rows]

@app.get("/api/calls/{call_id}")
def get_call(call_id: str):
    api_key = os.getenv("CALLE_API_KEY")
    if not api_key:
        raise HTTPException(503, "CALL-E is not configured")
    try:
        response = httpx.get(f"{CALLE_BASE_URL}/v2/calls/{call_id}", headers={"Authorization": f"Bearer {api_key}"}, timeout=20)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(exc.response.status_code, "CALL-E could not return this call status")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach CALL-E")
