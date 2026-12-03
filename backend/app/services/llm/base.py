"""LLMProvider interface.

Endpoints never call a backend directly; they call a provider. All inference
runs inside the runtime host - no external AI APIs, ever.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator


class LLMProvider(ABC):
    """Every backend exposes generate() and reports its own health."""

    name: str = "base"
    model: str = ""

    @abstractmethod
    def health(self) -> dict:
        """Return {ok: bool, model: str, detail: str}."""

    @abstractmethod
    def generate(
        self, prompt: str, system: str | None = None, stream: bool = True
    ) -> Iterator[str]:
        """Yield text chunks. Implementations must be lazily connected."""

    def summarize(self, texts: list[str]) -> str:
        """Default memory-summary helper (used by the chat pipeline)."""
        prompt = (
            "Summarize the following conversation excerpts in at most 120 words, "
            "keeping key facts, numbers and names:\n\n" + "\n".join(texts[:8])
        )
        chunks = list(self.generate(prompt, system=None, stream=False))
        return "".join(chunks).strip()
