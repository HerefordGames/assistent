from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any

import pyautogui

try:
    import pytesseract
    from PIL import Image

    HAS_OCR = True
except ImportError:
    HAS_OCR = False


async def take_screenshot() -> dict[str, Any]:
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            path = Path(tmp.name)

        screenshot = await asyncio.to_thread(pyautogui.screenshot)
        screenshot.save(path)

        text = ""
        if HAS_OCR:
            text = await asyncio.to_thread(pytesseract.image_to_string, Image.open(path), lang="rus+eng")

        path.unlink(missing_ok=True)
        message = text.strip()[:200] if text.strip() else "Скриншот сделан, текст на экране не распознан"
        return {"success": True, "text": text.strip(), "message": message}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def web_search(query: str) -> dict[str, Any]:
    try:
        import urllib.parse
        import webbrowser

        url = "https://www.google.com/search?q=" + urllib.parse.quote(query)
        webbrowser.open(url)
        return {"success": True, "message": f"Открыт поиск: {query}"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
