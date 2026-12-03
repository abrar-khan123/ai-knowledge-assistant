"""Process-wide service singletons (LLM provider, embeddings, vector store).

Initialized once in the app lifespan; routers read from here so they never
construct heavy resources per request and never import app.main (circular).
"""
from __future__ import annotations

import time

from ..config import Settings, settings
from .embeddings import EmbeddingBackend, get_embedding_backend
from .llm import get_llm_provider
from .llm.base import LLMProvider
from .vector_store import VectorStore


class Runtime:
    def __init__(self) -> None:
        self.llm: LLMProvider | None = None
        self.embedding: EmbeddingBackend | None = None
        self.vector_store: VectorStore | None = None
        self.started_at: float = time.time()
        self.ready: bool = False

    def init(self, s: Settings = settings) -> None:
        self.llm = get_llm_provider(s)
        self.embedding = get_embedding_backend(s)
        self.vector_store = VectorStore(s.chroma_dir)
        self.started_at = time.time()
        self.ready = True

    @property
    def uptime_s(self) -> int:
        return int(time.time() - self.started_at)


runtime = Runtime()
