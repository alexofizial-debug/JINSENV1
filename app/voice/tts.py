"""Síntesis de voz neural (edge-tts) con respaldo sin conexión (voces de Windows).

Las frases se sintetizan por adelantado mientras suena la anterior. La reproducción usa un flujo de
salida continuo (callback): de ahí salen el nivel real para animar el núcleo, la señal de referencia
para el cancelador de eco, el "ducking" suave del volumen y el corte sin chasquidos.
"""
from __future__ import annotations

import asyncio
import logging
import os
import queue
import re
import subprocess
import tempfile
import threading
import wave
from typing import Callable

import numpy as np

log = logging.getLogger(__name__)
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# Voces neuronales masculinas en español (y la femenina chilena de referencia).
VOICES = [
    ("es-CL-LorenzoNeural", "Lorenzo — Chile (masculina)"),
    ("es-ES-AlvaroNeural", "Álvaro — España (masculina)"),
    ("es-MX-JorgeNeural", "Jorge — México (masculina)"),
    ("es-AR-TomasNeural", "Tomás — Argentina (masculina)"),
    ("es-CO-GonzaloNeural", "Gonzalo — Colombia (masculina)"),
    ("es-US-AlonsoNeural", "Alonso — EE. UU. (masculina)"),
    ("es-PE-AlexNeural", "Alex — Perú (masculina)"),
    ("es-CL-CatalinaNeural", "Catalina — Chile (femenina)"),
]


def clean_for_speech(t: str) -> str:
    t = re.sub(r"https?://\S+", " enlace ", t)
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", t)
    t = t.replace("%", " por ciento").replace("°C", " grados").replace("km/h", " kilómetros por hora")
    t = re.sub(r"[*_#`~>|]", " ", t).replace("&", " y ")
    return re.sub(r"\s{2,}", " ", re.sub(r"\s*\n+\s*", ". ", t)).strip()


async def _edge(text: str, voice: str, rate: int, pitch: int) -> bytes:
    import edge_tts
    com = edge_tts.Communicate(text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz")
    data = bytearray()
    async for ch in com.stream():
        if ch["type"] == "audio":
            data += ch["data"]
    if not data:
        raise RuntimeError("edge-tts no devolvió audio")
    return bytes(data)


def _decode_mp3(data: bytes) -> tuple[np.ndarray, int]:
    import miniaudio
    d = miniaudio.decode(data, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=24000)
    return np.frombuffer(d.samples, dtype=np.int16).copy(), 24000


_PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $s.SelectVoiceByHints('Male','NotSet',0,[System.Globalization.CultureInfo]'es-ES') } catch {}
$s.Rate = [int]$env:JINSEN_RATE
$s.SetOutputToWaveFile($env:JINSEN_WAV)
$s.Speak($env:JINSEN_TXT)
$s.Dispose()
"""


def _sapi(text: str, rate_pct: int) -> tuple[np.ndarray, int]:
    if os.name != "nt":
        raise RuntimeError("Respaldo de voz solo disponible en Windows")
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        env = {**os.environ, "JINSEN_WAV": path, "JINSEN_TXT": text, "JINSEN_RATE": str(max(-10, min(10, rate_pct // 10)))}
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS], env=env,
                       creationflags=NO_WINDOW, timeout=40, check=True, capture_output=True)
        with wave.open(path, "rb") as w:
            sr, ch = w.getframerate(), w.getnchannels()
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            if ch > 1:
                pcm = pcm[::ch]
        return pcm.copy(), sr
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


OUT_SR = 24000
BLOCK = 480                    # 20 ms a 24 kHz  ->  320 muestras a 16 kHz (2 tramas de 10 ms)
DUCK_GAIN = 0.22


def resample_to(pcm: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    """Remuestreo sencillo (int16 -> int16). Suficiente para voz y para la señal de referencia."""
    if sr_in == sr_out or len(pcm) == 0:
        return pcm
    x = pcm.astype(np.float32)
    if sr_out < sr_in:
        x = np.convolve(x, [0.25, 0.5, 0.25], "same")          # filtro anti-alias básico
    n_out = int(len(x) * sr_out / sr_in)
    y = np.interp(np.arange(n_out) * (sr_in / sr_out), np.arange(len(x)), x)
    return np.clip(y, -32768, 32767).astype(np.int16)


class Speaker:
    """Cola de frases -> síntesis anticipada -> reproducción continua con nivel, referencia de eco y ducking."""

    def __init__(self, settings, on_level: Callable[[float], None], on_start: Callable[[], None],
                 on_idle: Callable[[], None], on_error: Callable[[str], None], echo=None):
        self.settings, self.on_level, self.on_start, self.on_idle, self.on_error = settings, on_level, on_start, on_idle, on_error
        self.echo = echo                                  # EchoProcessor (opcional)
        self._text_q: queue.Queue = queue.Queue()
        self._pcm_q: queue.Queue = queue.Queue(maxsize=3)
        self._ev: queue.SimpleQueue = queue.SimpleQueue()
        self._pending = 0
        self._lock = threading.Lock()
        self._gen = 0                                      # se incrementa al interrumpir: descarta trabajo viejo
        self._cur: list | None = None                      # [gen, pcm24, posición]
        self._gain, self._duck_target = 1.0, 1.0
        self._stream = None
        self._stream_lock = threading.Lock()
        self._edge_ok = True
        self._piper = None
        threading.Thread(target=self._synth_loop, name="tts-synth", daemon=True).start()
        threading.Thread(target=self._event_loop, name="tts-events", daemon=True).start()

    # ------------------------------------------------------------------ API pública
    @property
    def busy(self) -> bool:
        return self._pending > 0

    def say(self, text: str) -> None:
        text = clean_for_speech(text)
        if not text:
            return
        with self._lock:
            self._pending += 1
            gen = self._gen
        self._text_q.put((gen, text))

    def duck(self, on: bool) -> None:
        """Baja (o restablece) suavemente el volumen mientras el usuario habla."""
        self._duck_target = DUCK_GAIN if on else 1.0

    def stop(self) -> None:
        """Interrumpe al instante (con un fundido de 20 ms para evitar el chasquido)."""
        with self._lock:
            self._gen += 1
            for q in (self._text_q, self._pcm_q):
                while True:
                    try:
                        q.get_nowait()
                    except queue.Empty:
                        break
            self._pending = 0
        self._duck_target = 1.0
        self.on_level(0.0)
        self.on_idle()

    def reset_stream(self) -> None:
        """Cierra el flujo de salida; se reabrirá (con el dispositivo elegido) en la próxima frase."""
        with self._stream_lock:
            if self._stream is not None:
                try:
                    self._stream.stop(); self._stream.close()
                except Exception:
                    log.exception("Reiniciando salida de audio")
                self._stream = None

    def close(self) -> None:
        self.stop()
        with self._stream_lock:
            if self._stream is not None:
                try:
                    self._stream.stop(); self._stream.close()
                except Exception:
                    log.exception("Cerrando flujo de salida")
                self._stream = None

    # ------------------------------------------------------------------ flujo de salida
    def _ensure_stream(self) -> None:
        with self._stream_lock:
            if self._stream is not None and self._stream.active:
                return
            if self._stream is not None:                    # se detuvo (p. ej. cambió el dispositivo)
                try:
                    self._stream.close()
                except Exception:
                    pass
            import sounddevice as sd
            from .audio_in import output_device_index
            self._stream = sd.OutputStream(samplerate=OUT_SR, channels=1, dtype="int16", blocksize=BLOCK, callback=self._cb,
                                           latency="low", device=output_device_index(self.settings.output_device))
            self._stream.start()

    def _next_item(self):
        while True:
            try:
                gen, pcm = self._pcm_q.get_nowait()
            except queue.Empty:
                return None
            if gen == self._gen:
                self._ev.put(("start", gen))
                return [gen, pcm, 0]

    def _cb(self, outdata, frames, time_info, status) -> None:
        """Callback de audio: debe ser rápido y no bloquear."""
        try:
            out = np.zeros(frames, dtype=np.float32)
            filled, fade = 0, False
            while filled < frames:
                cur = self._cur
                if cur is not None and cur[0] != self._gen:        # interrumpido: fundido de salida
                    fade, cur = True, cur
                    self._cur = None
                elif cur is None:
                    cur = self._cur = self._next_item()
                    if cur is None:
                        break
                gen, pcm, pos = cur
                chunk = pcm[pos:pos + frames - filled]
                out[filled:filled + len(chunk)] = chunk
                filled += len(chunk)
                cur[2] = pos + len(chunk)
                if fade:
                    break
                if cur[2] >= len(pcm):
                    self._cur = None
                    self._ev.put(("end", gen))
            if fade and filled:
                out[:filled] *= np.linspace(1.0, 0.0, filled, dtype=np.float32)
            g0 = self._gain
            g1 = g0 + (self._duck_target - g0) * 0.35
            self._gain = g1
            out *= np.linspace(g0, g1, frames, dtype=np.float32) * float(self.settings.voice_volume)
            pcm_out = np.clip(out, -32768, 32767).astype(np.int16)
            outdata[:, 0] = pcm_out
            echo = self.echo
            if echo is not None and echo.available:             # referencia exacta de lo que suena
                echo.feed_far(resample_to(pcm_out, OUT_SR, 16000))
            if filled:
                rms = float(np.sqrt(np.mean((pcm_out.astype(np.float32) / 32768.0) ** 2)))
                self.on_level(min(1.0, rms * 5.5))
        except Exception:  # noqa: BLE001
            outdata.fill(0)
            log.exception("Callback de salida")

    def _event_loop(self) -> None:
        while True:
            kind, gen = self._ev.get()
            if kind == "start":
                if gen == self._gen:
                    self.on_start()
            else:
                self._done(gen)

    def _done(self, gen: int) -> None:
        with self._lock:
            if gen != self._gen:
                return
            self._pending = max(0, self._pending - 1)
            idle = self._pending == 0
        if idle:
            self.on_level(0.0)
            self.on_idle()

    # ------------------------------------------------------------------ síntesis
    def _synth(self, text: str) -> tuple[np.ndarray, int]:
        s = self.settings
        if s.voice_engine == "piper":                       # voz local sin Internet (opcional)
            try:
                from .piper_tts import PiperSynth
                if self._piper is None or self._piper.voice_name != s.piper_voice:
                    self._piper = PiperSynth(s.piper_voice, lambda m: self.on_error(m) if m else None)
                return self._piper.synth(text, s.voice_rate)
            except Exception as e:  # noqa: BLE001 - paquete ausente, sin descarga, etc.
                log.warning("Voz local no disponible (%s); uso la voz de Windows", e)
                self.on_error("Voz local no disponible; uso la voz de Windows.")
                return _sapi(text, s.voice_rate)
        if s.voice_engine == "edge" and self._edge_ok:
            try:
                return _decode_mp3(asyncio.run(_edge(text, s.voice_name, s.voice_rate, s.voice_pitch)))
            except Exception as e:  # sin Internet, servicio caído, etc.
                log.warning("edge-tts falló (%s); uso voz de Windows", e)
                self.on_error("Voz neural no disponible; uso la voz de Windows.")
        return _sapi(text, s.voice_rate)

    def _synth_loop(self) -> None:
        while True:
            gen, text = self._text_q.get()
            if gen != self._gen:
                continue
            try:
                pcm, sr = self._synth(text)
                pcm = resample_to(pcm, sr, OUT_SR)
                self._ensure_stream()
            except Exception:
                log.exception("Síntesis o salida de audio fallida")
                self.on_error("No pude generar o reproducir la voz.")
                self._done(gen)
                continue
            if gen == self._gen:
                self._pcm_q.put((gen, pcm))
