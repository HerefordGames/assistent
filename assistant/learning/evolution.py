from __future__ import annotations

import logging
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


class EvolutionPlanner:
    """Uses LLM to analyze learning journal and plan self-evolution."""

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

    def build_cursor_prompt(self, journal_brief: str, evolution_plan: str) -> str:
        return (
            "Ты улучшаешь собственный код — голосовой PC-ассистент на Python.\n"
            "Проект: assistant/core/orchestrator.py, assistant/tools/, assistant/learning/, config.yaml.\n"
            "Задача: модернизировать, дополнить и развить ассистента по плану ниже.\n"
            "Минимальные сфокусированные правки. Сохраняй существующие соглашения.\n"
            "Не редактируй plan-файлы. Проверь синтаксис после правок.\n\n"
            f"## План развития (от AI-анализа)\n{evolution_plan}\n\n"
            f"## Журнал использования\n{journal_brief}\n\n"
            "Внеси конкретные изменения в код: новые инструменты, исправления, улучшения UX."
        )
