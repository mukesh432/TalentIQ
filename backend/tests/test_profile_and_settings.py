import io
from PIL import Image
from fastapi.testclient import TestClient


def _make_png_bytes(width: int = 320, height: int = 200, color: tuple = (79, 70, 229)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=color)
    img.save(buf, format="PNG")
    return buf.getvalue()


def _register(client: TestClient, email: str, name: str = "User One") -> dict:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPassword123!",
            "target_role": "Full Stack Developer",
            "experience_level": "Fresher",
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return {"token": data["access_token"], "user_id": data["user_id"], "email": email}


def test_profile_extended_fields_and_completion_persistence(client: TestClient, registered_user):
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    payload = {
        "full_name": "Rakesh Kumar",
        "education": "Bachelor's",
        "college": "National Institute of Technology",
        "degree": "B.Tech",
        "specialization": "Computer Science",
        "graduation_year": 2025,
        "experience_level": "Intermediate",
        "target_role": "Backend Engineer",
        "preferred_job_roles": ["Backend Engineer", "AI Engineer"],
        "career_interests": ["Distributed Systems", "Applied AI"],
        "skills": ["Python", "FastAPI", "MongoDB"],
        "career_objective": "Build scalable AI-powered backend platforms.",
        "bio": "Passionate software engineer.",
    }
    upd = client.put("/api/users/me", json=payload, headers=headers)
    assert upd.status_code == 200, upd.text
    fetched = client.get("/api/users/me", headers=headers).json()
    assert fetched["college"] == "National Institute of Technology"
    assert fetched["degree"] == "B.Tech"
    assert fetched["graduation_year"] == 2025
    assert fetched["preferred_job_roles"] == ["Backend Engineer", "AI Engineer"]
    assert fetched["career_interests"] == ["Distributed Systems", "Applied AI"]
    assert "password_hash" not in fetched


def test_profile_photo_upload_validation_and_removal(client: TestClient, registered_user):
    headers = {"Authorization": f"Bearer {registered_user['token']}"}

    # Empty file rejected
    empty_res = client.post(
        "/api/users/me/photo",
        files={"file": ("empty.png", b"", "image/png")},
        headers=headers,
    )
    assert empty_res.status_code == 400

    # Corrupted image rejected
    bad_res = client.post(
        "/api/users/me/photo",
        files={"file": ("bad.png", b"not-a-real-image", "image/png")},
        headers=headers,
    )
    assert bad_res.status_code == 400

    # Unsupported mime rejected
    txt_res = client.post(
        "/api/users/me/photo",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=headers,
    )
    assert txt_res.status_code == 400

    # Oversized (> 2 MB) rejected
    big_res = client.post(
        "/api/users/me/photo",
        files={"file": ("big.png", b"x" * (2 * 1024 * 1024 + 10), "image/png")},
        headers=headers,
    )
    assert big_res.status_code == 400

    # Valid PNG uploaded, center-cropped, resized to 256x256
    png_bytes = _make_png_bytes(400, 240)
    ok_res = client.post(
        "/api/users/me/photo",
        files={"file": ("avatar.png", png_bytes, "image/png")},
        headers=headers,
    )
    assert ok_res.status_code == 200, ok_res.text
    data = ok_res.json()
    assert data["profile_photo_base64"]
    assert data["profile_photo_mime"] == "image/png"

    # Delete photo
    del_res = client.delete("/api/users/me/photo", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["profile_photo_base64"] is None


def test_preferences_merge_voice_speed_validation_and_notifications(client: TestClient, registered_user):
    headers = {"Authorization": f"Bearer {registered_user['token']}"}

    # Invalid speed (< 0.5 or > 2.0) rejected by schema validation
    bad_speed = client.put(
        "/api/users/me",
        json={"preferences": {"speaking_speed": 2.5}},
        headers=headers,
    )
    assert bad_speed.status_code == 422

    # Save interview + voice + notification prefs
    pref_res = client.put(
        "/api/users/me",
        json={
            "preferences": {
                "preferred_interview_type": "Technical",
                "default_job_role": "AI/ML Engineer",
                "default_experience_level": "Intermediate",
                "preferred_difficulty": "Hard",
                "default_duration_minutes": 30,
                "default_question_count": 8,
                "preferred_language": "Hinglish",
                "preferred_technical_subjects": ["System Design", "AI / ML"],
                "preferred_coding_language": "python",
                "voice_id": "en-IN-NeerjaNeural",
                "speaking_speed": 1.25,
                "playback_volume": 0.8,
                "notify_interview_reminders": True,
                "notify_practice_reminders": True,
            }
        },
        headers=headers,
    )
    assert pref_res.status_code == 200, pref_res.text

    # Partial theme update must preserve voice_id and speaking_speed
    theme_res = client.put(
        "/api/users/me",
        json={"preferences": {"theme": "light"}},
        headers=headers,
    )
    assert theme_res.status_code == 200
    prefs = theme_res.json()["preferences"]
    assert prefs["theme"] == "light"
    assert prefs["voice_id"] == "en-IN-NeerjaNeural"
    assert prefs["speaking_speed"] == 1.25
    assert prefs["playback_volume"] == 0.8
    assert prefs["default_job_role"] == "AI/ML Engineer"
    assert prefs["notify_interview_reminders"] is True


def test_security_session_export_and_isolated_account_deletion(client: TestClient):
    user_a = _register(client, "usera_s15@example.com", "User A")
    user_b = _register(client, "userb_s15@example.com", "User B")
    headers_a = {"Authorization": f"Bearer {user_a['token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['token']}"}

    # Session info exposes metadata without raw token or password hash
    sess = client.get("/api/users/me/session", headers=headers_a)
    assert sess.status_code == 200
    sess_json = sess.json()
    assert sess_json["email"] == "usera_s15@example.com"
    assert "token" not in sess_json
    assert "password_hash" not in sess_json

    # Change password requires correct current password
    wrong_pw = client.post(
        "/api/auth/change-password",
        json={"current_password": "WrongPassword1!", "new_password": "NewPassword99!"},
        headers=headers_a,
    )
    assert wrong_pw.status_code == 400

    ok_pw = client.post(
        "/api/auth/change-password",
        json={"current_password": "StrongPassword123!", "new_password": "NewPassword99!"},
        headers=headers_a,
    )
    assert ok_pw.status_code == 200

    # Export data is isolated per user
    exp_b = client.get("/api/users/me/export", headers=headers_b)
    assert exp_b.status_code == 200
    exp_json = exp_b.json()
    assert exp_json["profile"]["email"] == "userb_s15@example.com"
    assert "password_hash" not in exp_json["profile"]

    # Account deletion requires confirm=true
    no_conf = client.delete("/api/users/me?confirm=false", headers=headers_a)
    assert no_conf.status_code == 400

    # Deleting User A does not affect User B
    del_a = client.delete("/api/users/me?confirm=true", headers=headers_a)
    assert del_a.status_code == 200
    assert client.get("/api/users/me", headers=headers_a).status_code == 401
    assert client.get("/api/users/me", headers=headers_b).status_code == 200
