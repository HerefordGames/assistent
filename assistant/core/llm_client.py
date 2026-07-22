"""LLM client for llama-server with CUDA crash recovery."""

from __future__ import annotations

import asyncio
import logging
import re
import subprocess
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)

CUDA_ERROR_PATTERNS = (
    r"CUDA error",
    r"unsupported toolchain",
    r"0xc0000409",
    r"stack-based buffer",
    r"llama-server process has terminated",
    r"status code: 500",
)


@dataclass
class LLMResponse:
    text: str
    used_fallback: bool = False


class LLMClientError(Exception):
    """Raised when LLM is unavailable after retries."""


class LLMClient:
    def __init__(self, config: dict[str, Any]) -> None:
        llm_cfg = config.get("llm", {})
        self.base_url = llm_cfg.get("base_url", "http://127.0.0.1:8080").rstrip("/")
        self.model = llm_cfg.get("model", "local")
        self.timeout = float(llm_cfg.get("timeout_sec", 60))
        self.max_retries = int(llm_cfg.get("max_retries", 2))
        fallback = llm_cfg.get("fallback", {})
        self.fallback_enabled = bool(fallback.get("enabled", True))
        self.restart_on_crash = bool(fallback.get("restart_on_crash", True))
        self.cpu_flags: list[str] = list(fallback.get("cpu_flags", ["--n-gpu-layers", "0"]))
        self.fallback_message = fallback.get(
            "user_message",
            "Модель временно недоступна. Пробую перезапуск.",
        )
        self._using_cpu_fallback = False
        self._server_cmd: list[str] | None = llm_cfg.get("server_command")

    @staticmethod
    def is_cuda_crash(error_text: str) -> bool:
        text = error_text.lower()
        return any(re.search(p, text, re.IGNORECASE) for p in CUDA_ERROR_PATTERNS)

    async def chat(self, messages: list[dict[str, str]], tools: list[dict] | None = None) -> LLMResponse:
        last_error = ""
        for attempt in range(self.max_retries + 1):
            try:
                return await self._request(messages, tools)
            except LLMClientError as exc:
                last_error = str(exc)
                if not self.is_cuda_crash(last_error):
                    raise
                logger.warning("LLM CUDA/crash detected (attempt %s): %s", attempt + 1, last_error)
                if self.fallback_enabled and attempt < self.max_retries:
                    await self._recover_from_crash()
                    continue
                raise LLMClientError(
                    f"{self.fallback_message} ({last_error})"
                ) from exc
        raise LLMClientError(last_error)

    async def _request(
        self, messages: list[dict[str, str]], tools: list[dict] | None = None
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(f"{self.base_url}/v1/chat/completions", json=payload)
                if resp.status_code >= 500:
                    raise LLMClientError(
                        f"llama-server process has terminated: {resp.text} (status code: {resp.status_code})"
                    )
                resp.raise_for_status()
                data = resp.json()
                text = data["choices"][0]["message"].get("content", "") or ""
                tool_calls = data["choices"][0]["message"].get("tool_calls")
                if tool_calls:
                    text = text or str(tool_calls)
                return LLMResponse(text=text.strip(), used_fallback=self._using_cpu_fallback)
        except httpx.HTTPError as exc:
            body = getattr(getattr(exc, "response", None), "text", "") or str(exc)
            raise LLMClientError(body) from exc

    async def _recover_from_crash(self) -> None:
        """Restart llama-server on CPU after GPU/PTX crash."""
        self._using_cpu_fallback = True
        logger.info("Attempting llama-server CPU fallback")
        if self.restart_on_crash and self._server_cmd:
            await asyncio.to_thread(self._restart_server_cpu)
        else:
            await asyncio.sleep(2)

    def _restart_server_cpu(self) -> None:
        cmd = list(self._server_cmd or [])
        if self.cpu_flags:
            cmd.extend(self.cpu_flags)
        logger.info("Restarting llama-server: %s", " ".join(cmd))
        try:
            subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=120)
        except (subprocess.SubprocessError, OSError) as exc:
            logger.error("Failed to restart llama-server: %s", exc)
