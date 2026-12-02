# TalentIQ — Production Readiness Checklist

Complete every item below before approving live deployment.

## 1. Secrets & Environment
- [ ] `ENVIRONMENT=production` and `DEBUG=false`
- [ ] `USE_MOCK_DB=false` and `MOCK_AI=false`
- [ ] `JWT_SECRET_KEY` replaced with a fresh 48+ byte random secret (`secrets.token_urlsafe(48)`)
- [ ] `CORS_ORIGINS` set strictly to the exact `https://` frontend domain(s) (no `*`)
- [ ] `.env` is NOT committed to git (`.gitignore` excludes `.env`)

## 2. Database & Backups
- [ ] MongoDB Atlas cluster is active and backend outbound IP(s) are allowlisted in Atlas Network Access
- [ ] TLS verification enabled (`tlsCAFile` via `certifi` for `mongodb+srv://`, never disabled)
- [ ] `/health` returns `{"status": "healthy", "database_connected": true}`
- [ ] `mongodump` backup verified and stored safely before launch (see `BACKUP_RESTORE_GUIDE.md`)

## 3. Security & Sandbox
- [ ] HTTPS enforced for both Streamlit frontend and FastAPI backend
- [ ] Security headers verified (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Cache-Control: no-store` on `/api/`)
- [ ] Coding sandbox tested with target runtimes (`python`, and `node`/`java`/`g++` if installed on host)
- [ ] Rate limiting (`auth_rate_limiter`, `ai_rate_limiter`) active; Redis-backed rate limiting planned if scaling beyond 1 backend worker

## 4. Functional & Browser Smoke Tests
- [ ] Register, Login, Logout, and Password Change tested over HTTPS
- [ ] Profile photo upload/crop/remove and Settings persistence verified across browser refresh
- [ ] Live Interview microphone permission, VAD auto-stop, TTS playback / gTTS fallback, and Repeat/Pause/Resume verified in Chrome/Edge
- [ ] Resume Studio upload + PDF/DOCX export verified
- [ ] PDF Report Studio generation + download verified
- [ ] Full `pytest` suite passes (`pytest backend/tests -v`)
