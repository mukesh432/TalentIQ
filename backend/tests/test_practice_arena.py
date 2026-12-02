"""
Tests for Step 11 TalentIQ AI Practice Arena.
"""

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from frontend.api_client import api_client
from backend.tests.test_frontend_pages import _bridge_api_client_to_testclient


def test_arena_all_8_formats_learning_mode_and_sandbox(client: TestClient, registered_user):
    headers = registered_user["headers"]

    cat = client.get("/api/arena/catalog", headers=headers).json()
    assert len(cat["formats"]) == 8
    assert "DSA" in cat["subjects"]["Computer Science"]

    start = client.post(
        "/api/arena/start",
        headers=headers,
        json={
            "subject": "DSA",
            "topic": "Algorithms",
            "difficulty": "Medium",
            "num_questions": 8,
            "question_formats": ["mixed"],
            "time_limit_minutes": 20,
            "programming_language": "python",
            "mode": "learning",
            "negative_marking": False,
        },
    )
    assert start.status_code == 201, start.text
    att = start.json()
    aid = att["id"]
    qs = att["questions"]
    assert len(qs) == 8

    # Answer every format accurately (including real Python execution for coding & debugging)
    for q in qs:
        qt = q["question_type"]
        if qt == "single_mcq":
            ans = q["correct_answer"]
        elif qt == "multi_mcq":
            # Test partial credit: subset of correct options
            ans = [q["correct_answer"][0]]
        elif qt == "fill_blank":
            ans = "  LOG N  "
        elif qt == "matching":
            ans = q["correct_pairs"]
        elif qt == "true_false":
            ans = "True"
        elif qt == "descriptive":
            ans = "Time complexity measures steps while space complexity measures memory, e.g., a hash map trades memory for speed."
        elif qt in ("coding", "debugging"):
            ans = "import sys\nprint(sum(map(int, sys.stdin.read().split())))\n"
        else:
            ans = ""

        chk = client.post(
            f"/api/arena/attempts/{aid}/check",
            headers=headers,
            json={"question_id": q["id"], "answer": ans},
        )
        assert chk.status_code == 200, chk.text
        if qt == "multi_mcq":
            assert 0 < chk.json()["score"] < 1.0
        else:
            assert chk.json()["is_correct"] is True, f"Failed format {qt}: {chk.json()}"

    sub = client.post(f"/api/arena/attempts/{aid}/submit", headers=headers)
    assert sub.status_code == 200
    res = sub.json()["results"]
    assert res["percentage"] > 80.0


def test_arena_exam_mode_masks_answers_autosave_and_negative_marking(client: TestClient, registered_user):
    headers = registered_user["headers"]
    start = client.post(
        "/api/arena/start",
        headers=headers,
        json={
            "subject": "Python",
            "topic": "Basics",
            "difficulty": "Easy",
            "num_questions": 2,
            "question_formats": ["single_mcq", "true_false"],
            "time_limit_minutes": 10,
            "mode": "exam",
            "negative_marking": True,
        },
    )
    assert start.status_code == 201
    att = start.json()
    aid = att["id"]
    for q in att["questions"]:
        assert "correct_answer" not in q
        assert "explanation" not in q

    q1_id = att["questions"][0]["id"]
    save = client.post(
        f"/api/arena/attempts/{aid}/save",
        headers=headers,
        json={"question_id": q1_id, "answer": "Wrong Answer", "marked_for_review": True},
    )
    assert save.status_code == 200
    fetched = client.get(f"/api/arena/attempts/{aid}", headers=headers).json()
    assert q1_id in fetched["marked_for_review"]
    assert fetched["answers"][q1_id] == "Wrong Answer"

    # Submit & check recommendations + history
    sub = client.post(f"/api/arena/attempts/{aid}/submit", headers=headers).json()
    assert sub["status"] == "completed"
    assert sub["results"]["total_score"] == 0.0  # floored at 0 with negative marking

    recs = client.get("/api/arena/recommendations", headers=headers).json()
    assert "Basics" in recs["weak_topics"]
    assert len(client.get("/api/arena/attempts", headers=headers).json()) == 1


def test_arena_user_isolation_and_ui(client: TestClient, registered_user, monkeypatch):
    monkeypatch.setattr(api_client, "_request", _bridge_api_client_to_testclient(client))
    att = client.post(
        "/api/arena/start",
        headers=registered_user["headers"],
        json={"subject": "Python", "topic": "OOP", "num_questions": 2, "question_formats": ["single_mcq"]},
    ).json()

    other = client.post(
        "/api/auth/register",
        json={
            "full_name": "Other Arena User",
            "email": "other_arena@example.com",
            "password": "StrongPassword123!",
            "target_role": "Software Engineer",
            "experience_level": "Fresher",
        },
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/api/arena/attempts/{att['id']}", headers=other_headers).status_code == 404

    for theme in ("dark", "light"):
        at = AppTest.from_file("frontend/app.py", default_timeout=15)
        at.session_state["auth_token"] = registered_user["token"]
        at.session_state["user_email"] = registered_user["email"]
        at.session_state["user_name"] = "Test Candidate"
        at.session_state["user_id"] = registered_user["user_id"]
        at.session_state["ui_theme"] = theme
        at.session_state["nav_page"] = "AI Practice Arena"
        at.run()
        assert not at.exception, f"Arena UI error ({theme}): {at.exception}"
        assert any("AI Practice Arena" in m.value for m in at.markdown)
