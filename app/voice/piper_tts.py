"""Voz neural LOCAL con Piper (opcional): sin Internet y sin enviar texto a ningún servicio.

Instalación (opcional): pip install piper-tts. La primera vez se descarga la voz elegida (~60-100 MB) desde
huggingface.co/rhasspy/piper-voices. Si algo falla, JINSEN usa la voz de Windows.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import requests

from ..config import models_dir

log = logging.getLogger(__name__)
BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
VOICES = {  # nombre: (idioma, región, voz, calidad)
    "es_MX-claude-high": ("es", "es_MX", "claude", "high"),
    "es_ES-davefx-medium": ("es", "es_ES", "davefx", "medium"),
    "es_ES-sharvard-medium": ("es", "es_ES", "sharvard", "medium"),
    "es_AR-daniela-high": ("es", "es_AR", "daniela", "high"),
}
LABELS = {"es_MX-claude-high": "Claude — México (alta calidad)", "es_ES-davefx-medium": "Davefx — España",
          "es_ES-sharvard-medium": "Sharvard — España", "es_AR-daniela-high": "Daniela — Argentina"}


def model_paths(voice: str) -> tuple[Path, Path]:
    d = models_dir() / "piper"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{voice}.onnx", d / f"{voice}.onnx.json"


def _download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=30) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.replace(dest)


def ensure_voice(voice: str, on_status=lambda s: None) -> tuple[Path, Path]:
    if voice not in VOICES:
        raise ValueError(f"Voz desconocida: {voice}")
    onnx, cfg = model_paths(voice)
    if not (onnx.exists() and cfg.exists()):
        lang, region, name, quality = VOICES[voice]
        base = f"{BASE}/{lang}/{region}/{name}/{quality}/{voice}"
        on_status(f"Descargando la voz local «{voice}» (solo la primera vez)…")
        _download(base + ".onnx", onnx)
        _download(base + ".onnx.json", cfg)
        on_status("")
    return onnx, cfg


class PiperSynth:
    def __init__(self, voice: str, on_status=lambda s: None):
        self.voice_name, self.on_status, self._voice = voice, on_status, None

    def _load(self):
        if self._voice is None:
            from piper import PiperVoice                      # import tardío: el paquete es opcional
            onnx, cfg = ensure_voice(self.voice_name, self.on_status)
            self._voice = PiperVoice.load(str(onnx), config_path=str(cfg))
        return self._voice

    def synth(self, text: str, rate_pct: int = 0) -> tuple[np.ndarray, int]:
        v = self._load()
        length_scale = max(0.6, min(1.6, 1.0 / (1.0 + rate_pct / 100.0)))   # >1 = más lento
        if hasattr(v, "synthesize_stream_raw"):                              # piper-tts 1.2
            data = b"".join(v.synthesize_stream_raw(text, length_scale=length_scale))
            sr = v.config.sample_rate
        else:                                                                # piper-tts 1.3+
            from piper import SynthesisConfig
            chunks = list(v.synthesize(text, syn_config=SynthesisConfig(length_scale=length_scale)))
            data = b"".join(c.audio_int16_bytes for c in chunks)
            sr = chunks[0].sample_rate if chunks else 22050
        if not data:
            raise RuntimeError("Piper no devolvió audio")
        return np.frombuffer(data, dtype=np.int16).copy(), sr
