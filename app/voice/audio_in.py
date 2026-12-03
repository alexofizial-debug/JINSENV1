"""Captura del micrófono: cancelación de eco, detección de voz (VAD adaptativo) e interrupciones.

El audio solo se procesa en este equipo (nunca se envía a Internet) y solo se transcribe cuando
se detecta voz. Mientras el asistente habla, el micrófono sigue escuchando: se le resta el eco, y si
el usuario habla de forma sostenida se baja el volumen (ducking), se confirma la interrupción y se
CONSERVA lo que dijo para transcribirlo.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from collections import deque
from typing import Callable

import numpy as np

log = logging.getLogger(__name__)
RATE = 16000
FRAME = 480                 # 30 ms
PRE_ROLL = 14               # ~0.4 s previos al inicio de la voz
END_SILENCE = 20            # ~0.6 s de silencio cierra la frase
MAX_FRAMES = int(25 / 0.03)
MIN_VOICED = 8              # ~0.25 s mínimos de voz
MIN_ABS_RMS = 330.0
# --- interrupciones mientras el asistente habla
CONFIRM_FRAMES = 10         # ~0.3 s de voz sostenida confirman la interrupción
WARMUP_FRAMES = int(4 / 0.03)  # los primeros ~4 s de voz el cancelador aún converge: umbral más alto
WARMUP_MULT = 3.2
SPEAK_MULT = 1.9            # con cancelación de eco ya convergida
NOAEC_MULT = 3.2            # sin cancelación de eco (modo de respaldo)
TAIL_FRAMES = 8             # ~0.25 s de cautela tras terminar de hablar (cola de eco)


def list_input_devices() -> list[tuple[int, str]]:
    """Micrófonos disponibles (sin duplicados entre APIs de audio)."""
    import sounddevice as sd
    try:
        default_api = sd.query_hostapis(sd.default.hostapi)["index"] if sd.default.hostapi >= 0 else None
    except Exception:
        default_api = None
    out, seen = [], set()
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and (default_api is None or d["hostapi"] == default_api):
            name = d["name"]
            if name not in seen:
                seen.add(name)
                out.append((i, name))
    return out


def suggest_sensitivity(floor: float) -> int:
    """Sensibilidad (1-10) recomendada según el ruido ambiente: sala silenciosa -> más sensible; ruidosa -> menos."""
    return 7 if floor < 100 else 6 if floor < 200 else 5 if floor < 350 else 4 if floor < 700 else 3


def list_output_devices() -> list[tuple[int, str]]:
    """Salidas de audio disponibles (sin duplicados entre APIs de audio)."""
    import sounddevice as sd
    try:
        default_api = sd.query_hostapis(sd.default.hostapi)["index"] if sd.default.hostapi >= 0 else None
    except Exception:
        default_api = None
    out, seen = [], set()
    for i, d in enumerate(sd.query_devices()):
        if d["max_output_channels"] > 0 and (default_api is None or d["hostapi"] == default_api) and d["name"] not in seen:
            seen.add(d["name"])
            out.append((i, d["name"]))
    return out


def output_device_index(name: str):
    if not name:
        return None
    for i, n in list_output_devices():
        if n == name:
            return i
    return None


def device_index(name: str):
    if not name:
        return None
    for i, n in list_input_devices():
        if n == name:
            return i
    return None


class Microphone:
    """Segmenta el audio en frases y llama a on_utterance(np.int16) por cada una.

    is_speaking(): True mientras el asistente está hablando.
    on_duck(bool): pide bajar/restablecer el volumen del asistente.
    on_barge_in(): el usuario interrumpió de forma sostenida (se debe callar al asistente).
    """

    def __init__(self, device_name: str, sensitivity: int, on_utterance: Callable[[np.ndarray], None],
                 on_level: Callable[[float], None], is_speaking: Callable[[], bool], echo=None,
                 allow_barge_in: bool = True, on_duck: Callable[[bool], None] | None = None,
                 on_barge_in: Callable[[], None] | None = None, on_error: Callable[[str], None] | None = None,
                 on_chunk: Callable[[np.ndarray, int], None] | None = None):
        self.device_name, self.on_utterance, self.on_level = device_name, on_utterance, on_level
        self.is_speaking, self.echo, self.allow_barge_in = is_speaking, echo, allow_barge_in
        self.on_duck, self.on_barge_in, self.on_error = on_duck, on_barge_in, on_error
        self.on_chunk = on_chunk                       # (audio, flags): bit0 = continúa una frase cortada, bit1 = se cortó a mitad
        self.floor = 200.0                             # ruido ambiente aprendido (se usa para calibrar la sensibilidad)
        self.end_silence = END_SILENCE                 # el dictado lo acorta para escribir más rápido
        self.chunk_frames: int | None = None           # dictado: corta las frases largas cada ~3,5 s en una pausa breve
        self.factor = 3.5 - 0.22 * max(1, min(10, sensitivity))
        self._q: queue.Queue = queue.Queue(maxsize=200)
        self._stream = None
        self._run = False
        self._thread: threading.Thread | None = None

    @property
    def active(self) -> bool:
        return self._run

    @property
    def aec_on(self) -> bool:
        return bool(self.echo is not None and self.echo.available)

    def start(self) -> None:
        if self._run:
            return
        import sounddevice as sd
        self._stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=FRAME,
                                      device=device_index(self.device_name), callback=self._cb)
        self._run = True
        self._stream.start()
        self._thread = threading.Thread(target=self._loop, name="mic-vad", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._run = False
        if self._stream is not None:
            try:
                self._stream.stop(); self._stream.close()
            except Exception:
                log.exception("Cerrando micrófono")
            self._stream = None

    def _cb(self, indata, frames, t, status):
        try:
            self._q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    def _duck(self, on: bool) -> None:
        if self.on_duck:
            try:
                self.on_duck(on)
            except Exception:
                log.exception("on_duck")

    # ------------------------------------------------------------------
    def _loop(self) -> None:
        """Si algo inesperado falla, el hilo de audio se reinicia solo (nunca deja el micrófono mudo)."""
        failures = 0
        while self._run:
            try:
                self._loop_inner()
            except Exception:  # noqa: BLE001
                failures += 1
                log.exception("Fallo en el hilo del micrófono (reinicio %s)", failures)
                time.sleep(0.2)

    def _loop_inner(self) -> None:
        pre: deque = deque(maxlen=PRE_ROLL)
        buf: list = []
        in_speech, voiced, silence, n_voiced = False, 0, 0, 0
        during_speaking, confirmed, ducked = False, False, False
        rms_buf: list = []
        starts_cont = False
        floor, echo_est, play_frames, tail = 200.0, 0.0, 0, 0
        calib: list = []                                   # los primeros ~0,8 s de calma calibran el ruido ambiente
        seen_max, frames_seen = 0.0, 0
        while self._run:
            try:
                fr = self._q.get(timeout=0.3)
            except queue.Empty:
                continue
            if self.aec_on:
                fr = self.echo.process(fr)                         # resta el eco del altavoz
            x = fr.astype(np.float32)
            x -= x.mean()
            rms = float(np.sqrt(np.mean(x * x))) + 1e-6
            frames_seen += 1
            seen_max = max(seen_max, rms)
            if frames_seen == 170 and seen_max < 1.0 and self.on_error:        # ~5 s sin señal
                self.on_error("El micrófono no entrega señal. Revise Windows > Privacidad > Micrófono.")
            self.on_level(min(1.0, (rms / 2500.0) ** 0.7))
            if len(calib) < 25 and not self.is_speaking():
                calib.append(rms)
                if len(calib) == 25:
                    med = float(np.median(calib))
                    if max(calib) < max(3 * med, 400):        # sin voz durante la calibración: se adopta como piso inicial
                        floor = min(1500.0, max(50.0, med))
            self.floor = floor

            speaking = bool(self.is_speaking())
            if speaking:
                play_frames += 1
                tail = TAIL_FRAMES
            elif tail:
                tail -= 1
            if speaking and not self.allow_barge_in:                # sin interrupción por voz: se ignora todo
                buf, in_speech, voiced, silence, n_voiced = [], False, 0, 0, 0
                pre.clear()
                if ducked:
                    ducked = False; self._duck(False)
                continue

            base = max(MIN_ABS_RMS, floor * self.factor)
            if speaking:
                mult = (WARMUP_MULT if play_frames < WARMUP_FRAMES else SPEAK_MULT) if self.aec_on else NOAEC_MULT
                thr = max(base * mult, echo_est * 3.0)              # eco residual estimado
            elif tail:
                thr = base * (1.5 if self.aec_on else NOAEC_MULT)
            else:
                thr = base
            speech = rms > thr
            if not speech:
                if speaking:
                    echo_est = rms if echo_est == 0 else echo_est * 0.97 + rms * 0.03
                elif not in_speech:
                    floor = min(3000.0, floor * 0.97 + rms * 0.03)  # ruido ambiente adaptativo

            if not in_speech:
                pre.append(fr)
                voiced = voiced + 1 if speech else 0
                if voiced >= 3:
                    in_speech, silence, n_voiced = True, 0, voiced
                    buf = list(pre)
                    rms_buf = [0.0] * len(buf)
                    starts_cont = False
                    pre.clear()
                    during_speaking, confirmed = speaking, not speaking
                    if speaking and not ducked:                      # el usuario empieza a hablar: baja el volumen
                        ducked = True; self._duck(True)
            else:
                buf.append(fr)
                rms_buf.append(rms)
                silence = 0 if speech else silence + 1
                if speech:
                    n_voiced += 1
                if during_speaking and not confirmed and n_voiced >= CONFIRM_FRAMES:
                    confirmed = True                                  # interrupción sostenida: se confirma
                    if self.on_barge_in:
                        try:
                            self.on_barge_in()
                        except Exception:
                            log.exception("on_barge_in")
                if self.chunk_frames and in_speech and len(buf) >= self.chunk_frames and not during_speaking:
                    recent = rms_buf[-25:]                            # busca el punto más silencioso reciente
                    j = len(buf) - len(recent) + int(np.argmin(recent))
                    if rms_buf[j] < thr * 0.7 or len(buf) >= int(self.chunk_frames * 1.7):
                        part, buf, rms_buf = buf[:j + 1], buf[j + 1:], rms_buf[j + 1:]
                        flags = (1 if starts_cont else 0) | 2
                        starts_cont = True
                        n_voiced = sum(1 for r_ in rms_buf if r_ > thr)
                        if len(part) >= MIN_VOICED:
                            try:
                                (self.on_chunk or (lambda a_, f_: self.on_utterance(a_)))(np.concatenate(part), flags)
                            except Exception:
                                log.exception("on_chunk")
                if silence >= self.end_silence or len(buf) >= MAX_FRAMES:
                    audio = np.concatenate(buf)
                    ok = n_voiced >= MIN_VOICED and (confirmed or not during_speaking)
                    buf, in_speech, voiced, silence, n_voiced = [], False, 0, 0, 0
                    if ducked:
                        ducked = False; self._duck(False)            # falsa alarma o ya interrumpido: restablece
                    if ok:
                        try:
                            if starts_cont and self.on_chunk:
                                self.on_chunk(audio, 1)               # último trozo de una frase larga
                            else:
                                self.on_utterance(audio)              # lo dicho al interrumpir se conserva
                        except Exception:
                            log.exception("on_utterance")
                    starts_cont = False
