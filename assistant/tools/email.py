"""Email sending tool via SMTP."""

from __future__ import annotations

import os
from email.message import EmailMessage
from typing import Any

import aiosmtplib

from .base import BaseTool, ToolResult


class EmailTool(BaseTool):
    name = "send_email"
    description = (
        "Отправить электронное письмо. Используй, когда пользователь просит написать или отправить email."
    )

    def __init__(self, config: dict[str, Any]) -> None:
        self.cfg = config.get("email", {})

    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Адрес получателя"},
                "subject": {"type": "string", "description": "Тема письма"},
                "body": {"type": "string", "description": "Текст письма"},
            },
            "required": ["to", "subject", "body"],
        }

    async def run(self, **kwargs: Any) -> ToolResult:
        to_addr = kwargs.get("to", "").strip()
        subject = kwargs.get("subject", "").strip()
        body = kwargs.get("body", "").strip()

        if not to_addr or not subject:
            return ToolResult(
                success=False,
                message="Нужны получатель и тема письма. Скажи, кому отправить и о чём.",
            )

        user = os.environ.get("ASSISTANT_EMAIL_USER") or self.cfg.get("username", "")
        password = os.environ.get("ASSISTANT_EMAIL_PASSWORD") or self.cfg.get("password", "")
        if not user or not password:
            return ToolResult(
                success=False,
                message=(
                    "Почта не настроена. Задай переменные ASSISTANT_EMAIL_USER "
                    "и ASSISTANT_EMAIL_PASSWORD или укажи их в config.yaml."
                ),
            )

        msg = EmailMessage()
        msg["From"] = self.cfg.get("default_from") or user
        msg["To"] = to_addr
        msg["Subject"] = subject
        msg.set_content(body or "(пустое сообщение)")

        host = self.cfg.get("smtp_host", "smtp.gmail.com")
        port = int(self.cfg.get("smtp_port", 587))
        use_tls = bool(self.cfg.get("use_tls", True))

        try:
            await aiosmtplib.send(
                msg,
                hostname=host,
                port=port,
                username=user,
                password=password,
                start_tls=use_tls,
            )
            return ToolResult(
                success=True,
                message=f"Письмо отправлено на {to_addr}.",
                data={"to": to_addr, "subject": subject},
            )
        except Exception as exc:
            return ToolResult(success=False, message=f"Не удалось отправить письмо: {exc}")
