"""RAG pipeline: retrieval, grounded prompting, citations, conversation memory.

Contract (spec):
- Answer only from provided context; if not found, say so.
- Context budget ~3000 tokens; memory = last 6 turns + rolling summary.
- Every answer returns filename, page, snippet and chunk score per source.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from ..config import Settings
from .embeddings import EmbeddingBackend
from .vector_store import VectorStore

GENERAL_SYSTEM_PROMPT = (
    "You are a helpful, conversational AI assistant. "
    "Answer the user's question clearly and naturally. "
    "Use the conversation history when it is relevant. "
    "Do not claim to have searched or read documents unless document mode is enabled."
)

SYSTEM_PROMPT = (
    "You are a precise enterprise knowledge assistant. "
    "Answer ONLY from the numbered CONTEXT blocks provided. "
    "Cite sources inline using their block number, e.g. [2]. "
    "If the context does not contain the answer, reply exactly: "
    "'I could not find this in your documents.' Never invent facts."
)


@dataclass
class RetrievedContext:
    hits: list[dict] = field(default_factory=list)
    context_text: str = ""
    sources: list[dict] = field(default_factory=list)


def retrieve(
    query: str,
    user_id: str,
    embedding: EmbeddingBackend,
    store: VectorStore,
    settings: Settings,
    document_ids: list[str] | None = None,
) -> RetrievedContext:
    vector = embedding.encode([query])[0]
    # The 0.3 cosine floor is calibrated for real semantic embeddings; the
    # deterministic CI fallback uses bag-of-words cosine, which needs a lower
    # floor to stay meaningful (documented behavior difference).
    effective_min_score = settings.min_score
    if embedding.backend != "sentence_transformers":
        effective_min_score = min(settings.min_score, 0.05)
    raw_hits = store.query(
        embedding=vector,
        user_id=user_id,
        k=settings.top_k,
        document_ids=document_ids,
        min_score=effective_min_score,
    )
    if not raw_hits:
        return RetrievedContext()

    # Build context blocks within the token budget.
    blocks: list[str] = []
    sources: list[dict] = []
    budget_chars = settings.context_budget_tokens * 4
    used = 0
    for i, hit in enumerate(raw_hits, start=1):
        snippet = hit["text"].replace("\n", " ").strip()
        label = f"p.{hit['page']}" if hit["page"] > 0 else "document"
        block = f"[{i}] ({hit['filename']}, {label}):\n{snippet}"
        if used + len(block) > budget_chars and blocks:
            break
        blocks.append(block)
        used += len(block)
        sources.append(
            {
                "index": i,
                "document_id": hit["document_id"],
                "filename": hit["filename"],
                "page": hit["page"],
                "chunk_index": hit["chunk_index"],
                "snippet": snippet[:600],
                "score": hit["score"],
            }
        )
    context_text = "\n\n".join(blocks)
    return RetrievedContext(hits=raw_hits, context_text=context_text, sources=sources)


def build_prompt(
    question: str,
    ctx: RetrievedContext,
    history: list[dict] | None = None,
    summary: str = "",
) -> str:
    parts = []
    if summary:
        parts.append(f"Conversation summary so far:\n{summary}\n")
    if history:
        lines = [f"{m['role'].title()}: {m['content']}" for m in history]
        parts.append("Recent conversation:\n" + "\n".join(lines) + "\n")
    if ctx.context_text:
        parts.append("CONTEXT:\n" + ctx.context_text + "\n")
    parts.append(f"QUESTION: {question}")
    return "\n".join(parts)


def sources_json(sources: list[dict]) -> str:
    return json.dumps(sources, ensure_ascii=False)


def no_context_answer(question: str) -> str:
    return (
        "I could not find this in your documents. Try rephrasing the question or "
        "uploading a document that covers it."
    )
