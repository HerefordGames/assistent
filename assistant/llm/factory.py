from __future__ import annotations

import logging

from assistant.config import AppConfig
from assistant.llm.base import LLMClient
from assistant.llm.ollama_client import OllamaClient
from assistant.llm.openai_compatible_client import OpenAICompatibleClient

logger = logging.getLogger(__name__)

DEEPSEEK_BASE_URL = "https://api.deepseek.com"


def create_llm_client(config: AppConfig) -> tuple[LLMClient, str]:
    """Create LLM client. Falls back to Ollama if API key is missing."""
    provider = config.llm_provider

    if provider == "deepseek":
        if config.deepseek_api_key:
            return (
                OpenAICompatibleClient(
                    api_key=config.deepseek_api_key,
                    model=config.deepseek_model,
                    base_url=config.deepseek_base_url,
                ),
                "deepseek",
            )
        logger.warning(
            "DEEPSEEK_API_KEY не задан — использую Ollama (%s). "
            "Добавьте ключ в .env для диалога через DeepSeek.",
            config.ollama_model,
        )
        provider = "ollama"

    if provider == "openai":
        if config.openai_api_key:
            return (
                OpenAICompatibleClient(
                    api_key=config.openai_api_key,
                    model=config.openai_model,
                ),
                "openai",
            )
        logger.warning(
            "OPENAI_API_KEY не задан — использую Ollama (%s).",
            config.ollama_model,
        )
        provider = "ollama"

    return (
        OllamaClient(host=config.ollama_host, model=config.ollama_model),
        "ollama",
    )


def create_fallback_client(
    config: AppConfig,
    current_provider: str,
) -> tuple[LLMClient | None, str | None]:
    """Return a cloud LLM fallback when the primary local provider fails."""
    if current_provider == "ollama" and config.deepseek_api_key:
        return (
            OpenAICompatibleClient(
                api_key=config.deepseek_api_key,
                model=config.deepseek_model,
                base_url=config.deepseek_base_url,
            ),
            "deepseek",
        )
    if current_provider == "ollama" and config.openai_api_key:
        return (
            OpenAICompatibleClient(
                api_key=config.openai_api_key,
                model=config.openai_model,
            ),
            "openai",
        )
    return None, None
