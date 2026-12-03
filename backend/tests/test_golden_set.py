"""Golden-set retrieval eval (spec change #12).

20 stored questions with known answer (document, page). The test ingests the
committed sample documents into a fresh user's index and asserts that the
expected page is cited. Target: >= 90% correct within top-k.

This is the automated measure that converts "correct page citations" from a
manual check into a repeatable CI number.
"""
import json
import os
import re

import pytest
from conftest import SAMPLE_DOCS

MIN_REQUIRED_CORRECT = 18  # 90% of 20


@pytest.fixture(scope="module")
def indexed_user():
    """Register a user and ingest all sample documents once for the module.

    Uses its own module-scoped TestClient (the function-scoped `client`
    fixture cannot be shared into module scope).
    """
    import uuid

    from app.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        creds = {"email": f"golden-{uuid.uuid4().hex[:8]}@example.com", "password": "golden-set-123"}
        tokens = client.post("/api/auth/register", json=creds).json()
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        uploaded = []
        for name in sorted(os.listdir(SAMPLE_DOCS)):
            path = os.path.join(SAMPLE_DOCS, name)
            with open(path, "rb") as fh:
                r = client.post(
                    "/api/documents",
                    files={"file": (name, fh.read())},
                    headers=headers,
                )
            assert r.json().get("status") == "ready", f"{name}: {r.text}"
            uploaded.append(name)
        assert len(uploaded) == 5
        yield {"headers": headers, "client": client}


def test_golden_set_retrieval(indexed_user):
    client = indexed_user["client"]
    headers = indexed_user["headers"]

    with open(os.path.join(os.path.dirname(__file__), "golden_set.json"), encoding="utf-8") as fh:
        golden = json.load(fh)["questions"]
    assert len(golden) == 20

    top1_correct = 0
    topk_correct = 0
    misses = []
    for item in golden:
        r = client.post(
            "/api/chat/stream",
            json={"message": item["q"]},
            headers=headers,
        )
        assert r.status_code == 200
        meta = json.loads(re.search(r"event: meta\ndata: ({.*?})\n\n", r.text, re.DOTALL).group(1))
        sources = meta["sources"]
        expected = (item["doc"], item["page"])

        got_top1 = None
        if sources:
            top = sources[0]
            got_top1 = (top["filename"], top["page"])
        pages_hit = [(s["filename"], s["page"]) for s in sources]

        if got_top1 == expected:
            top1_correct += 1
        if expected in pages_hit:
            topk_correct += 1
        else:
            misses.append({"q": item["q"], "expected": expected, "got": pages_hit})

    pct = topk_correct / len(golden) * 100
    print(f"\nGolden-set results: top-k {topk_correct}/20 ({pct:.0f}%), top-1 {top1_correct}/20")
    for m in misses:
        print(" MISS:", m)

    assert topk_correct >= MIN_REQUIRED_CORRECT, (
        f"Golden-set citation accuracy too low: {topk_correct}/20 (misses: {misses})"
    )
