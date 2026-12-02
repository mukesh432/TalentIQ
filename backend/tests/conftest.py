import os
import shutil
import tempfile
import pytest
from fastapi.testclient import TestClient

os.environ["USE_MOCK_DB"] = "true"
os.environ["MOCK_AI"] = "true"
os.environ["JWT_SECRET_KEY"] = "pytest-super-secret-key-at-least-32-chars-long"

from backend.config import get_settings
from backend.database.connection import reset_db_for_tests
from backend.database.indexes import ensure_indexes
from backend.main import create_app
from backend.utils.rate_limiter import ai_rate_limiter, auth_rate_limiter


@pytest.fixture(autouse=True)
def isolated_env(tmp_path):
    """Reset settings, mock DB, rate limiters, and temp upload dir for every test."""
    os.environ["USE_MOCK_DB"] = "true"
    os.environ["MOCK_AI"] = "true"
    os.environ["UPLOAD_DIR"] = str(tmp_path / "uploads")
    get_settings.cache_clear()
    auth_rate_limiter._hits.clear()
    ai_rate_limiter._hits.clear()
    reset_db_for_tests()
    ensure_indexes()
    yield
    reset_db_for_tests()
    if (tmp_path / "uploads").exists():
        shutil.rmtree(tmp_path / "uploads", ignore_errors=True)


@pytest.fixture
def client() -> TestClient:
    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def registered_user(client: TestClient):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Test Candidate",
            "email": "candidate@example.com",
            "password": "StrongPassword123!",
            "target_role": "Python Developer",
            "experience_level": "Fresher",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {
        "user_id": data["user_id"],
        "email": data["email"],
        "token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }
