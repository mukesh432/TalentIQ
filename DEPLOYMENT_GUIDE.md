# TalentIQ — Production Deployment Guide

This guide documents local Windows verification and recommended production hosting for **TalentIQ** (`FastAPI` backend + `Streamlit` frontend + `MongoDB Atlas` + `Gemini API`).

---

## 1. Architecture Overview

| Component | Entry Point / Service | Runtime Requirements |
| --- | --- | --- |
| **Backend API** | `uvicorn backend.main:app` | Python 3.11+, FastAPI, PyMuPDF, ReportLab, Pillow |
| **Frontend UI** | `streamlit run frontend/app.py` | Python 3.11+, Streamlit, Plotly |
| **Database** | MongoDB Atlas (`MONGODB_URI`) | TLS 1.2+, Atlas IP allowlist |
| **AI Engine** | Google Gemini (`google-genai`) | `GEMINI_API_KEY`, outbound HTTPS |
| **Voice / TTS** | `edge-tts` primary, `gTTS` fallback + browser `SpeechSynthesis` | Outbound HTTPS (gTTS/Edge-TTS), browser HTTPS for mic/audio |
| **Coding Sandbox** | `CodingService._run_in_sandbox` | `python` (always), optional `node`, `javac`/`java`, `g++` |

---

## 2. Windows Local Verification Commands

### Backend Only
```powershell
.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000 --reload
```

### Frontend Only (in a second terminal)
```powershell
.venv\Scripts\streamlit.exe run frontend\app.py --server.port 8501
```

### Unified Development Launcher
```powershell
.venv\Scripts\python.exe run.py
```

### Automated Test Suite
```powershell
.venv\Scripts\pytest.exe backend/tests -v
```

---

## 3. Recommended Production Hosting Architecture

Because TalentIQ runs **two long-lived web processes** (FastAPI + Streamlit) plus an **isolated coding subprocess sandbox** (requiring Python, Node.js, JDK, or g++ if multi-language execution is enabled), **split-service container/PaaS hosting** is recommended over serverless or Streamlit-only free hosting:

- **Recommended Option A — Render / Railway (2 Web Services + MongoDB Atlas):**
  - **Backend Service (Docker / Python Web Service):** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
    - Needs a paid/always-on tier (e.g., Render Starter ~\$7/mo or Railway Hobby ~\$5/mo) to avoid cold starts during live interviews and to install `nodejs`, `default-jdk`, and `g++` if multi-language coding execution is desired.
  - **Frontend Service (Python Web Service):** `streamlit run frontend/app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true`
    - Set `BACKEND_URL=https://<your-backend-service-url>`.
  - **Database:** MongoDB Atlas (M0 Free Tier for low-traffic staging; M10+ for production backups & dedicated SLA).

- **Option B — Single Linux VM / Cloud Run / DigitalOcean Droplet (Docker Compose + Reverse Proxy):**
  - Nginx/Caddy terminating HTTPS (required for browser microphone `getUserMedia`!) and routing `/` -> Streamlit (`8501`) and `/api/` -> FastAPI (`8000`).

---

## 4. Resolving Step 17 Live Integration Blockers Before Go-Live

1. **MongoDB Atlas `TLSV1_ALERT_INTERNAL_ERROR`:**
   - Open MongoDB Atlas → **Network Access** → add your deployment host's static outbound IP(s) (or temporary `0.0.0.0/0` only if required by dynamic PaaS IPs, paired with strong database credentials).
   - Verify the Atlas cluster is **Active** (not paused) and uses TLS 1.2+.
   - Never disable TLS certificate verification (`tlsAllowInvalidCertificates=true` must NOT be used).
2. **Edge-TTS HTTP `403`:**
   - Microsoft's `speech.platform.bing.com` endpoint may reject requests depending on `edge-tts` token rotation or datacenter IP reputation.
   - TalentIQ's `SpeechService` automatically falls back to `gTTS` (verified producing valid MP3 audio) and browser `window.speechSynthesis`. Test `edge-tts` upgrade (`pip install -U edge-tts`) before release if Edge-TTS neural pitch is required.
3. **Browser Microphone & HTTPS:**
   - Browsers block `navigator.mediaDevices.getUserMedia` on non-HTTPS origins (except `localhost`/`127.0.0.1`). Production deployment **must** serve Streamlit over `https://`.
