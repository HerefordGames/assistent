from __future__ import annotations

import json
import logging
import platform
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

API_BASE = "https://api.cursor.com/v1"
TERMINAL_STATUSES = {"FINISHED", "ERROR", "CANCELLED", "EXPIRED"}


@dataclass
class CloudRunResult:
    success: bool
    status: str
    agent_id: str | None
    run_id: str | None
    result_text: str
    error: str | None = None
    pr_url: str | None = None
    branch: str | None = None


PLACEHOLDER_REPO_MARKERS = (
    "github.com/you/",
    "your-org/your-repo",
    "ваш_логин",
    "your-username",
)


def is_placeholder_repo_url(repo_url: str) -> bool:
    normalized = repo_url.strip().lower()
    if not normalized:
        return True
    return any(marker in normalized for marker in PLACEHOLDER_REPO_MARKERS)


def normalize_repo_url(repo_url: str) -> str:
    cleaned = repo_url.strip()
    if is_placeholder_repo_url(cleaned):
        return ""
    return cleaned


def is_windows() -> bool:
    return platform.system().lower() == "windows"


def is_repo_validation_error(error: str | None) -> bool:
    if not error:
        return False
    lowered = error.lower()
    return (
        "validation_error" in lowered
        or "failed to verify existence of branch" in lowered
        or ("repository" in lowered and "branch" in lowered)
    )


class CursorCloudClient:
    """Run Cursor cloud agents via REST API (no local bridge)."""

    def __init__(
        self,
        api_key: str,
        model: str = "composer-2.5",
        timeout_seconds: int = 900,
        poll_interval_seconds: float = 5.0,
        create_timeout_seconds: int = 180,
        request_timeout_seconds: int = 90,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.poll_interval_seconds = poll_interval_seconds
        self.create_timeout_seconds = create_timeout_seconds
        self.request_timeout_seconds = request_timeout_seconds

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def run_improvement(
        self,
        prompt: str,
        *,
        repo_url: str = "",
        starting_ref: str = "",
        auto_create_pr: bool = False,
        json_output: bool = False,
        mode: str = "agent",
        model: str | None = None,
        model_params: list[dict[str, Any]] | None = None,
        timeout_seconds: int | None = None,
    ) -> CloudRunResult:
        if not self.api_key:
            return CloudRunResult(
                success=False,
                status="no_api_key",
                agent_id=None,
                run_id=None,
                result_text="",
                error="CURSOR_API_KEY не задан",
            )

        selected_model = model or self.model
        body: dict[str, Any] = {
            "prompt": {"text": prompt},
            "model": {"id": selected_model},
        }
        if model_params:
            body["model"]["params"] = model_params
        if mode in {"plan", "agent"}:
            body["mode"] = mode
        if repo_url:
            repo_entry: dict[str, str] = {"url": repo_url}
            if starting_ref:
                repo_entry["startingRef"] = starting_ref
            body["repos"] = [repo_entry]
            body["autoCreatePR"] = auto_create_pr
        elif json_output:
            body["prompt"]["text"] = (
                prompt
                + "\n\nВерни ТОЛЬКО валидный JSON без markdown:\n"
                '{"summary":"кратко что сделано","files":[{"path":"assistant/...","content":"полный код"}]}\n'
                "Пути относительно корня проекта. Минимальные рабочие изменения."
            )

        deadline_seconds = timeout_seconds or self.timeout_seconds
        return self._execute_run(body, deadline_seconds=deadline_seconds)

    def _create_agent(self, body: dict[str, Any]) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in (1, 2):
            try:
                return self._request(
                    "POST",
                    "/agents",
                    body,
                    timeout_seconds=self.create_timeout_seconds,
                )
            except (TimeoutError, RuntimeError) as exc:
                last_error = exc
                if attempt == 1 and "timed out" in str(exc).lower():
                    logger.warning(
                        "Cursor create timed out (attempt %s), retrying...",
                        attempt,
                    )
                    time.sleep(3)
                    continue
                raise
        raise last_error or RuntimeError("Cursor create failed")

    def _execute_run(
        self,
        body: dict[str, Any],
        *,
        deadline_seconds: int,
    ) -> CloudRunResult:
        try:
            created = self._create_agent(body)
        except Exception as exc:
            logger.exception("Cursor cloud create failed")
            error = str(exc)
            if "timed out" in error.lower():
                error = (
                    "Cursor Cloud не ответил вовремя при запуске агента. "
                    "Повторите позже или увеличьте create_timeout_seconds в config.yaml."
                )
            return CloudRunResult(
                success=False,
                status="startup_error",
                agent_id=None,
                run_id=None,
                result_text="",
                error=error,
            )

        agent = created.get("agent") or {}
        run = created.get("run") or {}
        agent_id = str(agent.get("id") or "")
        run_id = str(run.get("id") or "")
        if not agent_id or not run_id:
            return CloudRunResult(
                success=False,
                status="error",
                agent_id=agent_id or None,
                run_id=run_id or None,
                result_text="",
                error="Cursor cloud: пустой agent/run id в ответе",
            )

        deadline = time.monotonic() + deadline_seconds
        last_status = str(run.get("status") or "RUNNING")
        result_text = ""
        pr_url: str | None = None
        branch: str | None = None
        run_mode = body.get("mode", "agent")
        run_model = (body.get("model") or {}).get("id", self.model)

        logger.info(
            "Cursor cloud started: agent=%s run=%s mode=%s model=%s",
            agent_id,
            run_id,
            run_mode,
            run_model,
        )

        while time.monotonic() < deadline:
            try:
                run_data = self._request(
                    "GET",
                    f"/agents/{agent_id}/runs/{run_id}",
                    timeout_seconds=self.request_timeout_seconds,
                )
            except Exception as exc:
                logger.warning("Cursor cloud poll failed: %s", exc)
                time.sleep(self.poll_interval_seconds)
                continue

            last_status = str(run_data.get("status") or last_status)
            if last_status in TERMINAL_STATUSES:
                result_text = str(run_data.get("result") or "")
                git = run_data.get("git") or {}
                branches = git.get("branches") or []
                for item in branches:
                    if item.get("prUrl"):
                        pr_url = str(item["prUrl"])
                    if item.get("branch"):
                        branch = str(item["branch"])
                success = last_status == "FINISHED"
                error = None if success else (
                    result_text[:300] if result_text else f"Cursor cloud run {last_status}"
                )
                logger.info(
                    "Cursor cloud finished: status=%s agent=%s run=%s branch=%s pr=%s",
                    last_status,
                    agent_id,
                    run_id,
                    branch,
                    pr_url,
                )
                return CloudRunResult(
                    success=success,
                    status=last_status,
                    agent_id=agent_id,
                    run_id=run_id,
                    result_text=result_text,
                    error=error,
                    pr_url=pr_url,
                    branch=branch,
                )

            logger.debug("Cursor cloud polling: status=%s run=%s", last_status, run_id)

            time.sleep(self.poll_interval_seconds)

        return CloudRunResult(
            success=False,
            status="timeout",
            agent_id=agent_id,
            run_id=run_id,
            result_text=result_text,
            error=f"Cursor cloud timeout ({deadline_seconds}s)",
        )

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        timeout_seconds: int | None = None,
    ) -> dict[str, Any]:
        url = f"{API_BASE}{path}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(url, data=payload, headers=headers, method=method)
        timeout = timeout_seconds or self.request_timeout_seconds
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Cursor API {exc.code}: {detail[:500]}") from exc
        except urllib.error.URLError as exc:
            reason = str(exc.reason)
            if "timed out" in reason.lower():
                raise TimeoutError(f"Cursor API timeout ({timeout}s): {reason}") from exc
            raise RuntimeError(f"Cursor API network error: {exc}") from exc
        except TimeoutError:
            raise TimeoutError(f"Cursor API timeout ({timeout}s)") from None

        if not raw.strip():
            return {}
        return json.loads(raw)
