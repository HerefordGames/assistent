"""Tool registry."""

from __future__ import annotations

from typing import Any

from .base import BaseTool, ToolResult
from .email import EmailTool


class ToolRegistry:
    def __init__(self, config: dict[str, Any]) -> None:
        enabled = set(config.get("tools", {}).get("enabled", []))
        self._tools: dict[str, BaseTool] = {}

        if "email" in enabled:
            self.register(EmailTool(config))

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def schemas(self) -> list[dict[str, Any]]:
        return [t.schema() for t in self._tools.values()]

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    async def dispatch(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        tool = self.get(name)
        if tool is None:
            return ToolResult(success=False, message=f"Неизвестный инструмент: {name}")
        return await tool.run(**arguments)

    @property
    def names(self) -> list[str]:
        return list(self._tools.keys())
