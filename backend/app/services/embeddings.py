"""Embedding backends.

Primary: sentence-transformers with BAAI/bge-small-en-v1.5 (384-dim), cached
in ./data/models so the local edition never needs the internet after setup.
Fallback (CI/tests): a deterministic hashing embedder with the same 384-dim
contract so the whole pipeline - chunking, indexing, retrieval, golden-set
eval - runs with zero downloads.
"""
from __future__ import annotations

import hashlib
import logging
import math
import re
from collections.abc import Callable

from ..config import Settings

logger = logging.getLogger("app")

TOKEN_RE = re.compile(r"[a-z0-9]+")


class EmbeddingBackend:
    name: str = "base"
    backend: str = "base"
    dim: int = 0
    tokenizer_fn: Callable[[str], list[str]] | None = None

    def encode(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def count_tokens(self, text: str) -> int:
        if self.tokenizer_fn is not None:
            return len(self.tokenizer_fn(text))
        # ~4 chars per token approximation (documented fallback)
        return max(1, round(len(text) / 4))


class SentenceTransformerEmbedding(EmbeddingBackend):
    backend = "sentence_transformers"

    def __init__(self, model_name: str, models_dir: str) -> None:
        from sentence_transformers import SentenceTransformer  # lazy heavy import

        self.name = model_name
        self._model = SentenceTransformer(model_name, cache_folder=models_dir)
        self.dim = self._model.get_sentence_embedding_dimension()
        try:
            self.tokenizer_fn = lambda t: self._model.tokenizer.tokenize(t)
        except Exception:
            self.tokenizer_fn = None
        logger.info("Embeddings: sentence-transformers %s (dim=%s)", model_name, self.dim)

    def encode(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return [v.tolist() for v in vectors]


class DeterministicEmbedding(EmbeddingBackend):
    """Hashed bag-of-words with light stemming, L2-normalized.

    Count-based (positive) hashing approximates bag-of-words cosine similarity,
    which is stable and monotonic in lexical overlap - unlike random-sign
    hashing, which adds sign noise to the inner product. Stable across runs,
    no downloads. Intended for CI/tests, not production RAG quality.
    """

    backend = "deterministic"

    def __init__(self, dim: int = 384) -> None:
        self.name = "deterministic-hash-384"
        self.dim = dim

    @staticmethod
    def _stem(token: str) -> str:
        # Conservative Porter-ish suffix stripping (helps plural/verb forms).
        if len(token) > 4 and token.endswith("ies"):
            return token[:-3] + "y"
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        if len(token) > 4 and token.endswith("ed"):
            token = token[:-2]
        if len(token) > 5 and token.endswith("ing"):
            token = token[:-3]
        return token

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        counts: dict[int, float] = {}
        for tok in TOKEN_RE.findall(text.lower()):
            tok = self._stem(tok)
            if len(tok) < 2:
                continue
            # blake2b is used purely as a stable bucketing hash (non-cryptographic).
            digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest, "big") % self.dim
            counts[idx] = counts.get(idx, 0.0) + 1.0
        for idx, c in counts.items():
            vec[idx] = 1.0 + math.log(c)  # sublinear TF
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def encode(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]


def get_embedding_backend(s: Settings) -> EmbeddingBackend:
    chosen = s.embedding_backend.lower().strip()
    if chosen in {"auto", "sentence_transformers"}:
        try:
            return SentenceTransformerEmbedding(s.embedding_model, s.models_dir)
        except Exception as exc:
            if chosen == "sentence_transformers":
                raise
            logger.warning(
                "sentence-transformers unavailable (%s); using deterministic "
                "hashing embedder (fine for tests/CI, not for production RAG).",
                exc.__class__.__name__,
            )
    return DeterministicEmbedding(dim=s.embedding_dim)
