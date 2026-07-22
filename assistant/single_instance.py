from __future__ import annotations

import hashlib
import logging
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def _mutex_name(project_root: Path) -> str:
    digest = hashlib.sha256(str(project_root.resolve()).encode()).hexdigest()[:16]
    return f"Local\\VoiceAssistant_{digest}"


class SingleInstanceLock:
    """Prevent multiple assistant instances on Windows."""

    def __init__(self, project_root: Path) -> None:
        self._name = _mutex_name(project_root)
        self._handle = None

    def acquire(self) -> bool:
        if sys.platform != "win32":
            return True

        import ctypes

        kernel32 = ctypes.windll.kernel32
        self._handle = kernel32.CreateMutexW(None, False, self._name)
        already_running = kernel32.GetLastError() == 183
        if already_running:
            logger.error("Assistant is already running.")
            if self._handle:
                kernel32.CloseHandle(self._handle)
                self._handle = None
            return False
        return True

    def release(self) -> None:
        if sys.platform != "win32" or not self._handle:
            return

        import ctypes

        ctypes.windll.kernel32.CloseHandle(self._handle)
        self._handle = None
