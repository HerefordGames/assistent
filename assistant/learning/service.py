from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from assistant.config import PROJECT_ROOT
from assistant.learning.cursor_client import CursorImprovementClient
from assistant.learning.evolution import EvolutionPlanner
from assistant.learning.memory import LearningMemory
from assistant.learning.reflection import (
    ReflectionEngine,
    extract_forget_content,
    extract_remember_content,
    is_correction,
    is_email_capability_request,
    is_feature_request,
    is_forget_command,
    is_frustration_command,
    is_improve_command,
    is_recall_command,
    is_remember_command,
)
from assistant.learning.local_evolver import LocalCodeEvolver
from assistant.llm.base import LLMClient
from assistant.tools import email as email_tools
from assistant.tools import macros as macro_tools
from assistant.tools import reminders as reminder_tools
from assistant.tools.macros import parse_list_macros, parse_run_macro, parse_save_macro
from assistant.tools.reminders import parse_reminder_command

logger = logging.getLogger(__name__)


class LearningService:
    """Self-learning and self-evolution facade for the orchestrator."""

    def __init__(
        self,
        enabled: bool = True,
        memory_path: Path | None = None,
        auto_improve_threshold: int = 5,
        auto_evolve_after_interactions: int = 25,
        min_evolve_interval_minutes: int = 60,
        proactive_evolution: bool = True,
        cursor_enabled: bool = True,
        cursor_model: str = "composer-2.5",
        cursor_api_key: str = "",
        cursor_runtime: str = "auto",
        cursor_repo_url: str = "",
        cursor_starting_ref: str = "",
        cursor_auto_create_pr: bool = False,
        cursor_thinking_model: str = "composer-2.5",
        cursor_two_phase_evolution: bool = True,
        cursor_plan_timeout_seconds: int = 600,
        cursor_create_timeout_seconds: int = 180,
        evolve_hotkey: str = "ctrl+alt+e",
        evolution_mode: str = "auto",
        llm: LLMClient | None = None,
        llm_provider: str = "ollama",
    ) -> None:
        self.enabled = enabled
        self.auto_improve_threshold = auto_improve_threshold
        self.auto_evolve_after_interactions = auto_evolve_after_interactions
        self.min_evolve_interval_minutes = min_evolve_interval_minutes
        self.proactive_evolution = proactive_evolution
        self.evolve_hotkey = evolve_hotkey
        self.evolution_mode = evolution_mode
        self.llm_provider = llm_provider
        self._llm = llm
        self._current_interaction_id: int | None = None
        self._last_user_text: str = ""
        self._last_assistant_response: str = ""
        self._last_evolve_at: datetime | None = None
        self._evolving = False
        self._progress_callback: Callable[[str], Awaitable[None]] | None = None

        db_path = memory_path or (PROJECT_ROOT / "data" / "learning.db")
        self.memory = LearningMemory(db_path)
        self.reflection = ReflectionEngine(self.memory)
        self.evolution = EvolutionPlanner()
        self.cursor = CursorImprovementClient(
            project_root=PROJECT_ROOT,
            api_key=cursor_api_key,
            model=cursor_model,
            runtime=cursor_runtime,
            repo_url=cursor_repo_url,
            starting_ref=cursor_starting_ref,
            auto_create_pr=cursor_auto_create_pr,
            thinking_model=cursor_thinking_model,
            two_phase_evolution=cursor_two_phase_evolution,
            plan_timeout_seconds=cursor_plan_timeout_seconds,
            create_timeout_seconds=cursor_create_timeout_seconds,
        )
        self.cursor_enabled = cursor_enabled

    def set_progress_callback(
        self,
        callback: Callable[[str], Awaitable[None]] | None,
    ) -> None:
        self._progress_callback = callback

    async def _notify(self, message: str) -> None:
        if self._progress_callback:
            await self._progress_callback(message)

    def set_llm(self, llm: LLMClient, provider: str = "") -> None:
        self._llm = llm
        if provider:
            self.llm_provider = provider

    def start_interaction(self, user_text: str) -> None:
        if not self.enabled:
            return
        self._last_user_text = user_text
        self._current_interaction_id = self.memory.log_interaction(user_text)

    def finish_interaction(
        self,
        assistant_response: str = "",
        success: bool = True,
        error: str | None = None,
    ) -> None:
        if not self.enabled:
            return
        self._last_assistant_response = assistant_response
        if self._current_interaction_id is not None:
            self.memory.update_interaction(
                self._current_interaction_id,
                assistant_response,
                success,
                error,
            )

    def log_tool_result(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        if not self.enabled:
            return
        self.memory.log_tool_result(
            self._current_interaction_id,
            tool_name,
            arguments,
            result,
        )
        if result.get("success") is False:
            self.reflection.reflect_on_tool_failure(tool_name, arguments, result)

    async def handle_voice_command(self, text: str) -> str | None:
        if not self.enabled:
            return None

        if is_remember_command(text):
            content = extract_remember_content(text)
            if not content or content.lower() == text.lower().strip():
                return "Что именно запомнить? Скажите: запомни это, и ваш факт."
            self.memory.add_memory(content, category="user_note")
            return f"Запомнил: {content}"

        if is_forget_command(text):
            query = extract_forget_content(text)
            if not query:
                return "Что забыть? Скажите: забудь и ключевые слова."
            deleted = self.memory.delete_memory(query)
            if deleted <= 0:
                return f"В памяти ничего не нашёл по «{query}»."
            return f"Забыл записей: {deleted}."

        if is_recall_command(text):
            memories = self.memory.get_memories(limit=10)
            if not memories:
                return "Пока ничего не запомнил."
            lines = [f"{i + 1}. {m.content}" for i, m in enumerate(reversed(memories))]
            return "Я запомнил: " + "; ".join(lines)

        reminder = parse_reminder_command(text)
        if reminder:
            result = await reminder_tools.create_reminder(
                reminder["message"],
                reminder["minutes"],
            )
            return result.get("message", "Напоминание создано.")

        save_macro = parse_save_macro(text)
        if save_macro:
            result = await macro_tools.save_macro(
                save_macro["name"],
                description=save_macro["description"],
                steps=[{"type": "note", "text": save_macro["description"]}],
            )
            return result.get("message", "Навык сохранён.")

        run_name = parse_run_macro(text)
        if run_name:
            return f"__run_macro__:{run_name}"

        if parse_list_macros(text):
            result = await macro_tools.list_macros()
            return result.get("message", "Навыков нет.")

        if is_improve_command(text):
            result = await self._run_evolution(manual=True)
            return result.get("message", "Готово.")

        if is_feature_request(text):
            self.memory.log_feature_request(text)
            logger.info("Logged feature request: %s", text)
            if is_email_capability_request(text):
                status = email_tools.email_config_status()
                if status.get("configured"):
                    return (
                        "Отправка email уже доступна и настроена. "
                        "Скажите: отправь письмо на адрес с темой и текстом."
                    )
                return (
                    "Отправка email уже есть в коде, но SMTP не настроен. "
                    "Укажите SMTP_USER и SMTP_PASSWORD в .env (для Яндекса — пароль приложения)."
                )
            return (
                "Запрос сохранён. "
                f"Нажмите {self.evolve_hotkey} или скажите «развивайся», "
                "чтобы я реализовал это через саморазвитие."
            )

        if is_frustration_command(text):
            self.memory.log_reflection(
                kind="user_frustration",
                summary=f"Раздражение пользователя: {text}",
                context={"user_text": text},
            )
            return "__frustration__"

        return None

    async def process_user_text(self, text: str) -> str | None:
        if not self.enabled:
            return None

        voice_reply = await self.handle_voice_command(text)
        if voice_reply:
            return voice_reply

        if is_correction(text):
            context = f"Пользователь: {self._last_user_text}\nОтвет: {self._last_assistant_response}"
            self.reflection.reflect_on_correction(text, context)
            logger.info("Logged user correction: %s", text)

        return None

    def remember(self, content: str, category: str = "note") -> dict[str, Any]:
        if not self.enabled:
            return {"success": False, "error": "Самообучение отключено"}
        mem_id = self.memory.add_memory(content, category)
        return {"success": True, "id": mem_id, "message": f"Запомнил: {content}"}

    def maybe_habit_suggestion(self, text: str) -> str | None:
        """Non-blocking hint when the same phrase repeats often."""
        if not self.enabled:
            return None
        similar = self.memory.count_similar_interactions(text)
        if similar >= 3 and len(text.strip()) > 8:
            preview = text.strip()[:80]
            return (
                f"Кстати, вы часто говорите похожее. "
                f"Могу запомнить как привычку — скажите: запомни это: {preview}"
            )
        return None

    def forget(self, query: str) -> dict[str, Any]:
        if not self.enabled:
            return {"success": False, "error": "Самообучение отключено"}
        deleted = self.memory.delete_memory(query)
        if deleted <= 0:
            return {"success": False, "error": f"Ничего не нашёл по «{query}»"}
        return {"success": True, "deleted": deleted, "message": f"Забыл записей: {deleted}"}

    def recall(self, limit: int = 10) -> dict[str, Any]:
        if not self.enabled:
            return {"success": False, "error": "Самообучение отключено"}
        memories = self.memory.get_memories(limit=limit)
        return {
            "success": True,
            "memories": [{"content": m.content, "category": m.category} for m in memories],
            "count": len(memories),
        }

    def get_stats(self) -> dict[str, Any]:
        stats = self.memory.get_stats()
        counts = self.memory.count_since_improvement()
        return {
            "success": True,
            "stats": stats,
            "issues_since_last_improvement": counts,
            "interactions_since_improvement": self.memory.count_interactions_since_improvement(),
            "pending_feature_requests": self.memory.count_pending_features(),
            "auto_improve_threshold": self.auto_improve_threshold,
            "auto_evolve_after_interactions": self.auto_evolve_after_interactions,
            "cursor_configured": self.cursor.is_configured,
        }

    def should_auto_evolve(self) -> bool:
        if not self.enabled or not self.proactive_evolution:
            return False
        if self._evolving:
            return False
        if not self._can_evolve_yet():
            return False

        counts = self.memory.count_since_improvement()
        interactions = self.memory.count_interactions_since_improvement()
        pending_features = self.memory.count_pending_features()

        if counts["total_issues"] >= self.auto_improve_threshold:
            return True
        if pending_features >= 1:
            return True
        if interactions >= self.auto_evolve_after_interactions:
            return True
        return False

    def _can_evolve_yet(self) -> bool:
        if self._last_evolve_at is None:
            return True
        elapsed = (datetime.now(timezone.utc) - self._last_evolve_at).total_seconds() / 60
        return elapsed >= self.min_evolve_interval_minutes

    async def trigger_improvement(self) -> dict[str, Any]:
        return await self._run_evolution(manual=True)

    async def maybe_auto_evolve(self) -> dict[str, Any] | None:
        if not self.should_auto_evolve():
            return None
        logger.info("Auto-evolution triggered")
        return await self._run_evolution(manual=False)

    async def _run_evolution(self, manual: bool = False) -> dict[str, Any]:
        if not self.enabled:
            return {"success": False, "error": "Самообучение отключено"}
        if self._evolving:
            return {"success": False, "message": "Самоулучшение уже выполняется."}
        can_use_cursor = (
            self.evolution_mode in {"auto", "cursor"}
            and self.cursor_enabled
            and self.cursor.is_configured
        )
        if not self._llm and not can_use_cursor:
            return {"success": False, "message": "LLM недоступен для саморазвития."}

        self._evolving = True
        try:
            await self._notify("Собираю журнал использования.")
            journal_brief = self.reflection.build_improvement_brief()
            evolution_plan = ""

            use_cursor = (
                self.evolution_mode in {"auto", "cursor"}
                and self.cursor_enabled
                and self.cursor.is_configured
            )

            if use_cursor and self.cursor.two_phase_evolution:
                await self._notify(
                    f"Думающая модель Cursor анализирует журнал и определяет улучшения."
                )
                plan_result = await asyncio.to_thread(
                    self.cursor.analyze_journal,
                    journal_brief,
                )
                if plan_result.success and plan_result.result_text:
                    evolution_plan = plan_result.result_text
                    await self._notify(
                        self.evolution.summarize_plan_for_voice(evolution_plan)
                    )
                elif plan_result.error:
                    logger.warning("Cursor plan phase failed: %s", plan_result.error)
                    await self._notify(
                        "Не удалось составить план через Cursor. Пробую применить улучшения напрямую."
                    )
            elif self._llm and self.llm_provider in {"openai", "deepseek"}:
                try:
                    evolution_plan = await self.evolution.create_evolution_plan(
                        self._llm, journal_brief
                    )
                except Exception:
                    logger.exception("Evolution plan via LLM failed, using journal only")

            cursor_prompt = self.evolution.build_cursor_implementation_prompt(
                journal_brief,
                evolution_plan or "Определи улучшения самостоятельно по журналу.",
            )
            improvement_id = self.memory.log_improvement(
                (evolution_plan or journal_brief)[:500],
                status="running",
            )

            if use_cursor:
                await self._notify("Применяю улучшения в коде через Cursor.")
                logger.info("Trying Cursor self-evolution")
                run_result = await asyncio.to_thread(
                    self.cursor.run_improvement,
                    cursor_prompt,
                )
                if run_result.success:
                    if run_result.via == "cloud" and self.cursor.repo_url:
                        return self._finish_cloud_repo(improvement_id, run_result)
                    if run_result.via == "cloud" and not self.cursor.repo_url:
                        applied = await self._apply_cloud_json(run_result.result_text)
                        if applied.success:
                            return self._finish_local_apply(
                                improvement_id,
                                applied.summary,
                                applied.files_changed,
                                via="Cursor Cloud",
                            )
                        logger.warning(
                            "Cursor cloud returned no applicable JSON: %s",
                            applied.error,
                        )
                    elif run_result.via == "local":
                        return self._finish_evolution(improvement_id, run_result, via="Cursor")

                bridge_failed = run_result.error and (
                    "10038" in run_result.error or "сокет" in run_result.error.lower()
                )
                if self.evolution_mode == "cursor" and not bridge_failed and run_result.via == "local":
                    self.memory.update_improvement(
                        improvement_id, "failed", result_summary=run_result.error
                    )
                    return {
                        "success": False,
                        "message": f"Не удалось улучшить: {run_result.error}",
                    }
                if run_result.error:
                    logger.warning("Cursor failed (%s)", run_result.error)
                    if self.cursor.repo_url:
                        return self._finish_cursor_failure(improvement_id, run_result)

            use_ollama_fallback = (
                self._llm
                and self.evolution_mode != "cursor"
                and not self.cursor.repo_url
            )
            if use_ollama_fallback:
                logger.info("Running local LLM self-evolution (Ollama fallback)")
                local = LocalCodeEvolver(PROJECT_ROOT, self._llm)
                local_result = await local.evolve(cursor_prompt)
                self._last_evolve_at = datetime.now(timezone.utc)

                if local_result.success:
                    return self._finish_local_apply(
                        improvement_id,
                        local_result.summary,
                        local_result.files_changed,
                        via="локальный LLM",
                    )

                self.memory.update_improvement(
                    improvement_id, "failed", result_summary=local_result.error
                )
                return {
                    "success": False,
                    "message": f"Не удалось улучшить: {local_result.error}",
                }

            manual_hint = (
                f"Промпт сохранён в {self.cursor._prompt_backup}. "
                "Откройте его в Cursor IDE (Agent) и примените изменения вручную."
            )
            self.memory.update_improvement(
                improvement_id, "needs_manual", result_summary=manual_hint
            )
            return {
                "success": False,
                "message": manual_hint,
            }
        finally:
            self._evolving = False

    async def _apply_cloud_json(self, result_text: str):
        evolver = LocalCodeEvolver(PROJECT_ROOT)
        return await evolver.apply_from_text(result_text)

    def _finish_local_apply(
        self,
        improvement_id: int,
        summary: str,
        files_changed: list[str],
        via: str = "локальный LLM",
    ) -> dict[str, Any]:
        self._last_evolve_at = datetime.now(timezone.utc)
        self.memory.mark_feature_requests_processed()
        files = ", ".join(files_changed[:5])
        result_summary = f"{summary}. Файлы: {files}"
        self.memory.update_improvement(improvement_id, "completed", result_summary=result_summary)
        return {
            "success": True,
            "message": (
                f"Саморазвитие через {via} завершено. {summary}. "
                f"Изменено файлов: {len(files_changed)}. Перезапустите ассистента."
            ),
        }

    def _finish_cloud_repo(self, improvement_id: int, run_result) -> dict[str, Any]:
        self._last_evolve_at = datetime.now(timezone.utc)
        self.memory.mark_feature_requests_processed()
        summary = (run_result.result_text or "Изменения отправлены в GitHub")[:500]
        self.memory.update_improvement(
            improvement_id,
            "completed",
            cursor_run_id=run_result.run_id,
            result_summary=summary,
        )
        parts = ["Cursor Cloud завершил работу."]
        if run_result.pr_url:
            parts.append(f"Pull Request: {run_result.pr_url}")
        elif run_result.branch:
            parts.append(f"Ветка: {run_result.branch}")
        if run_result.agent_id:
            parts.append(f"Статус: https://cursor.com/agents/{run_result.agent_id}")
        parts.append("Выполните git pull и перезапустите ассистента.")
        return {
            "success": True,
            "message": " ".join(parts),
            "run_id": run_result.run_id,
        }

    def _finish_cursor_failure(self, improvement_id: int, run_result) -> dict[str, Any]:
        error = run_result.error or "Неизвестная ошибка Cursor"
        dashboard = (
            f" https://cursor.com/agents/{run_result.agent_id}"
            if run_result.agent_id
            else ""
        )
        message = f"Cursor Cloud не завершил улучшение: {error}.{dashboard}"
        self.memory.update_improvement(improvement_id, "failed", result_summary=error)
        return {"success": False, "message": message}

    def _finish_evolution(self, improvement_id: int, run_result, via: str = "Cursor") -> dict[str, Any]:
        self._last_evolve_at = datetime.now(timezone.utc)
        self.memory.mark_feature_requests_processed()
        summary = (run_result.result_text or "Изменения применены")[:500]
        self.memory.update_improvement(
            improvement_id,
            "completed",
            cursor_run_id=run_result.run_id,
            result_summary=summary,
        )
        return {
            "success": True,
            "message": f"Саморазвитие через {via} завершено. {summary[:180]} Перезапустите ассистента.",
            "run_id": run_result.run_id,
        }

    def get_prompt_context(self) -> str:
        if not self.enabled:
            return ""

        parts: list[str] = []
        memories = self.memory.get_memories(limit=5)
        if memories:
            lines = [f"- {m.content}" for m in reversed(memories)]
            parts.append("Запомненные факты о пользователе:\n" + "\n".join(lines))

        features = self.memory.get_pending_feature_requests(limit=3)
        if features:
            feat_lines = [f"- {f['user_text']}" for f in features]
            parts.append(
                "Пользователь просил добавить:\n" + "\n".join(feat_lines)
                + "\nДля реализации предложи trigger_self_improvement или hotkey саморазвития."
            )

        roadmap_path = PROJECT_ROOT / "data" / "evolution_roadmap.md"
        if roadmap_path.exists():
            parts.append(
                "Есть дорожная карта саморазвития (data/evolution_roadmap.md): "
                "циклы A–F. При запросе «развивайся» следуй текущему приоритету roadmap."
            )

        if not parts:
            return ""

        return "\n\n" + "\n\n".join(parts)
