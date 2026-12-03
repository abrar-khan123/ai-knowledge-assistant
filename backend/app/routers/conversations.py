"""Conversation history router."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Conversation, Message, User

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    counts = dict(
        db.query(Message.conversation_id, func.count(Message.id))
        .filter(Message.user_id == user.id)
        .group_by(Message.conversation_id)
        .all()
    )
    convos = (
        db.query(Conversation)
        .filter(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "title": c.title,
            "message_count": counts.get(c.id, 0),
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in convos
    ]


@router.get("/{conversation_id}/messages")
def get_messages(
    conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    convo = db.get(Conversation, conversation_id)
    if not convo or convo.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    rows = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id, Message.user_id == user.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "sources": json.loads(m.sources_json or "[]"),
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]


@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    convo = db.get(Conversation, conversation_id)
    if not convo or convo.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(convo)  # messages cascade
    db.commit()
    return {"detail": "Deleted", "id": conversation_id}
