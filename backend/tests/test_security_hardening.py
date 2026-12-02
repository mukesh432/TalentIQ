import os
from fastapi.testclient import TestClient

from backend.database.connection import get_db
from backend.database.indexes import ensure_indexes
from backend.services.coding_service import coding_service
from backend.utils.validators import sanitize_filename
from shared.schemas.coding import CodingLanguage, TestCaseItem


def test_security_headers_and_unauthenticated_protection(client: TestClient):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"
    assert health.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    for path in (
        "/api/users/me",
        "/api/users/me/export",
        "/api/analytics/unified",
        "/api/feedback/studio/history",
        "/api/notes/",
        "/api/arena/attempts",
    ):
        res = client.get(path)
        assert res.status_code == 401, f"Expected 401 for {path}, got {res.status_code}"
        assert res.headers.get("cache-control") == "no-store"


def test_file_upload_magic_bytes_and_filename_sanitization(client: TestClient, registered_user):
    headers = {"Authorization": f"Bearer {registered_user['token']}"}

    assert sanitize_filename("../../.env") == "env"
    assert sanitize_filename("..\\..\\secret/my resume?.pdf") == "my_resume_.pdf"

    # Disguised executable as PDF rejected on Resume & Notes
    fake_pdf = b"MZ\x90\x00\x03\x00\x00\x00This is not a PDF"
    res_resume = client.post(
        "/api/resume/upload",
        files={"file": ("evil.pdf", fake_pdf, "application/pdf")},
        headers=headers,
    )
    assert res_resume.status_code == 400
    assert "signature" in res_resume.json()["detail"].lower()

    res_notes_pdf = client.post(
        "/api/notes/upload",
        files={"file": ("evil.pdf", fake_pdf, "application/pdf")},
        headers=headers,
    )
    assert res_notes_pdf.status_code == 400

    # Disguised DOCX (not a ZIP container) rejected
    res_docx = client.post(
        "/api/resume/upload",
        files={
            "file": (
                "fake.docx",
                b"plain text pretending to be docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=headers,
    )
    assert res_docx.status_code == 400

    # Binary null bytes in .txt rejected on Notes
    res_txt = client.post(
        "/api/notes/upload",
        files={"file": ("binary.txt", b"hello\x00world", "text/plain")},
        headers=headers,
    )
    assert res_txt.status_code == 400


def test_coding_sandbox_env_isolation_length_and_output_limits(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-test-key-123")
    monkeypatch.setenv("JWT_SECRET_KEY", "super-secret-jwt-999")

    # 1. Source code exceeding 50,000 chars rejected safely
    huge_code = "print('x')\n" * 6000
    res_huge = coding_service._run_in_sandbox(
        CodingLanguage.PYTHON,
        huge_code,
        [TestCaseItem(input_data="", expected_output="x")],
    )
    assert len(res_huge) == 1
    assert res_huge[0].passed is False
    assert "50,000" in (res_huge[0].error or "")

    # 2. Subprocess cannot read parent secrets
    probe_code = (
        "import os\n"
        "print(os.environ.get('GEMINI_API_KEY', 'BLOCKED') + '|' + os.environ.get('JWT_SECRET_KEY', 'BLOCKED'))\n"
    )
    res_env = coding_service._run_in_sandbox(
        CodingLanguage.PYTHON,
        probe_code,
        [TestCaseItem(input_data="", expected_output="BLOCKED|BLOCKED")],
    )
    assert res_env[0].passed is True
    assert res_env[0].actual_output == "BLOCKED|BLOCKED"

    # 3. Output truncated safely to <= 10,000 chars
    flood_code = "print('A' * 25000)\n"
    res_flood = coding_service._run_in_sandbox(
        CodingLanguage.PYTHON,
        flood_code,
        [TestCaseItem(input_data="", expected_output="A")],
    )
    assert len(res_flood[0].actual_output) <= 10000


def test_database_indexes_created():
    ensure_indexes()
    db = get_db()
    assert "idx_users_email_unique" in db["users"].index_information()
    assert "idx_revoked_tokens_token" in db["revoked_tokens"].index_information()
    assert "idx_coding_sub_user_date" in db["coding_submissions"].index_information()
    assert "idx_generated_reports_user_date" in db["generated_reports"].index_information()


def test_db_unavailable_returns_clean_503_on_auth(client: TestClient, monkeypatch):
    from pymongo.errors import ServerSelectionTimeoutError

    class _FailingCollection:
        def find_one(self, *args, **kwargs):
            raise ServerSelectionTimeoutError("Simulated Atlas timeout")

    monkeypatch.setattr("backend.routes.auth.get_collection", lambda name: _FailingCollection())
    login_res = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 503
    assert "Database service is temporarily unavailable" in login_res.json()["detail"]

    reg_res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Test User",
            "email": "nobody@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert reg_res.status_code == 503
    assert "Database service is temporarily unavailable" in reg_res.json()["detail"]


def test_ping_db_exponential_backoff_and_health_recovery(client: TestClient, monkeypatch):
    from pymongo.errors import AutoReconnect
    from backend.database import connection as db_conn

    calls = {"n": 0}

    class _FlakyAdmin:
        def command(self, cmd: str):
            calls["n"] += 1
            if calls["n"] < 3:
                raise AutoReconnect("Transient network blip")
            return {"ok": 1}

    class _FlakyClient:
        admin = _FlakyAdmin()

    monkeypatch.setattr(db_conn, "get_client", lambda: _FlakyClient())
    assert db_conn.ping_db(retries=3, base_delay=0.01) is True
    assert calls["n"] == 3

    # /health recovers without permanently marking DB down
    health = client.get("/health").json()
    assert health["database_connected"] is True
    assert health["status"] == "healthy"
    assert "latency_ms" in health["database"]


def test_login_recovers_automatically_after_temporary_db_outage(client: TestClient, registered_user, monkeypatch):
    from pymongo.errors import ServerSelectionTimeoutError
    from backend.database.connection import get_collection as real_get_collection

    fail_flag = {"down": True}

    class _TemporaryOutageCollection:
        def find_one(self, *args, **kwargs):
            if fail_flag["down"]:
                raise ServerSelectionTimeoutError("Temporary Atlas outage")
            return real_get_collection("users").find_one(*args, **kwargs)

    monkeypatch.setattr("backend.routes.auth.get_collection", lambda name: _TemporaryOutageCollection() if name == "users" else real_get_collection(name))

    # 1. During outage -> clean 503
    r_down = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"], "password": "StrongPassword123!"},
    )
    assert r_down.status_code == 503

    # 2. Connectivity returns -> login succeeds immediately without app restart
    fail_flag["down"] = False
    r_up = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"], "password": "StrongPassword123!"},
    )
    assert r_up.status_code == 200
    assert r_up.json().get("access_token")
