"""Two-account isolation: documents, conversations and vector retrieval."""
import json
import os
import re
import tempfile
from pathlib import Path

from conftest import SAMPLE_DOCS, upload_file

HOTEL_QUESTION = "what is the nightly hotel limit in Europe?"
WALLET_TEXT = "The walnut project codename is BRONZE-OTTER for internal reference only. " * 25


def extract_meta_conversation(text: str) -> str:
    m = re.search(r"event: meta\ndata: ({.*?})\n\n", text, re.DOTALL)
    assert m, "meta event missing"
    return json.loads(m.group(1))["conversation_id"]


def test_documents_are_isolated(user, user_b, client):
    """User A cannot see User B's documents or chats."""
    path = os.path.join(SAMPLE_DOCS, "aurora_travel_expense_policy.pdf")
    r = upload_file(client, user["headers"], path)
    assert r.status_code == 200
    doc_id = r.json()["id"]

    docs_a = client.get("/api/documents", headers=user["headers"]).json()
    docs_b = client.get("/api/documents", headers=user_b["headers"]).json()
    assert len(docs_a) == 1
    assert docs_b == []

    # Direct access to A's document from B: 404 (never leaks existence).
    assert client.get(f"/api/documents/{doc_id}", headers=user_b["headers"]).status_code == 404
    assert client.get(f"/api/documents/{doc_id}/file", headers=user_b["headers"]).status_code == 404

    # B deletes A's document: 404.
    assert client.delete(f"/api/documents/{doc_id}", headers=user_b["headers"]).status_code == 404

    # Conversations: A chats, B cannot read the conversation.
    chat = client.post("/api/chat/stream", json={"message": HOTEL_QUESTION}, headers=user["headers"])
    assert chat.status_code == 200
    convo_id = extract_meta_conversation(chat.text)

    hist_a = client.get(f"/api/conversations/{convo_id}/messages", headers=user["headers"])
    assert hist_a.status_code == 200
    hist_b = client.get(f"/api/conversations/{convo_id}/messages", headers=user_b["headers"])
    assert hist_b.status_code == 404


def test_vector_retrieval_is_filtered_by_user(user, user_b, client):
    """B's question must not retrieve A's indexed chunks."""
    path = Path(tempfile.mkdtemp()) / "secret.txt"
    path.write_text(WALLET_TEXT, encoding="utf-8")
    r = upload_file(client, user["headers"], str(path))
    assert r.status_code == 200 and r.json()["status"] == "ready"

    # A retrieves it.
    chat_a = client.post(
        "/api/chat/stream",
        json={"message": "what is the walnut project codename?"},
        headers=user["headers"],
    )
    assert "BRONZE-OTTER" in chat_a.text

    # B asks the same question: no context, honest refusal, no leak.
    chat_b = client.post(
        "/api/chat/stream",
        json={"message": "what is the walnut project codename?"},
        headers=user_b["headers"],
    )
    assert chat_b.status_code == 200
    assert "could not find" in chat_b.text
    assert "BRONZE-OTTER" not in chat_b.text
