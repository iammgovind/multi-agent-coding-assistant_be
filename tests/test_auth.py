from pathlib import Path

from fastapi.testclient import TestClient

from coding_assistant.api.main import app
from coding_assistant.auth.db import init_db
from coding_assistant.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from coding_assistant.config import get_settings


def test_password_hashing() -> None:
    hashed = hash_password("supersecret123")
    assert hashed != "supersecret123"
    assert verify_password("supersecret123", hashed)
    assert not verify_password("wrongpassword", hashed)


def test_jwt_tokens() -> None:
    token = create_access_token({"sub": "42", "email": "test@example.com"})
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "42"
    assert payload["email"] == "test@example.com"
    assert decode_access_token("invalid.token.here") is None


def test_auth_endpoints(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "test_assistant.db"
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", db_file)
    init_db(db_file)

    client = TestClient(app)

    # 1. Verify default seeded admin can log in immediately
    admin_login = client.post(
        "/auth/login",
        json={"email": "admin@ai.com", "password": "Admin@123"},
    )
    assert admin_login.status_code == 200
    assert "access_token" in admin_login.json()
    assert admin_login.json()["email"] == "admin@ai.com"

    # 2. Register new user (no token in response, only success message & user info)
    reg_resp = client.post(
        "/auth/register",
        json={"email": "developer@example.com", "password": "mypassword123"},
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert reg_data["message"] == "User registered successfully"
    assert "access_token" not in reg_data
    assert reg_data["email"] == "developer@example.com"
    assert "id" in reg_data

    # 3. Duplicate Register -> 400
    dup_resp = client.post(
        "/auth/register",
        json={"email": "developer@example.com", "password": "anotherpassword"},
    )
    assert dup_resp.status_code == 400

    # 4. Login with newly registered user to get token
    login_resp = client.post(
        "/auth/login",
        json={"email": "developer@example.com", "password": "mypassword123"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    # 4. Login Failure -> 401
    bad_login = client.post(
        "/auth/login",
        json={"email": "developer@example.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # 5. GET /auth/me with Bearer token
    me_resp = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "developer@example.com"

    # 6. GET /auth/me without token -> 401
    unauth_resp = client.get("/auth/me")
    assert unauth_resp.status_code == 401

    # 7. POST /assist with authenticated user Bearer token
    assist_auth = client.post(
        "/assist",
        headers={"Authorization": f"Bearer {token}"},
        json={"requirement": "Create a task management endpoint with validation and tests."},
    )
    assert assist_auth.status_code == 200
    assert assist_auth.json()["user"] == "developer@example.com"

    # 8. POST /assist without auth (anonymous)
    assist_anon = client.post(
        "/assist",
        json={"requirement": "Create a task management endpoint with validation and tests."},
    )
    assert assist_anon.status_code == 200
    assert assist_anon.json()["user"] is None
