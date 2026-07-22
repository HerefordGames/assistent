from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from assistant.tools import (
    apps,
    clipboard,
    email,
    filesystem,
    input_control,
    macros,
    reminders,
    screen,
    shell,
    windows_ui,
)
from assistant.learning import tools as learning_tools

ToolHandler = Callable[..., Awaitable[dict[str, Any]]]


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "run_shell",
        "description": "Выполнить PowerShell команду на компьютере",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "PowerShell команда"},
            },
            "required": ["command"],
        },
    },
    {
        "name": "read_file",
        "description": "Прочитать текстовый файл",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Путь к файлу"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Записать текст в файл",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "list_directory",
        "description": "Показать содержимое папки",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "delete_file",
        "description": "Удалить файл",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "delete_directory",
        "description": "Удалить папку",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "move_path",
        "description": "Переместить файл или папку",
        "parameters": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "destination": {"type": "string"},
            },
            "required": ["source", "destination"],
        },
    },
    {
        "name": "launch_app",
        "description": "Запустить приложение",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "path": {"type": "string"},
            },
        },
    },
    {
        "name": "close_app",
        "description": "Закрыть приложение по имени процесса",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "type_text",
        "description": "Напечатать текст в активном окне",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "press_key",
        "description": "Нажать клавишу",
        "parameters": {
            "type": "object",
            "properties": {
                "key": {"type": "string"},
            },
            "required": ["key"],
        },
    },
    {
        "name": "take_screenshot",
        "description": "Сделать скриншот и распознать текст на экране",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "web_search",
        "description": "Открыть поиск в браузере",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "check_email_config",
        "description": "Проверить, настроена ли отправка email (SMTP в .env)",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "send_email",
        "description": "Отправить email письмо",
        "parameters": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Адрес получателя"},
                "subject": {"type": "string", "description": "Тема письма"},
                "body": {"type": "string", "description": "Текст письма"},
                "attachment_path": {
                    "type": "string",
                    "description": "Путь к файлу-вложению (необязательно)",
                },
            },
            "required": ["to", "body"],
        },
    },
    {
        "name": "create_reminder",
        "description": "Создать голосовое напоминание через N минут",
        "parameters": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "minutes": {"type": "integer", "default": 5},
            },
            "required": ["message"],
        },
    },
    {
        "name": "list_reminders",
        "description": "Показать активные напоминания",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "cancel_reminder",
        "description": "Отменить напоминание по id",
        "parameters": {
            "type": "object",
            "properties": {"reminder_id": {"type": "integer"}},
            "required": ["reminder_id"],
        },
    },
    {
        "name": "get_active_window",
        "description": "Узнать заголовок активного окна",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "list_windows",
        "description": "Список открытых окон",
        "parameters": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 20}},
        },
    },
    {
        "name": "focus_window",
        "description": "Переключить фокус на окно по части заголовка",
        "parameters": {
            "type": "object",
            "properties": {"title": {"type": "string"}},
            "required": ["title"],
        },
    },
    {
        "name": "click_screen",
        "description": "Клик мышью по координатам экрана",
        "parameters": {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "button": {"type": "string", "default": "left"},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "get_clipboard",
        "description": "Прочитать текст из буфера обмена",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "set_clipboard",
        "description": "Записать текст в буфер обмена",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "save_macro",
        "description": "Сохранить голосовой навык (макрос) по имени",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string"},
                "steps": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Шаги: [{tool, arguments}] или [{type:note,text}]",
                },
            },
            "required": ["name"],
        },
    },
    {
        "name": "list_macros",
        "description": "Список сохранённых навыков",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "run_macro",
        "description": "Запустить сохранённый навык по имени",
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
    },
    {
        "name": "delete_macro",
        "description": "Удалить навык по имени",
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
    },
    {
        "name": "forget_fact",
        "description": "Забыть сохранённые факты, содержащие указанный текст",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
]

LEARNING_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "remember_fact",
        "description": "Запомнить факт, предпочтение или инструкцию пользователя",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "category": {"type": "string", "default": "note"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "recall_memory",
        "description": "Показать сохранённые факты",
        "parameters": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 10}},
        },
    },
    {
        "name": "trigger_self_improvement",
        "description": "Запустить самоулучшение через Cursor",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "learning_stats",
        "description": "Статистика самообучения",
        "parameters": {"type": "object", "properties": {}},
    },
]


TOOL_HANDLERS: dict[str, ToolHandler] = {
    "run_shell": shell.run_shell,
    "read_file": filesystem.read_file,
    "write_file": filesystem.write_file,
    "list_directory": filesystem.list_directory,
    "delete_file": filesystem.delete_file,
    "delete_directory": filesystem.delete_directory,
    "move_path": filesystem.move_path,
    "launch_app": apps.launch_app,
    "close_app": apps.close_app,
    "type_text": input_control.type_text,
    "press_key": input_control.press_key,
    "take_screenshot": screen.take_screenshot,
    "web_search": screen.web_search,
    "send_email": email.send_email,
    "check_email_config": email.check_email_config,
    "create_reminder": reminders.create_reminder,
    "list_reminders": reminders.list_reminders,
    "cancel_reminder": reminders.cancel_reminder,
    "get_active_window": windows_ui.get_active_window,
    "list_windows": windows_ui.list_windows,
    "focus_window": windows_ui.focus_window,
    "click_screen": windows_ui.click_screen,
    "get_clipboard": clipboard.get_clipboard,
    "set_clipboard": clipboard.set_clipboard,
    "save_macro": macros.save_macro,
    "list_macros": macros.list_macros,
    "run_macro": macros.run_macro,
    "delete_macro": macros.delete_macro,
    "forget_fact": learning_tools.forget_fact,
}

LEARNING_TOOL_HANDLERS: dict[str, ToolHandler] = {
    "remember_fact": learning_tools.remember_fact,
    "recall_memory": learning_tools.recall_memory,
    "trigger_self_improvement": learning_tools.trigger_self_improvement,
    "learning_stats": learning_tools.learning_stats,
}


class ToolRegistry:
    def __init__(
        self,
        destructive_tools: list[str] | None = None,
        include_learning: bool = True,
    ) -> None:
        self.destructive_tools = set(destructive_tools or [])
        self.include_learning = include_learning

    def get_definitions(self) -> list[dict[str, Any]]:
        if self.include_learning:
            return TOOL_DEFINITIONS + LEARNING_TOOL_DEFINITIONS
        return TOOL_DEFINITIONS

    def is_destructive(self, tool_name: str) -> bool:
        return tool_name in self.destructive_tools

    async def execute(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        handler = TOOL_HANDLERS.get(tool_name)
        if handler is None and self.include_learning:
            handler = LEARNING_TOOL_HANDLERS.get(tool_name)
        if handler is None:
            return {"success": False, "error": f"Неизвестный инструмент: {tool_name}"}
        return await handler(**arguments)

    @staticmethod
    def serialize_result(result: Any) -> str:
        return json.dumps(result, ensure_ascii=False)
