from __future__ import annotations

import logging
import re
from typing import Any

from assistant.llm.base import LLMClient

logger = logging.getLogger(__name__)

EVOLUTION_SYSTEM = (
    "Ты архитектор голосового PC-ассистента на Python. "
    "Анализируй журнал использования и формулируй конкретный план развития кода. "
    "Цель — не только исправлять ошибки, но и модернизировать, дополнять и развивать ассистента: "
    "новые инструменты, улучшение промптов, UX, голосового взаимодействия. "
    "Ответь структурированным планом на русском: "
    "1) Приоритетные проблемы 2) Новые возможности 3) Конкретные файлы и изменения 4) Порядок реализации."
)

CURSOR_ANALYSIS_INSTRUCTION = (
    "Ты — архитектор и аналитик голосового PC-ассистента на Python для Windows.\n"
    "Проект: assistant/core/orchestrator.py, assistant/tools/, assistant/learning/, "
    "assistant/voice/, assistant/llm/, config.yaml, data/evolution_roadmap.md.\n\n"
    "Задача: САМОСТОЯТЕЛЬНО проанализировать журнал и roadmap, определить "
    "следующий шаг саморазвития. Один прогон = одна тема (один цикл A–F или один баг).\n\n"
    "Обязательно учти:\n"
    "- data/evolution_roadmap.md (текущий приоритет и циклы);\n"
    "- ошибки инструментов и неудачные диалоги;\n"
    "- исправления пользователя («не так», «исправь»);\n"
    "- запросы на новые функции («хочу чтобы ты…»);\n"
    "- запомненные факты о пользователе;\n"
    "- пробелы в UX, голосе, диалоге, безопасности.\n\n"
    "Ответь на русском структурированным планом:\n"
    "## Приоритеты (топ-3)\n"
    "## Выбранный цикл roadmap / баг\n"
    "## Баги и исправления\n"
    "## Новые возможности (что добавить)\n"
    "## Файлы и конкретные изменения\n"
    "## Порядок реализации\n"
    "## Критерии успеха\n"
)


class EvolutionPlanner:
    """Plans self-evolution from the learning journal."""

    async def create_evolution_plan(
        self,
        llm: LLMClient,
        journal_brief: str,
    ) -> str:
        messages = [
            {"role": "system", "content": EVOLUTION_SYSTEM},
            {
                "role": "user",
                "content": (
                    "На основе журнала ниже составь план саморазвития ассистента. "
                    "Будь конкретен — какие файлы менять и что добавить.\n\n"
                    f"{journal_brief}"
                ),
            },
        ]
        try:
            response = await llm.chat(messages)
            plan = (response.content or "").strip()
            if plan:
                logger.info("Evolution plan created (%d chars)", len(plan))
                return plan
        except Exception:
            logger.exception("Failed to create evolution plan via LLM")

        return (
            "План: проанализируй журнал ошибок и запросов пользователя, "
            "исправь баги, добавь недостающие инструменты и улучши диалог."
        )

    def build_cursor_analysis_prompt(self, journal_brief: str) -> str:
        return (
            f"{CURSOR_ANALYSIS_INSTRUCTION}\n\n"
            f"## Журнал использования\n{journal_brief}\n\n"
            "Проанализируй журнал глубоко. Определи приоритеты и составь детальный план "
            "саморазвития. Будь конкретен — указывай файлы, функции, инструменты."
        )

    def build_cursor_implementation_prompt(
        self,
        journal_brief: str,
        analysis_plan: str,
    ) -> str:
        return (
            "Ты улучшаешь собственный код — голосовой PC-ассистент на Python.\n"
            "Проект: assistant/core/orchestrator.py, assistant/tools/, assistant/learning/, "
            "assistant/voice/, config.yaml.\n\n"
            "Реализуй план саморазвития ниже. Минимальные сфокусированные правки. "
            "Сохраняй существующие соглашения. Новые инструменты регистрируй в "
            "assistant/tools/registry.py. Один прогон = одна тема из roadmap. "
            "Можно отметить цикл в секции «Прогресс» data/evolution_roadmap.md; "
            "не переписывай весь roadmap. Проверь синтаксис.\n\n"
            f"## План (определён thinking-моделью Cursor)\n{analysis_plan}\n\n"
            f"## Журнал использования\n{journal_brief}\n\n"
            "Внеси конкретные изменения в код согласно плану. "
            "Сначала критичные баги, затем запрошенные функции, затем UX."
        )

    def build_cursor_prompt(self, journal_brief: str, evolution_plan: str) -> str:
        if evolution_plan:
            return self.build_cursor_implementation_prompt(journal_brief, evolution_plan)
        return self.build_cursor_analysis_prompt(journal_brief)

    @staticmethod
    def summarize_plan_for_voice(plan_text: str, max_len: int = 220) -> str:
        if not plan_text.strip():
            return "План саморазвития готов. Применяю изменения."

        for pattern in (
            r"(?mi)^##\s*Приоритет[^\n]*\n+(.*?)(?=^##|\Z)",
            r"(?mi)^[-*•]\s+(.+)$",
            r"(?m)^(\d+[\).]\s*.+)$",
        ):
            match = re.search(pattern, plan_text, re.DOTALL)
            if match:
                line = match.group(1).strip().splitlines()[0].strip("-*• ")
                if line:
                    summary = f"Определил приоритет: {line}"
                    return summary[:max_len]

        first_line = next(
            (ln.strip("-*• ") for ln in plan_text.splitlines() if ln.strip()),
            "План саморазвития готов",
        )
        return f"Определил план: {first_line[:max_len]}"
