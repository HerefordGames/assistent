from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from assistant.llm.base import LLMClient

logger = logging.getLogger(__name__)

EVOLVER_SYSTEM = (
    "Ты разработчик Python. Улучшаешь голосовой PC-ассистент по журналу запросов. "
    "Верни ТОЛЬКО валидный JSON без markdown:\n"
    '{"summary":"кратко что сделано","files":[{"path":"assistant/tools/email.py","content":"полный код файла"}]}\n'
    "Пути относительно корня проекта. Создавай новые инструменты в assistant/tools/ "
    "и регистрируй их в assistant/tools/registry.py. "
    "Минимальные изменения. Код должен быть рабочим Python 3.11+."
)


@dataclass
class LocalEvolveResult:
    success: bool
    summary: str
    files_changed: list[str]
    error: str | None = None


class LocalCodeEvolver:
    """Apply self-improvements directly via LLM-generated file changes."""

    def __init__(self, project_root: Path, llm: LLMClient | None = None) -> None:
        self.project_root = project_root
        self.llm = llm

    async def apply_from_text(self, text: str) -> LocalEvolveResult:
        """Apply file changes parsed from LLM/Cursor JSON text."""
        try:
            payload = self._parse_json(text)
        except Exception as exc:
            return LocalEvolveResult(False, "", [], f"Не удалось разобрать JSON: {exc}")
        return await self.apply_payload(payload)

    async def apply_payload(self, payload: dict[str, Any]) -> LocalEvolveResult:
        summary = str(payload.get("summary") or "Изменения применены")
        files = payload.get("files") or []
        if not files:
            return LocalEvolveResult(False, summary, [], "Нет изменений файлов в ответе")

        changed: list[str] = []
        try:
            for item in files:
                rel_path = str(item.get("path", "")).strip()
                content = item.get("content")
                if not rel_path or content is None:
                    continue
                target = (self.project_root / rel_path).resolve()
                if not str(target).startswith(str(self.project_root.resolve())):
                    raise ValueError(f"Недопустимый путь: {rel_path}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(str(content), encoding="utf-8")
                changed.append(rel_path)
                logger.info("Applied evolution file: %s", rel_path)
        except Exception as exc:
            return LocalEvolveResult(False, summary, changed, str(exc))

        verify_error = await asyncio.to_thread(self._verify_syntax, changed)
        if verify_error:
            return LocalEvolveResult(False, summary, changed, verify_error)

        return LocalEvolveResult(True, summary, changed)

    async def evolve(self, brief: str) -> LocalEvolveResult:
        if not self.llm:
            return LocalEvolveResult(False, "", [], "LLM недоступен")
        messages = [
            {"role": "system", "content": EVOLVER_SYSTEM},
            {"role": "user", "content": brief},
        ]
        try:
            response = await self.llm.chat(messages)
            return await self.apply_from_text(response.content or "")
        except Exception as exc:
            logger.exception("Local evolution LLM failed")
            return LocalEvolveResult(False, "", [], str(exc))

    @staticmethod
    def _parse_json(text: str) -> dict[str, Any]:
        text = text.strip()
        fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
        if fence:
            text = fence.group(1).strip()
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
        return json.loads(text)

    def _verify_syntax(self, paths: list[str]) -> str | None:
        import py_compile

        for rel in paths:
            if not rel.endswith(".py"):
                continue
            target = self.project_root / rel
            try:
                py_compile.compile(str(target), doraise=True)
            except py_compile.PyCompileError as exc:
                return f"Синтаксическая ошибка в {rel}: {exc}"
        return None
