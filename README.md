# DawaiSaathi

**Speak your prescription. Confirm the details. Stay on track.**

DawaiSaathi is a multilingual, voice-first prototype that helps users organise medicine instructions they already received from a qualified healthcare professional.

## Safety boundaries
- Does not diagnose, prescribe, recommend, calculate, or change doses.
- Does not infer missing medicine details.
- Requires explicit user confirmation before saving an entry.
- Dose activity is self-reported, not proof of ingestion.
- The browser may use an online speech recognition service depending on browser implementation.
- Data is stored locally in the browser in this prototype. Clearing browser storage may delete it.

## Languages
English, Tamil and Hindi UI labels. Speech recognition support depends on browser/device language support.

## Run locally

### Backend (PowerShell)
```powershell
cd backend
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Add GEMINI_API_KEY to backend/.env to enable Gemini
uvicorn app.main:app --reload --port 8000
```

### Frontend (new PowerShell window)
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```
Open http://localhost:5173

Without a Gemini key, the app operates in demo mode and asks the user to manually review all fields. The frontend can also be tested without the backend using its safe fallback.

## Environment variables
Backend `.env`:
- `GEMINI_API_KEY` — optional for demo; required for Gemini extraction.
- `GEMINI_MODEL` — defaults to `gemini-2.5-flash`.
- `CORS_ORIGINS` — comma-separated frontend origins.

Frontend `.env`:
- `VITE_API_URL` — backend URL.

Never commit `.env` files or expose API keys in frontend variables.

## API
- `GET /api/health`
- `POST /api/extract` with `{ "transcript": "...", "language": "en|ta|hi" }`

## Prototype limitations
The current reminder experience is an in-app schedule and manual dose log. It does not guarantee background notifications. Always verify the original prescription. If anything is unclear, ask a pharmacist or doctor.

## DotVoice voice-call medicine reminders

DawaiSaathi can place an automated outbound voice call at each reminder time using the DotVoice CPaaS API. The call speaks the medicine name and the exact details saved by the user. It does not infer or change dosage instructions.

### 1. Get DotVoice credentials

Ask your DotVoice account manager for:
- Vendor API key (`sk_...`).
- Assigned outbound DID and its exact trunk (`trunk` or `trunk2`).
- Confirmation that your deployed backend server's public IP is whitelisted.
- A positive wallet balance (DotVoice rejects calls when the balance is below INR 1).

In the DotVoice portal, open **My DIDs** and use the DID in the exact format required by the guide for the assigned trunk (the guide specifies the `0091...` form for API requests). Do not guess the DID or trunk.

### 2. Configure the backend

Copy `backend/.env.example` to `backend/.env` and fill in:

```env
DOTVOICE_API_KEY=your_real_dotvoice_api_key
DOTVOICE_FROM_DID=0091your_assigned_number
DOTVOICE_TRUNK=trunk2
DOTVOICE_GATEWAY=http://rec.mindserv.co:8000
DOTVOICE_WS=ws://rec.mindserv.co:8000/vendor/stream
APP_TIMEZONE=Asia/Kolkata
```

Keep `backend/.env` private. Never put the DotVoice API key in the React frontend or commit it to GitHub. Add the backend machine's public IP to DotVoice's IP whitelist. If you deploy the backend to a cloud host, whitelist that host's outbound public IP, not your laptop's local address.

### 3. Install audio prerequisites

The reminder call audio is generated in English, Tamil or Hindi using gTTS and converted to 8 kHz mono audio for DotVoice's G.711 mu-law WebSocket stream. Install FFmpeg on the backend machine and ensure `ffmpeg` is available on PATH. The backend Python dependencies are listed in `backend/requirements.txt`.

### 4. Start the app

Backend:

```powershell
cd backend
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env with your real credentials
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Frontend (another terminal):

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

### 5. Set up a patient's call reminders

1. Enter the patient's phone number in international format, e.g. `+919876543210`.
2. Enter only confirmed medicine reminder times in 24-hour format, comma-separated, e.g. `08:00,20:00`.
3. Add the medicine, review every extracted field against the prescription, and confirm it.
4. DawaiSaathi stores the reminder on the backend. The backend scheduler originates a DotVoice call at each configured time and streams the spoken reminder after the call is answered.
5. Remove a medicine in the app to deactivate its backend call schedule.

The scheduler uses the browser's IANA timezone (for example `Asia/Kolkata`). It runs on the backend, so the patient does not need to keep the web page open. Keep the backend process running continuously for scheduled calls.

### API endpoints added

- `POST /api/reminders` — save/update a confirmed medicine call schedule.
- `GET /api/reminders` — list configured schedules (phone numbers masked).
- `DELETE /api/reminders/{medicine_id}` — deactivate a schedule.
- `GET /api/calls` — recent outbound reminder call attempts.
- `GET /api/dotvoice/balance` — check the DotVoice wallet.
- `GET /api/health` — includes DotVoice configuration and stream connection status.

### Important limitations and costs

- DotVoice charges the vendor wallet for outbound calls. Its guide states that billing is applied after hang-up and the minimum billable duration is 30 seconds. Check your wallet and per-minute rates with DotVoice before enabling calls for real patients.
- DotVoice requires the API server IP to be whitelisted and the DID/trunk pair to match the portal assignment.
- This implementation makes one-way reminder calls; it does not yet understand spoken responses or confirm whether a patient took the medicine.
- gTTS needs internet access and FFmpeg is required for audio conversion. Voice availability and pronunciation should be tested on the actual backend host before patient use.
- Calls depend on the backend remaining online, DotVoice service availability, sufficient wallet balance, carrier delivery and the recipient answering. This is not an emergency or guaranteed-delivery service.
- Obtain the patient's explicit consent before saving their phone number or placing automated calls. Follow applicable telecom/DND and privacy requirements. Do not call third parties without their permission.
- Reminder times must be entered explicitly from the prescription or confirmed instructions. DawaiSaathi never derives a dose time from frequency text.
