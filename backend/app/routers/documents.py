"""Document router: upload (validated), list, detail, delete, file download."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import Document, User
from ..services.embeddings import get_embedding_backend
from ..services.ingest import (
    ValidationError,
    ingest_document,
    sanitize_filename,
    validate_upload,
)
from ..services.vector_store import VectorStore

logger = logging.getLogger("app")
router = APIRouter(prefix="/api/documents", tags=["documents"])


def _user_file_path(user_id: str, document_id: str, filename: str) -> Path:
    user_dir = Path(settings.upload_dir) / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    return user_dir / f"{document_id}__{filename}"


def _get_user_document(db: Session, user: User, document_id: str) -> Document:
    doc = db.get(Document, document_id)
    # Per-user isolation: a foreign document id is simply "not found".
    if not doc or doc.user_id != user.id:
        raise HTTPException(status_code=404, detail="Document not found.")
    return doc


@router.post("", response_model=dict)
def upload_document(
    file: UploadFile,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if settings.demo_mode:
        raise HTTPException(
            status_code=403,
            detail="Uploads are disabled in the public demo. The local edition supports pdf, docx and txt.",
        )
    payload = file.file.read()
    try:
        ext = validate_upload(file.filename or "", payload, settings)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    safe_name = sanitize_filename(file.filename or "document")
    doc = Document(
        user_id=user.id,
        filename=safe_name,
        original_name=file.filename or safe_name,
        mime_type=f"application/{ext}",
        size_bytes=len(payload),
        status="processing",
    )
    db.add(doc)
    db.commit()

    path = _user_file_path(user.id, doc.id, safe_name)
    path.write_bytes(payload)

    from ..services.runtime import runtime

    embedding = runtime.embedding or get_embedding_backend(settings)
    store: VectorStore = runtime.vector_store or VectorStore(settings.chroma_dir)

    try:
        pages, chunk_count = ingest_document(
            path=path,
            document_id=doc.id,
            user_id=user.id,
            filename=safe_name,
            ext=ext,
            settings=settings,
            embedding=embedding,
            store=store,
        )
        doc.pages = pages
        doc.chunk_count = chunk_count
        doc.status = "ready"
    except Exception as exc:
        doc.status = "failed"
        doc.error = f"{exc.__class__.__name__}: {exc}"
        logger.exception("ingestion failed for %s", safe_name)
    db.commit()
    return {"id": doc.id, "status": doc.status, "chunks": doc.chunk_count, "error": doc.error}


@router.get("")
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    docs = (
        db.query(Document)
        .filter(Document.user_id == user.id)
        .order_by(Document.created_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "original_name": d.original_name,
            "size_bytes": d.size_bytes,
            "pages": d.pages,
            "chunk_count": d.chunk_count,
            "status": d.status,
            "error": d.error,
            "created_at": d.created_at.isoformat(),
        }
        for d in docs
    ]


@router.get("/{document_id}")
def get_document(document_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    d = _get_user_document(db, user, document_id)
    return {
        "id": d.id,
        "filename": d.filename,
        "original_name": d.original_name,
        "size_bytes": d.size_bytes,
        "pages": d.pages,
        "chunk_count": d.chunk_count,
        "status": d.status,
        "error": d.error,
        "created_at": d.created_at.isoformat(),
    }


@router.get("/{document_id}/file")
def download_document(
    document_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    d = _get_user_document(db, user, document_id)
    path = _user_file_path(user.id, d.id, d.filename)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing from storage.")
    from fastapi.responses import FileResponse

    return FileResponse(path, filename=d.original_name)


@router.delete("/{document_id}")
def delete_document(
    document_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    """Delete vectors, file and DB rows; verify cleanup (spec requirement)."""
    d = _get_user_document(db, user, document_id)

    store = VectorStore(settings.chroma_dir)
    remaining = store.delete_document(document_id=d.id, user_id=user.id)
    if remaining:
        raise HTTPException(
            status_code=500,
            detail=f"Vector cleanup verification failed ({remaining} chunks remain). Nothing deleted.",
        )

    path = _user_file_path(user.id, d.id, d.filename)
    if path.exists():
        path.unlink()
    db.delete(d)
    db.commit()
    logger.info("deleted document %s (user %s)", document_id, user.id)
    return {"detail": "Deleted", "id": document_id}
