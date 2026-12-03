"""llama.cpp provider (demo edition).

Loads a pinned GGUF file in-process via llama-cpp-python - no Ollama sidecar
on the free host. The heavy import and model load are lazy so tests and CI
never require the library.
"""
from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path

from .base import LLMProvider


class LlamaCppProvider(LLMProvider):
    name = "llamacpp"

    def __init__(self, gguf_path: str) -> None:
        self.gguf_path = gguf_path
        self._llm = None
        self._lock = threading.Lock()

    def _load(self):
        if self._llm is not None:
            return self._llm
        with self._lock:
            if self._llm is None:
                from llama_cpp import Llama  # imported lazily (heavy)

                self._llm = Llama(
                    model_path=self.gguf_path,
                    n_ctx=4096,
                    n_threads=2,  # 2 vCPU on the free Space
                    verbose=False,
                )
        return self._llm

    def health(self) -> dict:
        path = Path(self.gguf_path)
        if not path.exists():
            return {
                "ok": False,
                "model": self.model_name(),
                "detail": f"GGUF file not found at {self.gguf_path}",
            }
        size_gb = path.stat().st_size / 1e9
        return {
            "ok": True,
            "model": self.model_name(),
            "detail": f"GGUF ready ({size_gb:.2f} GB)",
        }

    def model_name(self) -> str:
        return Path(self.gguf_path).name

    def generate(
        self, prompt: str, system: str | None = None, stream: bool = True
    ) -> Iterator[str]:
        llm = self._load()
        full_prompt = (
            (f"[SYSTEM]\n{system}\n[/SYSTEM]\n\n" if system else "") + prompt
        )
        out = llm.create_completion(
            prompt=full_prompt,
            max_tokens=700,
            temperature=0.2,
            stream=stream,
        )
        if stream:
            for chunk in out:
                piece = chunk["choices"][0]["text"]
                if piece:
                    yield piece
        else:
            yield out["choices"][0]["text"]
