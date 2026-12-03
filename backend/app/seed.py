"""Demo seed job (idempotent) and daily reset job.

Seeding runs before the first request is served: it creates the demo account
and ingests 3-5 polished sample documents into SQLite + ChromaDB. If seeding
fails the Space turns unhealthy immediately instead of serving an empty demo.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from .config import settings
from .database import SessionLocal
from .middleware import rate_limiter
from .models import AppSetting, Conversation, Document, User
from .security import hash_password
from .services.ingest import ingest_document
from .services.runtime import runtime

logger = logging.getLogger("app")

SEED_FLAG = "demo_seeded"


def _ensure_demo_user(db) -> User:
    user = db.scalar(select(User).where(User.email == settings.demo_user_email))
    if user is None:
        user = User(
            email=settings.demo_user_email,
            display_name="Demo Recruiter",
            password_hash=hash_password(settings.demo_user_password),
            is_demo=True,
        )
        db.add(user)
        db.commit()
        logger.info("created demo account %s", settings.demo_user_email)
    return user


def seed_demo_data() -> list[str]:
    """Idempotent: ingest any sample document the demo user does not have yet."""
    if not settings.demo_mode or not settings.seed_on_boot:
        return []
    sample_dir = Path(settings.sample_docs_dir)
    if not sample_dir.exists():
        logger.warning("sample docs dir missing: %s", sample_dir)
        return []
    db = SessionLocal()
    ingested: list[str] = []
    try:
        user = _ensure_demo_user(db)
        embedding = runtime.embedding
        store = runtime.vector_store
        if embedding is None or store is None:
            raise RuntimeError("runtime services not initialized")
        existing = {
            d.filename
            for d in db.scalars(select(Document).where(Document.user_id == user.id)).all()
        }
        for path in sorted(sample_dir.iterdir()):
            ext = path.suffix.lower().lstrip(".")
            if ext not in {"pdf", "docx", "txt"}:
                continue
            if path.name in existing:
                continue
            size = path.stat().st_size
            doc = Document(
                user_id=user.id,
                filename=path.name,
                original_name=path.name,
                mime_type=f"application/{ext}",
                size_bytes=size,
                status="processing",
            )
            db.add(doc)
            db.commit()
            pages, chunks = ingest_document(
                path=path,
                document_id=doc.id,
                user_id=user.id,
                filename=path.name,
                ext=ext,
                settings=settings,
                embedding=embedding,
                store=store,
            )
            doc.pages = pages
            doc.chunk_count = chunks
            doc.status = "ready"
            db.commit()
            ingested.append(path.name)
            logger.info("seeded %s (%s chunks)", path.name, chunks)
        db.merge(AppSetting(key=SEED_FLAG, value=datetime.now(UTC).isoformat()))
        db.commit()
    finally:
        db.close()
    return ingested


def reset_demo_data() -> dict:
    """Delete demo conversations/messages (uploads are impossible in demo)."""
    if not settings.demo_mode:
        return {"deleted_conversations": 0}
    db = SessionLocal()
    deleted = 0
    try:
        user = db.scalar(select(User).where(User.email == settings.demo_user_email))
        if user:
            convos = db.scalars(
                select(Conversation).where(Conversation.user_id == user.id)
            ).all()
            deleted = len(convos)
            for convo in convos:
                db.delete(convo)
            db.commit()
    finally:
        db.close()
    rate_limiter.clear()
    logger.info("demo reset: removed %s conversations", deleted)
    return {"deleted_conversations": deleted}


async def daily_reset_loop() -> None:
    """Sleep until the next RESET_HOUR_UTC, then reset once per day."""
    while True:
        now = datetime.now(UTC)
        target = now.replace(hour=settings.reset_hour_utc, minute=0, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        await asyncio.sleep((target - now).total_seconds())
        try:
            reset_demo_data()
        except Exception:
            logger.exception("daily reset failed")
