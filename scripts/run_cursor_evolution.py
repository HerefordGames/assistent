"""Run Cursor self-evolution in an isolated subprocess (Windows-safe)."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) < 5:
        print(json.dumps({"success": False, "error": "Usage: run_cursor_evolution.py <prompt_file> <cwd> <api_key> <model>"}))
        return 1

    prompt_file = Path(sys.argv[1])
    cwd = sys.argv[2]
    api_key = sys.argv[3]
    model = sys.argv[4]

    try:
        from cursor_sdk import Agent, AgentOptions, CursorAgentError, LocalAgentOptions
    except ImportError as exc:
        print(json.dumps({"success": False, "error": f"cursor-sdk not installed: {exc}"}))
        return 1

    prompt = prompt_file.read_text(encoding="utf-8")

    try:
        result = Agent.prompt(
            prompt,
            AgentOptions(
                api_key=api_key,
                model=model,
                local=LocalAgentOptions(cwd=cwd),
            ),
        )
    except CursorAgentError as exc:
        print(json.dumps({"success": False, "error": exc.message, "status": "startup_error"}))
        return 1
    except Exception as exc:
        print(json.dumps({"success": False, "error": str(exc), "status": "error"}))
        return 1

    run_id = getattr(result, "id", None) or getattr(result, "run_id", None)
    result_text = getattr(result, "result", "") or ""
    status = getattr(result, "status", "unknown")

    print(
        json.dumps(
            {
                "success": status != "error",
                "status": status,
                "run_id": str(run_id) if run_id else None,
                "result_text": result_text,
                "error": None if status != "error" else "Cursor agent finished with error",
            },
            ensure_ascii=False,
        )
    )
    return 0 if status != "error" else 2


if __name__ == "__main__":
    raise SystemExit(main())
