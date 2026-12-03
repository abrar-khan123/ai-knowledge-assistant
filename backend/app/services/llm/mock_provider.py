"""Deterministic offline mock provider.

Used for CI, tests, and quick development runs without a model. It produces a
grounded answer derived from the prompt's CONTEXT blocks so streaming,
citations and the UI can be exercised end-to-end with zero setup.
"""
from __future__ import annotations

import re
import time
from collections.abc import Iterator

from .base import LLMProvider


class MockLLMProvider(LLMProvider):
    name = "mock"
    model = "mock-1"

    def __init__(self, delay: float = 0.0) -> None:
        self.delay = delay

    def health(self) -> dict:
        return {"ok": True, "model": self.model, "detail": "in-process mock backend"}

    def generate(
        self, prompt: str, system: str | None = None, stream: bool = True
    ) -> Iterator[str]:
        if self.summarize_mode(prompt):
            answer = self.mock_summary(prompt)
        else:
            answer = self.grounded_answer(prompt)
        words = answer.split()
        if stream and self.delay > 0:
            for word in words:
                yield word + " "
                time.sleep(self.delay)
        elif stream:
            # stream in small chunks even with zero delay
            for i in range(0, len(words), 4):
                yield " ".join(words[i : i + 4]) + " "
        else:
            yield answer

    # --- helpers -----------------------------------------------------------
    @staticmethod
    def summarize_mode(prompt: str) -> bool:
        return "Summarize the following conversation excerpts" in prompt

    @staticmethod
    def mock_summary(prompt: str) -> str:
        body = prompt.split("\n\n", 1)[-1]
        sentences = re.split(r"(?<=[.!?]) +", body.strip())
        picked, total = [], 0
        for s in sentences:
            if total + len(s.split()) > 90:
                break
            picked.append(s.strip())
            total += len(s.split())
        return " ".join(picked) or "The earlier conversation covered document questions."

    @staticmethod
    def grounded_answer(prompt: str) -> str:
        """Build an answer strictly from the CONTEXT section of the prompt."""
        m = re.search(r"CONTEXT:\s*\n(.*?)\nQUESTION:", prompt, re.DOTALL)
        if not m:
            return "I could not find relevant context for this question."
        context = m.group(1)
        blocks = re.findall(
            r"\[(\d+)\] \(([^)]+)\):\s*\n(.*?)(?=\n\[\d+\] |\Z)", context, re.DOTALL
        )
        if not blocks:
            return "I could not find relevant context for this question."
        question = prompt.rsplit("QUESTION:", 1)[-1].strip()
        q_tokens = set(re.findall(r"[a-z0-9]{3,}", question.lower()))
        scored = []
        for idx, label, text in blocks:
            t_tokens = set(re.findall(r"[a-z0-9]{3,}", text.lower()))
            overlap = len(q_tokens & t_tokens)
            scored.append((overlap, idx, label, text.strip()))
        scored.sort(reverse=True)
        parts = [
            "Based on the indexed documents:",
            "",
        ]
        for _overlap, idx, _label, text in scored[:2]:
            first = text.split(". ")[0][:400]
            parts.append(f"{first}. [{idx}]")
        if all(s[0] == 0 for s in scored):
            parts.append(
                "The context does not contain a direct answer to your question. [1]"
            )
        return "\n".join(parts)
