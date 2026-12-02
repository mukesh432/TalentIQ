"""
Tests for Step 14 TalentIQ Advanced PDF Report Studio.
"""

import fitz
from fastapi.testclient import TestClient


def test_pdf_report_studio_all_6_categories_and_validation(client: TestClient, registered_user):
    headers = registered_user["headers"]

    # 1. Empty state: catalog shows has_data=False and generate rejects 400
    cat_empty = client.get("/api/feedback/studio/catalog", headers=headers).json()["categories"]
    assert all(not c["has_data"] for c in cat_empty)
    assert client.post("/api/feedback/studio/generate", headers=headers, json={"report_type": "overall"}).status_code == 400

    # 2. Seed all 5 data sources (including Unicode text)
    # 2a. Interview + Report
    s = client.post("/api/interviews/start", headers=headers, json={"interview_type": "Mixed", "job_role": "Backend Engineer", "total_questions": 2}).json()
    q1 = s["questions"][0]["id"]
    t1 = client.post(f"/api/interviews/{s['id']}/answer", headers=headers, json={"question_id": q1, "answer_text": "Built scalable APIs with FastAPI & MongoDB — 99.9% uptime."}).json()
    client.post(f"/api/interviews/{s['id']}/answer", headers=headers, json={"question_id": t1["next_question"]["id"], "answer_text": "Used compound indexes and Pydantic validation."})

    # 2b. Coding
    prob = client.post("/api/coding/problem?language=python", headers=headers).json()
    client.post("/api/coding/submit", headers=headers, json={"problem_id": prob["id"], "language": "python", "source_code": prob["starter_code"]})

    # 2c. Practice Arena
    att = client.post("/api/arena/start", headers=headers, json={"subject": "Python", "topic": "Dicts", "num_questions": 1, "question_formats": ["true_false"]}).json()
    client.post(f"/api/arena/attempts/{att['id']}/save", headers=headers, json={"question_id": att["questions"][0]["id"], "answer": "True"})
    client.post(f"/api/arena/attempts/{att['id']}/submit", headers=headers)

    # 2d. Resume
    r_pdf = fitz.open()
    r_pdf.new_page().insert_text((50, 72), "Rakesh Kumar\nrakesh@example.com\nSKILLS\nPython, FastAPI, MongoDB")
    client.post("/api/resume/upload", headers=headers, files={"file": ("resume.pdf", r_pdf.tobytes(), "application/pdf")})

    # 2e. Notes-to-Quiz
    ndoc = client.post("/api/notes/upload", headers=headers, files={"file": ("notes.txt", b"Chapter 1: Trees\nBinary trees have at most two children per node.", "text/plain")}).json()
    natt = client.post("/api/notes/generate-quiz", headers=headers, json={"document_id": ndoc["id"], "num_questions": 1, "question_formats": ["true_false"]}).json()
    client.post(f"/api/arena/attempts/{natt['id']}/save", headers=headers, json={"question_id": natt["questions"][0]["id"], "answer": "True"})
    client.post(f"/api/arena/attempts/{natt['id']}/submit", headers=headers)

    # 3. Verify all 6 categories report has_data=True and generate valid PDFs
    cat_full = client.get("/api/feedback/studio/catalog", headers=headers).json()["categories"]
    assert all(c["has_data"] for c in cat_full)

    for rtype in ("interview", "coding", "arena", "resume", "notes", "overall"):
        gen = client.post("/api/feedback/studio/generate", headers=headers, json={"report_type": rtype, "days": 7})
        assert gen.status_code == 201, f"{rtype} failed: {gen.text}"
        meta = gen.json()
        assert meta["page_count"] >= 1

        dl = client.get(f"/api/feedback/studio/download/{meta['id']}", headers=headers)
        assert dl.status_code == 200
        assert dl.content.startswith(b"%PDF")
        with fitz.open(stream=dl.content, filetype="pdf") as parsed:
            assert len(parsed) >= 1
            page_txt = parsed[0].get_text("text")
            assert "TalentIQ" in page_txt
            assert "Page 1" in page_txt

    # 4. Date filter with no matching range returns 400
    assert client.post("/api/feedback/studio/generate", headers=headers, json={"report_type": "overall", "start_date": "2099-01-01"}).status_code == 400

    # 5. History lists all 6 generated reports
    hist = client.get("/api/feedback/studio/history", headers=headers).json()
    assert len(hist) == 6


def test_pdf_report_studio_user_isolation(client: TestClient, registered_user):
    headers = registered_user["headers"]
    prob = client.post("/api/coding/problem?language=python", headers=headers).json()
    client.post("/api/coding/submit", headers=headers, json={"problem_id": prob["id"], "language": "python", "source_code": prob["starter_code"]})

    gen = client.post("/api/feedback/studio/generate", headers=headers, json={"report_type": "coding"}).json()

    other = client.post(
        "/api/auth/register",
        json={
            "full_name": "Other Report User",
            "email": "other_rep@example.com",
            "password": "StrongPassword123!",
            "target_role": "Software Engineer",
            "experience_level": "Fresher",
        },
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/api/feedback/studio/download/{gen['id']}", headers=other_headers).status_code == 404
