from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from assistant.voice.tts import TextToSpeech

logger = logging.getLogger(__name__)

ACTION_DESCRIPTIONS: dict[str, Callable[[dict[str, Any]], str]] = {
    "run_shell": lambda a: f"Выполняю команду: {a.get('command', '')}",
    "read_file": lambda a: f"Читаю файл {a.get('path', '')}",
    "write_file": lambda a: f"Записываю файл {a.get('path', '')}",
    "list_directory": lambda a: f"Просматриваю папку {a.get('path', '')}",
    "delete_file": lambda a: f"Удаляю файл {a.get('path', '')}",
    "delete_directory": lambda a: f"Удаляю папку {a.get('path', '')}",
    "move_path": lambda a: f"Перемещаю {a.get('source', '')} в {a.get('destination', '')}",
    "launch_app": lambda a: f"Открываю {a.get('name', a.get('path', 'приложение'))}",
    "close_app": lambda a: f"Закрываю {a.get('name', 'приложение')}",
    "type_text": lambda a: "Печатаю текст",
    "press_key": lambda a: f"Нажимаю клавишу {a.get('key', '')}",
    "take_screenshot": lambda _: "Делаю скриншот экрана",
    "web_search": lambda a: f"Ищу в интернете: {a.get('query', '')}",
    "send_email": lambda a: f"Отправляю письмо на {a.get('to', '')}",
    "check_email_config": lambda _: "Проверяю настройки почты",
    "create_reminder": lambda a: f"Ставлю напоминание: {a.get('message', '')[:60]}",
    "list_reminders": lambda _: "Смотрю напоминания",
    "cancel_reminder": lambda a: f"Отменяю напоминание {a.get('reminder_id', '')}",
    "get_active_window": lambda _: "Смотрю активное окно",
    "list_windows": lambda _: "Смотрю список окон",
    "focus_window": lambda a: f"Переключаюсь на окно {a.get('title', '')}",
    "click_screen": lambda a: f"Кликаю в {a.get('x', '')},{a.get('y', '')}",
    "get_clipboard": lambda _: "Читаю буфер обмена",
    "set_clipboard": lambda _: "Копирую в буфер",
    "save_macro": lambda a: f"Сохраняю навык {a.get('name', '')}",
    "list_macros": lambda _: "Смотрю навыки",
    "run_macro": lambda a: f"Запускаю навык {a.get('name', '')}",
    "delete_macro": lambda a: f"Удаляю навык {a.get('name', '')}",
    "forget_fact": lambda a: f"Забываю: {a.get('query', '')[:60]}",
    "remember_fact": lambda a: f"Запоминаю: {a.get('content', '')[:80]}",
    "recall_memory": lambda _: "Проверяю память",
    "trigger_self_improvement": lambda _: "Запускаю самоулучшение через Cursor",
    "learning_stats": lambda _: "Показываю статистику обучения",
}


class Narrator:
    def __init__(self, tts: TextToSpeech) -> None:
        self.tts = tts

    def describe_action(self, tool_name: str, args: dict[str, Any]) -> str:
        formatter = ACTION_DESCRIPTIONS.get(tool_name)
        if formatter:
            return formatter(args)
        return f"Выполняю действие {tool_name}"

    def summarize_result(self, tool_name: str, result: Any) -> str:
        if isinstance(result, dict):
            if result.get("success") is False:
                return f"Ошибка: {result.get('error', 'неизвестная ошибка')}"
            if "message" in result:
                return str(result["message"])
            if tool_name == "list_directory" and "entries" in result:
                count = len(result["entries"])
                return f"Найдено элементов: {count}"
            if tool_name == "read_file" and "content" in result:
                preview = str(result["content"])[:120]
                return f"Файл прочитан. Начало: {preview}"
            if tool_name == "take_screenshot" and "text" in result:
                preview = str(result["text"])[:120]
                return f"На экране: {preview}"
            if tool_name == "check_email_config":
                return str(result.get("message", "Проверено"))
            if tool_name == "recall_memory" and "memories" in result:
                count = result.get("count", 0)
                return f"В памяти {count} записей"
            if tool_name == "learning_stats" and "stats" in result:
                s = result["stats"]
                return (
                    f"Взаимодействий: {s.get('interactions', 0)}, "
                    f"память: {s.get('memories', 0)}, ошибок: {s.get('tool_failures', 0)}"
                )
            if tool_name == "trigger_self_improvement" and "message" in result:
                return str(result["message"])[:200]
        return "Готово"

    async def announce(self, text: str) -> None:
        await self.tts.speak(text)

    async def execute_with_voice(
        self,
        tool_name: str,
        args: dict[str, Any],
        fn: Callable[[], Awaitable[Any]],
    ) -> Any:
        await self.announce(self.describe_action(tool_name, args))
        result = await fn()
        await self.announce(self.summarize_result(tool_name, result))
        return result

    async def ask_confirmation(self, tool_name: str, args: dict[str, Any]) -> None:
        description = self.describe_action(tool_name, args)
        await self.announce(f"{description}. Подтверждаете? Скажите да или нет.")

    @staticmethod
    def is_confirmation(text: str) -> bool:
        normalized = text.lower().strip()
        yes_words = {"да", "yes", "подтверждаю", "конечно", "верно", "ага", "ок", "окей"}
        return any(word in normalized for word in yes_words)

    @staticmethod
    def is_denial(text: str) -> bool:
        normalized = text.lower().strip()
        no_words = {"нет", "no", "отмена", "отменить", "не надо"}
        return any(word in normalized for word in no_words)
