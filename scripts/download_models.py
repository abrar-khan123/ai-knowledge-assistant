#!/usr/bin/env python3
"""Bake pinned model artifacts into the demo image at build time.

Downloads:
  1. the embedding model (BAAI/bge-small-en-v1.5) into ./data/models,
  2. the pinned GGUF LLM file into ./data/models/gguf.

Pin GGUF_REPO + GGUF_FILE via build args. Fails loudly so a broken Space turns
unhealthy instead of serving an empty demo.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

MODELS_DIR = Path(os.environ.get("MODELS_DIR", "/app/data/models"))
GGUF_DIR = MODELS_DIR / "gguf"


def main() -> int:
    from huggingface_hub import hf_hub_download, snapshot_download

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    GGUF_DIR.mkdir(parents=True, exist_ok=True)

    embedding_model = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    print(f"[models] downloading embedding model: {embedding_model}")
    # cache_dir must match SENTENCE_TRANSFORMERS_HOME at runtime
    # (MODELS_DIR) so the baked cache is found without network access.
    snapshot_download(repo_id=embedding_model, cache_dir=str(MODELS_DIR))

    repo = os.environ["GGUF_REPO"]
    filename = os.environ["GGUF_FILE"]
    revision = os.environ.get("GGUF_REVISION", None)
    print(f"[models] downloading GGUF: {repo}/{filename}")
    path = hf_hub_download(
        repo_id=repo,
        filename=filename,
        revision=revision,
        local_dir=str(GGUF_DIR),
    )
    size_gb = Path(path).stat().st_size / 1e9
    print(f"[models] GGUF ready: {path} ({size_gb:.2f} GB)")
    if size_gb > 1.0:
        print("[models] WARNING: GGUF exceeds the 1 GB demo budget; consider a smaller quant.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
