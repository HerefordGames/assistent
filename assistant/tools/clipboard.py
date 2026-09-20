from __future__ import annotations

import asyncio
from typing import Any


async def get_clipboard() -> dict[str, Any]:
    try:
        import pyperclip
    except ImportError:
        return {
            "success": False,
            "error": "Установите pyperclip: pip install pyperclip",
        }
    try:
        text = await asyncio.to_thread(pyperclip.paste)
        preview = (text or "")[:300]
        return {
            "success": True,
            "content": text or "",
            "message": f"В буфере: {preview}" if preview else "Буфер пуст",
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def set_clipboard(text: str) -> dict[str, Any]:
    try:
        import pyperclip
    except ImportError:
        return {
            "success": False,
            "error": "Установите pyperclip: pip install pyperclip",
        }
    try:
        await asyncio.to_thread(pyperclip.copy, text or "")
        return {"success": True, "message": "Скопировано в буфер обмена"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
