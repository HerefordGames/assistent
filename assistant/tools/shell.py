from __future__ import annotations

import asyncio
import subprocess
from typing import Any


async def run_shell(command: str, timeout: int = 30) -> dict[str, Any]:
    try:
        completed = await asyncio.to_thread(
            subprocess.run,
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        output = (completed.stdout or "") + (completed.stderr or "")
        output = output.strip() or "Команда выполнена без вывода"
        return {
            "success": completed.returncode == 0,
            "output": output,
            "message": output[:200],
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Превышено время ожидания команды"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
