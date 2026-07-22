#!/usr/bin/env python3
"""Entry point for the voice PC assistant."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from assistant.core.orchestrator import Orchestrator
from assistant.learning.usage_log import UsageLogAnalyzer

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


async def _noop_speak(text: str) -> None:
    print(f"🤖 {text}")


async def main_async(args: argparse.Namespace) -> int:
    if args.analyze_journal:
        report = UsageLogAnalyzer.analyze_known_failures()
        print(f"Записей в журнале: {report.total_entries}")
        print("\nРекомендации:")
        for rec in report.recommendations:
            print(f"  • {rec}")
        if report.failures:
            print("\nНеудачные диалоги:")
            for f in report.failures:
                print(f"  [{f.category}] {f.user_text!r} → {f.suggestion}")
        return 0

    orchestrator = Orchestrator(config_path=args.config, on_speak=_noop_speak)

    if args.text:
        reply = await orchestrator.handle_input(args.text)
        print(reply)
        return 0

    async def stdin_listen() -> str:
        return await asyncio.to_thread(sys.stdin.readline)

    logger.info("Ассистент запущен. Введите текст (Ctrl+C для выхода).")
    try:
        await orchestrator.run_loop(stdin_listen)
    except KeyboardInterrupt:
        await orchestrator.shutdown()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Голосовой PC-ассистент")
    parser.add_argument("-c", "--config", default="config.yaml", help="Путь к config.yaml")
    parser.add_argument("-t", "--text", help="Обработать одну фразу и выйти")
    parser.add_argument(
        "--analyze-journal",
        action="store_true",
        help="Проанализировать журнал неудачных диалогов",
    )
    args = parser.parse_args()
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
