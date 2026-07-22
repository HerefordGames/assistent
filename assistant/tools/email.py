from __future__ import annotations

import asyncio
import os
import smtplib
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any


def _smtp_settings() -> dict[str, Any]:
    return {
        "host": os.getenv("SMTP_HOST", "smtp.yandex.ru"),
        "port": int(os.getenv("SMTP_PORT", "465")),
        "user": os.getenv("SMTP_USER", ""),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "use_ssl": os.getenv("SMTP_USE_SSL", "true").lower() in ("1", "true", "yes"),
    }


def _send_sync(
    to: str,
    subject: str,
    body: str,
    attachment_path: str = "",
) -> dict[str, Any]:
    settings = _smtp_settings()
    user = settings["user"]
    password = settings["password"]

    if not user or not password:
        return {
            "success": False,
            "error": (
                "Почта не настроена. Укажите SMTP_USER и SMTP_PASSWORD в .env "
                "(для Яндекса — пароль приложения)."
            ),
        }

    msg = MIMEMultipart()
    msg["From"] = user
    msg["To"] = to
    msg["Subject"] = subject or "Сообщение от ассистента"
    msg.attach(MIMEText(body or "", "plain", "utf-8"))

    if attachment_path:
        path = Path(attachment_path).expanduser()
        if not path.is_file():
            return {"success": False, "error": f"Вложение не найдено: {path}"}
        part = MIMEBase("application", "octet-stream")
        part.set_payload(path.read_bytes())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f'attachment; filename="{path.name}"')
        msg.attach(part)

    host = settings["host"]
    port = settings["port"]
    use_ssl = settings["use_ssl"] or port == 465

    if use_ssl:
        server = smtplib.SMTP_SSL(host, port, timeout=60)
    else:
        server = smtplib.SMTP(host, port, timeout=60)
        server.starttls()

    with server:
        server.login(user, password)
        server.sendmail(user, [to], msg.as_string())

    return {
        "success": True,
        "message": f"Письмо отправлено на {to}",
    }


async def send_email(
    to: str,
    subject: str = "",
    body: str = "",
    attachment_path: str = "",
) -> dict[str, Any]:
    try:
        return await asyncio.to_thread(_send_sync, to, subject, body, attachment_path)
    except smtplib.SMTPAuthenticationError:
        return {
            "success": False,
            "error": (
                "Ошибка входа в SMTP. Проверьте SMTP_USER и пароль приложения в .env."
            ),
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def check_email_config() -> dict[str, Any]:
    settings = _smtp_settings()
    user = settings["user"]
    password = settings["password"]
    if not user or not password:
        return {
            "success": True,
            "configured": False,
            "message": (
                "Почта не настроена. Укажите SMTP_USER и SMTP_PASSWORD в .env "
                "(для Яндекса — пароль приложения)."
            ),
        }
    return {
        "success": True,
        "configured": True,
        "message": f"Почта настроена: {user} через {settings['host']}:{settings['port']}",
        "host": settings["host"],
        "port": settings["port"],
        "user": user,
    }
