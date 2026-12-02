from fastapi.testclient import TestClient


def test_qa_journeys_a_through_f_end_to_end(client: TestClient):
    # ── Journey A: Register -> Login -> Dashboard -> Setup -> Live Interview -> History -> PDF
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "QA Journey Candidate",
            "email": "qa_journey@example.com",
            "password": "QaPassword123!",
            "target_role": "Full Stack Developer",
            "experience_level": "Fresher",
        },
    )
    assert reg.status_code == 201, reg.text
    login = client.post(
        "/api/auth/login",
        json={"email": "qa_journey@example.com", "password": "QaPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    dash = client.get("/api/analytics/dashboard", headers=headers)
    assert dash.status_code == 200

    start = client.post(
        "/api/interviews/start",
        json={
            "interview_type": "Technical",
            "job_role": "Python Developer",
            "experience_level": "Fresher",
            "difficulty": "Medium",
            "duration_minutes": 15,
            "total_questions": 2,
            "language": "English",
            "voice_gender": "Male",
            "voice_id": "en-US-GuyNeural",
            "speaking_speed": 1.25,
            "instant_feedback": True,
        },
        headers=headers,
    )
    assert start.status_code == 201, start.text
    sess = start.json()
    sid = sess["id"]

    q1 = sess["questions"][0]["id"]
    turn1 = client.post(
        f"/api/interviews/{sid}/answer",
        json={"question_id": q1, "answer_text": "FastAPI uses Pydantic for request validation.", "input_mode": "text"},
        headers=headers,
    )
    assert turn1.status_code == 200
    q2 = turn1.json()["next_question"]["id"]
    turn2 = client.post(
        f"/api/interviews/{sid}/answer",
        json={"question_id": q2, "answer_text": "MongoDB compound indexes improve query latency.", "input_mode": "text"},
        headers=headers,
    )
    assert turn2.status_code == 200
    assert turn2.json()["status"] == "completed"

    hist = client.get("/api/interviews/", headers=headers)
    assert hist.status_code == 200 and len(hist.json()) >= 1
    pdf = client.get(f"/api/feedback/{sid}/pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    # ── Journey B: Resume Upload -> JD Match -> Save Version -> Export PDF & DOCX
    from backend.tests.test_resume_studio import _make_sample_pdf_bytes

    up_res = client.post(
        "/api/resume/upload",
        files={"file": ("qa_resume.pdf", _make_sample_pdf_bytes(), "application/pdf")},
        headers=headers,
    )
    assert up_res.status_code == 201, up_res.text
    rid = up_res.json()["id"]
    jd = client.post(
        f"/api/resume/{rid}/match-jd",
        json={"job_description": "Seeking Python FastAPI engineer with MongoDB and Docker."},
        headers=headers,
    )
    assert jd.status_code == 200
    ver = client.post(
        f"/api/resume/{rid}/versions",
        json={"title": "QA Tailored v1", "summary": "Backend engineer", "skills": ["Python", "FastAPI"], "experience_bullets": ["Built APIs."]},
        headers=headers,
    )
    assert ver.status_code == 201
    exp_pdf = client.post(f"/api/resume/{rid}/export?fmt=pdf", json={}, headers=headers)
    assert exp_pdf.status_code == 200 and exp_pdf.content.startswith(b"%PDF")
    exp_docx = client.post(f"/api/resume/{rid}/export?fmt=docx", json={}, headers=headers)
    assert exp_docx.status_code == 200 and exp_docx.content.startswith(b"PK")

    # ── Journey C: Coding Interview -> Generate -> Run -> Submit -> History
    prob = client.post(
        "/api/coding/problem",
        json={"language": "python", "difficulty": "Easy", "job_role": "Backend Engineer", "topic": "Arrays", "mode": "standard"},
        headers=headers,
    )
    assert prob.status_code == 201, prob.text
    pid = prob.json()["id"]
    run_res = client.post(
        "/api/coding/run",
        json={"problem_id": pid, "language": "python", "source_code": "print('ok')"},
        headers=headers,
    )
    assert run_res.status_code == 200
    sub_res = client.post(
        "/api/coding/submit",
        json={"problem_id": pid, "language": "python", "source_code": "print('ok')"},
        headers=headers,
    )
    assert sub_res.status_code == 200 and "ai_feedback" in sub_res.json()
    c_hist = client.get("/api/coding/history", headers=headers)
    assert c_hist.status_code == 200 and len(c_hist.json()) >= 1

    # ── Journey D: Practice Arena -> Start -> Answer -> Submit -> Unified Analytics
    arena_start = client.post(
        "/api/arena/start",
        json={
            "category": "Programming",
            "subject": "Python",
            "topic": "Basics",
            "difficulty": "Easy",
            "mode": "learning",
            "question_count": 2,
            "question_types": ["mcq"],
        },
        headers=headers,
    )
    assert arena_start.status_code == 201, arena_start.text
    aid = arena_start.json()["id"]
    q_ids = [q["id"] for q in arena_start.json()["questions"]]
    arena_sub = client.post(
        f"/api/arena/attempts/{aid}/submit",
        json={"answers": {qid: "0" for qid in q_ids}, "elapsed_seconds": 30},
        headers=headers,
    )
    assert arena_sub.status_code == 200
    unified = client.get("/api/analytics/unified", headers=headers)
    assert unified.status_code == 200

    # ── Journey E: Upload Notes TXT -> Generate Quiz -> Attempt -> View Results
    note_up = client.post(
        "/api/notes/upload",
        files={"file": ("qa_notes.txt", b"Chapter 1: Indexing\nB-Trees speed up range queries in databases.", "text/plain")},
        headers=headers,
    )
    assert note_up.status_code == 201, note_up.text
    did = note_up.json()["id"]
    quiz_start = client.post(
        "/api/notes/generate-quiz",
        json={"document_id": did, "difficulty": "Easy", "mode": "learning", "num_questions": 2, "question_formats": ["mcq"]},
        headers=headers,
    )
    assert quiz_start.status_code == 201, quiz_start.text
    q_attempt_id = quiz_start.json()["id"]
    nq_ids = [q["id"] for q in quiz_start.json()["questions"]]
    quiz_sub = client.post(
        f"/api/arena/attempts/{q_attempt_id}/submit",
        json={"answers": {qid: "0" for qid in nq_ids}, "elapsed_seconds": 25},
        headers=headers,
    )
    assert quiz_sub.status_code == 200

    # ── Journey F: Theme + Voice Preferences -> Save -> Re-fetch -> Verify Persistence
    upd = client.put(
        "/api/users/me",
        json={
            "preferences": {
                "theme": "light",
                "voice_id": "en-GB-RyanNeural",
                "preferred_voice": "Male",
                "speaking_speed": 1.5,
                "playback_volume": 0.75,
            }
        },
        headers=headers,
    )
    assert upd.status_code == 200
    me_after = client.get("/api/users/me", headers=headers).json()["preferences"]
    assert me_after["theme"] == "light"
    assert me_after["voice_id"] == "en-GB-RyanNeural"
    assert me_after["speaking_speed"] == 1.5
    assert me_after["playback_volume"] == 0.75
