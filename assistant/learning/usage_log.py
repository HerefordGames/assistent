"""Interaction log analysis and learning from failed dialogs."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class FailureInsight:
    user_text: str
    error: str
    category: str
    suggestion: str


@dataclass
class AnalysisReport:
    total_entries: int
    failures: list[FailureInsight] = field(default_factory=list)
    missing_tools: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)


class UsageLogAnalyzer:
    """Analyze interaction journal and propose code-level improvements."""

    EMAIL_INTENT = re.compile(r"\b(e-?mail|письм|отправ.*почт|написать.*на)\b", re.I)
    FRUSTRATION = re.compile(r"\b(заебал|надоел|хватит слушать|отстань)\b", re.I)
    STOP_INTENT = re.compile(r"^\s*(стоп|stop|тише|замолчи|хватит)\s*[!.]?$", re.I)

    ERROR_CATEGORIES = {
        "cuda": re.compile(r"CUDA|PTX|0xc0000409|stack-based buffer", re.I),
        "asyncio": re.compile(r"name 'asyncio' is not defined", re.I),
        "llm_crash": re.compile(r"llama-server process has terminated", re.I),
    }

    SUGGESTIONS = {
        "cuda": "Включить CPU-fallback и перезапуск llama-server без GPU-слоёв.",
        "asyncio": "Добавить `import asyncio` в orchestrator и использовать его в обработчике «Стоп».",
        "llm_crash": "Оборачивать вызовы LLM в retry с понятным сообщением пользователю.",
        "email_request": "Зарегистрировать инструмент send_email и описать его в system prompt.",
        "frustration": "Распознавать раздражение: кратко извиниться, остановить TTS и не перебивать.",
        "stop": "Обрабатывать «Стоп» локально без вызова LLM.",
    }

    def __init__(self, log_path: str | Path) -> None:
        self.log_path = Path(log_path)

    def append(
        self,
        user_text: str,
        assistant_text: str = "",
        error: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "user": user_text,
            "assistant": assistant_text,
            "error": error,
            "metadata": metadata or {},
        }
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def load_entries(self) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        entries = []
        for line in self.log_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                entries.append(json.loads(line))
        return entries

    def analyze(self, entries: list[dict[str, Any]] | None = None) -> AnalysisReport:
        entries = entries if entries is not None else self.load_entries()
        report = AnalysisReport(total_entries=len(entries))
        categories: Counter[str] = Counter()

        for entry in entries:
            user_text = entry.get("user", "")
            error = entry.get("error", "")

            if self.EMAIL_INTENT.search(user_text):
                report.missing_tools.append("send_email")
                report.failures.append(
                    FailureInsight(
                        user_text=user_text,
                        error=error,
                        category="email_request",
                        suggestion=self.SUGGESTIONS["email_request"],
                    )
                )
                categories["email_request"] += 1

            if self.FRUSTRATION.search(user_text):
                report.failures.append(
                    FailureInsight(
                        user_text=user_text,
                        error=error,
                        category="frustration",
                        suggestion=self.SUGGESTIONS["frustration"],
                    )
                )
                categories["frustration"] += 1

            if self.STOP_INTENT.match(user_text) and error:
                report.failures.append(
                    FailureInsight(
                        user_text=user_text,
                        error=error,
                        category="stop",
                        suggestion=self.SUGGESTIONS["stop"],
                    )
                )
                categories["stop"] += 1

            for cat, pattern in self.ERROR_CATEGORIES.items():
                if error and pattern.search(error):
                    report.failures.append(
                        FailureInsight(
                            user_text=user_text,
                            error=error,
                            category=cat,
                            suggestion=self.SUGGESTIONS.get(cat, ""),
                        )
                    )
                    categories[cat] += 1

        if categories.get("cuda") or categories.get("llm_crash"):
            report.recommendations.append(self.SUGGESTIONS["cuda"])
        if categories.get("asyncio") or categories.get("stop"):
            report.recommendations.append(self.SUGGESTIONS["asyncio"])
        if categories.get("email_request"):
            report.recommendations.append(self.SUGGESTIONS["email_request"])
        if categories.get("frustration"):
            report.recommendations.append(self.SUGGESTIONS["frustration"])

        # Deduplicate
        report.recommendations = list(dict.fromkeys(report.recommendations))
        report.missing_tools = list(dict.fromkeys(report.missing_tools))
        return report

    @classmethod
    def analyze_known_failures(cls) -> AnalysisReport:
        """Bootstrap analysis from the documented failure journal."""
        journal = [
            {
                "user": "Хочу, чтобы ты умел отправлять e-mail.",
                "error": (
                    "llama-server process has terminated: exit status 0xc0000409: "
                    "CUDA error: the provided PTX was compiled with an unsupported toolchain. "
                    "(status code: 500)"
                ),
            },
            {
                "user": "да заебал ты меня слушать",
                "error": (
                    "llama-server process has terminated: exit status 0xc0000409: "
                    "CUDA error: the provided PTX was compiled with an unsupported toolchain. "
                    "(status code: 500)"
                ),
            },
            {
                "user": "Нот.",
                "error": (
                    "llama-server process has terminated: exit status 0xc0000409: "
                    "CUDA error: the provided PTX was compiled with an unsupported toolchain. "
                    "(status code: 500)"
                ),
            },
            {
                "user": "Стоп!",
                "error": "name 'asyncio' is not defined",
            },
        ]
        analyzer = cls("data/interaction_log.jsonl")
        return analyzer.analyze(journal)
