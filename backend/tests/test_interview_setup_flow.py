"""
Tests for TalentIQ Step 7 Advanced Interview Setup Experience.
"""

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from frontend.api_client import api_client
from backend.tests.test_frontend_pages import _bridge_api_client_to_testclient


def test_advanced_interview_config_and_personality(client: TestClient, registered_user):
    headers = registered_user["headers"]
    for itype in ("HR", "Technical", "Behavioral", "Project-Based", "Mixed"):
        res = client.post(
            "/api/interviews/start",
            headers=headers,
            json={
                "interview_type": itype,
                "job_role": "AI/ML Engineer",
                "company_name": "TalentIQ Labs",
                "experience_level": "Intermediate",
                "years_of_experience": 3,
                "education_level": "B.Tech / B.E.",
                "difficulty": "Hard",
                "duration_minutes": 30,
                "total_questions": 4,
                "language": "English",
                "voice_gender": "Male",
                "speaking_speed": 1.6,
                "interviewer_personality": "Friendly",
                "relevant_skills": ["Python", "FastAPI"],
                "topics": ["System Design"],
            },
        )
        assert res.status_code == 201, res.text
        data = res.json()
        assert data["interview_type"] == itype
        assert data["speaking_speed"] == 1.6
        assert "Friendly" in data["interviewer_persona"]


def test_setup_preferences_persistence(client: TestClient, registered_user):
    headers = registered_user["headers"]
    res = client.put(
        "/api/users/me",
        headers=headers,
        json={
            "preferences": {
                "preferred_interview_type": "Technical",
                "preferred_difficulty": "Hard",
                "preferred_language": "Hinglish",
                "preferred_voice": "Male",
                "speaking_speed": 0.6,
                "interviewer_personality": "Calm",
                "default_duration_minutes": 45,
            }
        },
    )
    assert res.status_code == 200, res.text
    prefs = res.json()["preferences"]
    assert prefs["preferred_interview_type"] == "Technical"
    assert prefs["preferred_difficulty"] == "Hard"
    assert prefs["interviewer_personality"] == "Calm"
    assert prefs["default_duration_minutes"] == 45
    assert prefs["speaking_speed"] == 0.6


def test_setup_validation_rejects_invalid_speed_and_role(client: TestClient, registered_user):
    headers = registered_user["headers"]
    bad_speed = client.post(
        "/api/interviews/start",
        headers=headers,
        json={"job_role": "Python Developer", "speaking_speed": 2.5},
    )
    assert bad_speed.status_code == 422

    bad_role = client.post(
        "/api/interviews/start",
        headers=headers,
        json={"job_role": "A"},
    )
    assert bad_role.status_code == 422


def test_interview_setup_ui_renders_both_themes(client: TestClient, registered_user, monkeypatch):
    monkeypatch.setattr(api_client, "_request", _bridge_api_client_to_testclient(client))
    for theme in ("dark", "light"):
        at = AppTest.from_file("frontend/app.py", default_timeout=15)
        at.session_state["auth_token"] = registered_user["token"]
        at.session_state["user_email"] = registered_user["email"]
        at.session_state["user_name"] = "Test Candidate"
        at.session_state["user_id"] = registered_user["user_id"]
        at.session_state["ui_theme"] = theme
        at.session_state["nav_page"] = "Interview Setup"
        at.run()
        assert not at.exception, f"Interview Setup exception ({theme}): {at.exception}"
        assert any("Resume Upload & Interview Setup" in m.value for m in at.markdown)
        assert any("Configuration Summary" in m.value for m in at.markdown)
