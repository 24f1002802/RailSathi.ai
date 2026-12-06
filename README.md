# RailSaathi (`samvaad-ai`) 🚆🇮🇳

**Voice-First Indian Railways Live Tracker, Multilingual AI Assistant & Phone Helpline**

RailSaathi (`v2.0.0-alpha`) is a full-stack Indian Railways passenger assistant built with **FastAPI**, **Google Gemini (`gemini-3.5-flash-lite`)**, **Sarvam AI (`saaras:v4` STT & `bulbul:v3` TTS)**, **RailRadar**, and **Twilio / Exotel** telephony. Passengers can track live GPS train routes, scan physical tickets or station boards with Gemini Vision, speak in **11 Indian languages + Hinglish/English**, or use **zero-internet PSTN phone calls** (dial-in helpline or one-click callback) to hear live train status in natural regional voices.

---

## 🌟 Core Capabilities

### 1. Live Railway Tracking & Interactive GPS Map (`/ui`)
- **Spot Train & Trains Between Stations:** Autocomplete train/station search, live running status, delay computation, target-station ETA & platform prediction, and route milestone timeline/table view.
- **Interactive Leaflet GPS Map:** Live train coordinates with station-level fallback and Light / Dark / System theme-synced tiles.
- **Strict Data Freshness Engine:** Tags every telemetry payload as `LIVE`, `ESTIMATED`, or `STALE` (>45 minutes old by default) with zero-hallucination guardrails—plus built-in offline simulation scenarios (`/api/trains/simulate/{scenario}`: `on-time`, `delayed`, `stale`, `estimated`).

### 2. Multilingual Voice & Conversational NLU (13 Language Modes)
- **11 Indian Languages + Hinglish & English:** Hindi (`hi-IN`), Hinglish, English (`en-IN`), Bengali (`bn-IN`), Tamil (`ta-IN`), Telugu (`te-IN`), Marathi (`mr-IN`), Gujarati (`gu-IN`), Kannada (`kn-IN`), Malayalam (`ml-IN`), Punjabi (`pa-IN`), and Odia (`or-IN`).
- **Gemini Conversational Understanding:** Resolves casual, indirect, and multi-turn queries (e.g., *"Malwa wali gaadi kitni der mein aayegi?"*, *"12919 pakadni hai, ghar se niklun ya time hai?"*) alongside deterministic **0ms fast-paths** for bare train numbers and greetings.
- **Sarvam AI Speech Pipeline:** Voice-to-voice queries via **Saaras v4 STT** and **Bulbul v3 TTS** (`priya`, `22050 Hz` WAV by default for web, `8000 Hz` WAV for telephony).

### 3. Zero-Internet Phone Helpline (Twilio & Exotel)
- **Dial-In Voice Helpline (Twilio):** Callers dial your Twilio number, hear a pre-warmed Sarvam Hindi welcome (`POST /api/telephony/twilio/inbound` or root `POST /` webhook fallback), and speak in Hindi/regional languages or enter their 5-digit train number on the keypad (`/api/telephony/twilio/gather`).
  - *Smart Language Handling:* Bare train numbers / DTMF keypad inputs default to **Hindi (`hi-IN`)** (or keep the caller's active session language across turns), while spoken questions automatically reply in the caller's language.
- **Outbound "Request Callback" (`Call` Bottom Dock Tab):** From the **Phone Call Status** page (`📲 Request Callback` / `☎️ Dial Helpline`), enter any train number, optional station code, mobile number, and Hindi/English preference (`POST /api/telephony/call-status`) to receive a live spoken update call via **Twilio** or **Exotel**—with an automatic interactive **audio preview fallback** when telephony keys are omitted.
- **Exotel Voicebot WebSocket (`WS /api/telephony/exotel/stream`):** Bidirectional `8000 Hz` 16-bit mono PCM audio streaming (`320`-byte aligned framing) with energy-based VAD, DTMF `#` lookup, and barge-in interruption.

### 4. Smart Passenger Tools & Offline PWA
- **AI Ticket & Station-Board Vision Scanner (`POST /api/tickets/scan`):** Upload/snap a railway ticket or platform board to auto-extract train number, route, and PNR with Gemini Vision.
- **Coach Comfort Pulse (`/api/trains/{train_number}/coach-pulse`):** Crowd-sourced coach crowd, AC, and water-availability reports.
- **3 AM Wake-Up Alarm, Station Stays & Journey Share / RailMadad:** Destination wake-up alert, nearby stays, live journey sharing, grievance composer, and 24×7 helpline directory (`139`, `182`, `108`).
- **Offline / Low-Network PWA (`/sw.js`):** Service worker shell caching paired with local schedule dead-reckoning estimates.

### 5. Accounts, Google Sign-In & Razorpay Pro Tiers
- **Authentication:** Email/password registration (`PBKDF2` + HMAC tokens), Google OAuth 2.0 Sign-In (`GOOGLE_CLIENT_ID`), or Local Dev Email Chooser in `development` mode.
- **Freemium Quota & Billing:** Backed by SQLite (`railsaathi.db`), enforcing `FREE_AI_TRIAL_LIMIT=3` free AI queries with Razorpay Pro plans (`₹149/month`, `₹999/year`).

---

## 🔄 Request & Voice Architecture

```mermaid
flowchart LR
    Web["Web UI / PWA (/ui)"] -->|REST / Voice Audio| API["FastAPI (app/main.py & routes.py)"]
    Phone["Phone Callers (Twilio / Exotel)"] -->|Webhooks & 8kHz WS via ngrok| API
    API -->|Sliding-Window Limiter| RL["Rate Limit & Singleflight Cache"]
    API -->|NLU & Ticket Vision| Gemini["Google Gemini (gemini-3.5-flash-lite)"]
    API -->|Live GPS & ETA| RR["RailRadar API (60s TTL Cache)"]
    API -->|STT & TTS| Sarvam["Sarvam AI (saaras:v4 & bulbul:v3)"]
    API -->|Auth, Trials & Call Logs| DB["SQLite (railsaathi.db)"]
```

---

## 🏗️ Project Structure

```text
samvaad-ai/
├── app/
│   ├── __init__.py
│   ├── main.py                        # FastAPI lifespan HTTP pool (200 conns), CORS, rate limit & error handlers
│   ├── config.py                      # Pydantic Settings with .env mtime auto-reloading
│   ├── api/
│   │   └── routes.py                  # All REST, WebSocket, Twilio & Exotel webhook endpoints
│   ├── models/
│   │   ├── assistant.py               # Language registry, voice/text NLU query & response schemas
│   │   ├── auth.py                    # Auth, Google OAuth, subscription & Razorpay payment schemas
│   │   ├── common.py                  # WelcomeResponse & ErrorResponse
│   │   ├── health.py                  # HealthResponse
│   │   ├── telephony.py               # Outbound/inbound phone normalization, call state & status models
│   │   └── train.py                   # LiveTrainResponse, StationInfo, CoachPulse & ScannedTicketInfo
│   ├── services/
│   │   ├── assistant_service.py       # STT -> 0ms fast-paths / Gemini NLU -> RailRadar -> TTS pipeline
│   │   ├── auth_service.py            # SQLite users, PBKDF2/HMAC auth, quotas & Razorpay plans
│   │   ├── cache_service.py           # LRU TTL cache + singleflight request coalescing
│   │   ├── coach_pulse_service.py     # Crowd-sourced coach reports
│   │   ├── exotel_service.py          # Bidirectional Exotel Voicebot WebSocket state machine
│   │   ├── llm_service.py             # Gemini NLU, multilingual reply generator & Vision ticket extractor
│   │   ├── outbound_call_service.py   # Twilio/Exotel/demo outbound calling, SQLite call logs & WAV cache
│   │   ├── railway_service.py         # RailRadar client, station ETA calculator & freshness classifier
│   │   ├── rate_limit_service.py      # Sliding-window IP rate limiter (120 req/min default)
│   │   ├── sarvam_stt_service.py      # Sarvam AI Saaras STT client
│   │   ├── sarvam_tts_service.py      # Sarvam AI Bulbul TTS client + audio cache
│   │   ├── session_service.py         # Multi-turn conversation & CallSid session memory
│   │   └── telephony_audio.py         # 8kHz PCM16/WAV transcoding & energy VAD
│   └── static/
│       ├── index.html                 # Single-page responsive Web UI (/ui)
│       ├── manifest.webmanifest       # PWA manifest
│       ├── sw.js                      # Offline service worker (/sw.js)
│       ├── css/styles.css             # Custom animations, waveform & scrollbar styling
│       └── js/                        # Modular frontend: app, auth, autocomplete, booking, map,
│                                      # smart-features, state, theme, train-view, utilities, voice-chat
├── tests/                             # 69 automated mocked pytest tests
│   ├── conftest.py
│   ├── test_api.py
│   ├── test_assistant.py
│   ├── test_exotel.py
│   ├── test_outbound_calls.py
│   ├── test_railway_service.py
│   └── test_scale_auth_subscription.py
├── .env.example                       # Environment template matching active .env configuration
├── pytest.ini                         # Pytest asyncio configuration
├── requirements.txt                   # Python dependencies
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites
- **Python 3.11+**
- **Core API Keys:**
  - `RAILRADAR_API_KEY` — live Indian Railways train telemetry ([railradar.in](https://railradar.in/))
  - `GEMINI_API_KEY` — NLU, conversational replies, and ticket Vision scan ([aistudio.google.com/apikey](https://aistudio.google.com/apikey))
  - `SARVAM_API_KEY` — Indian language STT & TTS ([dashboard.sarvam.ai](https://dashboard.sarvam.ai/))
- **Optional Integrations:**
  - **Twilio** or **Exotel** credentials + `ngrok` for live PSTN phone calls (falls back to interactive web audio preview if omitted)
  - **Google OAuth Client ID** & **Razorpay** keys for live Google Sign-In & Pro checkout

### 1. Setup Virtual Environment & Install Dependencies

```powershell
cd d:\CODE\ANTIGRAVITY\samvaad-ai

python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows PowerShell
# source .venv/bin/activate       # Linux/macOS

pip install -r requirements.txt
```

### 2. Configure `.env` from `.env.example`

```powershell
copy .env.example .env
```

Minimum active configuration in `.env` (matching [`.env.example`](.env.example)):

```env
# RailRadar API credentials
RAILRADAR_API_KEY=your_railradar_api_key_here
RAILRADAR_BASE_URL=https://api.railradar.in
RAILRADAR_TIMEOUT_SECONDS=10.0
STALE_DATA_THRESHOLD_MINUTES=45

# Application Runtime
ENVIRONMENT=development
APP_HOST=0.0.0.0
APP_PORT=8000
DEBUG=false

# Google Gemini LLM
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite

# Sarvam AI Speech
SARVAM_API_KEY=your_sarvam_api_key_here
SARVAM_TTS_MODEL=bulbul:v3
SARVAM_TTS_SPEAKER=priya
SARVAM_TTS_SAMPLE_RATE=22050

# Outbound & Inbound Telephony (Twilio)
TELEPHONY_PROVIDER=twilio
PUBLIC_BASE_URL=https://your-ngrok-domain.ngrok-free.app
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your_twilio_auth_token_here
TWILIO_FROM_NUMBER=+1xxxxxxxxxx
```

*(Note: `get_settings()` caches configuration by `.env` file `mtime`, so edits to `.env` are picked up automatically on subsequent requests.)*

---

## 💻 Running the Application

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

> **Windows Tip:** Omit `--reload` when running persistent background instances on Windows to avoid WatchFiles socket lock errors (`WinError 10048`) across restarts.

Once running, open:
- **RailSaathi Web App:** http://localhost:8000/ui
- **Interactive Swagger Docs:** http://localhost:8000/docs
- **ReDoc API Reference:** http://localhost:8000/redoc
- **Credential & Health Check:** http://localhost:8000/health

---

## 📞 Phone Call Setup (Twilio & Exotel)

### Option A: Twilio Inbound Helpline + Outbound Callback
1. Start the FastAPI server on port `8000`:
   ```powershell
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
2. Expose port `8000` over HTTPS with `ngrok`:
   ```powershell
   ngrok http 8000
   ```
3. Copy the forwarding HTTPS URL (e.g. `https://xxxx.ngrok-free.app`) into `PUBLIC_BASE_URL` in `.env`, set `TELEPHONY_PROVIDER=twilio`, and fill in `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM_NUMBER`.
4. **Configure Inbound Helpline in Twilio Console:**
   - Go to **Phone Numbers → Manage → Active numbers** and select your Twilio number.
   - Under **Voice Configuration → A call comes in**, set **Webhook (`HTTP POST`)** to:
     ```text
     https://xxxx.ngrok-free.app/api/telephony/twilio/inbound
     ```
     *(Root `POST /` also forwards to the same inbound welcome flow as a safeguard.)*
   - On **Twilio Trial accounts**, verify destination numbers under **Verified Caller IDs** and enable **India (+91)** under **Voice → Settings → Geo Permissions**.
5. **Test Callback & Helpline in the Web UI:**
   - Open http://localhost:8000/ui → **Call** tab in the bottom taskbar (or **📞 Call Me Status** inside any live train view) to switch between **📲 Request Callback** and **☎️ Dial Helpline**.

### Option B: Exotel Voicebot Applet (Indian ExoPhone)
- **Dynamic WebSocket Lookup:** `GET /api/telephony/exotel/endpoint` (returns `wss://<host>/api/telephony/exotel/stream`).
- **Bidirectional PCM Stream:** `WS /api/telephony/exotel/stream` (`8000 Hz`, 16-bit mono PCM, `320`-byte aligned chunks, energy VAD, DTMF `#` train lookup, and barge-in interruption).

---

## 📡 API Reference Summary

| Category | Method & Path | Description |
| :--- | :--- | :--- |
| **System & PWA** | `GET /`, `POST /`, `GET /health`, `GET /ui`, `GET /sw.js` | API info, Twilio root fallback, health status, Web UI, PWA worker |
| **Train Telemetry** | `GET /api/trains/{train_number}/live` | Live GPS, delay, station timeline, optional `?station=` ETA & voice summary |
| **Search & Routes** | `GET /api/trains/search`, `GET /api/stations/search`, `GET /api/trains/between/{from_station}/{to_station}` | Autocomplete & trains between stations (with optional `?date=`) |
| **Demo Simulator** | `GET /api/trains/simulate/{scenario}` | Deterministic demo telemetry (`on-time`, `delayed`, `stale`, `estimated`) |
| **AI Assistant** | `POST /api/assistant/query`, `POST /api/assistant/voice`, `DELETE /api/assistant/session/{session_id}` | Text & voice NLU + RailRadar + Sarvam TTS with multi-turn session memory |
| **Speech (Sarvam)** | `POST /api/voice/stt`, `POST /api/voice/tts`, `GET /api/languages` | Direct Saaras STT, Bulbul TTS & 13 language options |
| **Outbound Calls** | `POST /api/telephony/call-status`, `GET /api/telephony/calls`, `GET /api/telephony/calls/{call_id}` | Trigger outbound callback & list persisted SQLite call logs |
| **Twilio Webhooks** | `GET/POST /api/telephony/twilio/inbound`, `POST /api/telephony/twilio/gather`, `GET/POST /api/telephony/twilio/twiml/{call_id}`, `GET /api/telephony/audio/{call_id}.wav`, `POST /api/telephony/status-callback/{call_id}` | Inbound welcome/gather TwiML, outbound TwiML, 8kHz Sarvam WAV audio & status webhooks |
| **Exotel Stream** | `GET /api/telephony/exotel/endpoint`, `WS /api/telephony/exotel/stream` | Dynamic Exotel WSS discovery & bidirectional PCM stream |
| **Smart Features** | `POST /api/tickets/scan`, `GET/POST /api/trains/{train_number}/coach-pulse` | Gemini Vision ticket/board scanner & crowd-sourced coach comfort pulse |
| **Auth & Billing** | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/google/config`, `POST /api/auth/google`, `GET /api/auth/me`, `GET /api/subscriptions/*`, `POST /api/subscriptions/create-order`, `POST /api/subscriptions/checkout`, `POST /api/subscriptions/cancel` | Account auth, Google Sign-In, trial quota (`3` free queries) & Razorpay Pro checkout |

---

## 🧪 Automated Testing

All upstream external integrations (RailRadar, Gemini, Sarvam AI, Twilio, and Exotel) are mocked for deterministic offline execution:

```powershell
pytest -v
```

*(Verified **69 tests** across `tests/test_api.py`, `tests/test_assistant.py`, `tests/test_exotel.py`, `tests/test_outbound_calls.py`, `tests/test_railway_service.py`, and `tests/test_scale_auth_subscription.py`.)*
