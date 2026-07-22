from __future__ import annotations

import logging

from assistant.config import AppConfig
from assistant.llm.base import LLMClient
from assistant.llm.fallback_client import FallbackLLMClient
from assistant.llm.ollama_client import OllamaClient
from assistant.llm.openai_compatible_client import OpenAICompatibleClient

logger = logging.getLogger(__name__)

DEEPSEEK_BASE_URL = "https://api.deepseek.com"


def _deepseek_client(config: AppConfig) -> OpenAICompatibleClient | None:
    if not config.deepseek_api_key:
        return None
    return OpenAICompatibleClient(
        api_key=config.deepseek_api_key,
        model=config.deepseek_model,
        base_url=config.deepseek_base_url,
    )


def _openai_client(config: AppConfig) -> OpenAICompatibleClient | None:
    if not config.openai_api_key:
        return None
    return OpenAICompatibleClient(
        api_key=config.openai_api_key,
        model=config.openai_model,
    )


def _ollama_with_fallback(
    config: AppConfig,
) -> tuple[LLMClient, str]:
    primary = OllamaClient(host=config.ollama_host, model=config.ollama_model)
    fallback = _deepseek_client(config) or _openai_client(config)
    if fallback is None:
        return primary, "ollama"

    fallback_name = "deepseek" if config.deepseek_api_key else "openai"
    logger.info(
        "Ollama с резервом: при сбое CUDA переключусь на %s.",
        fallback_name,
    )
    return (
        FallbackLLMClient(primary, fallback, "ollama", fallback_name),
        "ollama",
    )


def create_llm_client(config: AppConfig) -> tuple[LLMClient, str]:
    """Create LLM client. Falls back to Ollama if API key is missing."""
    provider = config.llm_provider

    if provider == "deepseek":
        client = _deepseek_client(config)
        if client:
            return client, "deepseek"
        logger.warning(
            "DEEPSEEK_API_KEY не задан — использую Ollama (%s). "
            "Добавьте ключ в .env для диалога через DeepSeek.",
            config.ollama_model,
        )
        return _ollama_with_fallback(config)

    if provider == "openai":
        client = _openai_client(config)
        if client:
            return client, "openai"
        logger.warning(
            "OPENAI_API_KEY не задан — использую Ollama (%s).",
            config.ollama_model,
        )
        return _ollama_with_fallback(config)

    return _ollama_with_fallback(config)
