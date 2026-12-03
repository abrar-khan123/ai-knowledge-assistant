"""Provider factory - selected by LLM_BACKEND, never called from routers."""
from __future__ import annotations

import logging

from ...config import Settings
from .base import LLMProvider
from .llamacpp_provider import LlamaCppProvider
from .mock_provider import MockLLMProvider
from .ollama_provider import OllamaProvider

logger = logging.getLogger("app")

__all__ = ["LLMProvider", "MockLLMProvider", "get_llm_provider"]


def get_llm_provider(s: Settings) -> LLMProvider:
    backend = s.llm_backend.lower().strip()
    if backend == "ollama":
        logger.info("LLM backend: ollama (%s, model=%s)", s.ollama_host, s.llm_model)
        return OllamaProvider(s.ollama_host, s.llm_model)
    if backend == "llamacpp":
        logger.info("LLM backend: llama-cpp (%s)", s.gguf_path)
        provider = LlamaCppProvider(s.gguf_path)
        provider.model = provider.model_name()
        return provider
    if backend == "mock":
        logger.info("LLM backend: mock (CI/dev)")
        return MockLLMProvider(delay=s.mock_llm_delay)
    raise ValueError(
        f"Unknown LLM_BACKEND '{backend}'. Expected ollama | llamacpp | mock."
    )
