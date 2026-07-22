from __future__ import annotations

import logging
from typing import Any

from assistant.llm.base import LLMClient, LLMResponse

logger = logging.getLogger(__name__)

_OLLAMA_FAILURE_MARKERS = (
    "cuda",
    "ptx",
    "llama-server",
    "ollama недоступна",
    "status code: 500",
    "stack-based buffer",
)


def is_ollama_failure(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in _OLLAMA_FAILURE_MARKERS)


class FallbackLLMClient(LLMClient):
    """Try primary LLM first; on Ollama GPU/CUDA failure use fallback (e.g. DeepSeek)."""

    def __init__(
        self,
        primary: LLMClient,
        fallback: LLMClient,
        primary_provider: str,
        fallback_provider: str,
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.primary_provider = primary_provider
        self.fallback_provider = fallback_provider
        self.active_provider = primary_provider
        self._fallback_used = False

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        try:
            response = await self.primary.chat(messages, tools=tools)
            self.active_provider = self.primary_provider
            return response
        except Exception as exc:
            if not is_ollama_failure(exc):
                raise
            logger.warning(
                "Primary LLM (%s) failed: %s — switching to %s",
                self.primary_provider,
                exc,
                self.fallback_provider,
            )
            self._fallback_used = True
            response = await self.fallback.chat(messages, tools=tools)
            self.active_provider = self.fallback_provider
            return response
