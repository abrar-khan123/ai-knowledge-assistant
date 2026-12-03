"""Rate limits (429), demo registration block, daily reset job."""
import os
import uuid

import pytest
from conftest import SAMPLE_DOCS, upload_file


@pytest.fixture()
def demo_mode(client):
    # depends on `client` so the DB migrations have run before we touch it
    from app.config import settings
    from app.database import SessionLocal
    from app.middleware import rate_limiter
    from app.models import User
    from app.security import hash_password
    from sqlalchemy import select

    settings.demo_mode = True
    rate_limiter.clear()

    # Ensure the demo account exists (seed does this in real demo boot).
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == settings.demo_user_email))
        if not user:
            db.add(
                User(
                    email=settings.demo_user_email,
                    display_name="Demo Recruiter",
                    password_hash=hash_password(settings.demo_user_password),
                    is_demo=True,
                )
            )
            db.commit()
    finally:
        db.close()

    yield settings

    settings.demo_mode = False
    settings.demo_chat_per_hour = 10
    settings.auth_rate_per_min = 5
    rate_limiter.clear()


def _login(client, demo_mode):
    r = client.post(
        "/api/auth/login",
        json={"email": demo_mode.demo_user_email, "password": demo_mode.demo_user_password},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_demo_registration_disabled(demo_mode, client):
    r = client.post("/api/auth/register", json={"email": "new@example.com", "password": "whatever-123"})
    assert r.status_code == 403


def test_demo_chat_limit_returns_429(demo_mode, client):
    from app.middleware import rate_limiter

    demo_mode.demo_chat_per_hour = 3
    rate_limiter.clear()
    headers = {"Authorization": f"Bearer {_login(client, demo_mode)}"}
    upload_file(client, headers, os.path.join(SAMPLE_DOCS, "aurora_travel_expense_policy.pdf"))

    codes, bodies = [], []
    for i in range(4):
        r = client.post("/api/chat/stream", json={"message": f"hotel limit question {i}"}, headers=headers)
        codes.append(r.status_code)
        bodies.append(r)
    assert codes[:3] == [200, 200, 200]
    assert codes[3] == 429
    assert "Retry-After" in bodies[3].headers
    assert "10 messages/hour" in bodies[3].json()["detail"]


def test_auth_rate_limit_429(client):
    from app.config import settings as s
    from app.middleware import rate_limiter

    old = s.auth_rate_per_min
    s.auth_rate_per_min = 2
    rate_limiter.clear()
    try:
        codes = []
        for _ in range(4):
            r = client.post("/api/auth/login", json={"email": f"x{uuid.uuid4().hex[:6]}@example.com", "password": "bad"})
            codes.append(r.status_code)
        assert codes[:2] == [401, 401]
        assert codes[2] == 429 and codes[3] == 429
    finally:
        s.auth_rate_per_min = old
        rate_limiter.clear()


def test_demo_message_length_cap(demo_mode, client):
    headers = {"Authorization": f"Bearer {_login(client, demo_mode)}"}
    long_message = "a" * (demo_mode.demo_max_message_chars + 1)
    r = client.post("/api/chat/stream", json={"message": long_message}, headers=headers)
    assert r.status_code == 400
    assert "500 characters" in r.json()["detail"]


def test_public_config_in_demo(demo_mode, client):
    body = client.get("/api/config").json()
    assert body["demo_mode"] is True
    assert "Public demo" in body["banner"]
    assert body["uploads_enabled"] is False
    assert body["demo_credentials"]["email"] == demo_mode.demo_user_email


def test_health_reflects_demo(demo_mode, client):
    body = client.get("/health").json()
    assert body["demo_mode"] is True


def test_daily_reset_empties_demo_conversations(demo_mode, client):
    from app.seed import reset_demo_data

    reset_demo_data()  # start clean: earlier tests may have created demo chats

    headers = {"Authorization": f"Bearer {_login(client, demo_mode)}"}
    upload_file(client, headers, os.path.join(SAMPLE_DOCS, "aurora_travel_expense_policy.pdf"))
    r = client.post("/api/chat/stream", json={"message": "hotel limit in Europe"}, headers=headers)
    assert r.status_code == 200

    convos = client.get("/api/conversations", headers=headers).json()
    assert len(convos) == 1

    result = reset_demo_data()
    assert result["deleted_conversations"] >= 1  # may include earlier demo chats
    assert client.get("/api/conversations", headers=headers).json() == []
