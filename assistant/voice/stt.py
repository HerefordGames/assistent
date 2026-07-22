from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)


class SpeechToText:
    def __init__(
        self,
        model_size: str = "medium",
        language: str = "ru",
        device: str = "auto",
        compute_type: str = "auto",
    ) -> None:
        self.language = language
        self._model_size = model_size
        self._device = device
        self._compute_type = compute_type
        logger.info("Loading Whisper model: %s (device=%s)", model_size, device)
        self._model = WhisperModel(model_size, device=device, compute_type=compute_type)

    def _reload_cpu(self, model_size: str) -> None:
        logger.warning("STT GPU failed, falling back to CPU")
        self._device = "cpu"
        self._compute_type = "int8"
        self._model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        if audio.size == 0:
            return ""

        audio = audio.astype(np.float32)
        if audio.ndim > 1:
            audio = audio.mean(axis=1)

        peak = np.max(np.abs(audio))
        if peak > 0:
            audio = audio / peak

        try:
            segments, _ = self._model.transcribe(
                audio,
                language=self.language,
                beam_size=5,
                vad_filter=True,
            )
        except RuntimeError as exc:
            if self._device != "cpu" and "cublas" in str(exc).lower():
                self._reload_cpu(self._model_size)
                segments, _ = self._model.transcribe(
                    audio,
                    language=self.language,
                    beam_size=5,
                    vad_filter=True,
                )
            else:
                raise
        text = " ".join(segment.text.strip() for segment in segments).strip()
        logger.info("STT result: %s", text)
        return text

    def transcribe_file(self, path: Path) -> str:
        segments, _ = self._model.transcribe(
            str(path),
            language=self.language,
            beam_size=5,
            vad_filter=True,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
