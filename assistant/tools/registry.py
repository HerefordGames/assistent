from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from assistant.tools import apps, email, filesystem, input_control, screen, shell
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
        "name": "send_email",
        "description": (
            "Отправить email письмо через SMTP (Яндекс и др.). "
            "Требует SMTP_USER и SMTP_PASSWORD в .env. "
            "Перед первой отправкой можно вызвать check_email_config."
        ),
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
        "name": "check_email_config",
        "description": "Проверить, настроена ли отправка email (SMTP в .env)",
        "parameters": {"type": "object", "properties": {}},
    },
]

LEARNING_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "remember_fact",
        "description": "Запомнить факт, предпочтение или инструкцию пользователя для будущих диалогов",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Что запомнить"},
                "category": {
                    "type": "string",
                    "description": "Категория: note, preference, lesson",
                    "default": "note",
                },
            },
            "required": ["content"],
        },
    },
    {
        "name": "recall_memory",
        "description": "Показать сохранённые факты и память ассистента",
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Сколько записей показать", "default": 10},
            },
        },
    },
    {
        "name": "trigger_self_improvement",
        "description": "Запустить самоулучшение: анализ журнала и правки кода через Cursor",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "learning_stats",
        "description": "Статистика самообучения: взаимодействия, ошибки, память",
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
