# TalentIQ — AI Powered Interview Preparation Platform

**Practice Smarter. Interview Better. Get Hired.**

---

## 1. Project Introduction
**TalentIQ** is a full-stack AI-powered interview preparation platform built with **FastAPI**, **Streamlit**, **MongoDB**, and **Google Gemini**. It provides end-to-end mock interviews with real-time voice synthesis and microphone recording, resume intelligence & ATS job matching, multi-language coding practice, an 8-format AI Practice Arena, a Notes-to-Quiz studio, unified performance analytics, and a 6-category PDF Report Studio.

---

## 2. Problem Statement
Job candidates often prepare across disconnected tools—reading static question banks, pasting resumes into generic chatbots, practicing algorithms without interview-style feedback, and lacking unified visibility into their readiness across technical, behavioral, and coding rounds.

---

## 3. Project Objectives
- Deliver realistic, adaptive AI mock interviews (HR, Technical, Behavioral, Project-Based, Resume-Based, Coding, and Full Mock) with configurable interviewer personas and voice controls.
- Personalize interview questions and ATS recommendations directly from each candidate's uploaded PDF/DOCX resume.
- Provide an isolated coding & debugging sandbox with real test-case execution and AI code review.
- Unify interview, coding, practice arena, notes-quiz, and resume metrics into one analytics and PDF reporting workspace.

---

## 4. Key Features
- **Authentication & Security:** JWT authentication (`HS256`), bcrypt password hashing, token revocation on logout, password reset workflow, sliding-window rate limiting, and strict per-user data isolation.
- **Dashboard & Navigation:** 11-page sidebar workspace with Dark and Light themes persisted in MongoDB.
- **Advanced Interview Setup:** Configurable interview types, difficulty, duration, question count, languages (`English`, `Hindi`, `Hinglish`), technical subjects, interviewer personality, and resume context.
- **Live AI Voice Interview Room:** Male/Female interviewer avatars, 13-voice TTS catalog (`edge-tts` with automatic `gTTS` fallback and browser `SpeechSynthesis`), speed (`0.5x`–`2.0x`), volume, repeat/pause/resume controls, Web Audio VAD silence detection, and adaptive follow-up questions.
- **Resume Intelligence Studio:** PDF/DOCX upload & parsing, ATS quality scoring, Job Description (JD) matching, versioned before/after editing, and PDF/DOCX export.
- **Coding Interview & Debugging Lab:** Isolated subprocess execution for **Python**, **JavaScript (Node.js)**, **Java (JDK)**, and **C++ (g++)** with sample test runs, hidden test grading, AI feedback, and submission analytics.
- **AI Practice Arena:** 8 question formats across Programming, CS Fundamentals, Aptitude, and Reasoning in both **Learning Mode** and **Exam Mode**.
- **Notes-to-Quiz Studio:** Upload PDF, DOCX, or TXT study notes, extract chapters/topics, and generate source-grounded quizzes with PDF report export.
- **Unified Analytics & AI Insights:** Cross-module readiness overview, date-range filters (`7d`, `30d`, `90d`, `All time`, custom), Plotly charts, and AI preparation plans.
- **PDF Report Studio:** 6-category print-friendly PDF reports (`interview`, `coding`, `arena`, `resume`, `notes`, `overall`) validated with PyMuPDF, with report history and re-download.
- **Profile & Settings:** Profile completion indicator, private photo upload (auto-cropped/resized to 256×256 PNG), academic/career details, voice preview player, JSON data export, and confirmed account deletion.

---

## 5. Technology Stack
- **Backend:** FastAPI, Uvicorn, Pydantic v2, PyJWT, bcrypt, ReportLab, PyMuPDF (`fitz`), `python-docx`, Pillow
- **Frontend:** Streamlit, Plotly, custom HTML5/Web Audio bi-directional voice widget
- **Database:** MongoDB / MongoDB Atlas (`pymongo`, `certifi`), `mongomock` for offline/test mode
- **AI & Speech:** Google Gen AI SDK (`google-genai`, `gemini-2.5-flash`), `edge-tts`, `gTTS`, `SpeechRecognition`
- **Testing:** `pytest`, `pytest-asyncio`, FastAPI `TestClient`, Streamlit `AppTest`

---

## 6. System Architecture
```text
┌──────────────────────────────┐        REST / JSON / Binary        ┌──────────────────────────────┐
│     Streamlit Frontend       │ ─────────────────────────────────► │       FastAPI Backend        │
│  (frontend/app.py :8501)     │ ◄───────────────────────────────── │   (backend/main.py :8000)    │
└──────────────────────────────┘                                    └──────────────┬───────────────┘
                                                                                   │
                    ┌──────────────────────────────┬───────────────────────────────┼───────────────────────┐
                    ▼                              ▼                               ▼                       ▼
         ┌────────────────────┐        ┌───────────────────────┐       ┌─────────────────────┐  ┌─────────────────────┐
         │   MongoDB Atlas    │        │   Google Gemini API   │       │  Edge-TTS / gTTS    │  │  Coding Subprocess  │
         │ (Users, Sessions,  │        │ (Questions, ATS,      │       │  SpeechRecognition  │  │  Sandbox (TempDir)  │
         │  Reports, Resumes) │        │  Eval, Insights)      │       │                     │  │                     │
         └────────────────────┘        └───────────────────────┘       └─────────────────────┘  └─────────────────────┘
```

---

## 7. Project Folder Structure
```text
Ai_Interview_prep_plat/
├── backend/
│   ├── config.py                  # Pydantic settings loader (.env)
│   ├── main.py                    # FastAPI app, CORS, security headers, health check
│   ├── database/                  # MongoDB connection, serialization, index creation
│   ├── routes/                    # auth, users, resume, interviews, questions, analytics, feedback, arena, notes
│   ├── services/                  # Gemini, Speech, Coding Sandbox, Resume, PDF Studio, Arena, Notes, Analytics
│   ├── tests/                     # 50 automated backend & Streamlit AppTest tests
│   └── utils/                     # JWT/bcrypt security, sliding-window rate limiter, file validators
├── frontend/
│   ├── app.py                     # Main Streamlit entrypoint & 11-page navigation
│   ├── api_client.py              # REST client connecting Streamlit to FastAPI
│   ├── assets/                    # Interviewer avatars & UI illustrations (.webp)
│   ├── components/                # Cards, charts, avatar, code editor, voice_interview_widget
│   ├── pages/                     # 11 authenticated pages + auth pages
│   └── styles/                    # Centralized design tokens & Dark/Light CSS theme
├── shared/
│   └── schemas/                   # Shared Pydantic request/response & AI schemas
├── uploads/                       # Ephemeral upload directory (.gitkeep only)
├── .env.example                   # Safe environment variable template
├── .gitignore                     # Excludes .env, .venv, caches, logs, private uploads
├── requirements.txt               # Pinned Python dependencies
├── run.py                         # Unified local Windows dev launcher
├── DEPLOYMENT_GUIDE.md            # Production hosting & blocker notes
├── BACKUP_RESTORE_GUIDE.md        # MongoDB backup, restore & rollback guide
├── PRODUCTION_CHECKLIST.md        # Pre-launch security & functional checklist
└── PRODUCTION_ENV.example         # Production environment template
```

---

## 8. Screenshots
> Add screenshots from your local browser session here (e.g., under `docs/screenshots/`):
- **Dashboard (Dark & Light Mode):** `[Screenshot Placeholder — Dashboard]`
- **Live AI Voice Interview Room:** `[Screenshot Placeholder — Live Interview]`
- **Resume Intelligence Studio:** `[Screenshot Placeholder — Resume Studio]`
- **Coding Interview & Debugging Lab:** `[Screenshot Placeholder — Coding Lab]`
- **PDF Report Studio & Unified Analytics:** `[Screenshot Placeholder — Analytics & PDF Studio]`

---

## 9. Installation Prerequisites
- **OS:** Windows 10/11 (or Linux/macOS)
- **Python:** 3.11+ (tested on Python 3.14)
- **Database:** MongoDB Atlas cluster (or set `USE_MOCK_DB=true` for local in-memory testing)
- **AI Key:** Google Gemini API key (or set `MOCK_AI=true` for offline/mock testing)
- **Optional Coding Runtimes:** Node.js (`node`), Java JDK (`javac`/`java`), and C++ (`g++`) on `PATH` for non-Python coding execution

---

## 10. Windows Setup Instructions
```powershell
git clone https://github.com/<your-username>/TalentIQ.git
cd TalentIQ
```

---

## 11. Virtual Environment Setup (Windows PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

---

## 12. Dependency Installation
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## 13. Environment Variable Configuration
Copy `.env.example` to `.env` and fill in your own local values (never commit `.env`):
```powershell
Copy-Item .env.example .env
```
Generate a strong `JWT_SECRET_KEY`:
```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

---

## 14. MongoDB Atlas Configuration
1. Create a free MongoDB Atlas cluster and database user.
2. Under **Network Access**, add your current IP address (or `0.0.0.0/0` for dynamic IPs during local development).
3. Copy your `mongodb+srv://...` connection string into `MONGODB_URI` in `.env` and set `USE_MOCK_DB=false`.

---

## 15. Gemini API Configuration
1. Obtain a Gemini API key from Google AI Studio.
2. Set `GEMINI_API_KEY` in `.env`, `GEMINI_MODEL=gemini-2.5-flash`, and `MOCK_AI=false`.

---

## 16. Backend Startup Commands
```powershell
.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Verify health at `http://127.0.0.1:8000/health`.

---

## 17. Frontend Startup Commands
In a second PowerShell terminal:
```powershell
.venv\Scripts\streamlit.exe run frontend\app.py --server.port 8501
```
Or launch both backend and frontend together using the unified launcher:
```powershell
.venv\Scripts\python.exe run.py
```
Open `http://localhost:8501` in Chrome or Edge.

---

## 18. Testing Commands
Run the complete automated test suite (`USE_MOCK_DB=true`, `MOCK_AI=true` via `conftest.py`):
```powershell
.venv\Scripts\pytest.exe backend/tests -v
```

---

## 19. Troubleshooting
- **MongoDB `TLSV1_ALERT_INTERNAL_ERROR`:** Ensure your current IP is allowlisted in MongoDB Atlas Network Access and that your cluster is active (not paused).
- **Edge-TTS HTTP `403`:** TalentIQ automatically falls back to `gTTS` and browser `window.speechSynthesis` if Microsoft Edge-TTS returns `403`.
- **Microphone not working:** Use `http://localhost:8501` locally (or `https://` in production) and allow microphone permission in Chrome/Edge.
- **`g++` / `java` / `node` unavailable in Coding Lab:** Install the corresponding runtime and ensure it is on your Windows `PATH`.

---

## 20. Security Notes
- Never commit `.env` or API keys to version control.
- Rotate `GEMINI_API_KEY`, `MONGODB_URI` passwords, and `JWT_SECRET_KEY` if ever exposed.
- All user endpoints enforce JWT authentication and `user_id` ownership filtering.

---

## 21. Future Enhancements
- Docker/container-level OS isolation for untrusted multi-tenant coding execution.
- Redis-backed distributed rate limiting for multi-worker deployments.
- Email/push notification delivery workers when SMTP/push providers are configured.

---

## 22. Author
**Rakesh Kumar** — Creator & Developer of **TalentIQ**.
