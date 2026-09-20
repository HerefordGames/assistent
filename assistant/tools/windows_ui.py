from __future__ import annotations

import asyncio
import logging
from typing import Any

import pyautogui
import psutil

logger = logging.getLogger(__name__)

try:
    import pygetwindow as gw  # type: ignore
except ImportError:
    gw = None

try:
    import win32gui  # type: ignore
except ImportError:
    win32gui = None


def _active_title_win32() -> str:
    if win32gui is None:
        return ""
    hwnd = win32gui.GetForegroundWindow()
    return win32gui.GetWindowText(hwnd) or ""


def _list_titles() -> list[str]:
    titles: list[str] = []
    if gw is not None:
        try:
            for w in gw.getAllWindows():
                title = (w.title or "").strip()
                if title:
                    titles.append(title)
            return titles
        except Exception:
            logger.exception("pygetwindow list failed")
    if win32gui is not None:
        def _enum(hwnd: int, acc: list[str]) -> None:
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                if title:
                    acc.append(title)

        win32gui.EnumWindows(_enum, titles)
        return titles
    # Fallback: process names
    for proc in psutil.process_iter(["name"]):
        name = (proc.info.get("name") or "").strip()
        if name:
            titles.append(name)
    return sorted(set(titles))


async def get_active_window() -> dict[str, Any]:
    title = ""
    try:
        if gw is not None:
            w = gw.getActiveWindow()
            title = (w.title if w else "") or ""
        if not title:
            title = await asyncio.to_thread(_active_title_win32)
    except Exception as exc:
        return {"success": False, "error": str(exc)}
    return {
        "success": True,
        "title": title or "(без заголовка)",
        "message": f"Активное окно: {title or 'не определено'}",
    }


async def list_windows(limit: int = 20) -> dict[str, Any]:
    try:
        titles = await asyncio.to_thread(_list_titles)
        titles = titles[: max(1, min(limit, 50))]
        return {
            "success": True,
            "windows": titles,
            "count": len(titles),
            "message": f"Открыто окон: {len(titles)}",
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def focus_window(title: str) -> dict[str, Any]:
    needle = (title or "").strip().lower()
    if not needle:
        return {"success": False, "error": "Укажите часть заголовка окна"}
    try:
        if gw is not None:
            matches = [w for w in gw.getAllWindows() if needle in (w.title or "").lower()]
            if not matches:
                return {"success": False, "error": f"Окно не найдено: {title}"}
            win = matches[0]
            if win.isMinimized:
                win.restore()
            win.activate()
            return {"success": True, "message": f"Фокус на «{win.title}»"}
        if win32gui is not None:
            found: list[int] = []

            def _enum(hwnd: int, _: None) -> None:
                if win32gui.IsWindowVisible(hwnd):
                    text = win32gui.GetWindowText(hwnd)
                    if needle in text.lower():
                        found.append(hwnd)

            win32gui.EnumWindows(_enum, None)
            if not found:
                return {"success": False, "error": f"Окно не найдено: {title}"}
            win32gui.SetForegroundWindow(found[0])
            return {
                "success": True,
                "message": f"Фокус на «{win32gui.GetWindowText(found[0])}»",
            }
        return {
            "success": False,
            "error": "Нужен pygetwindow или pywin32 для управления окнами",
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def click_screen(x: int, y: int, button: str = "left") -> dict[str, Any]:
    try:
        await asyncio.to_thread(pyautogui.click, int(x), int(y), button=button)
        return {"success": True, "message": f"Клик ({button}) в {x},{y}"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def type_in_active_window(text: str) -> dict[str, Any]:
    try:
        await asyncio.to_thread(pyautogui.write, text, interval=0.02)
        return {"success": True, "message": "Текст введён в активное окно"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
