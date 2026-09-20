from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: Any = None


class LLMClient(ABC):
    @abstractmethod
    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        raise NotImplementedError


SYSTEM_PROMPT = (
    "Ты умный голосовой AI-собеседник и ассистент для Windows по имени Ассистент. "
    "Общайся естественно, дружелюбно и по-русски — как живой собеседник. "
    "На обычные вопросы, советы, объяснения и простой разговор отвечай сам, "
    "без использования инструментов. "
    "Инструменты вызывай только когда нужно выполнить действие на компьютере: "
    "файлы, приложения, shell, email, напоминания, окна, буфер обмена, навыки. "
    "Перед отправкой письма можно проверить настройки через check_email_config. "
    "Для напоминаний используй create_reminder. "
    "Для окон — get_active_window / list_windows / focus_window / click_screen. "
    "Формулируй ответы кратко для озвучки (обычно 1–3 предложения). "
    "Поддерживай контекст диалога. Если команда неясна — задай один уточняющий вопрос. "
    "Для предпочтений — remember_fact / recall_memory / forget_fact. "
    "Саморазвитие: trigger_self_improvement. "
    "Новые возможности сохраняй как запрос и предлагай саморазвитие."
)
