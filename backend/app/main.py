import os, json, asyncio, base64, sqlite3, tempfile, subprocess, time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from typing import Optional
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import httpx
import websockets
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

load_dotenv()
app = FastAPI(title="DawaiSaathi API", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","), allow_credentials=False, allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["*"])

DB_PATH = os.getenv("DATABASE_PATH", str(Path(__file__).resolve().parent.parent / "dawaisaathi.db"))
GATEWAY = os.getenv("DOTVOICE_GATEWAY", "http://rec.mindserv.co:8000").rstrip("/")
WS_GATEWAY = os.getenv("DOTVOICE_WS", "ws://rec.mindserv.co:8000/vendor/stream")
API_KEY = os.getenv("DOTVOICE_API_KEY", "")
FROM_DID = os.getenv("DOTVOICE_FROM_DID", "")
TRUNK = os.getenv("DOTVOICE_TRUNK", "trunk2")
TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS reminders (
            medicine_id TEXT PRIMARY KEY, phone TEXT NOT NULL, medicine_name TEXT NOT NULL,
            strength TEXT, quantity TEXT, times_json TEXT NOT NULL, language TEXT NOT NULL,
            timezone TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
            last_sent_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS call_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, medicine_id TEXT, phone TEXT,
            medicine_name TEXT, scheduled_for TEXT, status TEXT, call_id TEXT,
            details TEXT, created_at TEXT NOT NULL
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

class ReminderInput(BaseModel):
    medicine_id: str = Field(min_length=1, max_length=100)
    phone: str = Field(pattern=r"^\+?[0-9]{10,15}$")
    medicine_name: str = Field(min_length=1, max_length=150)
    strength: str = Field(default="", max_length=80)
    quantity_per_dose: str = Field(default="", max_length=80)
    times: list[str] = Field(min_length=1, max_length=8)
    language: str = Field(default="en", pattern="^(en|ta|hi)$")
    timezone: str = Field(default="Asia/Kolkata")
    confirmed: bool = True

SYSTEM_PROMPT = """Extract ONLY medicine instructions explicitly stated. This is structuring, not medical advice. Never infer, recommend, calculate, normalize doses or fill missing details. If absent or ambiguous return null and include its key in missing_fields. Return JSON matching the schema."""

@app.on_event("startup")
async def startup():
    init_db()
    scheduler.start()
    if API_KEY and FROM_DID:
        asyncio.create_task(dotvoice_connection())

@app.on_event("shutdown")
async def shutdown():
    scheduler.shutdown(wait=False)

@app.get("/api/health")
def health():
    configured = bool(API_KEY and FROM_DID)
    return {"status": "ok", "service": "DawaiSaathi", "dotvoice_configured": configured, "voice_stream_connected": stream_state["connected"]}

@app.post("/api/extract", response_model=MedicineExtraction)
def extract(req: ExtractRequest):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return MedicineExtraction(missing_fields=["medicine_name", "strength", "quantity_per_dose", "frequency", "timing"], mode="demo")
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"), contents=f"{SYSTEM_PROMPT}\nLanguage: {req.language}\nTranscript: {req.transcript}", config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=MedicineExtraction, temperature=0))
        parsed = MedicineExtraction.model_validate_json(response.text)
        parsed.mode = "gemini"
        parsed.requires_confirmation = True
        return parsed
    except Exception:
        return MedicineExtraction(missing_fields=["medicine_name", "strength", "quantity_per_dose", "frequency", "timing"], mode="demo")

@app.post("/api/reminders")
def save_reminder(req: ReminderInput):
    if not req.confirmed:
        raise HTTPException(400, "Only user-confirmed medicine schedules can be called.")
    if not API_KEY or not FROM_DID:
        raise HTTPException(503, "DotVoice is not configured. Add API key, assigned DID and trunk in backend/.env.")
    try:
        ZoneInfo(req.timezone)
    except Exception:
        raise HTTPException(400, "Invalid timezone")
    for t in req.times:
        try:
            datetime.strptime(t, "%H:%M")
        except ValueError:
            raise HTTPException(400, f"Invalid reminder time: {t}. Use HH:MM (24-hour).")
    with db() as c:
        c.execute("""INSERT INTO reminders(medicine_id,phone,medicine_name,strength,quantity,times_json,language,timezone,active,last_sent_json,created_at)
        VALUES(?,?,?,?,?,?,?,?,1,'{}',?) ON CONFLICT(medicine_id) DO UPDATE SET phone=excluded.phone,medicine_name=excluded.medicine_name,strength=excluded.strength,quantity=excluded.quantity,times_json=excluded.times_json,language=excluded.language,timezone=excluded.timezone,active=1""",
        (req.medicine_id, req.phone, req.medicine_name, req.strength, req.quantity_per_dose, json.dumps(sorted(set(req.times))), req.language, req.timezone, datetime.utcnow().isoformat()))
    return {"status": "scheduled", "medicine_id": req.medicine_id, "times": sorted(set(req.times)), "phone": req.phone[-4:].rjust(len(req.phone), "•"), "timezone": req.timezone}

@app.get("/api/reminders")
def list_reminders():
    with db() as c:
        rows = c.execute("SELECT medicine_id,phone,medicine_name,strength,quantity,times_json,language,timezone,active FROM reminders ORDER BY medicine_name").fetchall()
    return [{"medicine_id":r["medicine_id"],"phone_masked":"•"*(max(0,len(r["phone"])-4))+r["phone"][-4:],"medicine_name":r["medicine_name"],"strength":r["strength"],"quantity_per_dose":r["quantity"],"times":json.loads(r["times_json"]),"language":r["language"],"timezone":r["timezone"],"active":bool(r["active"])} for r in rows]

@app.delete("/api/reminders/{medicine_id}")
def delete_reminder(medicine_id: str):
    with db() as c: c.execute("UPDATE reminders SET active=0 WHERE medicine_id=?", (medicine_id,))
    return {"status":"cancelled", "medicine_id":medicine_id}

@app.get("/api/calls")
def calls():
    with db() as c: rows=c.execute("SELECT * FROM call_logs ORDER BY id DESC LIMIT 30").fetchall()
    return [dict(r) for r in rows]

@app.get("/api/dotvoice/balance")
async def dotvoice_balance():
    if not API_KEY: raise HTTPException(503, "DotVoice API key is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        r=await client.get(f"{GATEWAY}/v1/balance",headers={"X-API-Key":API_KEY})
    if r.is_error: raise HTTPException(r.status_code, r.text[:300])
    return r.json()

stream_state={"connected":False,"ws":None,"ready":asyncio.Event()}
pending_calls={}

async def dotvoice_connection():
    delay=2
    while True:
        try:
            url=f"{WS_GATEWAY}?api_key={API_KEY}"
            async with websockets.connect(url, ping_interval=20, ping_timeout=20, max_size=2**20) as ws:
                stream_state["ws"]=ws
                first=json.loads(await asyncio.wait_for(ws.recv(),timeout=15))
                if first.get("event")=="error": raise RuntimeError(first.get("message","DotVoice stream rejected connection"))
                stream_state["connected"]=True; stream_state["ready"].set(); delay=2
                print("DotVoice stream connected", first)
                async for raw in ws:
                    data=json.loads(raw); event=data.get("event")
                    if event=="stream_start":
                        cid=data.get("call_id")
                        msg=pending_calls.get(cid)
                        if msg:
                            asyncio.create_task(play_reminder(ws,cid,msg["text"],msg["language"]))
                    elif event=="stream_stop":
                        cid=data.get("call_id")
                        with db() as c: c.execute("UPDATE call_logs SET status='ended',details=? WHERE call_id=?",(json.dumps(data),cid))
                        pending_calls.pop(cid,None)
                    elif event=="error": print("DotVoice stream error",data)
        except asyncio.CancelledError: raise
        except Exception as e:
            print("DotVoice stream disconnected:",str(e))
        finally:
            stream_state["connected"]=False; stream_state["ws"]=None; stream_state["ready"].clear()
        await asyncio.sleep(delay); delay=min(delay*2,60)

MESSAGES={
 "en":lambda n,s,q:f"Hello. This is your DawaiSaathi medicine reminder. It is time for your scheduled medicine, {n}, {s}. Your saved instruction says {q}. Please follow your prescription. Press no buttons to confirm; open DawaiSaathi to record whether you took it.",
 "ta":lambda n,s,q:f"வணக்கம். இது டவைசாத்தியின் மருந்து நினைவூட்டல். நீங்கள் அட்டவணைப்படி எடுத்துக்கொள்ள வேண்டிய மருந்து {n}, {s}. சேமித்துள்ள அறிவுறுத்தல்: {q}. உங்கள் மருத்துவர் வழங்கிய மருந்துச் சீட்டைப் பின்பற்றவும். எடுத்துக்கொண்டதை செயலியில் பதிவு செய்யவும்.",
 "hi":lambda n,s,q:f"नमस्ते। यह दवाईसाथी की दवा याद दिलाने वाली कॉल है। आपकी तय दवा लेने का समय है: {n}, {s}। आपका सहेजा हुआ निर्देश है: {q}। कृपया अपने डॉक्टर के पर्चे का पालन करें और दवा लेने की स्थिति ऐप में दर्ज करें।"
}

async def make_mulaw(text, language):
    from gtts import gTTS
    from pydub import AudioSegment
    def convert():
        with tempfile.TemporaryDirectory() as td:
            mp3=Path(td)/"voice.mp3"; wav=Path(td)/"voice.wav"
            gTTS(text=text,lang={"en":"en","ta":"ta","hi":"hi"}.get(language,"en"),slow=False).save(str(mp3))
            audio=AudioSegment.from_file(str(mp3)).set_frame_rate(8000).set_channels(1).set_sample_width(2)
            audio.export(str(wav),format="wav")
            return audio.raw_data
    pcm=await asyncio.to_thread(convert)
    try:
        import audioop
        return audioop.lin2ulaw(pcm,2)
    except ImportError:
        import audioop_lts
        return audioop_lts.lin2ulaw(pcm,2)

async def play_reminder(ws, call_id, text, language):
    try:
        mulaw=await make_mulaw(text,language)
        for i in range(0,len(mulaw)-159,160):
            await ws.send(json.dumps({"event":"media","call_id":call_id,"audio":base64.b64encode(mulaw[i:i+160]).decode()}))
            await asyncio.sleep(0.02)
        # Let the final audio drain before requesting hangup.
        await asyncio.sleep(1.5)
        await ws.send(json.dumps({"event":"control","call_id":call_id,"action":"hangup"}))
    except Exception as e:
        print("Reminder audio failed",call_id,str(e))
        try: await ws.send(json.dumps({"event":"control","call_id":call_id,"action":"hangup"}))
        except Exception: pass

async def originate_reminder(row, scheduled_for):
    if not stream_state["connected"] or not stream_state["ws"]:
        raise RuntimeError("DotVoice audio stream is not connected")
    lang=row["language"]
    text=MESSAGES.get(lang,MESSAGES["en"])(row["medicine_name"],row["strength"] or "",row["quantity"] or "")
    async with httpx.AsyncClient(timeout=20) as client:
        response=await client.post(f"{GATEWAY}/v1/calls",headers={"X-API-Key":API_KEY,"Content-Type":"application/json"},json={"to":row["phone"],"from_number":FROM_DID,"trunk":TRUNK})
    if response.status_code not in (200,201): raise RuntimeError(f"DotVoice call failed ({response.status_code}): {response.text[:300]}")
    payload=response.json(); cid=payload.get("call_id")
    if not cid: raise RuntimeError("DotVoice did not return a call_id")
    pending_calls[cid]={"text":text,"language":lang}
    with db() as c: c.execute("INSERT INTO call_logs(medicine_id,phone,medicine_name,scheduled_for,status,call_id,details,created_at) VALUES(?,?,?,?,?,?,?,?)",(row["medicine_id"],row["phone"],row["medicine_name"],scheduled_for,"initiated",cid,json.dumps(payload),datetime.utcnow().isoformat()))

async def check_due_reminders():
    if not (API_KEY and FROM_DID and stream_state["connected"]): return
    now_utc=datetime.now(ZoneInfo("UTC"))
    with db() as c: rows=c.execute("SELECT * FROM reminders WHERE active=1").fetchall()
    for row in rows:
        try:
            local=now_utc.astimezone(ZoneInfo(row["timezone"]))
            sent=json.loads(row["last_sent_json"] or "{}")
            due_time=None
            for hm in json.loads(row["times_json"]):
                target=datetime.combine(local.date(), datetime.strptime(hm, "%H:%M").time(), tzinfo=ZoneInfo(row["timezone"]))
                age=(local-target).total_seconds()
                # A short grace window lets a briefly disconnected DotVoice stream recover.
                if 0 <= age <= 180 and sent.get(hm)!=target.strftime("%Y-%m-%d %H:%M"):
                    due_time=(hm,target); break
            if not due_time: continue
            hm,target=due_time
            key=target.strftime("%Y-%m-%d %H:%M")
            # Reserve this minute before originating to avoid duplicate calls across scheduler ticks.
            sent[hm]=key
            with db() as c: c.execute("UPDATE reminders SET last_sent_json=? WHERE medicine_id=?",(json.dumps(sent),row["medicine_id"]))
            try:
                await originate_reminder(row,key)
            except Exception as e:
                sent.pop(hm,None)
                with db() as c: c.execute("UPDATE reminders SET last_sent_json=? WHERE medicine_id=?",(json.dumps(sent),row["medicine_id"]))
                with db() as c: c.execute("INSERT INTO call_logs(medicine_id,phone,medicine_name,scheduled_for,status,details,created_at) VALUES(?,?,?,?,?,?,?)",(row["medicine_id"],row["phone"],row["medicine_name"],key,"failed",str(e),datetime.utcnow().isoformat()))
                print("Could not place reminder call:",e)
        except Exception as e: print("Reminder scheduler error",e)

scheduler=AsyncIOScheduler()
scheduler.add_job(check_due_reminders,IntervalTrigger(seconds=20),id="medicine_call_reminders",max_instances=1,coalesce=True)
