"""Shared pytest fixtures.

Environment is pinned BEFORE the app imports so Settings picks up the temp
data dir. starlette's TestClient runs the app lifespan (migrations + runtime).
"""
from __future__ import annotations

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="rag_tests_")
os.environ.setdefault("DATA_DIR", _TMP)
os.environ.setdefault("LLM_BACKEND", "mock")
os.environ.setdefault("EMBEDDING_BACKEND", "deterministic")
os.environ.setdefault("MOCK_LLM_DELAY", "0")
os.environ.setdefault("SERVE_FRONTEND", "false")
os.environ.setdefault("JWT_SECRET", "test-secret-0123456789abcdef0123456789abcdef")

import uuid

import pytest
from app.middleware import rate_limiter
from fastapi.testclient import TestClient

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SAMPLE_DOCS = os.environ.get("RAG_SAMPLE_DOCS_DIR", os.path.join(REPO, "sample_docs"))


@pytest.fixture()
def client():
    from app.main import app

    rate_limiter.clear()
    with TestClient(app) as c:
        yield c
    rate_limiter.clear()


@pytest.fixture()
def user(client):
    """A registered, logged-in user: returns (headers, tokens)."""
    creds = {
        "email": f"alice-{uuid.uuid4().hex[:8]}@example.com",
        "password": "correct-horse-1",
        "display_name": "Alice",
    }
    r = client.post("/api/auth/register", json=creds)
    assert r.status_code == 200, r.text
    tokens = r.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    return {"headers": headers, "tokens": tokens, "creds": creds}


@pytest.fixture()
def user_b(client):
    creds = {
        "email": f"bob-{uuid.uuid4().hex[:8]}@example.com",
        "password": "battery-staple-2",
        "display_name": "Bob",
    }
    r = client.post("/api/auth/register", json=creds)
    assert r.status_code == 200, r.text
    tokens = r.json()
    return {"headers": {"Authorization": f"Bearer {tokens['access_token']}"}, "tokens": tokens, "creds": creds}


def upload_file(client, headers, path: str, name: str | None = None):
    with open(path, "rb") as fh:
        return client.post(
            "/api/documents",
            files={"file": (name or os.path.basename(path), fh.read())},
            headers=headers,
        )
