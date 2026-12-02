"""
Tests for Step 13 TalentIQ Unified Analytics & Performance Intelligence.
"""

import io
import fitz
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from frontend.api_client import api_client
from backend.tests.test_frontend_pages import _bridge_api_client_to_testclient


def test_unified_analytics_empty_state_and_date_filters(client: TestClient, registered_user):
    headers = registered_user["headers"]

    # Empty state: never fabricate scores
    empty = client.get("/api/analytics/unified", headers=headers)
    assert empty.status_code == 200, empty.text
    ov = empty.json()["overview"]
    assert ov["total_activity"] == 0
    assert ov["average_practice_score"] is None
    assert empty.json()["resume_analytics"]["latest_quality_score"] is None

    # Seed activity across Coding + Practice Arena + Notes + Resume
    prob = client.post("/api/coding/problem?language=python", headers=headers).json()
    client.post(
        "/api/coding/submit",
        headers=headers,
        json={"problem_id": prob["id"], "language": "python", "source_code": prob["starter_code"]},
    )

    att = client.post(
        "/api/arena/start",
        headers=headers,
        json={"subject": "Python", "topic": "Lists", "num_questions": 1, "question_formats": ["true_false"]},
    ).json()
    client.post(f"/api/arena/attempts/{att['id']}/save", headers=headers, json={"question_id": att["questions"][0]["id"], "answer": "True"})
    client.post(f"/api/arena/attempts/{att['id']}/submit", headers=headers)

    pdf = fitz.open()
    pdf.new_page().insert_text((50, 72), "Rakesh Kumar\nrakesh@example.com\nSKILLS\nPython, FastAPI, MongoDB")
    client.post("/api/resume/upload", headers=headers, files={"file": ("r.pdf", pdf.tobytes(), "application/pdf")})

    client.post("/api/notes/upload", headers=headers, files={"file": ("n.txt", b"Chapter 1: Python\nPython lists are mutable sequences.", "text/plain")})

    unified = client.get("/api/analytics/unified?days=7", headers=headers).json()
    assert unified["overview"]["coding_attempted"] == 1
    assert unified["overview"]["coding_solved"] == 1
    assert unified["overview"]["practice_assessments_completed"] == 1
    assert unified["overview"]["resume_analyses_completed"] == 1
    assert unified["notes_analytics"]["documents_uploaded"] == 1
    assert unified["resume_analytics"]["latest_quality_score"] is not None

    # Future date filter returns 0 activity
    fut = client.get("/api/analytics/unified?start_date=2099-01-01", headers=headers).json()
    assert fut["overview"]["total_activity"] == 0


def test_ai_insights_prep_plan_and_user_isolation(client: TestClient, registered_user, monkeypatch):
    monkeypatch.setattr(api_client, "_request", _bridge_api_client_to_testclient(client))
    headers = registered_user["headers"]

    ins = client.post("/api/analytics/insights", headers=headers)
    assert ins.status_code == 200
    assert ins.json()["source"] == "deterministic"

    plan = client.get("/api/analytics/prep-plan", headers=headers).json()
    assert len(plan["tasks"]) >= 1
    tid = plan["tasks"][0]["id"]

    toggled = client.put(f"/api/analytics/prep-plan/{tid}", headers=headers, json={"completed": True}).json()
    assert toggled["tasks"][0]["completed"] is True

    # User isolation
    other = client.post(
        "/api/auth/register",
        json={
            "full_name": "Other Analytics",
            "email": "other_ana@example.com",
            "password": "StrongPassword123!",
            "target_role": "Software Engineer",
            "experience_level": "Fresher",
        },
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.put(f"/api/analytics/prep-plan/{tid}", headers=other_headers, json={"completed": False}).status_code == 404

    for theme in ("dark", "light"):
        at = AppTest.from_file("frontend/app.py", default_timeout=15)
        at.session_state["auth_token"] = registered_user["token"]
        at.session_state["user_email"] = registered_user["email"]
        at.session_state["user_name"] = "Test Candidate"
        at.session_state["user_id"] = registered_user["user_id"]
        at.session_state["ui_theme"] = theme
        at.session_state["nav_page"] = "Performance Reports"
        at.run()
        assert not at.exception, f"Performance UI error ({theme}): {at.exception}"
        assert any("AI Performance Reports" in m.value for m in at.markdown)
