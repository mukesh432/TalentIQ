"""
Tests for Step 9 TalentIQ AI Resume Intelligence Studio.
"""

import io
import fitz
from docx import Document
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from frontend.api_client import api_client
from backend.tests.test_frontend_pages import _bridge_api_client_to_testclient


def _make_sample_pdf_bytes() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (50, 72),
        "Rakesh Kumar\nrakesh@example.com | +91-9876543210\n"
        "SUMMARY\nSoftware developer experienced in Python, FastAPI, MongoDB, and React.\n"
        "PROJECTS\n- Built TalentIQ AI Interview Prep Platform reducing manual prep time by 40%.\n"
        "EDUCATION\nB.Tech in Computer Science and Engineering\n"
        "SKILLS\nPython, FastAPI, MongoDB, React, Docker, Git",
    )
    return doc.tobytes()


def _make_sample_docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("Rakesh Kumar", level=0)
    doc.add_paragraph("rakesh@example.com | +91-9876543210")
    doc.add_heading("Skills", level=1)
    doc.add_paragraph("Python, FastAPI, MongoDB, React, SQL, Docker")
    doc.add_heading("Projects", level=1)
    doc.add_paragraph("Built an AI Interview Platform with REST APIs and automated voice evaluation.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_resume_studio_pdf_docx_scoring_jd_version_and_export(client: TestClient, registered_user):
    headers = registered_user["headers"]

    # 1. Upload PDF
    pdf_up = client.post(
        "/api/resume/upload",
        headers=headers,
        files={"file": ("resume.pdf", _make_sample_pdf_bytes(), "application/pdf")},
    )
    assert pdf_up.status_code == 201, pdf_up.text
    rid = pdf_up.json()["id"]

    # 2. Upload DOCX
    docx_up = client.post(
        "/api/resume/upload",
        headers=headers,
        files={
            "file": (
                "resume.docx",
                _make_sample_docx_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_up.status_code == 201, docx_up.text

    # 3. Corrupted PDF rejected cleanly (400)
    bad_pdf = client.post(
        "/api/resume/upload",
        headers=headers,
        files={"file": ("broken.pdf", b"not-a-valid-pdf-stream", "application/pdf")},
    )
    assert bad_pdf.status_code == 400

    # 4. Studio payload (Quality + ATS + Improvements + Versions)
    studio_res = client.get(f"/api/resume/{rid}/studio", headers=headers)
    assert studio_res.status_code == 200, studio_res.text
    studio = studio_res.json()
    quality = studio["quality_report"]
    assert 0 <= quality["overall_score"] <= 100
    assert len(quality["section_scores"]) == 10
    ats = studio["ats_assessment"]
    assert "not guarantee" in ats["disclaimer"].lower()
    assert len(studio["improvements"]) >= 1

    # 5. Job Description Matching
    jd_res = client.post(
        f"/api/resume/{rid}/match-jd",
        headers=headers,
        json={"job_description": "Seeking a Python and FastAPI backend engineer with MongoDB, Docker, and Kubernetes experience."},
    )
    assert jd_res.status_code == 200, jd_res.text
    jd_data = jd_res.json()
    assert "python" in jd_data["matched_skills"]
    assert "kubernetes" in jd_data["missing_skills"]

    # 6. Save Version
    ver_res = client.post(
        f"/api/resume/{rid}/versions",
        headers=headers,
        json={
            "label": "Backend Tailored v1",
            "template": "Software Developer",
            "summary": "Backend engineer skilled in Python and FastAPI.",
            "accepted_improvements": [{"section": "Summary", "suggested_text": "Backend engineer skilled in Python and FastAPI."}],
        },
    )
    assert ver_res.status_code == 201, ver_res.text

    # 7. Export PDF & DOCX
    exp_pdf = client.post(
        f"/api/resume/{rid}/export?fmt=pdf",
        headers=headers,
        json={"template": "Software Developer"},
    )
    assert exp_pdf.status_code == 200
    assert exp_pdf.content.startswith(b"%PDF")

    exp_docx = client.post(
        f"/api/resume/{rid}/export?fmt=docx",
        headers=headers,
        json={"template": "AI/ML Engineer"},
    )
    assert exp_docx.status_code == 200
    parsed_docx = Document(io.BytesIO(exp_docx.content))
    assert len(parsed_docx.paragraphs) > 0


def test_resume_studio_user_isolation(client: TestClient, registered_user):
    up = client.post(
        "/api/resume/upload",
        headers=registered_user["headers"],
        files={"file": ("owner.pdf", _make_sample_pdf_bytes(), "application/pdf")},
    )
    rid = up.json()["id"]

    other = client.post(
        "/api/auth/register",
        json={
            "full_name": "Other User",
            "email": "other_studio@example.com",
            "password": "StrongPassword123!",
            "target_role": "Backend Developer",
            "experience_level": "Fresher",
        },
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/api/resume/{rid}/studio", headers=other_headers).status_code == 404
    assert client.post(f"/api/resume/{rid}/export?fmt=pdf", headers=other_headers, json={}).status_code == 404


def test_resume_studio_ui_renders_both_themes(client: TestClient, registered_user, monkeypatch):
    monkeypatch.setattr(api_client, "_request", _bridge_api_client_to_testclient(client))
    client.post(
        "/api/resume/upload",
        headers=registered_user["headers"],
        files={"file": ("ui.pdf", _make_sample_pdf_bytes(), "application/pdf")},
    )
    for theme in ("dark", "light"):
        at = AppTest.from_file("frontend/app.py", default_timeout=15)
        at.session_state["auth_token"] = registered_user["token"]
        at.session_state["user_email"] = registered_user["email"]
        at.session_state["user_name"] = "Test Candidate"
        at.session_state["user_id"] = registered_user["user_id"]
        at.session_state["ui_theme"] = theme
        at.session_state["nav_page"] = "Resume Intelligence Studio"
        at.run()
        assert not at.exception, f"Studio UI error ({theme}): {at.exception}"
        assert any("Resume Intelligence Studio" in m.value for m in at.markdown)
