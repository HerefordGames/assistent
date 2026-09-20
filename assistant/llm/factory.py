from __future__ import annotations

import logging

from assistant.config import AppConfig
from assistant.llm.base import LLMClient
from assistant.llm.fallback_client import FallbackLLMClient
from assistant.llm.ollama_client import OllamaClient
from assistant.llm.openai_compatible_client import OpenAICompatibleClient

logger = logging.getLogger(__name__)


def create_llm_client(config: AppConfig) -> tuple[LLMClient, str]:
    """Create LLM client with optional DeepSeek GPU fallback for Ollama."""
    provider = config.llm_provider

    deepseek = None
    if config.deepseek_api_key:
        deepseek = OpenAICompatibleClient(
            api_key=config.deepseek_api_key,
            model=config.deepseek_model,
            base_url=config.deepseek_base_url,
        )

    if provider == "deepseek":
        if deepseek:
            return deepseek, "deepseek"
        logger.warning(
            "DEEPSEEK_API_KEY не задан — использую Ollama (%s).",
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

    ollama = OllamaClient(host=config.ollama_host, model=config.ollama_model)
    if deepseek:
        logger.info("Ollama primary with DeepSeek GPU fallback enabled")
        return (
            FallbackLLMClient(
                primary=ollama,
                fallback=deepseek,
                primary_name="ollama",
                fallback_name="deepseek",
            ),
            "ollama",
        )
    return ollama, "ollama"
