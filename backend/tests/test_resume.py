import io
from docx import Document
from fastapi.testclient import TestClient


def _make_sample_docx() -> bytes:
    doc = Document()
    doc.add_paragraph("Rakesh Kumar")
    doc.add_paragraph("Email: rakesh@example.com | Phone: +91-9876543210")
    doc.add_paragraph("Education: B.Tech in Computer Science and Engineering")
    doc.add_paragraph("Technical Skills: Python, FastAPI, MongoDB, Machine Learning, React, Docker")
    doc.add_paragraph("Projects: Smart AI Interview Platform using FastAPI, Gemini API, and MongoDB Atlas.")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()


def test_upload_analyze_and_delete_resume(client: TestClient, registered_user):
    docx_bytes = _make_sample_docx()
    headers = registered_user["headers"]

    upload = client.post(
        "/api/resume/upload",
        headers=headers,
        files={
            "file": (
                "candidate_resume.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert upload.status_code == 201, upload.text
    data = upload.json()
    assert "Python" in data["analysis"]["technical_skills"]
    resume_id = data["id"]

    listed = client.get("/api/resume/", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    fetched = client.get(f"/api/resume/{resume_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == resume_id

    deleted = client.delete(f"/api/resume/{resume_id}", headers=headers)
    assert deleted.status_code == 200

    after_del = client.get(f"/api/resume/{resume_id}", headers=headers)
    assert after_del.status_code == 404


def test_reject_invalid_resume_type(client: TestClient, registered_user):
    resp = client.post(
        "/api/resume/upload",
        headers=registered_user["headers"],
        files={"file": ("malware.exe", b"MZ12345", "application/octet-stream")},
    )
    assert resp.status_code == 400
