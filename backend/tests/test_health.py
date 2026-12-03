"""Health, public config, and system status endpoints."""


def test_health_fields(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    for key in ("status", "llm_backend", "model", "db_migrations_current", "vector_count", "uptime"):
        assert key in body, f"missing {key}"
    assert body["llm_backend"] == "mock"
    assert body["db_migrations_current"] is True
    assert body["status"] in {"healthy", "degraded"}


def test_public_config(client):
    r = client.get("/api/config")
    assert r.status_code == 200
    body = r.json()
    assert body["demo_mode"] is False
    assert body["uploads_enabled"] is True
    assert body["banner"] == ""


def test_system_status_requires_auth(client):
    assert client.get("/api/system/status").status_code == 401


def test_system_status(user, client):
    r = client.get("/api/system/status", headers=user["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["llm_ok"] is True
    assert body["embedding_backend"] == "deterministic"
    assert body["migrations_current"] is True
    assert body["demo_mode"] is False
