"""Streaming chat: POST + Server-Sent Events.

- SSE consumed with fetch + ReadableStream on the client (EventSource cannot POST).
- X-Accel-Buffering: no so host proxies do not buffer the stream.
- Heartbeat comment every 15 s keeps connections alive.
- Graceful degradation: backend down -> HTTP 503; no first token within the
  timeout -> SSE error event. Stop button = client abort; partial answer kept.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
from datetime import UTC

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import Conversation, Message, User
from ..schemas import ChatIn
from ..services.rag import (
    GENERAL_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    build_prompt,
    no_context_answer,
    retrieve,
    sources_json,
)
from ..services.runtime import runtime

logger = logging.getLogger("app")
router = APIRouter(prefix="/api/chat", tags=["chat"])

HEARTBEAT_S = 15


def _sse(event: str, data: dict | str) -> str:
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _history_and_summary(db: Session, conversation: Conversation) -> tuple[list[dict], str]:
    rows = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    keep = settings.memory_turns * 2  # a turn is a user+assistant pair
    older = rows[:-keep] if len(rows) > keep else []
    recent = rows[-keep:] if len(rows) > keep else rows
    history = [{"role": m.role, "content": m.content} for m in recent]
    summary = conversation.summary
    if older and not summary:
        texts = [f"{m.role}: {m.content[:500]}" for m in older]
        try:
            summary = runtime.llm.summarize(texts) if runtime.llm else ""
        except Exception as exc:
            logger.warning("summarization failed: %s", exc.__class__.__name__)
    return history, summary


def _persist_assistant_message(
    db: Session, conversation: Conversation, content: str, sources: list[dict], user_message: Message
) -> Message:
    from datetime import datetime

    msg = Message(
        conversation_id=conversation.id,
        user_id=conversation.user_id,
        role="assistant",
        content=content.strip(),
        sources_json=sources_json(sources),
    )
    db.add(msg)
    if conversation.title == "New conversation" and user_message.content:
        conversation.title = user_message.content[:60].strip() or "New conversation"
    conversation.updated_at = datetime.now(UTC)
    db.commit()
    return msg


def _maybe_update_summary(db: Session, conversation: Conversation) -> None:
    rows = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    keep = settings.memory_turns * 2
    if len(rows) <= keep:
        return
    older = rows[:-keep]
    texts = [f"{m.role}: {m.content[:500]}" for m in older]
    try:
        conversation.summary = runtime.llm.summarize(texts[-8:]) if runtime.llm else ""
        db.commit()
    except Exception as exc:
        logger.warning("summary update failed: %s", exc.__class__.__name__)


@router.post("/stream")
def chat_stream(
    payload: ChatIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    llm = runtime.llm
    embedding = runtime.embedding
    store = runtime.vector_store
    if not runtime.ready or llm is None or embedding is None or store is None:
        raise HTTPException(status_code=503, detail="Service is still starting. Please retry.")

    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message must not be empty.")
    if settings.demo_mode and len(message) > settings.demo_max_message_chars:
        raise HTTPException(
            status_code=400,
            detail=f"Demo messages are limited to {settings.demo_max_message_chars} characters.",
        )

    health = llm.health()
    if not health.get("ok"):
        raise HTTPException(
            status_code=503,
            detail=f"LLM backend unavailable: {health.get('detail', 'unknown')}. "
            "Please retry shortly - the model may still be loading.",
        )

    # Resolve or create the conversation (always owned by this user).
    conversation = None
    if payload.conversation_id:
        conversation = db.get(Conversation, payload.conversation_id)
        if not conversation or conversation.user_id != user.id:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    if conversation is None:
        conversation = Conversation(user_id=user.id)
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    user_message = Message(
        conversation_id=conversation.id,
        user_id=user.id,
        role="user",
        content=message,
    )
    db.add(user_message)
    db.commit()

    if payload.document_mode:
        ctx = retrieve(
        query=message,
        user_id=user.id,
        embedding=embedding,
        store=store,
        settings=settings,
        document_ids=payload.document_ids,
    )
    else:
        from ..services.rag import RetrievedContext
        ctx = RetrievedContext()
    history, summary = _history_and_summary(db, conversation)
    prompt = build_prompt(message, ctx, history, summary)
    system_prompt = SYSTEM_PROMPT if payload.document_mode else GENERAL_SYSTEM_PROMPT
    conversation_id = conversation.id

    buffer: list[str] = []

    async def event_stream():
        aq: asyncio.Queue = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def producer() -> None:
            """Worker thread: pushes ('token', str) / ('error', str) / (None, None)."""
            try:
                first = True
                for chunk in llm.generate(prompt, system=system_prompt, stream=True):
                    if first:
                        first = False
                        loop.call_soon_threadsafe(aq.put_nowait, ("first", None))
                    loop.call_soon_threadsafe(aq.put_nowait, ("token", chunk))
            except Exception as exc:
                loop.call_soon_threadsafe(aq.put_nowait, ("error", f"{exc.__class__.__name__}: {exc}"))
            finally:
                loop.call_soon_threadsafe(aq.put_nowait, (None, None))



        yield _sse(
            "meta",
            {
                "conversation_id": conversation_id,
                "sources": ctx.sources,
                "llm_backend": llm.name,
                "model": llm.model,
            },
        )

        if payload.document_mode and not ctx.context_text:
            # Nothing retrieved: answer honestly without calling the model.
            answer = no_context_answer(message)
            buffer.append(answer)
            yield _sse("token", {"t": answer})
            _persist_assistant_message(db, conversation, answer, [], user_message)
            yield _sse("done", {"conversation_id": conversation_id})
            return
        threading.Thread(target=producer, daemon=True).start()

        got_first = False
        try:
            while True:
                try:
                    timeout = settings.llm_first_token_timeout if not got_first else HEARTBEAT_S
                    kind, value = await asyncio.wait_for(aq.get(), timeout=timeout)
                except TimeoutError:
                    if not got_first:
                        yield _sse(
                            "error",
                            {"message": "The model took too long to respond. Please retry."},
                        )
                        yield _sse("done", {"conversation_id": conversation_id})
                        return
                    yield ": ping\n\n"  # heartbeat keeps proxies alive
                    continue
                if kind is None:
                    break
                if kind == "first":
                    got_first = True
                elif kind == "token":
                    buffer.append(value)
                    yield _sse("token", {"t": value})
                elif kind == "error":
                    yield _sse("error", {"message": str(value)})
        finally:
            answer = "".join(buffer)
            if answer.strip():
                try:
                    _persist_assistant_message(db, conversation, answer, ctx.sources, user_message)
                    _maybe_update_summary(db, conversation)
                except Exception:
                    logger.exception("failed to persist assistant message")
        yield _sse("done", {"conversation_id": conversation_id})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
