import pytest
from streamlit.testing.v1 import AppTest

from frontend.api_client import ApiClientError, api_client


def _bridge_api_client_to_testclient(client):
    """Forward frontend api_client requests directly to FastAPI TestClient."""

    def _mock_request(
        method,
        path,
        token=None,
        json_data=None,
        params=None,
        data=None,
        files=None,
        timeout=60,
    ):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        resp = client.request(
            method=method,
            url=path,
            headers=headers,
            json=json_data,
            params=params,
            data=data,
            files=files,
        )
        if 200 <= resp.status_code < 300:
            if resp.headers.get("content-type", "").startswith("application/pdf"):
                return resp.content
            return resp.json() if resp.content else {}
        try:
            detail = resp.json().get("detail", resp.text)
        except Exception:
            detail = resp.text
        raise ApiClientError(str(detail), status_code=resp.status_code)

    return _mock_request


def test_all_streamlit_pages_render_without_blank_or_error(client, registered_user, monkeypatch):
    monkeypatch.setattr(api_client, "_request", _bridge_api_client_to_testclient(client))

    # 1. Unauthenticated login page
    at = AppTest.from_file("frontend/app.py", default_timeout=15)
    at.run()
    assert not at.exception, f"Login page exception: {at.exception}"
    assert any("Welcome Back" in m.value for m in at.markdown)

    # 2. Authenticate session and test every sidebar page
    at.session_state["auth_token"] = registered_user["token"]
    at.session_state["user_email"] = registered_user["email"]
    at.session_state["user_name"] = "Test Candidate"
    at.session_state["user_id"] = registered_user["user_id"]

    expected_headings = {
        "Dashboard": "Candidate Performance Dashboard",
        "Interview Setup": "Resume Upload & Interview Setup",
        "Live Interview": "Live AI Voice Interview Room",
        "Coding Interview": "Coding Interview Sandbox",
        "Resume Intelligence Studio": "Resume Intelligence Studio",
        "AI Practice Arena": "AI Practice Arena",
        "Notes to Quiz": "AI Notes & Document to Quiz Studio",
        "Interview History": "Interview History",
        "Performance Reports": "AI Performance Reports",
        "Profile": "Candidate Profile",
        "Settings": "Platform Settings",
    }

    for theme_mode in ("dark", "light"):
        at.session_state["ui_theme"] = theme_mode
        for page_name, heading in expected_headings.items():
            at.session_state["nav_page"] = page_name
            at.run()
            assert not at.exception, f"Exception on page '{page_name}' ({theme_mode}): {at.exception}"
            assert any(heading in m.value for m in at.markdown), (
                f"Page '{page_name}' ({theme_mode}) rendered blank or missing heading '{heading}'. "
                f"Markdowns: {[m.value for m in at.markdown]}"
            )
