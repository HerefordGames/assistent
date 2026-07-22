from __future__ import annotations

import logging
from typing import Any

from assistant.llm.base import LLMClient, LLMResponse

logger = logging.getLogger(__name__)

_RECOVERABLE_MARKERS = (
    "cuda",
    "ptx",
    "llama-server",
    "ollama",
    "connection",
    "refused",
    "timeout",
    "500",
    "503",
    "unavailable",
    "terminated",
)


class FallbackLLMClient(LLMClient):
    """Primary LLM with automatic fallback when Ollama/CUDA fails."""

    def __init__(
        self,
        primary: LLMClient,
        fallback: LLMClient | None,
        primary_provider: str,
        fallback_provider: str = "",
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._primary_provider = primary_provider
        self._fallback_provider = fallback_provider
        self.active_provider = primary_provider

    @property
    def has_fallback(self) -> bool:
        return self._fallback is not None

    @staticmethod
    def _is_recoverable(exc: Exception) -> bool:
        text = str(exc).lower()
        return any(marker in text for marker in _RECOVERABLE_MARKERS)

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        try:
            response = await self._primary.chat(messages, tools=tools)
            self.active_provider = self._primary_provider
            return response
        except Exception as exc:
            if self._fallback is None or not self._is_recoverable(exc):
                raise
            logger.warning(
                "Primary LLM (%s) failed, switching to %s: %s",
                self._primary_provider,
                self._fallback_provider,
                exc,
            )
            response = await self._fallback.chat(messages, tools=tools)
            self.active_provider = self._fallback_provider
            return response
