from __future__ import annotations

import asyncio
import os
import subprocess
from typing import Any

import psutil


COMMON_APPS: dict[str, str] = {
    "chrome": "chrome",
    "блокнот": "notepad",
    "notepad": "notepad",
    "калькулятор": "calc",
    "calc": "calc",
    "проводник": "explorer",
    "explorer": "explorer",
    "telegram": "telegram",
    "edge": "msedge",
    "firefox": "firefox",
}


async def launch_app(name: str = "", path: str = "") -> dict[str, Any]:
    try:
        if path:
            target = path
        else:
            key = name.lower().strip()
            target = COMMON_APPS.get(key, name)

        if os.path.isfile(target):
            subprocess.Popen([target], shell=False)
        else:
            subprocess.Popen(f"start {target}", shell=True)

        await asyncio.sleep(0.5)
        label = name or path or target
        return {"success": True, "message": f"Приложение {label} запущено"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def close_app(name: str) -> dict[str, Any]:
    try:
        key = name.lower().strip()
        closed = 0
        for proc in psutil.process_iter(["name", "pid"]):
            proc_name = (proc.info.get("name") or "").lower()
            if key in proc_name:
                proc.terminate()
                closed += 1

        if closed == 0:
            return {"success": False, "error": f"Процесс {name} не найден"}

        return {"success": True, "message": f"Закрыто процессов: {closed}"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
