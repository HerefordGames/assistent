from __future__ import annotations

import asyncio
import logging
import signal
import sys

from assistant.config import PROJECT_ROOT, get_config
from assistant.core.orchestrator import Orchestrator
from assistant.llm.fallback_client import FallbackLLMClient
from assistant.single_instance import SingleInstanceLock

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def main() -> None:
    config = get_config()
    orchestrator = Orchestrator(config)

    loop = asyncio.get_running_loop()

    async def request_shutdown() -> None:
        logger.info("Shutting down...")
        await orchestrator.stop()

    def shutdown() -> None:
        loop.call_soon_threadsafe(lambda: asyncio.create_task(request_shutdown()))

    if sys.platform == "win32":
        signal.signal(signal.SIGINT, lambda *_: shutdown())
        signal.signal(signal.SIGTERM, lambda *_: shutdown())
    else:
        loop.add_signal_handler(signal.SIGINT, shutdown)
        loop.add_signal_handler(signal.SIGTERM, shutdown)

    logger.info(
        "Assistant started. Provider=%s, hotkey=%s",
        orchestrator.llm_provider,
        config.hotkey,
    )

    if config.llm_provider != orchestrator.llm_provider:
        await orchestrator.narrator.announce(
            f"Провайдер {config.llm_provider} недоступен без API-ключа. "
            f"Работаю через {orchestrator.llm_provider}."
        )
    elif isinstance(orchestrator.llm, FallbackLLMClient):
        await orchestrator.narrator.announce(
            "Ollama основной провайдер. При сбое видеокарты переключусь на DeepSeek."
        )
    await orchestrator.run()


if __name__ == "__main__":
    lock = SingleInstanceLock(PROJECT_ROOT)
    if not lock.acquire():
        print("Ассистент уже запущен. Используйте stop.bat для остановки.")
        sys.exit(1)

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Stopped by user")
    finally:
        lock.release()
