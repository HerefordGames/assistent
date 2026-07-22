from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import keyboard
import numpy as np
import sounddevice as sd

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000
CHANNELS = 1
DTYPE = "float32"
CHUNK_MS = 100
CHUNK_SAMPLES = int(SAMPLE_RATE * CHUNK_MS / 1000)
SILENCE_THRESHOLD = 0.015


@dataclass
class RecordingResult:
    audio: np.ndarray
    cancelled: bool = False


class VoiceListener:
    def __init__(
        self,
        hotkey: str,
        silence_duration: float = 1.5,
        max_record_seconds: float = 30.0,
        on_toggle: Callable[[bool], None] | None = None,
    ) -> None:
        self.hotkey = hotkey
        self.silence_duration = silence_duration
        self.max_record_seconds = max_record_seconds
        self.on_toggle = on_toggle

        self._listening = False
        self._stop_event = threading.Event()
        self._cancel_event = threading.Event()
        self._record_event: asyncio.Event | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def is_active(self) -> bool:
        return self._listening

    def _get_record_event(self) -> asyncio.Event:
        if self._record_event is None:
            self._record_event = asyncio.Event()
        return self._record_event

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._get_record_event()
        keyboard.add_hotkey(self.hotkey, self._on_hotkey, suppress=False)
        logger.info("Hotkey registered: %s", self.hotkey)

    def stop(self) -> None:
        keyboard.remove_hotkey(self.hotkey)
        self._stop_event.set()
        self.interrupt()

    def interrupt(self) -> None:
        self._cancel_event.set()
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._get_record_event().set)

    def _on_hotkey(self) -> None:
        if self._loop is None:
            return

        if self._listening:
            self._cancel_event.set()
        else:
            self._loop.call_soon_threadsafe(self._get_record_event().set)

    async def wait_for_recording(
        self,
        on_listen_start: Callable[[], Awaitable[None]] | None = None,
    ) -> RecordingResult:
        await self._get_record_event().wait()
        self._get_record_event().clear()
        self._cancel_event.clear()
        self._listening = True

        if self.on_toggle:
            self.on_toggle(True)

        if on_listen_start:
            await on_listen_start()

        try:
            return await asyncio.to_thread(self._record_until_silence)
        finally:
            self._listening = False
            if self.on_toggle:
                self.on_toggle(False)

    def _record_until_silence(self) -> RecordingResult:
        frames: list[np.ndarray] = []
        silent_chunks = 0
        silence_chunks_needed = int(self.silence_duration * 1000 / CHUNK_MS)
        max_chunks = int(self.max_record_seconds * 1000 / CHUNK_MS)
        chunk_count = 0
        speech_started = False

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype=DTYPE,
        ) as stream:
            while chunk_count < max_chunks:
                if self._cancel_event.is_set():
                    logger.info("Recording cancelled")
                    return RecordingResult(audio=np.array([], dtype=np.float32), cancelled=True)

                chunk, _ = stream.read(CHUNK_SAMPLES)
                chunk = chunk.flatten()
                frames.append(chunk)
                chunk_count += 1

                rms = float(np.sqrt(np.mean(chunk**2)))
                if rms > SILENCE_THRESHOLD:
                    speech_started = True
                    silent_chunks = 0
                elif speech_started:
                    silent_chunks += 1
                    if silent_chunks >= silence_chunks_needed:
                        break

        if not frames:
            return RecordingResult(audio=np.array([], dtype=np.float32))

        audio = np.concatenate(frames)
        return RecordingResult(audio=audio, cancelled=False)


class EvolveHotkey:
    """Global hotkey to trigger self-evolution without voice."""

    def __init__(self, hotkey: str) -> None:
        self.hotkey = hotkey
        self._event: asyncio.Event | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def _get_event(self) -> asyncio.Event:
        if self._event is None:
            self._event = asyncio.Event()
        return self._event

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._get_event()
        keyboard.add_hotkey(self.hotkey, self._on_hotkey, suppress=False)
        logger.info("Evolve hotkey registered: %s", self.hotkey)

    def stop(self) -> None:
        try:
            keyboard.remove_hotkey(self.hotkey)
        except (KeyError, ValueError):
            pass
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._get_event().set)

    def _on_hotkey(self) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._get_event().set)

    async def wait_trigger(self) -> None:
        await self._get_event().wait()
        self._get_event().clear()
