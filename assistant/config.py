from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.yaml"


def load_yaml_config() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    with CONFIG_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_provider: Literal["ollama", "openai", "deepseek"] = "ollama"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-chat"
    deepseek_base_url: str = "https://api.deepseek.com"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    cursor_api_key: str = ""


class AppConfig:
    def __init__(self) -> None:
        self.yaml = load_yaml_config()
        self.settings = Settings()

        voice = self.yaml.get("voice", {})
        self.tts_voice: str = voice.get("tts_voice", "ru-RU-DmitryNeural")
        self.stt_model: str = voice.get("stt_model", "medium")
        self.stt_language: str = voice.get("stt_language", "ru")
        self.stt_device: str = voice.get("stt_device", "cpu")
        self.stt_compute_type: str = voice.get("stt_compute_type", "int8")
        self.silence_duration: float = float(voice.get("silence_duration", 1.5))
        self.max_record_seconds: float = float(voice.get("max_record_seconds", 30))

        self.hotkey: str = self.yaml.get("hotkey", "ctrl+alt+space")
        self.evolve_hotkey: str = self.yaml.get("evolve_hotkey", "ctrl+alt+e")

        assistant = self.yaml.get("assistant", {})
        self.assistant_name: str = assistant.get("name", "Ассистент")
        self.language: str = assistant.get("language", "ru")

        safety = self.yaml.get("safety", {})
        self.require_confirmation: bool = safety.get("require_confirmation", True)
        self.destructive_tools: list[str] = safety.get(
            "destructive_tools",
            ["delete_file", "delete_directory", "run_shell"],
        )

        learning = self.yaml.get("learning", {})
        self.learning_enabled: bool = learning.get("enabled", True)
        memory_path = learning.get("memory_path", "data/learning.db")
        self.learning_memory_path: Path = (
            Path(memory_path)
            if Path(memory_path).is_absolute()
            else PROJECT_ROOT / memory_path
        )
        self.learning_auto_improve_threshold: int = int(
            learning.get("auto_improve_threshold", 5)
        )
        self.learning_auto_evolve_after_interactions: int = int(
            learning.get("auto_evolve_after_interactions", 25)
        )
        self.learning_min_evolve_interval_minutes: int = int(
            learning.get("min_evolve_interval_minutes", 60)
        )
        self.learning_proactive_evolution: bool = learning.get("proactive_evolution", True)
        self.learning_evolution_mode: str = learning.get("evolution_mode", "auto")
        cursor_cfg = learning.get("cursor", {})
        self.learning_cursor_enabled: bool = cursor_cfg.get("enabled", True)
        self.learning_cursor_model: str = cursor_cfg.get("model", "composer-2.5")
        self.learning_cursor_runtime: str = cursor_cfg.get("runtime", "auto")
        from assistant.learning.cursor_cloud import normalize_repo_url

        self.learning_cursor_repo_url: str = normalize_repo_url(
            str(cursor_cfg.get("repo_url", "") or "")
        )
        self.learning_cursor_starting_ref: str = cursor_cfg.get("starting_ref", "")
        self.learning_cursor_auto_create_pr: bool = cursor_cfg.get("auto_create_pr", False)
        self.learning_cursor_thinking_model: str = cursor_cfg.get(
            "thinking_model", cursor_cfg.get("model", "composer-2.5")
        )
        self.learning_cursor_two_phase: bool = cursor_cfg.get("two_phase_evolution", True)
        self.learning_cursor_plan_timeout: int = int(
            cursor_cfg.get("plan_timeout_seconds", 600)
        )
        self.learning_cursor_create_timeout: int = int(
            cursor_cfg.get("create_timeout_seconds", 180)
        )

    @property
    def llm_provider(self) -> str:
        return self.settings.llm_provider

    @property
    def openai_api_key(self) -> str:
        return self.settings.openai_api_key or os.getenv("OPENAI_API_KEY", "")

    @property
    def openai_model(self) -> str:
        return self.settings.openai_model

    @property
    def deepseek_api_key(self) -> str:
        return self.settings.deepseek_api_key or os.getenv("DEEPSEEK_API_KEY", "")

    @property
    def deepseek_model(self) -> str:
        return self.settings.deepseek_model

    @property
    def deepseek_base_url(self) -> str:
        return self.settings.deepseek_base_url

    @property
    def uses_openai_tool_format(self) -> bool:
        return self.llm_provider in {"openai", "deepseek"}

    @property
    def ollama_host(self) -> str:
        return self.settings.ollama_host

    @property
    def ollama_model(self) -> str:
        return self.settings.ollama_model

    @property
    def cursor_api_key(self) -> str:
        return self.settings.cursor_api_key or os.getenv("CURSOR_API_KEY", "")


def get_config() -> AppConfig:
    return AppConfig()
