"""Ollama provider (local edition). Streams JSON lines from /api/generate."""
from __future__ import annotations

import json
from collections.abc import Iterator

import httpx

from .base import LLMProvider


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, host: str, model: str) -> None:
        self.host = host.rstrip("/")
        self.model = model

    def health(self) -> dict:
        try:
            r = httpx.get(f"{self.host}/api/tags", timeout=3.0)
            r.raise_for_status()
            models = [m.get("name", "") for m in r.json().get("models", [])]
            installed = any(m.startswith(self.model) for m in models)
            detail = (
                f"model '{self.model}' available"
                if installed
                else f"reachable, but model '{self.model}' not pulled yet"
            )
            return {"ok": r.status_code == 200, "model": self.model, "detail": detail}
        except Exception as exc:
            return {
                "ok": False,
                "model": self.model,
                "detail": f"Ollama unreachable at {self.host}: {exc.__class__.__name__}",
            }

    def generate(
        self, prompt: str, system: str | None = None, stream: bool = True
    ) -> Iterator[str]:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": stream,
            "options": {"temperature": 0.2, "num_predict": 700},
        }
        if system:
            payload["system"] = system
        timeout = httpx.Timeout(connect=5.0, read=None, write=30.0, pool=5.0)
        with httpx.stream(
            "POST", f"{self.host}/api/generate", json=payload, timeout=timeout
        ) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line:
                    continue
                data = json.loads(line)
                if "error" in data:
                    raise RuntimeError(f"Ollama error: {data['error']}")
                chunk = data.get("response", "")
                if chunk:
                    yield chunk
                if data.get("done"):
                    break
