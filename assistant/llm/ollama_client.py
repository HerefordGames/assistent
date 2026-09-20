from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import ollama

from assistant.llm.base import LLMClient, LLMResponse, ToolCall

logger = logging.getLogger(__name__)


class OllamaClient(LLMClient):
    def __init__(self, host: str, model: str) -> None:
        self.host = host
        self.model = model
        self._client = ollama.Client(host=host)

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools

        try:
            response = await asyncio.to_thread(lambda: self._client.chat(**payload))
        except Exception as exc:
            logger.error("Ollama error: %s", exc)
            raise RuntimeError(
                f"Ollama недоступна: {exc}. "
                "Перезапустите Ollama с OLLAMA_NUM_GPU=0 или используйте саморазвитие через Cursor."
            ) from exc
        message = response.get("message", {})
        content = message.get("content") or ""

        tool_calls: list[ToolCall] = []
        for idx, call in enumerate(message.get("tool_calls") or []):
            fn = call.get("function", {})
            args = fn.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            tool_calls.append(
                ToolCall(
                    id=str(idx),
                    name=fn.get("name", ""),
                    arguments=args,
                )
            )

        return LLMResponse(content=content, tool_calls=tool_calls, raw=response)
