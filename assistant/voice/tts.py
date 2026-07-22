from __future__ import annotations

import asyncio
import io
import logging
import tempfile
from pathlib import Path

import edge_tts
import pygame

logger = logging.getLogger(__name__)


class TextToSpeech:
    def __init__(self, voice: str = "ru-RU-DmitryNeural") -> None:
        self.voice = voice
        self._lock: asyncio.Lock | None = None
        self._interrupted = False
        self._init_pygame()

    def _get_lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    def _init_pygame(self) -> None:
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=24000)

    async def speak(self, text: str) -> None:
        if not text or not text.strip():
            return

        async with self._get_lock():
            logger.info("TTS: %s", text)
            self._interrupted = False
            communicate = edge_tts.Communicate(text.strip(), self.voice)
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp_path = Path(tmp.name)

            try:
                await communicate.save(str(tmp_path))
                await asyncio.to_thread(self._play_and_cleanup, tmp_path)
            except Exception:
                tmp_path.unlink(missing_ok=True)
                raise

    def _play_and_cleanup(self, path: Path) -> None:
        try:
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                if self._interrupted:
                    pygame.mixer.music.stop()
                    break
                pygame.time.wait(50)
        finally:
            pygame.mixer.music.unload()
            for _ in range(10):
                try:
                    path.unlink(missing_ok=True)
                    break
                except PermissionError:
                    pygame.time.wait(100)

    async def stop(self) -> None:
        self._interrupted = True
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
