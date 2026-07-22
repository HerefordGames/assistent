"""Main voice assistant orchestrator."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Awaitable

import yaml

from assistant.core.llm_client import LLMClient, LLMClientError
from assistant.learning.usage_log import UsageLogAnalyzer
from assistant.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

AffectionateStopPattern = re.compile(
    r"^\s*(стоп|stop|тише|замолчи|хватит)\s*[!.]?$", re.IGNORECASE
)
FrustrationPattern = re.compile(
    r"\b(заебал|надоел|отстань|хватит\s+слушать)\b", re.IGNORECASE
)
EmailIntentPattern = re.compile(
    r"\b(e-?mail|письм|отправ.*почт|написать.*на\s+\S+@)\b", re.IGNORECASE
)
ShortAckPattern = re.compile(r"^\s*(нот|нет|да|ок|ага|угу)\s*[!.]?$", re.IGNORECASE)


@dataclass
class OrchestratorState:
    running: bool = True
    speaking: bool = False
    history: list[dict[str, str]] = field(default_factory=list)


class Orchestrator:
    def __init__(
        self,
        config_path: str | Path = "config.yaml",
        on_speak: Callable[[str], Awaitable[None]] | None = None,
        on_stop_speech: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self.llm = LLMClient(self.config)
        self.tools = ToolRegistry(self.config)
        self.state = OrchestratorState()
        self.on_speak = on_speak
        self.on_stop_speech = on_stop_speech

        log_path = self.config.get("learning", {}).get("log_path", "data/interaction_log.jsonl")
        self.usage_log = UsageLogAnalyzer(log_path)

        assistant_cfg = self.config.get("assistant", {})
        self.stop_words = [w.lower() for w in assistant_cfg.get("stop_words", ["стоп", "stop"])]

    @staticmethod
    def _load_config() -> dict[str, Any]:
        path = Path("config.yaml")
        if not path.exists():
            return {}
        with path.open(encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def _system_prompt(self) -> str:
        tool_list = ", ".join(self.tools.names) or "нет"
        return (
            "Ты голосовой PC-ассистент. Отвечай кратко, по-русски.\n"
            f"Доступные инструменты: {tool_list}.\n"
            "Если пользователь просит отправить email — используй send_email.\n"
            "При раздражении пользователя — извинись и замолчи."
        )

    async def speak(self, text: str) -> None:
        if not text or self.on_speak is None:
            return
        self.state.speaking = True
        try:
            await self.on_speak(text)
        finally:
            self.state.speaking = False

    async def stop_speech(self) -> None:
        self.state.speaking = False
        if self.on_stop_speech:
            await self.on_stop_speech()

    def is_stop_command(self, text: str) -> bool:
        normalized = text.strip().lower().rstrip("!. ")
        return normalized in self.stop_words or bool(AffectionateStopPattern.match(text))

    async def handle_input(self, user_text: str) -> str:
        """Process user utterance and return assistant reply."""
        user_text = (user_text or "").strip()
        if not user_text:
            return ""

        try:
            # Local fast-path: stop without LLM (fixes asyncio bug on «Стоп!»)
            if self.is_stop_command(user_text):
                await self.stop_speech()
                reply = "Останавливаюсь."
                self._log_interaction(user_text, reply)
                return reply

            if FrustrationPattern.search(user_text):
                await self.stop_speech()
                reply = "Понял, замолкаю. Скажи «стоп», если нужно прервать."
                self._log_interaction(user_text, reply)
                return reply

            if ShortAckPattern.match(user_text):
                reply = "Слушаю."
                self._log_interaction(user_text, reply)
                return reply

            if EmailIntentPattern.search(user_text) and "send_email" in self.tools.names:
                reply = await self._handle_email_intent(user_text)
                self._log_interaction(user_text, reply)
                return reply

            reply = await self._llm_turn(user_text)
            self._log_interaction(user_text, reply)
            return reply

        except Exception as exc:
            error_msg = str(exc)
            logger.exception("handle_input failed")
            reply = self._friendly_error(error_msg)
            self._log_interaction(user_text, reply, error=error_msg)
            return reply

    async def _handle_email_intent(self, user_text: str) -> str:
        """Try to extract email details or ask clarifying question."""
        addr_match = re.search(r"[\w.+-]+@[\w.-]+\.\w+", user_text)
        if not addr_match:
            return (
                "Могу отправить письмо. Назови адрес получателя, тему и текст — "
                "или скажи, например: «отправь письмо на test@example.com»."
            )

        to_addr = addr_match.group(0)
        result = await self.tools.dispatch(
            "send_email",
            {"to": to_addr, "subject": "Сообщение от ассистента", "body": user_text},
        )
        return result.message

    async def _llm_turn(self, user_text: str) -> str:
        self.state.history.append({"role": "user", "content": user_text})
        messages = [{"role": "system", "content": self._system_prompt()}] + self.state.history[-10:]

        try:
            response = await self.llm.chat(messages, tools=self.tools.schemas() or None)
        except LLMClientError as exc:
            raise

        content = response.text
        if response.used_fallback:
            prefix = self.config.get("llm", {}).get("fallback", {}).get("user_message", "")
            if prefix:
                content = f"{prefix}\n{content}" if content else prefix

        # Parse tool calls if returned as JSON string
        tool_reply = await self._maybe_run_tools(content)
        if tool_reply:
            content = tool_reply

        self.state.history.append({"role": "assistant", "content": content})
        return content

    async def _maybe_run_tools(self, content: str) -> str | None:
        if not content.startswith("[") and "tool_calls" not in content:
            return None
        try:
            calls = json.loads(content) if content.startswith("[") else None
        except json.JSONDecodeError:
            return None
        if not isinstance(calls, list):
            return None

        results = []
        for call in calls:
            fn = call.get("function", {})
            name = fn.get("name", "")
            args_raw = fn.get("arguments", "{}")
            args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
            result = await self.tools.dispatch(name, args)
            results.append(result.message)
        return " ".join(results) if results else None

    def _friendly_error(self, error_msg: str) -> str:
        if LLMClient.is_cuda_crash(error_msg):
            fallback_msg = self.config.get("llm", {}).get("fallback", {}).get(
                "user_message",
                "Сейчас не могу обратиться к модели из‑за ошибки GPU. Попробуй позже или перезапусти llama-server на CPU.",
            )
            return fallback_msg
        if "asyncio" in error_msg:
            return "Останавливаюсь."
        return "Произошла ошибка. Попробуй ещё раз или скажи «стоп»."

    def _log_interaction(self, user_text: str, reply: str, error: str = "") -> None:
        if self.config.get("learning", {}).get("auto_analyze", True):
            self.usage_log.append(user_text, reply, error)

    async def shutdown(self) -> None:
        self.state.running = False
        await self.stop_speech()

    async def run_loop(
        self,
        listen: Callable[[], Awaitable[str]],
        poll_interval: float = 0.1,
    ) -> None:
        """Main async loop: listen -> handle -> speak."""
        while self.state.running:
            try:
                user_text = await listen()
                if not user_text:
                    await asyncio.sleep(poll_interval)
                    continue
                reply = await self.handle_input(user_text)
                if reply:
                    await self.speak(reply)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("run_loop error")
                await self.speak(self._friendly_error(str(exc)))

    @classmethod
    def from_config(cls, config_path: str = "config.yaml", **kwargs: Any) -> "Orchestrator":
        return cls(config_path=config_path, **kwargs)
