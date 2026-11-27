# RailSaathi 🚆🇮🇳

**Voice-First Indian Railway AI Assistant — Phase 1 Backend**

RailSaathi is an intelligent railway assistant designed for Indian Railways passengers. Eventually, users will be able to call an Indian phone number and ask train questions naturally in **Hindi**, **Hinglish**, or **English**, with the AI providing instant real-time answers over voice.

> **Current Scope: Phase 1 ONLY**  
> A high-performance, modular Python backend powered by **FastAPI**, **HTTPX**, and **Pydantic** that retrieves, validates, and normalizes live train information using the **RailRadar API**.

---

## 🌟 Key Features (Phase 1)

1. **Live Train Telemetry & Status:**
   - Real-time GPS coordinates (latitude, longitude), current speed (km/h), and heading.
   - Accurate delay computation (in minutes) and operational running status.
   - Last reported station (departed milestone) and next approaching station.
   - Scheduled vs. estimated arrival timings and platform allocations.

2. **Data Freshness Engine (No Hallucinations):**
   - Strictly enforces factual data integrity; never invents or guesses railway information.
   - Categorizes every response into:
     - `LIVE`: Verified active GPS telemetry received recently.
     - `ESTIMATED`: Schedule-projected or interpolated calculations.
     - `STALE`: Telemetry timestamp older than configured threshold (>45 minutes).

3. **Voice-Ready Summaries for Telephony:**
   - Every train query automatically produces a concise, natural language voice sentence (`voice_summary`) tailored for Speech-to-Text (STT), Text-to-Speech (TTS), and Gemini Voice LLMs in Phase 2.

4. **Resilient Error & Rate-Limit Handling:**
   - `400 Bad Request`: Rejects non-digit or malformed train numbers before hitting upstream.
   - `404 Not Found`: Cleanly handles unlisted, invalid, or inactive trains.
   - `429 Too Many Requests`: Propagates upstream rate limits with `Retry-After` headers.
   - `502 Bad Gateway`: Handles upstream authentication errors or RailRadar API communication issues.
   - `504 Gateway Timeout`: Gracefully surfaces upstream timeouts.

---

## 🏗️ Architecture & Project Structure

```
HomingoHack/
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI application, CORS, exception handlers
│   ├── config.py                # Environment configuration using pydantic-settings
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes.py            # API routes (/, /health, /api/trains/{train_number}/live)
│   ├── models/
│   │   ├── __init__.py
│   │   ├── common.py            # WelcomeResponse, ErrorResponse schemas
│   │   ├── health.py            # HealthResponse schema
│   │   └── train.py             # LiveTrainResponse, StationInfo, LocationInfo, DataFreshness
│   └── services/
│       ├── __init__.py
│       └── railway_service.py   # RailRadar client, data parsing, freshness scoring, voice summary
├── tests/
│   ├── __init__.py
│   ├── conftest.py              # Pytest fixtures and mocked RailRadar payloads
│   ├── test_api.py              # Integration tests for all API endpoints & error flows
│   └── test_railway_service.py  # Unit tests for service logic, validation, and freshness
├── .env.example                 # Template for environment configuration
├── .gitignore                   # Standard Python/IDE ignore rules
├── pytest.ini                   # Pytest configuration
├── requirements.txt             # Python dependencies
└── README.md                    # Project documentation
```

---

## 🚀 Getting Started

### Prerequisites
- Python 3.11 or higher
- RailRadar API Key (Register at [railradar.in/docs/quickstart](https://railradar.in/docs/quickstart))

### 1. Clone & Set Up Virtual Environment

```bash
# Navigate to the repository
cd d:\CODE\ANTIGRAVITY\HomingoHack

# Create virtual environment (optional but recommended)
python -m venv .venv

# Activate virtual environment
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Windows (CMD):
.venv\Scripts\activate.bat
# Linux/macOS:
source .venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Create a `.env` file based on `.env.example`:

```bash
cp .env.example .env
```

Edit `.env` and insert your credentials:
```env
RAILRADAR_API_KEY=your_railradar_api_key_here
RAILRADAR_BASE_URL=https://api.railradar.in
RAILRADAR_TIMEOUT_SECONDS=10.0

# Phase 2: Gemini LLM (Text understanding) & Sarvam AI (Voice output)
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
SARVAM_API_KEY=your_sarvam_api_key_here
SARVAM_TTS_MODEL=bulbul:v3
SARVAM_TTS_SPEAKER=priya

STALE_DATA_THRESHOLD_MINUTES=45
ENVIRONMENT=development
APP_HOST=0.0.0.0
APP_PORT=8000
DEBUG=false
```

---

## 💻 Running the Application

Start the FastAPI application with Uvicorn:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Once running, access:
- **Interactive Voice Testing UI:** [http://localhost:8000/ui](http://localhost:8000/ui)
- **Interactive Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc Documentation:** [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## 🎙️ Interactive Voice Testing UI (`/ui`)

A purpose-built web console is integrated into the backend at `http://localhost:8000/ui` to preview and test the exact audio responses intended for voice callers:

1. **Browser Speech Synthesis (TTS):** Plays the synthesized `voice_summary` using browser voices with prioritization for Indian English (`en-IN`) and Hindi (`hi-IN`).
2. **Speed & Pitch Controls:** Adjust speech rate (0.75x – 1.5x) and pitch to test caller telephony intelligibility.
3. **Animated Waveform:** Live audio visualizer active during speech.
4. **Dual Mode:**
   - **Live API Mode:** Enter any 4 or 5-digit Indian Railways train number to fetch live status from RailRadar.
   - **Simulate Mode:** Switch between instant scenarios without external credentials (On-Time, 25m Delayed, Stale Telemetry >90m, Schedule Estimate).

---

## 📡 API Endpoints

### 1. `GET /` — Welcome & API Status
Returns service identity, version, and documentation links.

**Response (200 OK):**
```json
{
  "service": "RailSaathi",
  "message": "Welcome to RailSaathi - Voice-First Indian Railway AI Assistant API",
  "status": "operational",
  "version": "1.0.0",
  "docs_url": "/docs"
}
```

---

### 2. `GET /health` — Health Check
Checks server availability and verifies if `RAILRADAR_API_KEY` is configured.

**Response (200 OK):**
```json
{
  "status": "healthy",
  "service": "RailSaathi",
  "version": "1.0.0",
  "railradar_configured": true,
  "timestamp": "2026-11-24T10:15:00.000000Z"
}
```

---

### 3. `GET /api/trains/{train_number}/live` — Live Train Status & Station Arrival
Retrieves current running status, delay, telemetry, station checkpoints, target station predictions, and voice summary.

#### Path & Query Parameters
- `train_number` (string, path): 4 or 5-digit Indian Railways train number (e.g. `12919`, `12952`, `22436`).
- `station` (string, query, optional): Boarding or destination station code or name (e.g. `?station=BPL`, `?station=Mathura`, `?station=MTJ`) to calculate arrival time (ETA), expected platform, and remaining intermediate halts.

#### Sample Request
```bash
curl -X GET "http://localhost:8000/api/trains/12919/live?station=BPL" -H "Accept: application/json"
```

#### Sample Response:
```json
{
  "train_number": "12919",
  "train_name": "Malwa SF Express",
  "running_status": "Running on Time",
  "delay_minutes": 0,
  "is_delayed": false,
  "current_location": {
    "latitude": 27.1767,
    "longitude": 78.0081,
    "speed_kmh": 85.0,
    "bearing_degrees": 340.5,
    "segment_progress": 0.65,
    "readable_location": "Between Agra Cantt and Mathura Jn (moving at 85.0 km/h) | Coords: (27.1767, 78.0081)"
  },
  "target_station": {
    "station_code": "BPL",
    "station_name": "Bhopal Jn",
    "status": "Upcoming Stop (3 stops away)",
    "scheduled_arrival": "17:30",
    "expected_arrival": "17:30",
    "platform": "1",
    "delay_minutes": 0,
    "stations_remaining_count": 3,
    "distance_remaining_km": 508.0,
    "is_next_stop": false,
    "has_arrived": false,
    "has_departed": false,
    "voice_summary_target": "Train 12919 Malwa SF Express is running on time. It is expected to reach your station, Bhopal Jn, at 17:30 on Platform 1, with 3 stops remaining."
  },
  "last_reported_station": {
    "station_code": "AGC",
    "station_name": "Agra Cantt",
    "has_departed": true
  },
  "next_station": {
    "station_code": "MTJ",
    "station_name": "Mathura Jn",
    "scheduled_arrival": "11:05",
    "platform": "1",
    "has_departed": false
  },
  "journey_overview": {
    "origin_station_name": "New Delhi",
    "destination_station_name": "Indore Jn",
    "total_stations_count": 8,
    "completed_stations_count": 2,
    "remaining_stations_count": 6,
    "journey_progress_percent": 25.0
  },
  "voice_summary": "Train 12919 Malwa SF Express is running on time. It is expected to reach your station, Bhopal Jn, at 17:30 on Platform 1, with 3 stops remaining. Currently, the train is Between Agra Cantt and Mathura Jn (moving at 85.0 km/h).",
  "data_freshness": "LIVE"
}
```

---

## 🧪 Automated Testing

RailSaathi includes a comprehensive test suite covering live on-time trains, delays, stale data thresholds, estimated schedules, missing fields resilience, Exotel 8kHz PCM framing/VAD/WebSocket calling, and all upstream error codes (400, 404, 429, 502, 504).

All network calls to RailRadar, Gemini, and Sarvam are mocked, ensuring zero external dependencies and fast deterministic execution.

### Run Tests:
```bash
pytest -v
```

---

## 📞 Exotel Indian Phone Calling Setup (Voicebot Applet)

RailSaathi exposes a live bidirectional WebSocket endpoint compatible with **Exotel's Voicebot Applet**:

- **Dynamic Stream URL Endpoint:** `GET /api/telephony/exotel/endpoint` (returns `{"url": "wss://<your-host>/api/telephony/exotel/stream"}`)
- **Bidirectional Audio Stream:** `WS /api/telephony/exotel/stream` (`8000 Hz`, 16-bit mono Linear PCM, strict `320`-byte aligned chunks, energy VAD, DTMF 5-digit train lookup, and barge-in `clear` support)

### Quick Local Tunnel Test with ngrok:
1. Ensure `.env` has valid `RAILRADAR_API_KEY`, `GEMINI_API_KEY`, and `SARVAM_API_KEY`.
2. Start the server:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
3. Expose port `8000` over HTTPS/WSS using `ngrok`:
   ```bash
   ngrok http 8000
   ```
4. In your **Exotel Dashboard → App Builder (Passthru / Voicebot Applet)**:
   - Set **Sample Rate** to `8000 Hz` (`16-bit PCM` / `audio/x-raw`).
   - Either paste `wss://<your-ngrok-domain>/api/telephony/exotel/stream` directly or point the dynamic URL field to `https://<your-ngrok-domain>/api/telephony/exotel/endpoint`.
5. Call your Exophone number, speak in Hindi, Hinglish, or English (or press a 5-digit train number + `#` on your keypad), and interrupt anytime thanks to barge-in detection!

---

## 🗺️ Future Roadmap

1. **Live Station Boards & Coach Positions:**
   - Upcoming arrivals/departures at any station (`GET /v1/stations/{code}/live`) and coach composition details.
2. **Real-Time PNR & Seat Availability Lookups:**
   - Extend spoken queries with PNR confirmation predictions.
