from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any


def _resolve_path(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path))).resolve()


async def read_file(path: str) -> dict[str, Any]:
    try:
        target = _resolve_path(path)
        content = target.read_text(encoding="utf-8", errors="replace")
        return {"success": True, "content": content, "message": f"Файл {target.name} прочитан"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def write_file(path: str, content: str) -> dict[str, Any]:
    try:
        target = _resolve_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {"success": True, "message": f"Файл {target.name} записан"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def list_directory(path: str) -> dict[str, Any]:
    try:
        target = _resolve_path(path)
        entries = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        items = [
            {"name": entry.name, "type": "dir" if entry.is_dir() else "file"}
            for entry in entries
        ]
        return {"success": True, "entries": items, "message": f"В папке {target.name} {len(items)} элементов"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def delete_file(path: str) -> dict[str, Any]:
    try:
        target = _resolve_path(path)
        target.unlink(missing_ok=False)
        return {"success": True, "message": f"Файл {target.name} удалён"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def delete_directory(path: str) -> dict[str, Any]:
    try:
        target = _resolve_path(path)
        shutil.rmtree(target)
        return {"success": True, "message": f"Папка {target.name} удалена"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def move_path(source: str, destination: str) -> dict[str, Any]:
    try:
        src = _resolve_path(source)
        dst = _resolve_path(destination)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return {"success": True, "message": f"Перемещено в {dst}"}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
