from fastapi.testclient import TestClient


def test_register_login_logout_and_profile(client: TestClient):
    # 1. Register
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Aarav Sharma",
            "email": "aarav@example.com",
            "password": "Password123!",
            "target_role": "AI/ML Engineer",
            "experience_level": "Fresher",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Duplicate registration fails
    dup = client.post(
        "/api/auth/register",
        json={
            "full_name": "Aarav Duplicate",
            "email": "aarav@example.com",
            "password": "Password123!",
        },
    )
    assert dup.status_code == 409

    # 3. Protected profile access
    me = client.get("/api/users/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "aarav@example.com"

    # 4. Update profile
    upd = client.put(
        "/api/users/me",
        headers=headers,
        json={"skills": ["Python", "FastAPI", "MongoDB"], "bio": "B.Tech CSE AI/ML student"},
    )
    assert upd.status_code == 200
    assert "Python" in upd.json()["skills"]

    # 5. Logout revokes token
    out = client.post("/api/auth/logout", headers=headers)
    assert out.status_code == 200
    revoked_me = client.get("/api/users/me", headers=headers)
    assert revoked_me.status_code == 401

    # 6. Login again
    login = client.post(
        "/api/auth/login",
        json={"email": "aarav@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]


def test_forgot_and_reset_password(client: TestClient, registered_user):
    forgot = client.post("/api/auth/forgot-password", json={"email": registered_user["email"]})
    assert forgot.status_code == 200
    reset_token = forgot.json()["reset_token"]
    assert reset_token

    reset = client.post(
        "/api/auth/reset-password",
        json={"token": reset_token, "new_password": "NewSecurePassword99!"},
    )
    assert reset.status_code == 200

    # Old password fails, new password succeeds
    bad_login = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"], "password": "StrongPassword123!"},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"], "password": "NewSecurePassword99!"},
    )
    assert good_login.status_code == 200
