# RailSaathi (`samvaad-ai`) 🚆🇮🇳

**Voice-First Indian Railways Live Tracker, AI Assistant & Phone Helpline**

RailSaathi is a full-stack, voice-first Indian Railways passenger assistant built with **FastAPI**, **Google Gemini**, **Sarvam AI (STT/TTS)**, **RailRadar**, and **Twilio / Exotel** telephony. Passengers can search trains, inspect live GPS routes, scan physical tickets with Gemini Vision, talk to the AI in **11 Indian languages + Hinglish/English**, or **call a phone number / request an instant callback** to hear live train status in Sarvam AI's voice.

---

## 🌟 Key Features

### 1. Live Railway Data & Interactive GPS Dashboard (`/ui`)
- **Spot Train & Trains Between Stations:** Autocomplete train/station search, live running status, delay computation, target station ETA & platform prediction, and journey progress overview.
- **Interactive Live GPS Map:** Leaflet map showing live train coordinates with station-level fallback and Light / Dark / System theme-synced map tiles.
- **Data Freshness Engine:** Categorizes responses as `LIVE`, `ESTIMATED`, or `STALE` (>45 minutes old) with strict zero-hallucination guarantees, plus offline demo scenarios (`/api/trains/simulate/{scenario}`).

### 2. Multilingual AI Voice & Text Assistant
- **11 Indian Languages + Hinglish & English:** Hindi, Hinglish, English, Bengali, Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi, and Odia.
- **Indirect & Conversational NLU (Gemini):** Understands casual, indirect, and multi-turn queries (e.g., *"Malwa wali gaadi kitni der mein aayegi?"*, *"12919 pakadni hai, ghar se niklun ya time hai?"*) with deterministic 0ms fast-paths for train numbers and greetings.
- **Sarvam AI Speech Pipeline:** Voice-to-voice queries via **Saaras v4 STT** and **Bulbul v3 TTS** (`POST /api/assistant/voice`, `/api/assistant/query`, `/api/voice/stt`, `/api/voice/tts`).

### 3. Phone Call Train Status (Inbound & Outbound)
- **Dial-In Voice Helpline (Twilio):** Callers dial your Twilio number and ask by voice or 5-digit keypad (`POST /api/telephony/twilio/inbound` & `/gather`) and hear live status in Sarvam AI's voice (`<Play>` with 8kHz WAV streaming).
- **Outbound "Call Me Status":** From the **Call** dock tab or any Live Train page, enter your mobile number and RailSaathi calls you via **Twilio** or **Exotel** (`POST /api/telephony/call-status`) with live status tracking (`GET /api/telephony/calls`) — plus a `demo` audio preview fallback when telephony keys are not configured.
- **Exotel Voicebot WebSocket:** Bidirectional 8kHz PCM streaming (`WS /api/telephony/exotel/stream`) with energy-based VAD, DTMF `#` train lookup, and barge-in interruption.

### 4. Smart Passenger Tools & PWA
- **AI Ticket / Board Vision Scanner (`POST /api/tickets/scan`):** Upload or snap a photo of a railway ticket or station board to auto-extract train number, route, and PNR and open live tracking.
- **Coach Comfort Pulse (`/api/trains/{train_number}/coach-pulse`):** Live crowd-sourced coach crowd, AC, and water reports.
- **3 AM Wake-Up Alarm (Pro):** GPS + ETA chime and spoken alert before your destination station.
- **Offline / Low-Network PWA (`/sw.js`):** Service worker caching for shell assets and dead-reckoning schedule estimates.
- **Rail Care & Utilities:** Station Stays, Journey Share & RailMadad Grievance composer, and 24×7 Support Care desk (`139`, `182`, `108`).

### 5. Accounts, Google Sign-In & Pro Subscriptions
- Optional email/password auth, Google Sign-In (`GOOGLE_CLIENT_ID`), free AI trial quota tracking (`FREE_AI_TRIAL_LIMIT=3`), and Razorpay checkout integration backed by SQLite (`railsaathi.db`).

---

## 🏗️ Project Architecture

```text
samvaad-ai/
├── app/
│   ├── __init__.py
│   ├── main.py                        # FastAPI app, lifespan HTTP pool, rate limit & exception handlers
│   ├── config.py                      # Pydantic Settings loading .env with mtime auto-reload
│   ├── api/
│   │   └── routes.py                  # All REST, WebSocket & Twilio/Exotel webhook routes
│   ├── models/
│   │   ├── assistant.py               # NLU intent, voice/text query & supported language schemas
│   │   ├── auth.py                    # Auth, Google OAuth, subscription & Razorpay schemas
│   │   ├── common.py                  # WelcomeResponse, ErrorResponse
│   │   ├── health.py                  # HealthResponse
│   │   ├── telephony.py               # Outbound/inbound call request, normalization & status schemas
│   │   └── train.py                   # LiveTrainResponse, StationInfo, CoachPulse, ScannedTicketInfo
│   ├── services/
│   │   ├── assistant_service.py       # STT -> fast-paths/Gemini NLU -> RailRadar -> TTS orchestrator
│   │   ├── auth_service.py            # SQLite auth, PBKDF2 passwords, HMAC tokens & Razorpay plans
│   │   ├── cache_service.py           # LRU TTL cache + singleflight coalescing
│   │   ├── coach_pulse_service.py     # Crowd-sourced coach crowd/AC/water reports
│   │   ├── exotel_service.py          # Bidirectional Exotel Voicebot WebSocket session
│   │   ├── llm_service.py             # Gemini NLU, reply generation & ticket vision extraction
│   │   ├── outbound_call_service.py   # Twilio/Exotel/demo outbound calling, SQLite call logs & WAV cache
│   │   ├── railway_service.py         # RailRadar client, ETA computation & freshness scoring
│   │   ├── rate_limit_service.py      # Sliding-window IP rate limiter
│   │   ├── sarvam_stt_service.py      # Sarvam AI Saaras Speech-to-Text client
│   │   ├── sarvam_tts_service.py      # Sarvam AI Bulbul Text-to-Speech client
│   │   ├── session_service.py         # Multi-turn conversation memory
│   │   └── telephony_audio.py         # 8kHz PCM16/WAV framing & energy VAD
│   └── static/
│       ├── index.html                 # Single-page responsive web UI (/ui)
│       ├── manifest.webmanifest       # PWA manifest
│       ├── sw.js                      # Offline service worker (/sw.js)
│       ├── css/styles.css             # Custom animations, waveform & scrollbar styles
│       └── js/                        # Modular frontend (app, auth, autocomplete, booking, map,
│                                      # smart-features, state, theme, train-view, utilities, voice-chat)
├── tests/                             # 68 automated tests (API, Assistant, Exotel, Telephony, Auth, UI)
├── .env.example                       # Environment configuration template
├── pytest.ini                         # Pytest configuration
├── requirements.txt                   # Python dependencies
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites
- Python 3.11 or higher
- API keys in `.env`:
  - **RailRadar API Key** (live train telemetry)
  - **Google Gemini API Key** (NLU, spoken replies, ticket vision scan)
  - **Sarvam AI API Key** (Indian language STT & TTS)
  - *(Optional)* **Twilio** or **Exotel** credentials for real PSTN phone calls
  - *(Optional)* **Google OAuth Client ID** & **Razorpay** keys for Sign-In & Pro checkout

### 1. Create Virtual Environment & Install Dependencies

```powershell
# Navigate to the repository
cd d:\CODE\ANTIGRAVITY\samvaad-ai

# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows PowerShell
# source .venv/bin/activate       # Linux/macOS

# Install packages
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env` and fill in your credentials:

```powershell
copy .env.example .env
```

Key settings in `.env`:
```env
RAILRADAR_API_KEY=your_railradar_api_key
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
SARVAM_API_KEY=your_sarvam_api_key

# Optional: Phone Calling (Twilio or Exotel)
TELEPHONY_PROVIDER=twilio
PUBLIC_BASE_URL=https://your-ngrok-or-domain-url
TWILIO_ACCOUNT_SID=AC...
TWILIO_AUTH_TOKEN=...
TWILIO_FROM_NUMBER=+1...
```

*(Note: `get_settings()` watches `.env` modification time, so changes to `.env` take effect automatically.)*

---

## 💻 Running the Application

### Start the Server
```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
*(Add `--reload` for live code reloading during development; omit `--reload` on Windows if you want clean background restarts without reloader socket locks.)*

Once running, open:
- **RailSaathi Web App:** [http://localhost:8000/ui](http://localhost:8000/ui)
- **Interactive Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc API Docs:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **Health Check:** [http://localhost:8000/health](http://localhost:8000/health)

---

## 📞 Phone Call Setup (Twilio & Exotel)

### Option A: Twilio Inbound + Outbound Calls (Recommended for Quick Setup)
1. Start the local server:
   ```powershell
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
2. Expose port `8000` over HTTPS using `ngrok`:
   ```powershell
   ngrok http 8000
   ```
3. Copy the HTTPS URL (e.g. `https://xxxx.ngrok-free.app`) into `PUBLIC_BASE_URL` in `.env`, along with `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM_NUMBER`.
4. **For Inbound Calls (users calling your Twilio number):**
   - In Twilio Console → **Phone Numbers → Manage → Active numbers** → select your number.
   - Under **Voice Configuration → A call comes in**, set **Webhook** (`HTTP POST`) to:
     ```text
     https://xxxx.ngrok-free.app/api/telephony/twilio/inbound
     ```
   - *(Trial accounts)* Verify your destination phone under **Verified Caller IDs** and enable **India (+91)** under **Voice → Settings → Geo Permissions**.
5. **For Outbound "Call Me" Status:**
   - Open [http://localhost:8000/ui](http://localhost:8000/ui) → **Call** in the bottom taskbar (or **📞 Call Me Status** on any live train page) → enter your train number & mobile number → click **📞 Call Me Now**.

### Option B: Exotel Voicebot Applet (Indian ExoPhone)
- **Dynamic WebSocket URL:** `GET /api/telephony/exotel/endpoint` (returns `wss://<host>/api/telephony/exotel/stream`)
- **Bidirectional PCM Stream:** `WS /api/telephony/exotel/stream` (`8000 Hz`, 16-bit mono PCM, `320`-byte aligned chunks, energy VAD, DTMF `#` train lookup, and barge-in `clear` support).
- Point Exotel's **Voicebot Applet** to `https://<your-ngrok-domain>/api/telephony/exotel/endpoint`.

---

## 📡 Core API Endpoints

| Category | Method & Path | Description |
| :--- | :--- | :--- |
| **System & UI** | `GET /`, `GET /health`, `GET /ui`, `GET /sw.js` | API status, credential health check, Web UI, PWA worker |
| **Train Telemetry** | `GET /api/trains/{train_number}/live` | Live GPS, delay, station milestones, ETA (`?station=`) & voice summary |
| **Train & Route Search** | `GET /api/trains/search`, `GET /api/stations/search`, `GET /api/trains/between/{from}/{to}` | Autocomplete search & trains between stations (with optional `?date=`) |
| **Demo Simulator** | `GET /api/trains/simulate/{scenario}` | Pre-configured telemetry (`on-time`, `delayed`, `stale`, `estimated`) |
| **AI Assistant** | `POST /api/assistant/query`, `POST /api/assistant/voice`, `DELETE /api/assistant/session/{id}` | Text/voice NLU + RailRadar + Sarvam TTS with multi-turn session memory |
| **Speech (Sarvam)** | `POST /api/voice/stt`, `POST /api/voice/tts`, `GET /api/languages` | Direct Saaras STT, Bulbul TTS & supported language metadata |
| **Phone Calls** | `POST /api/telephony/call-status`, `GET /api/telephony/calls`, `GET /api/telephony/calls/{call_id}` | Trigger outbound status calls & query persisted call records |
| **Twilio Webhooks** | `POST /api/telephony/twilio/inbound`, `POST /api/telephony/twilio/gather`, `GET /api/telephony/audio/{id}.wav` | Inbound call greeting, speech/DTMF gather & 8kHz Sarvam WAV streaming |
| **Exotel WebSocket** | `GET /api/telephony/exotel/endpoint`, `WS /api/telephony/exotel/stream` | Dynamic endpoint & bidirectional PCM call stream |
| **Smart Features** | `POST /api/tickets/scan`, `GET/POST /api/trains/{train_number}/coach-pulse` | Gemini Vision ticket/board scanner & crowd-sourced coach pulse |
| **Auth & Pro** | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/google`, `GET /api/subscriptions/*`, `POST /api/subscriptions/checkout` | Passenger accounts, Google OAuth, entitlement & Razorpay Pro activation |

---

## 🧪 Automated Testing

All upstream external API calls (RailRadar, Gemini, Sarvam AI, Twilio, Exotel) are mocked in the test suite for deterministic offline execution.

```powershell
pytest -v
```

*(Currently **68 tests** covering API routes, NLU & voice pipelines, Exotel audio framing/WebSockets, Twilio inbound/outbound calling, auth/subscriptions, smart features, and UI contracts.)*
