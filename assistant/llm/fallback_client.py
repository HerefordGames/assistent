from __future__ import annotations

import logging
import re
from typing import Any

from assistant.llm.base import LLMClient, LLMResponse

logger = logging.getLogger(__name__)

GPU_ERROR_TOKENS = ("cuda", "ptx", "llama-server", "cublas", "gpu", "0xc0000409")


def is_gpu_llm_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(token in text for token in GPU_ERROR_TOKENS)


class FallbackLLMClient(LLMClient):
    """Try primary LLM, then secondary on GPU/CUDA crashes."""

    def __init__(
        self,
        primary: LLMClient,
        fallback: LLMClient | None,
        primary_name: str = "ollama",
        fallback_name: str = "deepseek",
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.primary_name = primary_name
        self.fallback_name = fallback_name
        self.active_name = primary_name
        self._switched = False

    @property
    def switched(self) -> bool:
        return self._switched

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        try:
            return await self.primary.chat(messages, tools)
        except Exception as exc:
            if self._switched or self.fallback is None or not is_gpu_llm_error(exc):
                raise
            logger.warning(
                "Primary LLM (%s) failed with GPU error, switching to %s: %s",
                self.primary_name,
                self.fallback_name,
                exc,
            )
            self._switched = True
            self.active_name = self.fallback_name
            return await self.fallback.chat(messages, tools)
