"""Documents: upload validation, magic bytes, size cap, deletion with cleanup."""
import os

from conftest import SAMPLE_DOCS, upload_file


def _txt_payload(tmp_path, content: str) -> str:
    p = tmp_path / "notes.txt"
    p.write_text(content, encoding="utf-8")
    return str(p)


def test_upload_txt_and_list(user, client, tmp_path):
    path = _txt_payload(tmp_path, "Aurora Systems refunds late deliveries within 14 business days. " * 30)
    r = upload_file(client, user["headers"], path, "notes.txt")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ready"
    assert body["chunks"] > 0

    listed = client.get("/api/documents", headers=user["headers"]).json()
    assert len(listed) == 1
    assert listed[0]["status"] == "ready"


def test_upload_sample_pdf_with_pages(user, client):
    path = os.path.join(SAMPLE_DOCS, "aurora_employee_handbook.pdf")
    r = upload_file(client, user["headers"], path)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"

    detail = client.get(f"/api/documents/{body['id']}", headers=user["headers"]).json()
    assert detail["pages"] == 6  # one section per page
    assert detail["chunk_count"] > 0


def test_reject_bad_extension(user, client, tmp_path):
    p = tmp_path / "evil.exe"
    p.write_bytes(b"MZ\x90\x00\x03\x00\x00\x00\x04")
    r = upload_file(client, user["headers"], str(p))
    assert r.status_code == 400
    assert "Unsupported file type" in r.json()["detail"]


def test_reject_magic_byte_mismatch(user, client, tmp_path):
    """A text file renamed to .pdf must fail the magic-byte check."""
    p = tmp_path / "fake.pdf"
    p.write_text("this is not a real pdf", encoding="utf-8")
    r = upload_file(client, user["headers"], str(p))
    assert r.status_code == 400
    assert "magic-byte" in r.json()["detail"]


def test_reject_oversize(user, client, tmp_path):
    from app.config import settings

    old = settings.max_upload_mb
    settings.max_upload_mb = 1
    try:
        p = tmp_path / "big.txt"
        p.write_text("x" * (1 * 1024 * 1024 + 10), encoding="utf-8")
        r = upload_file(client, user["headers"], str(p))
        assert r.status_code == 400
        assert "1 MB limit" in r.json()["detail"]
    finally:
        settings.max_upload_mb = old


def test_upload_disabled_in_demo(user, client, tmp_path):
    from app.config import settings

    path = _txt_payload(tmp_path, "demo upload attempt")
    settings.demo_mode = True
    try:
        r = upload_file(client, user["headers"], path)
        assert r.status_code == 403
    finally:
        settings.demo_mode = False


def test_delete_document_removes_vectors(user, client, tmp_path):
    from app.services.runtime import runtime

    path = _txt_payload(tmp_path, "Unique zebra quarantine protocol details for cleanup test. " * 40)
    doc = upload_file(client, user["headers"], path).json()
    assert doc["status"] == "ready"

    # vectors exist for this user before deletion
    assert runtime.vector_store.count(user_id=None) > 0
    r = client.delete(f"/api/documents/{doc['id']}", headers=user["headers"])
    assert r.status_code == 200

    listed = client.get("/api/documents", headers=user["headers"]).json()
    assert listed == []
    # cleanup verification: no chunks left for that document
    remaining = runtime.vector_store.collection.get(where={"document_id": doc["id"]})
    assert len(remaining.get("ids") or []) == 0
