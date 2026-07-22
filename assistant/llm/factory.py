from __future__ import annotations

import logging

from assistant.config import AppConfig
from assistant.llm.base import LLMClient
from assistant.llm.fallback_client import FallbackLLMClient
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
        _maybe_with_fallback(
            OllamaClient(host=config.ollama_host, model=config.ollama_model),
            "ollama",
            config,
        )
    )


def _maybe_with_fallback(
    primary: LLMClient,
    primary_provider: str,
    config: AppConfig,
) -> tuple[LLMClient, str]:
    """Wrap Ollama with DeepSeek fallback when API key is available."""
    if primary_provider != "ollama" or not config.deepseek_api_key:
        return primary, primary_provider

    fallback = OpenAICompatibleClient(
        api_key=config.deepseek_api_key,
        model=config.deepseek_model,
        base_url=config.deepseek_base_url,
    )
    logger.info(
        "DeepSeek настроен как резерв при сбое Ollama/CUDA (%s).",
        config.deepseek_model,
    )
    return (
        FallbackLLMClient(primary, fallback, primary_provider, "deepseek"),
        primary_provider,
    )
