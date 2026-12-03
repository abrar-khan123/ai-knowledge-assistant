"""Auth: register, login, refresh rotation, logout invalidation."""


def test_register_login_me(client):
    creds = {"email": "carol@example.com", "password": "super-secret-9"}
    r = client.post("/api/auth/register", json=creds)
    assert r.status_code == 200
    tokens = r.json()
    assert tokens["access_token"] and tokens["refresh_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "carol@example.com"


def test_login_wrong_password(client):
    client.post("/api/auth/register", json={"email": "dave@example.com", "password": "right-pass-123"})
    r = client.post("/api/auth/login", json={"email": "dave@example.com", "password": "wrong-pass-456"})
    assert r.status_code == 401


def test_duplicate_email_rejected(client):
    body = {"email": "erin@example.com", "password": "some-pass-777"}
    assert client.post("/api/auth/register", json=body).status_code == 200
    assert client.post("/api/auth/register", json=body).status_code == 409


def test_refresh_rotation_single_use(client):
    creds = {"email": "frank@example.com", "password": "rotation-test-1"}
    tokens = client.post("/api/auth/register", json=creds).json()
    old_refresh = tokens["refresh_token"]

    r1 = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert r1.status_code == 200
    new_tokens = r1.json()
    assert new_tokens["refresh_token"] != old_refresh

    # The old refresh token is revoked after rotation (replayed use fails).
    r2 = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert r2.status_code == 401

    # The new one still works.
    r3 = client.post("/api/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]})
    assert r3.status_code == 200


def test_logout_invalidates_refresh(client):
    creds = {"email": "grace@example.com", "password": "logout-test-1"}
    tokens = client.post("/api/auth/register", json=creds).json()

    r = client.post("/api/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200
    reused = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401


def test_expired_or_garbage_access_token_rejected(client):
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401
