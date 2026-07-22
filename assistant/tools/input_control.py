from __future__ import annotations

import asyncio
from typing import Any

import pyautogui

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05


async def type_text(text: str) -> dict[str, Any]:
    try:
        await asyncio.to_thread(pyautogui.write, text, interval=0.02)
        return {"success": True, "message": "Текст напечатан"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def press_key(key: str) -> dict[str, Any]:
    try:
        await asyncio.to_thread(pyautogui.press, key)
        return {"success": True, "message": f"Клавиша {key} нажата"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
