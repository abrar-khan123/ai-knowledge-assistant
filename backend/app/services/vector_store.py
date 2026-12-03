"""ChromaDB vector store with mandatory per-user isolation.

Every query and every delete includes user_id in the where filter - enforced
server-side, never trusted from the client (spec requirement).
"""
from __future__ import annotations

import logging
from pathlib import Path

from ..config import settings

logger = logging.getLogger("app")

COLLECTION = "chunks"


class VectorStore:
    def __init__(self, chroma_dir: str | Path) -> None:
        import chromadb  # imported at startup only

        self.client = chromadb.PersistentClient(path=str(chroma_dir))
        self._collection = None

    @property
    def collection(self):
        if self._collection is None:
            self._collection = self.client.get_or_create_collection(
                name=COLLECTION,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    # --- write ------------------------------------------------------------------
    def add_chunks(
        self,
        document_id: str,
        user_id: str,
        filename: str,
        chunks: list[str],
        pages: list[int],
        embeddings: list[list[float]],
    ) -> int:
        if not chunks:
            return 0
        ids = [f"{document_id}:{i}" for i in range(len(chunks))]
        metadatas = [
            {
                "user_id": user_id,
                "document_id": document_id,
                "filename": filename,
                "page": int(page),
                "chunk_index": i,
            }
            for i, page in enumerate(pages)
        ]
        self.collection.add(ids=ids, documents=chunks, metadatas=metadatas, embeddings=embeddings)
        return len(chunks)

    # --- read ---------------------------------------------------------------------
    def query(
        self,
        embedding: list[float],
        user_id: str,
        k: int = 5,
        document_ids: list[str] | None = None,
        min_score: float = 0.3,
    ) -> list[dict]:
        where: dict = {"user_id": user_id}
        if document_ids:
            where = {
                "$and": [
                    {"user_id": user_id},
                    {"document_id": {"$in": list(document_ids)}},
                ]
            }
        result = self.collection.query(
            query_embeddings=[embedding],
            n_results=k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        hits: list[dict] = []
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]
        for text, meta, dist in zip(docs, metas, dists, strict=False):
            score = 1.0 - float(dist)  # cosine distance -> similarity
            if score < min_score:
                continue
            hits.append(
                {
                    "document_id": meta.get("document_id", ""),
                    "filename": meta.get("filename", ""),
                    "page": int(meta.get("page", 0)),
                    "chunk_index": int(meta.get("chunk_index", 0)),
                    "text": text,
                    "score": round(score, 4),
                }
            )
        hits.sort(key=lambda h: h["score"], reverse=True)
        return hits

    # --- delete ---------------------------------------------------------------------
    def delete_document(self, document_id: str, user_id: str) -> int:
        """Delete one document's vectors; returns remaining count (verify=0)."""
        where = {"$and": [{"user_id": user_id}, {"document_id": document_id}]}
        self.collection.delete(where=where)
        remaining = self.collection.get(where=where)
        return len(remaining.get("ids") or [])

    # --- stats / maintenance --------------------------------------------------------
    def count(self, user_id: str | None = None) -> int:
        if user_id is None:
            return self.collection.count()
        got = self.collection.get(where={"user_id": user_id})
        return len(got.get("ids") or [])

    def reset(self) -> None:
        """Drop and recreate the collection (embedding-model re-index rule)."""
        try:
            self.client.delete_collection(COLLECTION)
        except Exception:
            pass
        self._collection = None
        self.collection  # noqa: B018 - recreate on next access


def get_vector_store() -> VectorStore:
    return VectorStore(settings.chroma_dir)
