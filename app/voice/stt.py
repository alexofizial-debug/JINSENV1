"""Reconocimiento de voz local con faster-whisper (CPU, int8). El audio no sale del equipo."""
from __future__ import annotations

import logging
import os
import re
from typing import Callable

import numpy as np

from ..config import models_dir

log = logging.getLogger(__name__)

# Frases que Whisper "alucina" con ruido o silencio.
HALLUCINATIONS = re.compile(
    r"(subt[ií]tulos|amara\.org|gracias por ver|suscr[ií]b|thanks for watching|no olvides|hasta la pr[oó]xima|"
    r"^\W*(gracias|ok|eh|mm+|ah+|um+)\W*$)", re.I)


def cuda_available() -> bool:
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:  # noqa: BLE001
        return False


class Transcriber:
    """device: auto (GPU NVIDIA si hay, si no CPU) | cpu | cuda. Si la GPU falla al cargar, usa la CPU."""

    def __init__(self, model_size: str = "base", on_status: Callable[[str], None] = lambda s: None, device: str = "auto"):
        self.size, self.on_status, self.model = model_size, on_status, None
        self.device, self.device_used = device, ""

    def load(self) -> None:
        if self.model is not None:
            return
        from faster_whisper import WhisperModel
        self.on_status(f"Cargando modelo de voz «{self.size}» (la primera vez se descarga)…")
        threads = max(2, min(4, (os.cpu_count() or 4) // 2))
        if self.device in ("auto", "cuda") and cuda_available():
            try:
                self.model = WhisperModel(self.size, device="cuda", compute_type="float16", download_root=str(models_dir()))
                self.device_used = "cuda"
                log.info("Reconocimiento de voz en GPU (CUDA)")
            except Exception as e:  # noqa: BLE001 - faltan las bibliotecas CUDA/cuDNN, poca VRAM, etc.
                log.warning("GPU no utilizable (%s); se usa la CPU", e)
                self.on_status("GPU no disponible: uso la CPU")
        elif self.device == "cuda":
            log.warning("Se pidió GPU pero no hay una GPU NVIDIA compatible; se usa la CPU")
        if self.model is None:
            self.model = WhisperModel(self.size, device="cpu", compute_type="int8", cpu_threads=threads,
                                      download_root=str(models_dir()))
            self.device_used = "cpu"
        self.on_status("")

    def transcribe(self, audio: np.ndarray, hint_words: str = "") -> str:
        """audio: int16 mono 16 kHz. Devuelve texto ('' si es ruido)."""
        self.load()
        x = audio.astype(np.float32) / 32768.0
        peak = float(np.max(np.abs(x))) or 1.0
        if peak < 0.6:                                              # normaliza voces suaves
            x *= min(4.0, 0.6 / peak)
        segs, _ = self.model.transcribe(
            x, language="es", beam_size=1, vad_filter=True, condition_on_previous_text=False,
            temperature=0.0, initial_prompt=f"Conversación en español de Chile. {hint_words}".strip(),
            no_speech_threshold=0.55)
        parts = []
        for s in segs:
            if s.no_speech_prob > 0.6 or s.avg_logprob < -1.3:
                continue
            parts.append(s.text.strip())
        text = " ".join(parts).strip()
        if hint_words and re.sub(r"\W+", "", text.lower()) == re.sub(r"\W+", "", hint_words.lower()):
            return ""                                     # Whisper repitió el texto-guía (ruido)
        if not text or HALLUCINATIONS.search(text):
            return ""
        return text
