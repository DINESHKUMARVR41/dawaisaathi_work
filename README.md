# DawaiSaathi

**Speak. Confirm. Remember.** DawaiSaathi organises medicine instructions supplied by the patient and can schedule consent-based outgoing medicine reminder calls through CALL-E.

## What is included
- React + Vite multilingual interface (English, Tamil, Hindi).
- FastAPI backend with optional Gemini extraction of explicitly stated prescription instructions.
- CALL-E outbound reminder integration using the CALL-E Developer API (`POST /v2/calls`).
- Daily reminder scheduler (Asia/Kolkata by default), SQLite persistence, call history, manual test-call action, and cancellation.
- Patient consent gate and AI disclosure in the call task.

## Important CALL-E limitations
- CALL-E is **not unlimited-free**. New accounts receive 100 free credits (US$1); further usage is billed. Check the CALL-E dashboard for current rates.
- CALL-E lists India (+91), Hindi and Tamil, but India is an international route intended primarily for development/testing. Do not assume production calling is enabled or reliable. Verify current region access and pricing with CALL-E before contacting patients.
- Scheduled calls are triggered by this backend process. Keep the backend server running continuously (or deploy it as a persistent worker/service) for scheduled calls to execute.
- The app cannot make real calls until a valid `CALLE_API_KEY` is configured. No API key is included in this repository.
- Obtain and record patient permission before scheduling. Follow applicable Indian telecom, privacy, healthcare and consent requirements. Honour opt-out requests immediately.

## Run locally (Windows PowerShell)

### Backend
```powershell
cd backend
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend/.env and add CALLE_API_KEY from the CALL-E developer dashboard.
# Add GEMINI_API_KEY only if you want Gemini-powered instruction extraction.
uvicorn app.main:app --reload --port 8000
```

### Frontend (second terminal)
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```
Open http://localhost:5173.

## CALL-E setup
1. Create a CALL-E developer account and obtain an API key from its dashboard.
2. Put the key in `backend/.env` as `CALLE_API_KEY=...`. Never put this key in a `VITE_` variable or frontend code.
3. Confirm that your account is enabled to call the intended destination (+91 India) and that the supported route is suitable for your use. International routes may be limited to development/testing.
4. Start the backend and frontend. Save a medicine after manually checking it against the original prescription.
5. In the CALL-E reminder panel, enter the patient's name and E.164 phone number (for example `+919876543210`), select a saved medicine, choose a daily call time, and confirm that the patient consented.
6. Use **Call now** only with an authorised test/patient number. Calls are real and may consume credits.

## Environment variables
Backend `.env`:
- `CALLE_API_KEY` — required for real CALL-E calls.
- `CALLE_BASE_URL` — defaults to `https://api.heycall-e.com`.
- `APP_TIMEZONE` — defaults to `Asia/Kolkata`.
- `DAWAISAATHI_DB` — SQLite path; defaults to `backend/app/dawaisaathi.db`.
- `GEMINI_API_KEY` — optional for extraction.
- `GEMINI_MODEL` — defaults to `gemini-2.5-flash`.
- `CORS_ORIGINS` — comma-separated frontend origins.

Frontend `.env`:
- `VITE_API_URL` — backend URL; defaults to `http://localhost:8000`.

## API
- `GET /api/health` — service and CALL-E configuration status.
- `POST /api/extract` — structure medicine instructions without inferring missing information.
- `GET /api/reminders`, `POST /api/reminders`, `DELETE /api/reminders/{id}` — manage daily reminders.
- `POST /api/reminders/{id}/call` — explicitly start an outgoing call now.
- `GET /api/calls` — local call submission history.
- `GET /api/calls/{call_id}` — retrieve CALL-E call result/transcript.

## Safety boundaries
- DawaiSaathi does not diagnose, prescribe, recommend, calculate, or change doses.
- Only confirmed patient-provided medicine instructions are used for reminder content.
- The AI call verifies the recipient before disclosing medicine details, identifies itself as AI, and must not provide medical advice.
- Dose activity is self-reported, not proof of ingestion.
- Patient contact details are stored in the backend SQLite database. Protect the server and database, use HTTPS in deployment, restrict access, and establish retention/deletion procedures before real patient use.
- This is a prototype, not a certified clinical or telecom compliance solution. Review local legal and clinical requirements before deployment.
