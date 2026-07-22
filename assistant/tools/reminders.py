from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone
from typing import Any

_DURATION = re.compile(
    r"(?:напомни(?:ть)?\s+)?через\s+"
    r"(?:(?P<hours>\d+)\s*(?:час(?:а|ов)?|ч))?\s*"
    r"(?:(?P<minutes>\d+)\s*(?:минут(?:у|ы)?|мин|м))?\s*"
    r"(?:(?P<seconds>\d+)\s*(?:секунд(?:у|ы)?|сек|с))?",
    re.IGNORECASE,
)

_REMIND_PREFIX = re.compile(
    r"^(?:напомни(?:ть)?(?:\s+мне)?(?:\s+через[^,.:]+)?[,:]?\s*)",
    re.IGNORECASE,
)


def parse_reminder_command(text: str) -> dict[str, Any] | None:
    """Parse 'напомни через 5 минут купить молоко'."""
    raw = text.strip()
    lower = raw.lower()
    if "напомн" not in lower:
        return None

    minutes = 0
    if "полчаса" in lower or "пол часа" in lower:
        minutes = 30
        message = re.sub(
            r"напомни(?:ть)?(?:\s+мне)?\s+через\s+пол\s*часа[,:]?\s*",
            "",
            raw,
            flags=re.IGNORECASE,
        ).strip(" .")
    else:
        match = _DURATION.search(raw)
        if not match:
            if lower.startswith("напомни"):
                minutes = 5
                message = _REMIND_PREFIX.sub("", raw).strip(" .")
            else:
                return None
        else:
            hours = int(match.group("hours") or 0)
            mins = int(match.group("minutes") or 0)
            secs = int(match.group("seconds") or 0)
            minutes = hours * 60 + mins
            if secs and not minutes:
                minutes = max(1, (secs + 59) // 60)
            if minutes <= 0:
                minutes = 5
            message = raw[match.end() :].strip(" ,.:—-")
            message = _REMIND_PREFIX.sub("", message).strip(" .")

    if not message:
        message = "Напоминание"
    due = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return {
        "message": message,
        "minutes": minutes,
        "due_at": due.isoformat(),
    }


async def create_reminder(message: str, minutes: int = 5) -> dict[str, Any]:
    from assistant.learning.tools import _require_service

    minutes = max(1, int(minutes))
    due = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    rid = _require_service().memory.add_reminder(message, due.isoformat())
    return {
        "success": True,
        "id": rid,
        "message": f"Напомню через {minutes} мин: {message}",
        "due_at": due.isoformat(),
    }


async def list_reminders() -> dict[str, Any]:
    from assistant.learning.tools import _require_service

    items = _require_service().memory.get_pending_reminders()
    return {
        "success": True,
        "reminders": items,
        "count": len(items),
        "message": f"Активных напоминаний: {len(items)}",
    }


async def cancel_reminder(reminder_id: int) -> dict[str, Any]:
    from assistant.learning.tools import _require_service

    ok = _require_service().memory.cancel_reminder(int(reminder_id))
    if not ok:
        return {"success": False, "error": f"Напоминание {reminder_id} не найдено"}
    return {"success": True, "message": f"Напоминание {reminder_id} отменено"}


class ReminderScheduler:
    """Background poller for due reminders."""

    def __init__(self, memory: Any, announce: Any) -> None:
        self.memory = memory
        self.announce = announce
        self._task: asyncio.Task | None = None
        self._running = False

    def start(self) -> None:
        if self._task is None:
            self._running = True
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        while self._running:
            try:
                due = self.memory.pop_due_reminders()
                for item in due:
                    await self.announce(f"Напоминание: {item['message']}")
            except Exception:
                pass
            await asyncio.sleep(15)
