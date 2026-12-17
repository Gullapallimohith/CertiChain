from datetime import timedelta
from app.core.security import create_access_token
from tests.conftest import auth_headers, login_and_get_token


def test_successful_user_registration(client):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Ananya Sharma",
            "email": "ananya@student.edu",
            "password": "Password123",
            "role": "STUDENT",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["email"] == "ananya@student.edu"
    assert data["role"] == "STUDENT"
    assert "password" not in data
    assert "password_hash" not in data


def test_duplicate_email_registration_rejected(client):
    payload = {
        "full_name": "Vikram Nair",
        "email": "vikram@employer.com",
        "password": "Password123",
        "role": "EMPLOYER",
    }
    first = client.post("/api/auth/register", json=payload)
    assert first.status_code == 201

    duplicate = client.post("/api/auth/register", json=payload)
    assert duplicate.status_code == 409


def test_successful_login_and_jwt_validation_and_logout(client):
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Ananya Sharma",
            "email": "ananya@student.edu",
            "password": "Password123",
            "role": "STUDENT",
        },
    )

    token = login_and_get_token(client, "ananya@student.edu", "Password123")
    me_resp = client.get("/api/auth/me", headers=auth_headers(token))
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "ananya@student.edu"

    # Also verify Phase 2 compatibility alias /api/v1/auth/me
    alias_resp = client.get("/api/v1/auth/me", headers=auth_headers(token))
    assert alias_resp.status_code == 200

    # Logout must revoke the token
    logout_resp = client.post("/api/auth/logout", headers=auth_headers(token))
    assert logout_resp.status_code == 200

    after_logout = client.get("/api/auth/me", headers=auth_headers(token))
    assert after_logout.status_code == 401


def test_invalid_password_rejected(client):
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Test User",
            "email": "user@student.edu",
            "password": "Password123",
            "role": "STUDENT",
        },
    )
    resp = client.post(
        "/api/auth/login",
        json={"email": "user@student.edu", "password": "WrongPassword1"},
    )
    assert resp.status_code == 401


def test_expired_token_rejected(client, super_admin_user):
    expired_token, _, _ = create_access_token(
        subject=str(super_admin_user.id),
        role=super_admin_user.role.value,
        expires_delta=timedelta(seconds=-10),
    )
    resp = client.get("/api/auth/me", headers=auth_headers(expired_token))
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"].lower()


def test_unauthorized_endpoint_access_rejected(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/admin/institutions").status_code == 401
    assert client.get("/api/students").status_code == 401
