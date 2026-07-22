from __future__ import annotations

import logging
from typing import Any

from assistant.llm.base import LLMClient, LLMResponse

logger = logging.getLogger(__name__)

_FALLBACK_ERROR_MARKERS = (
    "cuda",
    "ptx",
    "llama-server",
    "llama server",
    "status code: 500",
    "stack-based buffer",
    "connection refused",
    "connection error",
    "ollama недоступна",
)


def _should_fallback(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in _FALLBACK_ERROR_MARKERS)


class FallbackLLMClient(LLMClient):
    """Primary LLM with automatic fallback when local inference fails."""

    def __init__(
        self,
        primary: LLMClient,
        fallback: LLMClient,
        primary_name: str = "primary",
        fallback_name: str = "fallback",
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.primary_name = primary_name
        self.fallback_name = fallback_name
        self._using_fallback = False

    @property
    def active_provider(self) -> str:
        return self.fallback_name if self._using_fallback else self.primary_name

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        client = self.fallback if self._using_fallback else self.primary
        try:
            return await client.chat(messages, tools=tools)
        except Exception as exc:
            if self._using_fallback or not _should_fallback(exc):
                raise
            logger.warning(
                "%s failed (%s), switching to %s",
                self.primary_name,
                exc,
                self.fallback_name,
            )
            self._using_fallback = True
            return await self.fallback.chat(messages, tools=tools)
