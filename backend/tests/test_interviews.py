from fastapi.testclient import TestClient


def test_full_adaptive_interview_lifecycle(client: TestClient, registered_user):
    headers = registered_user["headers"]

    # 1. Start a 3-question interview
    start = client.post(
        "/api/interviews/start",
        headers=headers,
        json={
            "interview_type": "Technical",
            "job_role": "Python Developer",
            "experience_level": "Fresher",
            "difficulty": "Medium",
            "duration_minutes": 15,
            "total_questions": 3,
            "language": "English",
            "voice_gender": "Female",
            "instant_feedback": True,
        },
    )
    assert start.status_code == 201, start.text
    session = start.json()
    interview_id = session["id"]
    q1 = session["questions"][0]
    assert session["status"] == "in_progress"
    assert q1["question_number"] == 1

    # 2. Submit a very brief answer -> should trigger an adaptive follow-up question
    turn1 = client.post(
        f"/api/interviews/{interview_id}/answer",
        headers=headers,
        json={"question_id": q1["id"], "answer_text": "Yes I used Python.", "input_mode": "text"},
    )
    assert turn1.status_code == 200, turn1.text
    t1_data = turn1.json()
    assert t1_data["status"] == "in_progress"
    assert t1_data["evaluation"]["answer_status"] == "incomplete"
    q2 = t1_data["next_question"]
    assert q2 is not None
    assert q2["is_follow_up"] is True

    # 3. Submit detailed answer for Q2
    turn2 = client.post(
        f"/api/interviews/{interview_id}/answer",
        headers=headers,
        json={
            "question_id": q2["id"],
            "answer_text": (
                "In my FastAPI backend, I implemented JWT authentication with bcrypt password hashing, "
                "Pydantic request validation, and MongoDB compound indexes to keep query latency under 20ms."
            ),
            "input_mode": "text",
        },
    )
    assert turn2.status_code == 200
    q3 = turn2.json()["next_question"]
    assert q3 is not None

    # 4. Submit final answer for Q3 -> interview completes with closing statement
    turn3 = client.post(
        f"/api/interviews/{interview_id}/answer",
        headers=headers,
        json={
            "question_id": q3["id"],
            "answer_text": (
                "I handle errors with structured exception handlers, write pytest unit and integration tests "
                "using mocked external dependencies, and validate all API schemas before deployment."
            ),
            "input_mode": "voice",
            "speaking_duration_seconds": 18.5,
        },
    )
    assert turn3.status_code == 200
    t3_data = turn3.json()
    assert t3_data["status"] == "completed"
    assert t3_data["next_question"] is None
    assert t3_data["closing_statement"]


def test_user_cannot_access_other_users_interview(client: TestClient, registered_user):
    start = client.post(
        "/api/interviews/start",
        headers=registered_user["headers"],
        json={"interview_type": "HR", "job_role": "Developer", "total_questions": 3},
    )
    interview_id = start.json()["id"]

    other = client.post(
        "/api/auth/register",
        json={
            "full_name": "Other User",
            "email": "other@example.com",
            "password": "OtherPassword123!",
        },
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    res = client.get(f"/api/interviews/{interview_id}", headers=other_headers)
    assert res.status_code == 404
