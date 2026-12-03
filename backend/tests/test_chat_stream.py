"""Streaming chat: SSE event shape, citations, memory, persistence."""
import json
import os
import re

from conftest import SAMPLE_DOCS, upload_file


def sse_events(text: str) -> list[tuple[str, object]]:
    """Parse an SSE body into (event, data) tuples."""
    events = []
    for block in re.split(r"\n\n+", text):
        block = block.strip()
        if not block or block.startswith(":"):
            continue
        event, data = "", ""
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[7:].strip()
            elif line.startswith("data: "):
                data += line[6:]
        if event:
            try:
                events.append((event, json.loads(data)))
            except json.JSONDecodeError:
                events.append((event, data))
    return events


def test_chat_stream_full_flow(user, client):
    path = os.path.join(SAMPLE_DOCS, "aurora_travel_expense_policy.pdf")
    up = upload_file(client, user["headers"], path)
    assert up.json()["status"] == "ready"

    r = client.post(
        "/api/chat/stream",
        json={"message": "What is the nightly hotel limit in Europe?"},
        headers=user["headers"],
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers.get("x-accel-buffering") == "no"

    events = sse_events(r.text)
    kinds = [e[0] for e in events]
    assert "meta" in kinds and "token" in kinds and "done" in kinds

    meta = dict(events)["meta"]
    assert meta["conversation_id"]
    assert meta["sources"], "citations must be returned"
    src = meta["sources"][0]
    for key in ("index", "document_id", "filename", "page", "snippet", "score"):
        assert key in src
    assert src["filename"] == "aurora_travel_expense_policy.pdf"

    answer = "".join(d["t"] for e, d in events if e == "token")
    assert len(answer.strip()) > 10

    # Conversation persisted with title from the first question.
    convos = client.get("/api/conversations", headers=user["headers"]).json()
    assert len(convos) == 1
    assert "hotel limit" in convos[0]["title"].lower()

    messages = client.get(f"/api/conversations/{meta['conversation_id']}/messages", headers=user["headers"]).json()
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[1]["sources"], "assistant message stores sources JSON"


def test_second_message_reuses_conversation(user, client):
    path = os.path.join(SAMPLE_DOCS, "aurora_travel_expense_policy.pdf")
    upload_file(client, user["headers"], path)

    r1 = client.post("/api/chat/stream", json={"message": "hotel limit in Europe"}, headers=user["headers"])
    convo = json.loads(re.search(r"event: meta\ndata: ({.*?})\n\n", r1.text, re.DOTALL).group(1))["conversation_id"]
    r2 = client.post(
        "/api/chat/stream",
        json={"message": "and in the United States?", "conversation_id": convo},
        headers=user["headers"],
    )
    assert r2.status_code == 200
    messages = client.get(f"/api/conversations/{convo}/messages", headers=user["headers"]).json()
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]


def test_no_context_question_is_honest(user, client):
    r = client.post(
        "/api/chat/stream",
        json={"message": "zzzqqq unrelated gibberish query about nothing"},
        headers=user["headers"],
    )
    assert r.status_code == 200
    events = sse_events(r.text)
    meta = dict(events)["meta"]
    assert meta["sources"] == []
    answer = "".join(d["t"] for e, d in events if e == "token")
    assert "could not find" in answer


def test_empty_message_rejected(user, client):
    assert client.post("/api/chat/stream", json={"message": ""}, headers=user["headers"]).status_code in (400, 422)


def test_unauthenticated_chat_rejected(client):
    assert client.post("/api/chat/stream", json={"message": "hi"}).status_code == 401
