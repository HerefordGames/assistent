from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any

from assistant.config import AppConfig
from assistant.core.state import AssistantState
from assistant.learning import tools as learning_tools
from assistant.learning.reflection import is_frustration_command, is_stop_command
from assistant.learning.service import LearningService
from assistant.llm.base import SYSTEM_PROMPT, LLMResponse
from assistant.llm.factory import create_llm_client
from assistant.llm.fallback_client import FallbackLLMClient
from assistant.narrator import Narrator
from assistant.tools.macros import run_macro
from assistant.tools.reminders import ReminderScheduler
from assistant.tools.registry import ToolRegistry
from assistant.voice.listener import EvolveHotkey, VoiceListener
from assistant.voice.stt import SpeechToText
from assistant.voice.tts import TextToSpeech

logger = logging.getLogger(__name__)


@dataclass
class PendingAction:
    tool_name: str
    arguments: dict[str, Any]
    call_id: str


class Orchestrator:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.state = AssistantState.IDLE
        self.learning = LearningService(
            enabled=config.learning_enabled,
            memory_path=config.learning_memory_path,
            auto_improve_threshold=config.learning_auto_improve_threshold,
            auto_evolve_after_interactions=config.learning_auto_evolve_after_interactions,
            min_evolve_interval_minutes=config.learning_min_evolve_interval_minutes,
            proactive_evolution=config.learning_proactive_evolution,
            cursor_enabled=config.learning_cursor_enabled,
            cursor_model=config.learning_cursor_model,
            cursor_api_key=config.cursor_api_key,
            cursor_runtime=config.learning_cursor_runtime,
            cursor_repo_url=config.learning_cursor_repo_url,
            cursor_starting_ref=config.learning_cursor_starting_ref,
            cursor_auto_create_pr=config.learning_cursor_auto_create_pr,
            cursor_thinking_model=config.learning_cursor_thinking_model,
            cursor_two_phase_evolution=config.learning_cursor_two_phase,
            cursor_plan_timeout_seconds=config.learning_cursor_plan_timeout,
            cursor_create_timeout_seconds=config.learning_cursor_create_timeout,
            evolve_hotkey=config.evolve_hotkey,
            evolution_mode=config.learning_evolution_mode,
        )
        learning_tools.set_learning_service(self.learning)

        system_prompt = SYSTEM_PROMPT + self.learning.get_prompt_context()
        self.messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
        ]

        self.tts = TextToSpeech(voice=config.tts_voice)
        self.stt = SpeechToText(
            model_size=config.stt_model,
            language=config.stt_language,
            device=config.stt_device,
            compute_type=config.stt_compute_type,
        )
        self.narrator = Narrator(self.tts)
        self.learning.set_progress_callback(self.narrator.announce)
        self.llm, self.llm_provider = create_llm_client(config)
        self.learning.set_llm(self.llm, self.llm_provider)
        self.tools = ToolRegistry(
            destructive_tools=config.destructive_tools,
            include_learning=config.learning_enabled,
        )
        self.listener = VoiceListener(
            hotkey=config.hotkey,
            silence_duration=config.silence_duration,
            max_record_seconds=config.max_record_seconds,
        )
        self.evolve_hotkey = EvolveHotkey(config.evolve_hotkey)
        self.reminders = ReminderScheduler(self.learning.memory, self.narrator.announce)

        self._running = False
        self._pending: PendingAction | None = None
        self._max_history = 40
        self._quiet_listen = False
        self._llm_fallback_attempted = False

    def _trim_messages(self) -> None:
        if len(self.messages) <= self._max_history:
            return
        system = self.messages[0]
        self.messages = [system, *self.messages[-(self._max_history - 1) :]]

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        self.listener.start(loop)
        self.evolve_hotkey.start(loop)
        self._running = True

        evolve_task = asyncio.create_task(self._evolve_hotkey_loop())
        self.reminders.start()

        await self.narrator.announce(
            f"{self.config.assistant_name} готов. "
            f"Говорить: {self.config.hotkey}. Саморазвитие: {self.config.evolve_hotkey}."
        )

        try:
            while self._running:
                try:
                    await self._cycle()
                except Exception:
                    logger.exception("Cycle error")
                    await self.narrator.announce("Произошла ошибка. Попробуйте ещё раз.")
                    self.state = AssistantState.IDLE
        finally:
            await self.reminders.stop()
            evolve_task.cancel()
            try:
                await evolve_task
            except asyncio.CancelledError:
                pass

    async def stop(self) -> None:
        self._running = False
        self._pending = None
        await self.reminders.stop()
        self.listener.interrupt()
        self.evolve_hotkey.stop()
        self.listener.stop()
        await self.tts.stop()
        self.state = AssistantState.IDLE

    async def _evolve_hotkey_loop(self) -> None:
        while self._running:
            await self.evolve_hotkey.wait_trigger()
            if not self._running:
                break
            await self._trigger_evolution(manual=True)

    async def _trigger_evolution(self, manual: bool = False) -> None:
        if self.learning._evolving:
            await self.narrator.announce("Саморазвитие уже выполняется.")
            return

        await self.narrator.announce("Запускаю саморазвитие.")
        result = await self.learning.trigger_improvement()
        if result.get("message"):
            await self.narrator.announce(result["message"])

    async def _cycle(self) -> None:
        recording = await self.listener.wait_for_recording(
            on_listen_start=self._on_listen_start,
        )

        if recording.cancelled:
            if self.state == AssistantState.AWAITING_CONFIRMATION:
                self._pending = None
                self.state = AssistantState.IDLE
            await self.narrator.announce("Отменено")
            return

        awaiting_confirmation = (
            self.state == AssistantState.AWAITING_CONFIRMATION and self._pending is not None
        )

        self.state = AssistantState.PROCESSING
        text = await asyncio.to_thread(self.stt.transcribe, recording.audio)

        if not text:
            await self.narrator.announce("Не расслышал. Повторите, пожалуйста.")
            self.state = (
                AssistantState.AWAITING_CONFIRMATION
                if awaiting_confirmation
                else AssistantState.IDLE
            )
            return

        if is_stop_command(text):
            await self._handle_stop()
            return

        if is_frustration_command(text):
            await self._handle_frustration(text)
            return

        if awaiting_confirmation:
            await self._process_confirmation_text(text)
            return

        await self._process_user_text(text)

    async def _on_listen_start(self) -> None:
        self.state = AssistantState.LISTENING
        await self.tts.stop()
        if not self._quiet_listen:
            await self.narrator.announce("Слушаю")
        self._quiet_listen = False

    async def _handle_stop(self) -> None:
        self._pending = None
        self.state = AssistantState.IDLE
        self.listener.interrupt()
        await self.tts.stop()
        await self.narrator.announce("Остановлено")

    async def _handle_frustration(self, text: str) -> None:
        self._quiet_listen = True
        self.learning.start_interaction(text)
        self._pending = None
        self.state = AssistantState.IDLE
        self.listener.interrupt()
        await self.tts.stop()
        self.learning.finish_interaction("Понял, замолкаю.")
        await self.narrator.announce("Понял, замолкаю.")

    async def _process_user_text(self, text: str) -> None:
        logger.info("User said: %s", text)

        if is_stop_command(text):
            await self._handle_stop()
            return

        learning_reply = await self.learning.process_user_text(text)
        if learning_reply == "__frustration__":
            await self._handle_frustration(text)
            return

        if learning_reply and learning_reply.startswith("__run_macro__:"):
            name = learning_reply.split(":", 1)[1]
            await self._run_macro_by_name(name)
            return

        if learning_reply:
            self.learning.start_interaction(text)
            self.state = AssistantState.SPEAKING
            self.learning.finish_interaction(learning_reply)
            await self.narrator.announce(learning_reply)
            self.state = AssistantState.IDLE
            return

        self.learning.start_interaction(text)
        self.messages.append({"role": "user", "content": text})
        self._trim_messages()

        try:
            response = await self._chat_with_fallback()
            if (
                isinstance(self.llm, FallbackLLMClient)
                and self.llm.switched
                and not self._llm_fallback_attempted
            ):
                self._llm_fallback_attempted = True
                self.llm_provider = self.llm.active_name
                self.learning.set_llm(self.llm, self.llm_provider)
                await self.narrator.announce("Переключился на запасную модель из-за ошибки видеокарты.")

            while response.tool_calls:
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": response.content or "",
                }
                if self.llm_provider in {"openai", "deepseek"}:
                    assistant_msg["tool_calls"] = [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {
                                "name": call.name,
                                "arguments": json.dumps(call.arguments, ensure_ascii=False),
                            },
                        }
                        for call in response.tool_calls
                    ]
                else:
                    assistant_msg["tool_calls"] = [
                        {
                            "function": {
                                "name": call.name,
                                "arguments": call.arguments,
                            }
                        }
                        for call in response.tool_calls
                    ]
                self.messages.append(assistant_msg)

                for call in response.tool_calls:
                    if self.config.require_confirmation and self.tools.is_destructive(call.name):
                        self._pending = PendingAction(call.name, call.arguments, call.id)
                        self.state = AssistantState.AWAITING_CONFIRMATION
                        await self.narrator.ask_confirmation(call.name, call.arguments)
                        return

                    result = await self._execute_tool(call.name, call.arguments)
                    self._append_tool_result(call.name, call.id, result)

                response = await self._chat_with_fallback()
                self._trim_messages()

            if response.content:
                self.state = AssistantState.SPEAKING
                self.messages.append({"role": "assistant", "content": response.content})
                self.learning.finish_interaction(response.content)
                await self.narrator.announce(response.content)
                habit = self.learning.maybe_habit_suggestion(text)
                if habit:
                    await self.narrator.announce(habit)
            else:
                self.learning.finish_interaction()

            if self.learning.should_auto_evolve():
                await self._trigger_evolution(manual=False)

        except Exception as exc:
            logger.exception("Processing error")
            self.learning.finish_interaction(error=str(exc), success=False)
            await self.narrator.announce(self._friendly_llm_error(exc))
            self.state = AssistantState.IDLE
            return

        self.state = AssistantState.IDLE

    async def _chat_with_fallback(self) -> LLMResponse:
        return await self.llm.chat(self.messages, tools=self.tools.get_definitions())

    async def _run_macro_by_name(self, name: str) -> None:
        self.learning.start_interaction(f"запусти навык {name}")
        result = await run_macro(name)
        if not result.get("success"):
            msg = result.get("error", "Не удалось запустить навык")
            self.learning.finish_interaction(msg, success=False, error=msg)
            await self.narrator.announce(msg)
            self.state = AssistantState.IDLE
            return

        await self.narrator.announce(result.get("message", f"Запускаю навык {name}"))
        steps = result.get("steps") or []
        for step in steps:
            if not isinstance(step, dict):
                continue
            if step.get("type") == "note" or "tool" not in step:
                note = step.get("text") or step.get("description") or ""
                if note:
                    await self.narrator.announce(str(note)[:200])
                continue
            tool_name = str(step.get("tool") or "")
            arguments = step.get("arguments") or {}
            if not tool_name:
                continue
            if self.tools.is_destructive(tool_name):
                await self.narrator.announce(
                    f"Навык хочет выполнить {tool_name}. Пропускаю опасный шаг без подтверждения."
                )
                continue
            await self._execute_tool(tool_name, arguments)

        self.learning.finish_interaction(f"Навык {name} выполнен")
        await self.narrator.announce("Навык выполнен.")
        self.state = AssistantState.IDLE

    @staticmethod
    def _friendly_llm_error(exc: Exception) -> str:
        text = str(exc).lower()
        if "cuda" in text or "ptx" in text or "llama-server" in text:
            return (
                "Ollama упала из-за ошибки видеокарты. "
                "Добавьте DEEPSEEK_API_KEY в .env или перезапустите Ollama на CPU."
            )
        if "connection" in text or "refused" in text:
            return "Не удалось подключиться к языковой модели. Проверьте Ollama или API-ключ."
        return "Не удалось обработать запрос. Попробуйте ещё раз."

    async def _execute_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "run_macro":
            macro_name = str(arguments.get("name") or "")
            await self._run_macro_by_name(macro_name)
            return {"success": True, "message": f"Навык {macro_name} выполнен"}
        result = await self.narrator.execute_with_voice(
            name,
            arguments,
            lambda: self.tools.execute(name, arguments),
        )
        self.learning.log_tool_result(name, arguments, result)
        return result

    def _append_tool_result(self, tool_name: str, call_id: str, result: dict[str, Any]) -> None:
        content = self.tools.serialize_result(result)
        if self.llm_provider in {"openai", "deepseek"}:
            self.messages.append(
                {"role": "tool", "tool_call_id": call_id, "content": content}
            )
        else:
            self.messages.append({"role": "tool", "content": content})

    async def _process_confirmation_text(self, text: str) -> None:
        if is_stop_command(text):
            await self._handle_stop()
            return

        if self.narrator.is_denial(text):
            self._pending = None
            self.state = AssistantState.IDLE
            await self.narrator.announce("Действие отменено")
            return

        if not self.narrator.is_confirmation(text):
            await self.narrator.announce("Скажите да для подтверждения или нет для отмены.")
            self.state = AssistantState.AWAITING_CONFIRMATION
            return

        pending = self._pending
        self._pending = None
        if pending is None:
            self.state = AssistantState.IDLE
            return

        result = await self._execute_tool(pending.tool_name, pending.arguments)
        self._append_tool_result(pending.tool_name, pending.call_id, result)

        try:
            response = await self._chat_with_fallback()
            if response.content:
                self.state = AssistantState.SPEAKING
                self.messages.append({"role": "assistant", "content": response.content})
                await self.narrator.announce(response.content)
        except Exception as exc:
            await self.narrator.announce(self._friendly_llm_error(exc))

        self.state = AssistantState.IDLE
