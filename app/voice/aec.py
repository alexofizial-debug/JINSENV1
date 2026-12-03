"""Cancelación de eco y supresión de ruido en tiempo real (WebRTC AEC3, vía el paquete `livekit`).

Funcionamiento: el altavoz entrega aquí, bloque a bloque, lo que está reproduciendo (señal de
referencia, `feed_far`) y el micrófono pasa por `process`, que resta esa señal. Así JINSEN puede
escucharle mientras habla, incluso con parlantes.

Si el motor no está disponible (paquete ausente o error), `available` es False y el sistema usa
un modo de respaldo más conservador (umbrales más altos al interrumpir).
"""
from __future__ import annotations

import logging
import threading

import numpy as np

log = logging.getLogger(__name__)
RATE = 16000
FRAME = 160                   # 10 ms a 16 kHz: tamaño que exige el procesador de audio


class EchoProcessor:
    def __init__(self, enabled: bool = True, noise_suppression: bool = False, delay_ms: int = 120):
        self.available = False
        self.error = ""
        self._lock = threading.Lock()
        self._apm = None
        self._rtc = None
        if enabled:
            self._init(noise_suppression, delay_ms)
        else:
            self.error = "desactivada en Configuración"

    def _init(self, ns: bool, delay_ms: int) -> None:
        try:
            from livekit import rtc
            apm = rtc.AudioProcessingModule(echo_cancellation=True, noise_suppression=ns,
                                            high_pass_filter=True, auto_gain_control=False)
            apm.set_stream_delay_ms(max(0, min(500, int(delay_ms))))
            self._rtc, self._apm, self.available = rtc, apm, True
            log.info("Cancelación de eco activa (AEC3, retardo inicial %s ms)", delay_ms)
        except Exception as e:  # noqa: BLE001 - cualquier fallo => modo de respaldo
            self.error = str(e)
            log.warning("Cancelación de eco no disponible: %s", e)

    def _fail(self, e: Exception) -> None:
        log.exception("Fallo del cancelador de eco; se desactiva")
        self.available, self.error = False, str(e)

    def feed_far(self, pcm16: np.ndarray) -> None:
        """Referencia: lo que suena por el altavoz (int16, 16 kHz). Llamar en tiempo real."""
        if not self.available:
            return
        n = len(pcm16) // FRAME * FRAME
        try:
            with self._lock:
                for i in range(0, n, FRAME):
                    self._apm.process_reverse_stream(
                        self._rtc.AudioFrame(pcm16[i:i + FRAME].tobytes(), RATE, 1, FRAME))
        except Exception as e:  # noqa: BLE001
            self._fail(e)

    def process(self, pcm16: np.ndarray) -> np.ndarray:
        """Micrófono -> micrófono sin eco (int16, 16 kHz, longitud múltiplo de 160)."""
        if not self.available:
            return pcm16
        n = len(pcm16) // FRAME * FRAME
        out = np.empty(len(pcm16), dtype=np.int16)
        out[n:] = pcm16[n:]
        try:
            with self._lock:
                for i in range(0, n, FRAME):
                    fr = self._rtc.AudioFrame(pcm16[i:i + FRAME].tobytes(), RATE, 1, FRAME)
                    self._apm.process_stream(fr)
                    out[i:i + FRAME] = np.frombuffer(fr.data, dtype=np.int16)
        except Exception as e:  # noqa: BLE001
            self._fail(e)
            return pcm16
        return out
