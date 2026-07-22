from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from assistant.config import PROJECT_ROOT
from assistant.learning.cursor_cloud import (
    CursorCloudClient,
    is_repo_validation_error,
    is_windows,
    normalize_repo_url,
)

logger = logging.getLogger(__name__)

SCRIPT_PATH = PROJECT_ROOT / "scripts" / "run_cursor_evolution.py"

try:
    from cursor_sdk import CursorAgentError  # noqa: F401

    CURSOR_SDK_AVAILABLE = True
except ImportError:
    CURSOR_SDK_AVAILABLE = False


@dataclass
class CursorRunResult:
    success: bool
    status: str
    run_id: str | None
    result_text: str
    error: str | None = None
    agent_id: str | None = None
    pr_url: str | None = None
    branch: str | None = None
    via: str = "local"


class CursorImprovementClient:
    """Runs Cursor agents to apply code improvements."""

    def __init__(
        self,
        project_root: Path,
        api_key: str = "",
        model: str = "composer-2.5",
        timeout_seconds: int = 900,
        runtime: str = "auto",
        repo_url: str = "",
        starting_ref: str = "",
        auto_create_pr: bool = False,
    ) -> None:
        self.project_root = project_root
        self.api_key = api_key or os.getenv("CURSOR_API_KEY", "")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.runtime = runtime
        self.repo_url = normalize_repo_url(repo_url)
        self.starting_ref = starting_ref.strip() if self.repo_url else ""
        self.auto_create_pr = auto_create_pr
        self._prompt_backup = project_root / "data" / "last_evolution_prompt.md"
        self._cloud = CursorCloudClient(
            api_key=self.api_key,
            model=self.model,
            timeout_seconds=self.timeout_seconds,
        )

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    @property
    def setup_hint(self) -> str:
        if not self.api_key:
            return (
                "Задайте CURSOR_API_KEY в .env "
                "(Cursor Dashboard → Integrations → User API Keys)"
            )
        return ""

    def _save_prompt_backup(self, prompt: str) -> None:
        self._prompt_backup.parent.mkdir(parents=True, exist_ok=True)
        self._prompt_backup.write_text(prompt, encoding="utf-8")

    def _should_use_cloud(self) -> bool:
        if self.runtime == "cloud":
            return True
        if self.runtime == "local":
            return False
        return is_windows()

    def run_improvement(self, prompt: str) -> CursorRunResult:
        if not self.api_key:
            return CursorRunResult(
                success=False,
                status="no_api_key",
                run_id=None,
                result_text="",
                error="CURSOR_API_KEY не задан",
            )

        self._save_prompt_backup(prompt)

        if self._should_use_cloud():
            return self._run_cloud(prompt)

        if not CURSOR_SDK_AVAILABLE:
            return CursorRunResult(
                success=False,
                status="unavailable",
                run_id=None,
                result_text="",
                error="Пакет cursor-sdk не установлен. На Windows используйте runtime: cloud.",
            )

        if not SCRIPT_PATH.exists():
            return CursorRunResult(
                success=False,
                status="error",
                run_id=None,
                result_text="",
                error=f"Скрипт не найден: {SCRIPT_PATH}",
            )

        python_exe = sys.executable
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".md",
            delete=False,
            encoding="utf-8",
        ) as tmp:
            tmp.write(prompt)
            tmp_path = tmp.name

        try:
            logger.info("Launching Cursor local evolution subprocess")
            completed = subprocess.run(
                [
                    python_exe,
                    str(SCRIPT_PATH),
                    tmp_path,
                    str(self.project_root),
                    self.api_key,
                    self.model,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(self.project_root),
                timeout=self.timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            return CursorRunResult(
                success=False,
                status="timeout",
                run_id=None,
                result_text="",
                error=f"Cursor agent timeout ({self.timeout_seconds}s)",
            )
        finally:
            Path(tmp_path).unlink(missing_ok=True)

        stdout = (completed.stdout or "").strip()
        stderr = (completed.stderr or "").strip()

        if stdout:
            try:
                payload = json.loads(stdout.splitlines()[-1])
                return CursorRunResult(
                    success=bool(payload.get("success")),
                    status=str(payload.get("status", "unknown")),
                    run_id=payload.get("run_id"),
                    result_text=str(payload.get("result_text") or ""),
                    error=payload.get("error"),
                    via="local",
                )
            except json.JSONDecodeError:
                logger.warning("Could not parse subprocess output: %s", stdout[:500])

        error_text = stderr or stdout or f"Exit code {completed.returncode}"
        logger.error("Cursor subprocess failed: %s", error_text[:500])

        if "10038" in error_text or "сокет" in error_text.lower():
            logger.info("Local bridge failed on Windows, retrying via cloud REST")
            return self.run_improvement_cloud(prompt)

        return CursorRunResult(
            success=False,
            status="error",
            run_id=None,
            result_text="",
            error=error_text,
        )

    def _run_cloud(self, prompt: str, *, force_json: bool = False) -> CursorRunResult:
        use_repo = bool(self.repo_url) and not force_json
        logger.info(
            "Running Cursor cloud evolution (REST API%s)",
            ", repo mode" if use_repo else ", local JSON mode",
        )
        cloud = self._cloud.run_improvement(
            prompt,
            repo_url=self.repo_url if use_repo else "",
            starting_ref=self.starting_ref if use_repo else "",
            auto_create_pr=self.auto_create_pr if use_repo else False,
            json_output=not use_repo,
        )
        if (
            not cloud.success
            and use_repo
            and is_repo_validation_error(cloud.error)
        ):
            logger.warning(
                "Cursor repo mode failed (%s), retrying without repository",
                cloud.error,
            )
            return self._run_cloud(prompt, force_json=True)

        return CursorRunResult(
            success=cloud.success,
            status=cloud.status,
            run_id=cloud.run_id,
            agent_id=cloud.agent_id,
            result_text=cloud.result_text,
            error=cloud.error,
            pr_url=cloud.pr_url,
            branch=cloud.branch,
            via="cloud",
        )

    def run_improvement_cloud(self, prompt: str) -> CursorRunResult:
        self._save_prompt_backup(prompt)
        return self._run_cloud(prompt)
