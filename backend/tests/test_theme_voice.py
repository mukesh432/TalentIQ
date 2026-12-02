"""
Tests for Theme & Voice Customization features.

Covers:
  - GET /api/interviews/speech/voices  → voice catalog endpoint
  - POST /api/interviews/speech/test-voice  → test voice endpoint
  - PUT /api/users/me (preferences with voice/theme fields)
  - GET /api/users/me → verify preferences persisted
  - POST /api/interviews/start → verify voice_id/accent/speaking_speed/pitch stored in session
"""
import os
import pytest

os.environ.setdefault("USE_MOCK_DB", "true")
os.environ.setdefault("MOCK_AI", "true")


# ── Helpers ──────────────────────────────────────────────────────────────────

def _auth_headers(client, registered_user):
    """Return auth headers using the token already issued by the registered_user fixture."""
    return {"Authorization": f"Bearer {registered_user['token']}"}


# ── Voice Catalog ─────────────────────────────────────────────────────────────

def test_voice_catalog_endpoint(client, registered_user):
    headers = _auth_headers(client, registered_user)
    res = client.get("/api/interviews/speech/voices", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert "voices" in data
    assert isinstance(data["voices"], list)
    assert len(data["voices"]) > 0
    # Check structure of first voice entry
    v = data["voices"][0]
    assert "voice_id" in v
    assert "name" in v
    assert "gender" in v
    assert "accent" in v
    # Engine info
    assert "engine" in data
    assert "supports_pitch" in data


# ── Test Voice Endpoint ────────────────────────────────────────────────────────

def test_test_voice_endpoint_returns_response(client, registered_user):
    """In MOCK_AI mode, audio_base64 is None — endpoint should still return 200."""
    headers = _auth_headers(client, registered_user)
    res = client.post(
        "/api/interviews/speech/test-voice",
        data={
            "text": "Hello candidate, welcome to the interview.",
            "voice_id": "en-US-AriaNeural",
            "speaking_speed": "1.0",
            "pitch": "0",
            "language": "English",
            "voice_gender": "Female",
            "accent": "American English",
        },
        headers=headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert "audio_base64" in data
    assert "audio_mime_type" in data
    # In MOCK_AI mode both are None
    assert data["audio_base64"] is None
    assert data["audio_mime_type"] is None


# ── Voice Preferences Persistence ─────────────────────────────────────────────

def test_voice_preferences_persisted_and_retrieved(client, registered_user):
    headers = _auth_headers(client, registered_user)

    new_prefs = {
        "voice_id": "en-GB-SoniaNeural",
        "preferred_voice": "Female",
        "accent": "British English",
        "speaking_speed": 1.25,
        "pitch": 3,
        "silence_duration_sec": 5.0,
        "silence_threshold": 0.02,
        "max_record_seconds": 90,
        "auto_play_tts": True,
        "speak_feedback": True,
        "instant_feedback": False,
    }

    update_res = client.put(
        "/api/users/me",
        json={"preferences": new_prefs},
        headers=headers,
    )
    assert update_res.status_code == 200, update_res.text

    profile_res = client.get("/api/users/me", headers=headers)
    assert profile_res.status_code == 200, profile_res.text
    fetched_prefs = profile_res.json().get("preferences", {})

    assert fetched_prefs.get("voice_id") == "en-GB-SoniaNeural"
    assert fetched_prefs.get("accent") == "British English"
    assert float(fetched_prefs.get("speaking_speed", 0)) == pytest.approx(1.25, abs=0.01)
    assert int(fetched_prefs.get("pitch", 0)) == 3
    assert float(fetched_prefs.get("silence_duration_sec", 0)) == pytest.approx(5.0, abs=0.01)
    assert int(fetched_prefs.get("max_record_seconds", 0)) == 90
    assert fetched_prefs.get("speak_feedback") is True
    assert fetched_prefs.get("instant_feedback") is False


# ── Theme Preference ───────────────────────────────────────────────────────────

def test_theme_preference_dark_to_light(client, registered_user):
    headers = _auth_headers(client, registered_user)

    # Set light
    res = client.put("/api/users/me", json={"preferences": {"theme": "light"}}, headers=headers)
    assert res.status_code == 200

    profile = client.get("/api/users/me", headers=headers).json()
    assert profile["preferences"].get("theme") == "light"

    # Switch back to dark
    client.put("/api/users/me", json={"preferences": {"theme": "dark"}}, headers=headers)
    profile2 = client.get("/api/users/me", headers=headers).json()
    assert profile2["preferences"].get("theme") == "dark"


# ── Interview Session Stores Voice Settings ────────────────────────────────────

def test_interview_session_stores_voice_settings(client, registered_user):
    """Start interview with custom voice_id/accent/speed/pitch and verify stored in session."""
    headers = _auth_headers(client, registered_user)

    config = {
        "interview_type": "HR",
        "job_role": "Python Developer",
        "experience_level": "Fresher",
        "difficulty": "Easy",
        "duration_minutes": 10,
        "total_questions": 2,
        "language": "English",
        "voice_gender": "Female",
        "voice_id": "en-GB-SoniaNeural",
        "accent": "British English",
        "speaking_speed": 1.1,
        "pitch": 2,
        "resume_id": None,
        "instant_feedback": True,
    }
    res = client.post("/api/interviews/start", json=config, headers=headers)
    assert res.status_code == 201, res.text
    session = res.json()

    # voice_id, accent, speaking_speed, pitch should be stored in session doc
    assert session.get("voice_gender") == "Female"
    # Retrieve session detail to check stored fields
    sid = session["id"]
    detail_res = client.get(f"/api/interviews/{sid}", headers=headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail.get("voice_id") == "en-GB-SoniaNeural"
    assert detail.get("accent") == "British English"
    assert float(detail.get("speaking_speed", 0)) == pytest.approx(1.1, abs=0.05)
    assert int(detail.get("pitch", 0)) == 2
