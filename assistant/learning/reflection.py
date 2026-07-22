from __future__ import annotations

from typing import Any

from assistant.learning.memory import LearningMemory

CORRECTION_PHRASES = (
    "нет, не так",
    "не так",
    "исправь",
    "неправильно",
    "ошибка",
    "переделай",
    "не то",
    "не так сделал",
    "это не то",
)

REMEMBER_PHRASES = (
    "запомни это",
    "запомни",
    "сохрани это",
    "не забудь",
)

IMPROVE_PHRASES = (
    "улучши себя",
    "самоулучшение",
    "улучши ассистента",
    "исправь себя",
    "самообучение",
    "развивайся",
    "модернизируй себя",
    "дополни себя",
    "развивай себя",
    "эволюционируй",
)

FEATURE_REQUEST_PHRASES = (
    "хочу чтобы ты",
    "хочу чтоб ты",
    "добавь функцию",
    "добавь возможность",
    "научись",
    "научи себя",
    "сделай так чтобы",
    "мне нужно чтобы ты",
    "ты должен уметь",
    "добавь команду",
)

RECALL_PHRASES = (
    "что ты запомнил",
    "что запомнил",
    "что помнишь",
    "покажи память",
    "твоя память",
)

STOP_PHRASES = (
    "стоп",
    "остановись",
    "замолчи",
    "хватит",
    "прекрати",
    "отстань",
    "заткнись",
    "перестань",
    "тише",
)

FRUSTRATION_PHRASES = (
    "заебал",
    "достал",
    "хватит слушать",
    "перестань слушать",
    "отстань уже",
    "заткнись уже",
)

EMAIL_CAPABILITY_PHRASES = (
    "отправлять e-mail",
    "отправлять email",
    "отправлять e mail",
    "отправлять почту",
    "отправлять письм",
    "умел отправлять",
    "уметь отправлять",
    "научись отправлять",
    "научи отправлять",
    "умел слать",
    "уметь слать",
)

EMAIL_KEYWORDS = ("email", "e-mail", "e mail", "почт", "письм", "smtp")


def normalize(text: str) -> str:
    lowered = text.lower().strip()
    for ch in ",—–-;:.":
        lowered = lowered.replace(ch, " ")
    return " ".join(lowered.split())


def contains_phrase(text: str, phrases: tuple[str, ...]) -> bool:
    normalized = normalize(text)
    return any(phrase in normalized for phrase in phrases)


def is_correction(text: str) -> bool:
    return contains_phrase(text, CORRECTION_PHRASES)


def is_remember_command(text: str) -> bool:
    return contains_phrase(text, REMEMBER_PHRASES)


def is_improve_command(text: str) -> bool:
    return contains_phrase(text, IMPROVE_PHRASES)


def is_feature_request(text: str) -> bool:
    return contains_phrase(text, FEATURE_REQUEST_PHRASES)


def is_recall_command(text: str) -> bool:
    return contains_phrase(text, RECALL_PHRASES)


def is_stop_command(text: str) -> bool:
    normalized = normalize(text).strip("!.? ")
    if normalized in STOP_PHRASES:
        return True
    return contains_phrase(text, STOP_PHRASES)


def is_frustration(text: str) -> bool:
    return contains_phrase(text, FRUSTRATION_PHRASES)


def is_email_capability_request(text: str) -> bool:
    normalized = normalize(text)
    if any(phrase in normalized for phrase in EMAIL_CAPABILITY_PHRASES):
        return True
    return is_feature_request(text) and any(keyword in normalized for keyword in EMAIL_KEYWORDS)


def extract_remember_content(text: str) -> str:
    """Strip trigger phrase and return the fact to remember."""
    normalized = normalize(text)
    for phrase in REMEMBER_PHRASES:
        if phrase in normalized:
            idx = normalized.index(phrase)
            content = text[idx + len(phrase) :].strip(" :,-—.")
            if content:
                return content
    return text.strip()


class ReflectionEngine:
    def __init__(self, memory: LearningMemory) -> None:
        self.memory = memory

    def reflect_on_tool_failure(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
    ) -> str:
        error = result.get("error", "неизвестная ошибка")
        summary = f"Инструмент {tool_name} завершился с ошибкой: {error}"
        self.memory.log_reflection(
            kind="tool_failure",
            summary=summary,
            context={"tool_name": tool_name, "arguments": arguments, "result": result},
        )
        return summary

    def reflect_on_correction(self, user_text: str, previous_context: str) -> str:
        summary = f"Пользователь исправил: {user_text}"
        self.memory.log_correction(user_text, previous_context)
        self.memory.log_reflection(
            kind="user_correction",
            summary=summary,
            context={"user_text": user_text, "previous_context": previous_context},
        )
        return summary

    def build_improvement_brief(self, limit: int = 15) -> str:
        """Compile recent failures and corrections into a prompt for Cursor."""
        parts: list[str] = [
            "Проанализируй журнал взаимодействий голосового PC-ассистента и внеси улучшения в код.",
            "Проект: Python voice assistant (assistant/core/orchestrator.py, assistant/tools/, config.yaml).",
            "Минимальные, сфокусированные правки. Сохраняй существующие соглашения.",
            "",
        ]

        failures = self.memory.get_failed_tools(limit)
        if failures:
            parts.append("## Ошибки инструментов")
            for item in failures:
                parts.append(
                    f"- {item['tool_name']}: args={item['arguments']!r}, "
                    f"error={item['result'].get('error', item['result'])}"
                )
            parts.append("")

        corrections = self.memory.get_recent_corrections(limit)
        if corrections:
            parts.append("## Исправления пользователя")
            for item in corrections:
                parts.append(f"- «{item['user_text']}» (контекст: {item['previous_context'][:200]})")
            parts.append("")

        features = self.memory.get_pending_feature_requests(limit)
        if features:
            parts.append("## Запросы на новые возможности")
            for item in features:
                parts.append(f"- «{item['user_text']}»")
            parts.append("")

        memories = self.memory.get_memories(limit=10)
        if memories:
            parts.append("## Запомненные факты")
            for entry in memories:
                parts.append(f"- [{entry.category}] {entry.content}")
            parts.append("")

        interactions = self.memory.get_recent_interactions(limit)
        failed = [i for i in interactions if not i.success]
        if failed:
            parts.append("## Неудачные диалоги")
            for item in failed:
                parts.append(f"- Пользователь: {item.user_text}")
                if item.error:
                    parts.append(f"  Ошибка: {item.error}")
            parts.append("")

        if len(parts) <= 4:
            parts.append(
                "Явных проблем мало. Предложи улучшения: новые инструменты, "
                "лучший диалог, голосовой UX, интеграции."
            )

        parts.append(
            "Внеси конкретные изменения в код. Не редактируй plan-файлы. "
            "Добавляй новые возможности, а не только исправляй баги. "
            "Проверь синтаксис после правок."
        )
        return "\n".join(parts)
