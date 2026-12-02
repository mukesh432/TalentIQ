"""
Tests for Step 10 TalentIQ Advanced Coding Interview & Debugging Lab.
"""

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from frontend.api_client import api_client
from backend.tests.test_frontend_pages import _bridge_api_client_to_testclient


def test_coding_languages_run_submit_history_and_analytics(client: TestClient, registered_user):
    headers = registered_user["headers"]

    # 1. Supported languages endpoint
    lang_res = client.get("/api/coding/languages", headers=headers)
    assert lang_res.status_code == 200
    langs = {l["language"]: l["available"] for l in lang_res.json()["languages"]}
    assert langs.get("python") is True

    # 2. Generate problem with topic
    prob_res = client.post(
        "/api/coding/problem?language=python&difficulty=Medium&job_role=Backend+Developer&topic=Hashing&mode=standard",
        headers=headers,
    )
    assert prob_res.status_code == 201, prob_res.text
    prob = prob_res.json()
    pid = prob["id"]
    assert prob["topic"] == "Hashing"
    assert len(prob["hints"]) == 3

    # 3. Run sample tests only (no DB submission saved)
    run_res = client.post(
        "/api/coding/run",
        headers=headers,
        json={"problem_id": pid, "language": "python", "source_code": prob["starter_code"]},
    )
    assert run_res.status_code == 200, run_res.text
    run_data = run_res.json()
    assert run_data["total_cases"] == 2
    assert run_data["all_passed"] is True

    # 4. Submit full tests (hidden tests masked in response)
    sub_res = client.post(
        "/api/coding/submit",
        headers=headers,
        json={"problem_id": pid, "language": "python", "source_code": prob["starter_code"]},
    )
    assert sub_res.status_code == 200, sub_res.text
    sub_data = sub_res.json()
    assert sub_data["total_cases"] == 4
    assert sub_data["all_passed"] is True
    hidden_cases = [r for r in sub_data["results"] if r.get("is_hidden")]
    assert len(hidden_cases) == 2
    assert hidden_cases[0]["input_data"] == "[Hidden Test Case]"

    # 5. History & Analytics
    hist = client.get("/api/coding/history", headers=headers).json()
    assert len(hist) == 1
    assert hist[0]["problem_id"] == pid

    ana = client.get("/api/coding/analytics", headers=headers).json()
    assert ana["total_submissions"] == 1
    assert ana["unique_problems_solved"] == 1
    assert ana["success_rate"] == 100.0
    assert ana["by_topic"]["Hashing"]["solved"] == 1


def test_debugging_mode_runtime_error_and_sandbox_secret_isolation(client: TestClient, registered_user):
    headers = registered_user["headers"]

    dbg_res = client.post(
        "/api/coding/problem?language=python&difficulty=Easy&job_role=Python+Developer&topic=Hashing&mode=debugging",
        headers=headers,
    )
    assert dbg_res.status_code == 201
    dbg = dbg_res.json()
    pid = dbg["id"]
    assert dbg["mode"] == "debugging"
    assert dbg["bug_explanation"]

    # Buggy starter code must fail on real execution
    buggy_run = client.post(
        "/api/coding/submit",
        headers=headers,
        json={"problem_id": pid, "language": "python", "source_code": dbg["starter_code"]},
    )
    assert buggy_run.status_code == 200
    assert buggy_run.json()["all_passed"] is False

    # Sandbox secret isolation: user code cannot read JWT_SECRET_KEY or GEMINI_API_KEY
    leak_res = client.post(
        "/api/coding/run",
        headers=headers,
        json={
            "problem_id": pid,
            "language": "python",
            "source_code": "import os\nprint(os.environ.get('JWT_SECRET_KEY', 'SAFE_NONE'))\n",
        },
    )
    assert leak_res.status_code == 200
    assert leak_res.json()["results"][0]["actual_output"] == "SAFE_NONE"

    # Runtime error captured cleanly
    err_res = client.post(
        "/api/coding/run",
        headers=headers,
        json={"problem_id": pid, "language": "python", "source_code": "raise RuntimeError('boom')\n"},
    )
    assert err_res.status_code == 200
    assert err_res.json()["results"][0]["passed"] is False
    assert "boom" in (err_res.json()["results"][0]["error"] or "")


def test_coding_lab_user_isolation_and_ui(client: TestClient, registered_user, monkeypatch):
    monkeypatch.setattr(api_client, "_request", _bridge_api_client_to_testclient(client))

    prob = client.post("/api/coding/problem?language=python", headers=registered_user["headers"]).json()
    other = client.post(
        "/api/auth/register",
        json={
            "full_name": "Other Coder",
            "email": "other_coder@example.com",
            "password": "StrongPassword123!",
            "target_role": "Software Engineer",
            "experience_level": "Fresher",
        },
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.post(
        "/api/coding/run",
        headers=other_headers,
        json={"problem_id": prob["id"], "language": "python", "source_code": "print(1)"},
    ).status_code == 404

    for theme in ("dark", "light"):
        at = AppTest.from_file("frontend/app.py", default_timeout=15)
        at.session_state["auth_token"] = registered_user["token"]
        at.session_state["user_email"] = registered_user["email"]
        at.session_state["user_name"] = "Test Candidate"
        at.session_state["user_id"] = registered_user["user_id"]
        at.session_state["ui_theme"] = theme
        at.session_state["nav_page"] = "Coding Interview"
        at.run()
        assert not at.exception, f"Coding UI error ({theme}): {at.exception}"
        assert any("Coding Interview Sandbox" in m.value for m in at.markdown)
