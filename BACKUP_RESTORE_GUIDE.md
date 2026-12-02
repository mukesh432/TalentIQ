# TalentIQ — Backup, Restore & Migration Safety Guide

This guide covers safe backup, restore, and non-destructive schema evolution procedures for **TalentIQ** without risking existing MongoDB Atlas user data.

---

## 1. MongoDB Collections Inventory

TalentIQ stores all persistent user and activity data in MongoDB (`MONGODB_DB_NAME`):
- `users` (profiles, bcrypt password hashes, preferences, private profile photos)
- `resumes` (parsed resume text, ATS analyses, tailored versions)
- `interviews`, `interview_questions`, `interview_answers`, `evaluation_reports`
- `coding_problems`, `coding_submissions`
- `arena_attempts`, `study_documents`, `prep_plans`, `generated_reports`
- `user_progress`, `password_resets`, `revoked_tokens` (TTL auto-expire)

---

## 2. Backup Procedures

### Option A: Automated MongoDB Atlas Backups (Recommended)
- On MongoDB Atlas **M10+** clusters, enable **Continuous Cloud Backup** or scheduled snapshots.
- On **M0 Free Tier**, scheduled snapshots are not included; run manual `mongodump` backups before any maintenance or deployment.

### Option B: Manual Backup with `mongodump` (Windows / Linux)
Install MongoDB Database Tools (`mongodump` / `mongorestore`), then run:

```powershell
# PowerShell (Windows)
$TIMESTAMP = Get-Date -Format "yyyyMMdd_HHmmss"
mongodump --uri="$env:MONGODB_URI" --db="ai_interview_platform" --gzip --archive="talentiq_backup_$TIMESTAMP.gz"
```

```bash
# Bash (Linux/macOS)
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
mongodump --uri="$MONGODB_URI" --db="ai_interview_platform" --gzip --archive="talentiq_backup_${TIMESTAMP}.gz"
```

### Option C: Per-User Self-Service Export
Authenticated users can export their own profile and activity JSON anytime via:
- UI: **Settings → Account & Data → Prepare My Data Export**
- API: `GET /api/users/me/export`

---

## 3. Restore Procedure

> **WARNING:** Never run `--drop` against a live production database without first taking a fresh backup of the current state.

### Restore to a Staging / Verification Database First
```powershell
mongorestore --uri="$env:MONGODB_URI" --nsFrom="ai_interview_platform.*" --nsTo="ai_interview_platform_restore_test.*" --gzip --archive="talentiq_backup_YYYYMMDD_HHMMSS.gz"
```

### Full Restore (After Verification)
```powershell
mongorestore --uri="$env:MONGODB_URI" --nsInclude="ai_interview_platform.*" --drop --gzip --archive="talentiq_backup_YYYYMMDD_HHMMSS.gz"
```

After restore, restart the FastAPI backend (or call `ensure_indexes()`) so all indexes in `backend/database/indexes.py` are verified.

---

## 4. Database Migration & Rollback Plan

1. **Backward-Compatible Additive Changes Only:**
   - New fields on `UserProfile` / `UserPreferences` / session documents must always include Pydantic defaults so older MongoDB documents deserialize cleanly without a blocking migration.
2. **Pre-Migration Steps:**
   - Take a full `mongodump` archive.
   - Test the migration script on a restored staging copy (`ai_interview_platform_restore_test`).
3. **Rollback Procedure:**
   - Re-deploy the previous application release tag.
   - If a migration modified existing documents, restore from the pre-migration `mongodump` archive.
   - Verify `/health` returns `{"status": "healthy", "database_connected": true}`.

---

## 5. Uploaded File Backup Strategy

- Resume text, parsed structures, and profile photos (`profile_photo_base64`) are persisted directly inside MongoDB (`resumes` and `users` collections), so `mongodump` automatically backs them up.
- Any temporary files created in `uploads/` or `tempfile.TemporaryDirectory` during processing are ephemeral and do not require separate volume snapshots.
