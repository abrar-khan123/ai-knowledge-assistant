"""Public health + config endpoints and the authenticated system status."""
from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, Depends

from ..config import settings
from ..database import engine
from ..deps import get_current_user
from ..models import User
from ..schemas import SystemStatus
from ..services.runtime import runtime
from ..version import ALEMBIC_HEAD

router = APIRouter(tags=["system"])


def _migrations_current() -> bool:
    from sqlalchemy import text

    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT version_num FROM alembic_version")).fetchone()
            return bool(row) and row[0] == ALEMBIC_HEAD
    except Exception:
        return False


@router.get("/health")
def health() -> dict:
    """Public health probe (UptimeRobot pings this every 10 minutes)."""
    llm_health = runtime.llm.health() if runtime.llm else {"ok": False, "detail": "not initialized"}
    db_ok = _migrations_current()
    status = "healthy" if (runtime.ready and db_ok) else "degraded"
    return {
        "status": status,
        "llm_backend": runtime.llm.name if runtime.llm else "none",
        "model": runtime.llm.model if runtime.llm else "none",
        "llm_ok": bool(llm_health.get("ok")),
        "db_migrations_current": db_ok,
        "storage_free_gb": round(shutil.disk_usage(settings.data_dir).free / 1e9, 2),
        "vector_count": runtime.vector_store.count() if runtime.vector_store else 0,
        "uptime": runtime.uptime_s,
        "demo_mode": settings.demo_mode,
    }


@router.get("/api/config")
def public_config() -> dict:
    """Non-sensitive config for the UI (banner, demo limits, waking-up hints)."""
    return {
        "app_name": settings.app_name,
        "app_version": settings.app_version,
        "demo_mode": settings.demo_mode,
        "banner": (
            "Public demo. Local edition runs fully offline."
            if settings.demo_mode
            else ""
        ),
        "uploads_enabled": not settings.demo_mode,
        "max_message_chars": settings.demo_max_message_chars if settings.demo_mode else 8000,
        "demo_credentials": (
            {"email": settings.demo_user_email, "password": settings.demo_user_password}
            if settings.demo_mode
            else None
        ),
    }


@router.get("/api/system/status", response_model=SystemStatus)
def system_status(user: User = Depends(get_current_user)) -> SystemStatus:
    llm_health = runtime.llm.health() if runtime.llm else {"ok": False, "detail": "not initialized"}
    db_size = (
        Path(settings.db_path).stat().st_size / 1e6 if Path(settings.db_path).exists() else 0.0
    )
    return SystemStatus(
        status="healthy" if runtime.ready else "starting",
        llm_backend=runtime.llm.name if runtime.llm else "none",
        llm_model=runtime.llm.model if runtime.llm else "none",
        llm_ok=bool(llm_health.get("ok")),
        llm_detail=str(llm_health.get("detail", "")),
        embedding_backend=runtime.embedding.backend if runtime.embedding else "none",
        embedding_model=runtime.embedding.name if runtime.embedding else "none",
        embedding_dim=runtime.embedding.dim if runtime.embedding else 0,
        db_size_mb=round(db_size, 2),
        migrations_current=_migrations_current(),
        storage_free_gb=round(shutil.disk_usage(settings.data_dir).free / 1e9, 2),
        vector_count=runtime.vector_store.count() if runtime.vector_store else 0,
        uptime_s=runtime.uptime_s,
        demo_mode=settings.demo_mode,
        app_version=settings.app_version,
    )


@router.post("/api/system/reindex")
def reindex_user_documents(user: User = Depends(get_current_user)) -> dict:
    """Re-embed all of the current user's documents (embedding-model rule)."""
    from sqlalchemy import select

    from ..database import SessionLocal
    from ..models import Document
    from ..services.ingest import ingest_document

    db = SessionLocal()
    reindexed, failed = 0, 0
    try:
        docs = db.scalars(select(Document).where(Document.user_id == user.id)).all()
        store = runtime.vector_store
        embedding = runtime.embedding
        if store is None or embedding is None:
            return {"detail": "Service not ready", "reindexed": 0, "failed": 0}
        for doc in docs:
            if doc.status != "ready":
                continue
            user_dir = Path(settings.upload_dir) / user.id
            path = user_dir / f"{doc.id}__{doc.filename}"
            if not path.exists():
                failed += 1
                continue
            ext = path.suffix.lower().lstrip(".")
            store.delete_document(document_id=doc.id, user_id=user.id)
            try:
                pages, chunk_count = ingest_document(
                    path=path,
                    document_id=doc.id,
                    user_id=user.id,
                    filename=doc.filename,
                    ext=ext,
                    settings=settings,
                    embedding=embedding,
                    store=store,
                )
                doc.pages = pages
                doc.chunk_count = chunk_count
                reindexed += 1
            except Exception:
                failed += 1
        db.commit()
    finally:
        db.close()
    return {"detail": "Reindex complete", "reindexed": reindexed, "failed": failed}
