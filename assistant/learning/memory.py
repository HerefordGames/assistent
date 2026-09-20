from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class MemoryEntry:
    id: int
    content: str
    category: str
    created_at: str


@dataclass
class InteractionRecord:
    id: int
    user_text: str
    assistant_response: str
    success: bool
    error: str | None
    created_at: str


class LearningMemory:
    """Persistent SQLite store for interactions, corrections, and learned facts."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_text TEXT NOT NULL,
                    assistant_response TEXT DEFAULT '',
                    success INTEGER NOT NULL DEFAULT 1,
                    error TEXT,
                    tool_calls_json TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tool_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    interaction_id INTEGER,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (interaction_id) REFERENCES interactions(id)
                );

                CREATE TABLE IF NOT EXISTS corrections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_text TEXT NOT NULL,
                    previous_context TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'note',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reflections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    context_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS improvements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'proposed',
                    cursor_run_id TEXT,
                    result_summary TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS feature_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_text TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message TEXT NOT NULL,
                    due_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS macros (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT DEFAULT '',
                    steps_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def log_interaction(
        self,
        user_text: str,
        assistant_response: str = "",
        success: bool = True,
        error: str | None = None,
        tool_calls: list[dict[str, Any]] | None = None,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO interactions
                (user_text, assistant_response, success, error, tool_calls_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    user_text,
                    assistant_response,
                    int(success),
                    error,
                    json.dumps(tool_calls or [], ensure_ascii=False),
                    _utcnow(),
                ),
            )
            return int(cur.lastrowid)

    def update_interaction(
        self,
        interaction_id: int,
        assistant_response: str = "",
        success: bool = True,
        error: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE interactions
                SET assistant_response = ?, success = ?, error = ?
                WHERE id = ?
                """,
                (assistant_response, int(success), error, interaction_id),
            )

    def log_tool_result(
        self,
        interaction_id: int | None,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        success = result.get("success", True) is not False
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tool_results
                (interaction_id, tool_name, arguments_json, result_json, success, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    interaction_id,
                    tool_name,
                    json.dumps(arguments, ensure_ascii=False),
                    json.dumps(result, ensure_ascii=False),
                    int(success),
                    _utcnow(),
                ),
            )

    def log_correction(self, user_text: str, previous_context: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO corrections (user_text, previous_context, created_at)
                VALUES (?, ?, ?)
                """,
                (user_text, previous_context, _utcnow()),
            )

    def add_memory(self, content: str, category: str = "note") -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO memories (content, category, created_at)
                VALUES (?, ?, ?)
                """,
                (content, category, _utcnow()),
            )
            return int(cur.lastrowid)

    def get_memories(self, limit: int = 20, category: str | None = None) -> list[MemoryEntry]:
        with self._connect() as conn:
            if category:
                rows = conn.execute(
                    """
                    SELECT id, content, category, created_at
                    FROM memories WHERE category = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (category, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, content, category, created_at
                    FROM memories ORDER BY id DESC LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [
            MemoryEntry(
                id=row["id"],
                content=row["content"],
                category=row["category"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def delete_memory(self, query: str) -> int:
        """Delete memories whose content contains query. Returns deleted count."""
        needle = (query or "").strip()
        if not needle:
            return 0
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM memories WHERE lower(content) LIKE ?",
                (f"%{needle.lower()}%",),
            )
            return int(cur.rowcount or 0)

    def count_similar_interactions(self, fragment: str, limit: int = 50) -> int:
        frag = (fragment or "").strip().lower()
        if len(frag) < 4:
            return 0
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT user_text FROM interactions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return sum(1 for r in rows if frag in (r["user_text"] or "").lower())

    def add_reminder(self, message: str, due_at: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO reminders (message, due_at, status, created_at)
                VALUES (?, ?, 'pending', ?)
                """,
                (message, due_at, _utcnow()),
            )
            return int(cur.lastrowid)

    def get_pending_reminders(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, message, due_at, status, created_at
                FROM reminders WHERE status = 'pending'
                ORDER BY due_at ASC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def pop_due_reminders(self) -> list[dict[str, Any]]:
        now = _utcnow()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, message, due_at FROM reminders
                WHERE status = 'pending' AND due_at <= ?
                ORDER BY due_at ASC
                """,
                (now,),
            ).fetchall()
            due = [dict(r) for r in rows]
            for item in due:
                conn.execute(
                    "UPDATE reminders SET status = 'done' WHERE id = ?",
                    (item["id"],),
                )
        return due

    def cancel_reminder(self, reminder_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE reminders SET status = 'cancelled' WHERE id = ? AND status = 'pending'",
                (reminder_id,),
            )
            return cur.rowcount > 0

    def upsert_macro(
        self,
        name: str,
        steps: list[dict[str, Any]],
        description: str = "",
    ) -> int:
        payload = json.dumps(steps, ensure_ascii=False)
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM macros WHERE lower(name) = lower(?)",
                (name,),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE macros SET description = ?, steps_json = ? WHERE id = ?
                    """,
                    (description, payload, existing["id"]),
                )
                return int(existing["id"])
            cur = conn.execute(
                """
                INSERT INTO macros (name, description, steps_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (name, description, payload, _utcnow()),
            )
            return int(cur.lastrowid)

    def list_macros(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, description, steps_json, created_at FROM macros ORDER BY name"
            ).fetchall()
        result = []
        for r in rows:
            try:
                steps = json.loads(r["steps_json"] or "[]")
            except json.JSONDecodeError:
                steps = []
            result.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "description": r["description"],
                    "steps": steps,
                    "created_at": r["created_at"],
                }
            )
        return result

    def get_macro(self, name: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, name, description, steps_json, created_at
                FROM macros WHERE lower(name) = lower(?)
                """,
                (name,),
            ).fetchone()
        if not row:
            return None
        try:
            steps = json.loads(row["steps_json"] or "[]")
        except json.JSONDecodeError:
            steps = []
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "steps": steps,
            "created_at": row["created_at"],
        }

    def delete_macro(self, name: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM macros WHERE lower(name) = lower(?)",
                (name,),
            )
            return cur.rowcount > 0

    def log_reflection(self, kind: str, summary: str, context: dict[str, Any] | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO reflections (kind, summary, context_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (kind, summary, json.dumps(context or {}, ensure_ascii=False), _utcnow()),
            )

    def log_improvement(
        self,
        description: str,
        status: str = "proposed",
        cursor_run_id: str | None = None,
        result_summary: str | None = None,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO improvements
                (description, status, cursor_run_id, result_summary, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (description, status, cursor_run_id, result_summary, _utcnow()),
            )
            return int(cur.lastrowid)

    def update_improvement(
        self,
        improvement_id: int,
        status: str,
        cursor_run_id: str | None = None,
        result_summary: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE improvements
                SET status = ?, cursor_run_id = COALESCE(?, cursor_run_id),
                    result_summary = COALESCE(?, result_summary)
                WHERE id = ?
                """,
                (status, cursor_run_id, result_summary, improvement_id),
            )

    def get_recent_interactions(self, limit: int = 20) -> list[InteractionRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, user_text, assistant_response, success, error, created_at
                FROM interactions ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            InteractionRecord(
                id=row["id"],
                user_text=row["user_text"],
                assistant_response=row["assistant_response"],
                success=bool(row["success"]),
                error=row["error"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def get_failed_tools(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT tool_name, arguments_json, result_json, created_at
                FROM tool_results WHERE success = 0
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "tool_name": row["tool_name"],
                "arguments": json.loads(row["arguments_json"]),
                "result": json.loads(row["result_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def get_recent_corrections(self, limit: int = 20) -> list[dict[str, str]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_text, previous_context, created_at
                FROM corrections ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "user_text": row["user_text"],
                "previous_context": row["previous_context"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def log_feature_request(self, user_text: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO feature_requests (user_text, status, created_at)
                VALUES (?, 'pending', ?)
                """,
                (user_text, _utcnow()),
            )
            return int(cur.lastrowid)

    def get_pending_feature_requests(self, limit: int = 20) -> list[dict[str, str]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_text, created_at FROM feature_requests
                WHERE status = 'pending' ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [{"user_text": row["user_text"], "created_at": row["created_at"]} for row in rows]

    def mark_feature_requests_processed(self) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE feature_requests SET status = 'processed' WHERE status = 'pending'"
            )

    def count_interactions_since_improvement(self) -> int:
        with self._connect() as conn:
            last = conn.execute(
                "SELECT created_at FROM improvements ORDER BY id DESC LIMIT 1"
            ).fetchone()
            since = last["created_at"] if last else "1970-01-01T00:00:00+00:00"
            return conn.execute(
                "SELECT COUNT(*) AS c FROM interactions WHERE created_at > ?",
                (since,),
            ).fetchone()["c"]

    def count_pending_features(self) -> int:
        with self._connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) AS c FROM feature_requests WHERE status = 'pending'"
            ).fetchone()["c"]

    def count_since_improvement(self) -> dict[str, int]:
        with self._connect() as conn:
            last = conn.execute(
                "SELECT created_at FROM improvements ORDER BY id DESC LIMIT 1"
            ).fetchone()
            since = last["created_at"] if last else "1970-01-01T00:00:00+00:00"

            failures = conn.execute(
                "SELECT COUNT(*) AS c FROM tool_results WHERE success = 0 AND created_at > ?",
                (since,),
            ).fetchone()["c"]
            corrections = conn.execute(
                "SELECT COUNT(*) AS c FROM corrections WHERE created_at > ?",
                (since,),
            ).fetchone()["c"]
            failed_interactions = conn.execute(
                "SELECT COUNT(*) AS c FROM interactions WHERE success = 0 AND created_at > ?",
                (since,),
            ).fetchone()["c"]
        return {
            "tool_failures": failures,
            "corrections": corrections,
            "failed_interactions": failed_interactions,
            "total_issues": failures + corrections + failed_interactions,
        }

    def get_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            return {
                "interactions": conn.execute("SELECT COUNT(*) AS c FROM interactions").fetchone()["c"],
                "memories": conn.execute("SELECT COUNT(*) AS c FROM memories").fetchone()["c"],
                "corrections": conn.execute("SELECT COUNT(*) AS c FROM corrections").fetchone()["c"],
                "tool_failures": conn.execute(
                    "SELECT COUNT(*) AS c FROM tool_results WHERE success = 0"
                ).fetchone()["c"],
                "improvements": conn.execute("SELECT COUNT(*) AS c FROM improvements").fetchone()["c"],
            }
