"""Pydantic request/response schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- auth -------------------------------------------------------------------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: str
    email: str
    display_name: str
    is_demo: bool

    model_config = ConfigDict(from_attributes=True)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


# --- documents ---------------------------------------------------------------
class DocumentOut(BaseModel):
    id: str
    filename: str
    original_name: str
    size_bytes: int
    pages: int
    chunk_count: int
    status: str
    error: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- chat ---------------------------------------------------------------------
class ChatIn(BaseModel):
    document_mode: bool = False
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = None
    document_ids: list[str] | None = None
    


class SourceOut(BaseModel):
    index: int
    document_id: str
    filename: str
    page: int
    chunk_index: int
    snippet: str
    score: float


# --- conversations ------------------------------------------------------------
class ConversationOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    sources: list[SourceOut] = []
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- system -------------------------------------------------------------------
class SystemStatus(BaseModel):
    status: str
    llm_backend: str
    llm_model: str
    llm_ok: bool
    llm_detail: str
    embedding_backend: str
    embedding_model: str
    embedding_dim: int
    db_size_mb: float
    migrations_current: bool
    storage_free_gb: float
    vector_count: int
    uptime_s: int
    demo_mode: bool
    app_version: str
