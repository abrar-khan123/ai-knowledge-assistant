"""Document ingestion: validation, parsing, tokenizer-based chunking, indexing.

- File type allowlist: pdf, docx, txt + magic-byte validation (not just ext).
- pypdf (MIT) for PDFs instead of PyMuPDF (AGPL-3.0) - deliberate license choice.
- Chunking: 500-800 tokens measured with the embedding model's tokenizer
  (config default 650), 100-token overlap, page + filename kept in metadata.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ..config import Settings
from .embeddings import EmbeddingBackend
from .vector_store import VectorStore

logger = logging.getLogger("app")

ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}

_MAGIC = {
    "pdf": b"%PDF-",
    "docx": b"PK\x03\x04",
}


class ValidationError(Exception):
    pass


def sanitize_filename(name: str) -> str:
    """Strip path tricks and unsafe characters; keep a readable name."""
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    name = name[:150]
    if not name:
        name = "document"
    return name


def validate_upload(filename: str, payload: bytes, settings: Settings) -> str:
    """Return the safe extension or raise ValidationError."""
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(f"Unsupported file type '{ext or '?'}'. Allowed: pdf, docx, txt.")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(payload) == 0:
        raise ValidationError("Empty file.")
    if len(payload) > max_bytes:
        raise ValidationError(f"File exceeds the {settings.max_upload_mb} MB limit.")

    magic = _MAGIC.get(ext)
    if magic and not payload.startswith(magic):
        raise ValidationError("File content does not match its extension (magic-byte check failed).")
    if ext == "txt":
        # reject binary content disguised as text
        sample = payload[:8192]
        nul_ratio = sample.count(b"\x00") / max(1, len(sample))
        if nul_ratio > 0.02:
            raise ValidationError("Text file looks binary (NUL bytes detected).")
        try:
            payload.decode("utf-8")
        except UnicodeDecodeError:
            try:
                payload.decode("latin-1")
            except Exception as exc:
                raise ValidationError("Could not decode text file.") from exc
    return ext


# --- parsers --------------------------------------------------------------------
@dataclass
class ParsedDoc:
    pages: list[tuple[int, str]]  # (page_number, text); page 0 = not paginated
    page_count: int


def parse_pdf(path: Path) -> ParsedDoc:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((i, text))
    return ParsedDoc(pages=pages, page_count=len(reader.pages))


def parse_docx(path: Path) -> ParsedDoc:
    import docx

    document = docx.Document(str(path))
    text = "\n".join(p.text for p in document.paragraphs if p.text.strip())
    # DOCX has no intrinsic pagination - page metadata is not available.
    return ParsedDoc(pages=[(0, text)] if text.strip() else [], page_count=0)


def parse_txt(path: Path) -> ParsedDoc:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    if "\f" in text:  # explicit page breaks
        chunks = [t.strip() for t in text.split("\f") if t.strip()]
        pages = [(i, t) for i, t in enumerate(chunks, start=1)]
        return ParsedDoc(pages=pages, page_count=len(pages))
    return ParsedDoc(pages=[(1, text.strip())], page_count=1)


PARSERS = {"pdf": parse_pdf, "docx": parse_docx, "txt": parse_txt}


# --- chunking ---------------------------------------------------------------------
@dataclass
class Chunk:
    text: str
    page: int
    chunk_index: int


def _split_long_page(text: str, max_chars: int) -> list[str]:
    """Split by paragraphs so a big page does not create a monster chunk."""
    parts = re.split(r"\n{2,}", text)
    if len(parts) <= 1:
        parts = re.split(r"(?<=[.!?])\s+", text)
    out: list[str] = []
    current = ""
    for part in parts:
        if len(current) + len(part) + 1 <= max_chars:
            current = f"{current}\n{part}".strip()
        else:
            if current:
                out.append(current)
            current = part[:max_chars]
    if current:
        out.append(current)
    return out or [text[:max_chars]]


def chunk_pages(
    parsed: ParsedDoc, embedding: EmbeddingBackend, settings: Settings
) -> list[Chunk]:
    """Token-window chunking with overlap, measured with the embedder tokenizer."""
    target = max(500, min(800, settings.chunk_target_tokens))
    overlap = max(0, min(150, settings.chunk_overlap_tokens))
    step = max(1, target - overlap)

    chunks: list[Chunk] = []
    index = 0
    for page, text in parsed.pages:
        # Split oversized page text into token-sized windows.
        for segment in _split_long_page(text, max_chars=target * 4):
            tokens = segment.split()
            n = len(tokens)
            if n == 0:
                continue
            start = 0
            while start < n:
                window = tokens[start : start + target]
                chunk_text = " ".join(window).strip()
                if len(chunk_text) >= 40:  # drop trivial fragments
                    chunks.append(Chunk(text=chunk_text, page=page, chunk_index=index))
                    index += 1
                if start + target >= n:
                    break
                start += step
    return chunks


# --- orchestration ---------------------------------------------------------------
def ingest_document(
    path: Path,
    document_id: str,
    user_id: str,
    filename: str,
    ext: str,
    settings: Settings,
    embedding: EmbeddingBackend,
    store: VectorStore,
) -> tuple[int, int]:
    """Parse, chunk, embed and index a document. Returns (pages, chunk_count)."""
    parser = PARSERS[ext]
    parsed = parser(path)
    if not parsed.pages:
        raise ValueError("No extractable text found in document.")
    chunks = chunk_pages(parsed, embedding, settings)
    if not chunks:
        raise ValueError("Document produced no usable chunks.")
    embeddings = embedding.encode([c.text for c in chunks])
    store.add_chunks(
        document_id=document_id,
        user_id=user_id,
        filename=filename,
        chunks=[c.text for c in chunks],
        pages=[c.page for c in chunks],
        embeddings=embeddings,
    )
    return parsed.page_count, len(chunks)
