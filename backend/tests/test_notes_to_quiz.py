"""
Tests for Step 12 TalentIQ AI Notes & Document to Quiz Studio.
"""

import io
import fitz
from docx import Document
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from frontend.api_client import api_client
from backend.tests.test_frontend_pages import _bridge_api_client_to_testclient


def _make_notes_pdf() -> bytes:
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text(
        (50, 72),
        "Chapter 1: Database Normalization\n"
        "Normalization is defined as organizing relational tables to reduce redundancy.\n"
        "First Normal Form requires atomic column values.\n",
    )
    p2 = doc.new_page()
    p2.insert_text(
        (50, 72),
        "Chapter 2: Indexing and Query Optimization\n"
        "B-Tree indexes accelerate range and equality lookups in relational databases.\n"
        "For example, indexing user_id improves filter latency significantly.\n",
    )
    return doc.tobytes()


def _make_scanned_pdf() -> bytes:
    doc = fitz.open()
    doc.new_page()  # blank image-like page with zero extractable text
    return doc.tobytes()


def test_notes_upload_formats_validation_and_chapters(client: TestClient, registered_user):
    headers = registered_user["headers"]

    # 1. Valid PDF upload with chapters
    up_pdf = client.post(
        "/api/notes/upload",
        headers=headers,
        files={"file": ("db_notes.pdf", _make_notes_pdf(), "application/pdf")},
    )
    assert up_pdf.status_code == 201, up_pdf.text
    doc_data = up_pdf.json()
    assert doc_data["page_count"] == 2
    assert len(doc_data["chapters"]) >= 2

    # 2. Valid DOCX upload
    d = Document()
    d.add_heading("Chapter 1: Operating Systems", level=1)
    d.add_paragraph("Virtual memory maps virtual addresses to physical frames using page tables.")
    buf = io.BytesIO()
    d.save(buf)
    up_docx = client.post(
        "/api/notes/upload",
        headers=headers,
        files={"file": ("os_notes.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert up_docx.status_code == 201

    # 3. Valid TXT upload
    up_txt = client.post(
        "/api/notes/upload",
        headers=headers,
        files={"file": ("notes.txt", b"# Chapter 1: Graphs\nBFS explores neighbors level by level using a queue.", "text/plain")},
    )
    assert up_txt.status_code == 201

    # 4. Invalid / Scanned / Corrupted / Empty rejections
    assert client.post("/api/notes/upload", headers=headers, files={"file": ("bad.exe", b"123", "application/octet-stream")}).status_code == 400
    assert client.post("/api/notes/upload", headers=headers, files={"file": ("empty.txt", b"", "text/plain")}).status_code == 400
    assert client.post("/api/notes/upload", headers=headers, files={"file": ("corrupt.pdf", b"not-a-pdf", "application/pdf")}).status_code == 400
    scanned_res = client.post("/api/notes/upload", headers=headers, files={"file": ("scan.pdf", _make_scanned_pdf(), "application/pdf")})
    assert scanned_res.status_code == 400
    assert "ocr" in scanned_res.json()["detail"].lower()


def test_notes_quiz_generation_distribution_pdf_and_safe_delete(client: TestClient, registered_user):
    headers = registered_user["headers"]
    doc = client.post(
        "/api/notes/upload",
        headers=headers,
        files={"file": ("db_notes.pdf", _make_notes_pdf(), "application/pdf")},
    ).json()
    did = doc["id"]

    # Distribution mismatch rejected
    bad_dist = client.post(
        "/api/notes/generate-quiz",
        headers=headers,
        json={
            "document_id": did,
            "num_questions": 5,
            "format_distribution": {"single_mcq": 2, "true_false": 1},
        },
    )
    assert bad_dist.status_code == 400

    # Coding format rejected when notes contain no code signals
    bad_code = client.post(
        "/api/notes/generate-quiz",
        headers=headers,
        json={"document_id": did, "num_questions": 2, "question_formats": ["coding"]},
    )
    assert bad_code.status_code == 400

    # Valid source-grounded quiz with distribution
    quiz_res = client.post(
        "/api/notes/generate-quiz",
        headers=headers,
        json={
            "document_id": did,
            "selected_chapters": [doc["chapters"][0]["title"]],
            "difficulty": "Medium",
            "num_questions": 4,
            "format_distribution": {"single_mcq": 1, "fill_blank": 1, "true_false": 1, "descriptive": 1},
            "mode": "learning",
        },
    )
    assert quiz_res.status_code == 201, quiz_res.text
    att = quiz_res.json()
    aid = att["id"]
    assert att["source_document_id"] == did
    assert att["questions"][0]["chapter"] == doc["chapters"][0]["title"]
    assert att["questions"][0]["page_number"] >= 1

    # Answer & submit via reused Arena engine
    for q in att["questions"]:
        ans = q["correct_answer"] if q["question_type"] != "descriptive" else "Normalization reduces redundancy in relational tables."
        client.post(f"/api/arena/attempts/{aid}/save", headers=headers, json={"question_id": q["id"], "answer": ans})
    sub = client.post(f"/api/arena/attempts/{aid}/submit", headers=headers)
    assert sub.status_code == 200

    # Export validated PDF report
    pdf_res = client.get(f"/api/notes/attempts/{aid}/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    # Safe deletion: deleting document preserves past Arena quiz history
    del_res = client.delete(f"/api/notes/{did}", headers=headers)
    assert del_res.status_code == 200
    assert client.get(f"/api/arena/attempts/{aid}", headers=headers).status_code == 200


def test_notes_user_isolation_and_ui(client: TestClient, registered_user, monkeypatch):
    monkeypatch.setattr(api_client, "_request", _bridge_api_client_to_testclient(client))
    doc = client.post(
        "/api/notes/upload",
        headers=registered_user["headers"],
        files={"file": ("private.txt", b"Chapter 1: Private Notes\nConfidential study content for testing.", "text/plain")},
    ).json()

    other = client.post(
        "/api/auth/register",
        json={
            "full_name": "Other Notes User",
            "email": "other_notes@example.com",
            "password": "StrongPassword123!",
            "target_role": "Software Engineer",
            "experience_level": "Fresher",
        },
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/api/notes/{doc['id']}", headers=other_headers).status_code == 404
    assert client.delete(f"/api/notes/{doc['id']}", headers=other_headers).status_code == 404

    for theme in ("dark", "light"):
        at = AppTest.from_file("frontend/app.py", default_timeout=15)
        at.session_state["auth_token"] = registered_user["token"]
        at.session_state["user_email"] = registered_user["email"]
        at.session_state["user_name"] = "Test Candidate"
        at.session_state["user_id"] = registered_user["user_id"]
        at.session_state["ui_theme"] = theme
        at.session_state["nav_page"] = "Notes to Quiz"
        at.run()
        assert not at.exception, f"Notes UI error ({theme}): {at.exception}"
        assert any("AI Notes & Document to Quiz Studio" in m.value for m in at.markdown)
