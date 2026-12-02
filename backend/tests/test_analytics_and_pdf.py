from fastapi.testclient import TestClient


def test_analytics_report_and_pdf_export(client: TestClient, registered_user):
    headers = registered_user["headers"]

    # Start and complete a 2-question interview
    start = client.post(
        "/api/interviews/start",
        headers=headers,
        json={"interview_type": "Mixed", "job_role": "Full Stack Developer", "total_questions": 2},
    )
    assert start.status_code == 201
    interview_id = start.json()["id"]
    q1_id = start.json()["questions"][0]["id"]

    t1 = client.post(
        f"/api/interviews/{interview_id}/answer",
        headers=headers,
        json={
            "question_id": q1_id,
            "answer_text": "I built a full-stack platform with React, FastAPI, and MongoDB Atlas using REST APIs.",
            "input_mode": "text",
        },
    )
    q2_id = t1.json()["next_question"]["id"]

    t2 = client.post(
        f"/api/interviews/{interview_id}/answer",
        headers=headers,
        json={
            "question_id": q2_id,
            "answer_text": "I optimize MongoDB queries with compound indexes and validate inputs using Pydantic schemas.",
            "input_mode": "text",
        },
    )
    assert t2.json()["status"] == "completed"

    # Dashboard analytics
    dash = client.get("/api/analytics/dashboard", headers=headers)
    assert dash.status_code == 200
    dash_data = dash.json()
    assert dash_data["total_interviews"] == 1
    assert dash_data["completed_interviews"] == 1
    assert dash_data["average_score"] > 0

    # Evaluation report
    rep = client.get(f"/api/feedback/{interview_id}", headers=headers)
    assert rep.status_code == 200
    assert rep.json()["overall_score"] > 0

    # PDF Export
    pdf = client.get(f"/api/feedback/{interview_id}/pdf", headers=headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content[:4] == b"%PDF"

    # Delete interview updates analytics
    del_resp = client.delete(f"/api/interviews/{interview_id}", headers=headers)
    assert del_resp.status_code == 200
    dash_after = client.get("/api/analytics/dashboard", headers=headers).json()
    assert dash_after["total_interviews"] == 0
