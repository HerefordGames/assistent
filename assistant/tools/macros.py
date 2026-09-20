from __future__ import annotations

import json
import re
from typing import Any

SAVE_MACRO = re.compile(
    r"^(?:сохрани|запомни)\s+навык\s+(.+?)\s*:\s*(.+)$",
    re.IGNORECASE | re.DOTALL,
)
RUN_MACRO = re.compile(
    r"^(?:запусти|выполни|открой)\s+навык\s+(.+)$",
    re.IGNORECASE,
)
LIST_MACROS = re.compile(r"^(?:какие\s+навыки|список\s+навыков|покажи\s+навыки)", re.I)


def parse_save_macro(text: str) -> dict[str, str] | None:
    match = SAVE_MACRO.match(text.strip())
    if not match:
        return None
    return {"name": match.group(1).strip(" «»\""), "description": match.group(2).strip()}


def parse_run_macro(text: str) -> str | None:
    match = RUN_MACRO.match(text.strip())
    if not match:
        return None
    return match.group(1).strip(" «».!")


def parse_list_macros(text: str) -> bool:
    return bool(LIST_MACROS.match(text.strip()))


async def save_macro(name: str, steps: list[dict[str, Any]] | None = None, description: str = "") -> dict[str, Any]:
    from assistant.learning.tools import _require_service

    name = (name or "").strip()
    if not name:
        return {"success": False, "error": "Укажите имя навыка"}
    payload = steps or [{"type": "note", "text": description or name}]
    mid = _require_service().memory.upsert_macro(name, payload, description)
    return {
        "success": True,
        "id": mid,
        "message": f"Навык «{name}» сохранён",
    }


async def list_macros() -> dict[str, Any]:
    from assistant.learning.tools import _require_service

    items = _require_service().memory.list_macros()
    names = [m["name"] for m in items]
    return {
        "success": True,
        "macros": items,
        "count": len(items),
        "message": ("Навыки: " + ", ".join(names)) if names else "Навыков пока нет",
    }


async def run_macro(name: str) -> dict[str, Any]:
    """Return macro steps for the orchestrator to execute."""
    from assistant.learning.tools import _require_service

    macro = _require_service().memory.get_macro(name.strip())
    if not macro:
        return {"success": False, "error": f"Навык «{name}» не найден"}
    return {
        "success": True,
        "name": macro["name"],
        "steps": macro["steps"],
        "description": macro.get("description") or "",
        "message": f"Запускаю навык «{macro['name']}»",
    }


async def delete_macro(name: str) -> dict[str, Any]:
    from assistant.learning.tools import _require_service

    ok = _require_service().memory.delete_macro(name.strip())
    if not ok:
        return {"success": False, "error": f"Навык «{name}» не найден"}
    return {"success": True, "message": f"Навык «{name}» удалён"}
