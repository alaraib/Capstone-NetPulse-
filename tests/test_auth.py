from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import JWT_ALGORITHM, JWT_SECRET_KEY
from app.db.models import DeviceRow, UserRow
from app.main import app
from app.security import create_access_token, hash_password


@pytest.fixture
def auth_client(override_session):
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def create_user(
    session_factory,
    *,
    username: str = "adminuser",
    role: str = "admin",
    is_active: bool = True,
    password: str = "CorrectHorse9!",
) -> UserRow:
    with session_factory.begin() as session:
        user = UserRow(
            username=username,
            hashed_password=hash_password(password),
            role=role,
            is_active=is_active,
        )
        session.add(user)
        session.flush()
        user_id = user.id
    with session_factory() as session:
        return session.get(UserRow, user_id)


def test_login_and_profile_never_expose_password_hash(auth_client, session_factory) -> None:
    user = create_user(session_factory)
    response = auth_client.post(
        "/auth/login", json={"username": user.username, "password": "CorrectHorse9!"}
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert response.json()["expires_in"] == 30 * 60
    claims = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    assert claims["sub"] == str(user.id)
    assert "iat" in claims and "exp" in claims

    profile = auth_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    assert profile.json()["username"] == user.username
    assert profile.json()["role"] == "admin"
    assert "hashed_password" not in profile.json()
    assert user.hashed_password not in profile.text


@pytest.mark.parametrize(
    ("username", "password"),
    [("missing-user", "CorrectHorse9!"), ("adminuser", "wrong-password")],
)
def test_invalid_login_is_generic_401(auth_client, session_factory, username, password):
    create_user(session_factory)
    response = auth_client.post(
        "/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {"detail": "Invalid username or password"}


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"username": "", "password": "CorrectHorse9!"},
        {"username": "viewer1", "password": ""},
        {"username": 123, "password": "CorrectHorse9!"},
        {"username": "viewer1", "password": 123},
        {"username": "viewer1", "password": "CorrectHorse9!", "extra": "field"},
    ],
)
def test_login_validation_rejects_invalid_payloads(auth_client, payload):
    assert auth_client.post("/auth/login", json=payload).status_code == 422


def test_inactive_user_cannot_login_or_use_token(auth_client, session_factory):
    user = create_user(session_factory, is_active=False)
    login = auth_client.post(
        "/auth/login", json={"username": user.username, "password": "CorrectHorse9!"}
    )
    assert login.status_code == 401
    assert login.headers["WWW-Authenticate"] == "Bearer"

    token = create_access_token(user.id)
    profile = auth_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 401
    assert profile.headers["WWW-Authenticate"] == "Bearer"


def test_malformed_stored_password_hash_fails_closed(auth_client, session_factory):
    with session_factory.begin() as session:
        session.add(
            UserRow(
                username="malformed-user",
                hashed_password="not-a-valid-argon2-hash",
                role="viewer",
                is_active=True,
            )
        )

    response = auth_client.post(
        "/auth/login",
        json={"username": "malformed-user", "password": "CorrectHorse9!"},
    )
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {"detail": "Invalid username or password"}
    assert "argon2" not in response.text.lower()


def test_missing_expired_tampered_and_deleted_user_tokens_are_401(
    auth_client, session_factory
):
    missing = auth_client.get("/auth/me")
    assert missing.status_code == 401
    assert missing.headers["WWW-Authenticate"] == "Bearer"

    user = create_user(session_factory)
    now = datetime.now(UTC)
    expired = jwt.encode(
        {"sub": str(user.id), "iat": now - timedelta(minutes=40), "exp": now - timedelta(minutes=10)},
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )
    tampered_parts = create_access_token(user.id).split(".")
    tampered_parts[2] = "A" * len(tampered_parts[2])
    tampered = ".".join(tampered_parts)

    for token in (expired, tampered):
        response = auth_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"

    deleted_user_token = create_access_token(user.id)
    with session_factory.begin() as session:
        session.delete(session.get(UserRow, user.id))
    deleted = auth_client.get(
        "/auth/me", headers={"Authorization": f"Bearer {deleted_user_token}"}
    )
    assert deleted.status_code == 401
    assert deleted.headers["WWW-Authenticate"] == "Bearer"


def test_viewer_reads_but_cannot_write(auth_client, session_factory):
    user = create_user(session_factory, username="viewer1", role="viewer")
    token = create_access_token(user.id)
    headers = {"Authorization": f"Bearer {token}"}

    assert auth_client.get("/devices", headers=headers).status_code == 200
    assert auth_client.get("/devices/summary", headers=headers).status_code == 200
    assert auth_client.get("/devices/NOUSER1", headers=headers).status_code == 404
    assert auth_client.get("/devices/NOUSER1/probe", headers=headers).status_code == 404
    assert auth_client.get("/analytics/devices", headers=headers).status_code == 200
    assert auth_client.get("/alerts", headers=headers).status_code == 200
    payload = {
        "device_id": "RTR901",
        "name": "Admin Only Router",
        "device_type": "router",
        "ip_address": "192.168.90.1",
    }
    assert auth_client.post("/devices", json=payload, headers=headers).status_code == 403
    assert (
        auth_client.patch(
            "/devices/RTR901/status", json={"status": "offline"}, headers=headers
        ).status_code
        == 403
    )


def test_admin_can_create_and_update_and_validation_is_preserved(
    auth_client, session_factory
):
    user = create_user(session_factory)
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    payload = {
        "device_id": "RTR902",
        "name": "Admin Router",
        "device_type": "router",
        "ip_address": "192.168.90.2",
    }
    created = auth_client.post("/devices", json=payload, headers=headers)
    assert created.status_code == 201
    assert created.json()["status"] == "online"
    updated = auth_client.patch(
        "/devices/RTR902/status", json={"status": "offline"}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "offline"

    invalid = dict(payload, device_id="bad-id", ip_address="not-an-ip")
    assert auth_client.post("/devices", json=invalid, headers=headers).status_code == 422


def test_public_routes_security_headers_and_cors(auth_client):
    health = auth_client.get("/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert auth_client.get("/docs").status_code == 200
    assert auth_client.get("/openapi.json").status_code == 200

    allowed = auth_client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    denied = auth_client.get("/health", headers={"Origin": "https://untrusted.invalid"})
    assert "Access-Control-Allow-Origin" not in denied.headers

    preflight = auth_client.options(
        "/devices",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200
    assert "POST" in preflight.headers["Access-Control-Allow-Methods"]
    assert "authorization" in preflight.headers["Access-Control-Allow-Headers"].lower()