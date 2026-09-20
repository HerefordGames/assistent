from __future__ import annotations

from typing import Any

from assistant.learning.service import LearningService

_service: LearningService | None = None


def set_learning_service(service: LearningService) -> None:
    global _service
    _service = service


def _require_service() -> LearningService:
    if _service is None:
        raise RuntimeError("LearningService not initialized")
    return _service


async def remember_fact(content: str, category: str = "note") -> dict[str, Any]:
    return _require_service().remember(content, category)


async def recall_memory(limit: int = 10) -> dict[str, Any]:
    return _require_service().recall(limit)


async def trigger_self_improvement() -> dict[str, Any]:
    return await _require_service().trigger_improvement()


async def learning_stats() -> dict[str, Any]:
    return _require_service().get_stats()


async def forget_fact(query: str) -> dict[str, Any]:
    deleted = _require_service().memory.delete_memory(query)
    if deleted <= 0:
        return {"success": False, "error": f"Ничего не нашёл по «{query}»"}
    return {"success": True, "message": f"Забыл записей: {deleted}", "deleted": deleted}
