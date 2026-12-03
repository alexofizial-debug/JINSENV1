"""Prueba de eco: mide el retardo y el nivel del eco del altavoz en el micrófono y qué tanto lo
suprime el cancelador en este equipo. Se usa en el asistente inicial y en Configuración."""
from __future__ import annotations

import logging
import time

import numpy as np

from .aec import EchoProcessor
from .tts import OUT_SR, resample_to

log = logging.getLogger(__name__)
RATE = 16000
PLAY_SECONDS = 7.0


def synth_speechlike(seconds: float, sr: int, seed: int = 3) -> np.ndarray:
    """Señal parecida a la voz (armónicos + envolvente silábica) para excitar el altavoz."""
    r = np.random.default_rng(seed)
    n = int(seconds * sr)
    t = np.arange(n) / sr
    f = 120 * (1 + .15 * np.sin(2 * np.pi * .7 * t + seed))
    ph = 2 * np.pi * np.cumsum(f) / sr
    sig = sum(np.sin(k * ph) / k for k in range(1, 25))
    env = np.clip(np.sin(2 * np.pi * 3.5 * t + seed * 2) + .3, 0, None) ** 1.5
    sig = sig * env + .05 * r.standard_normal(n) * env
    sig /= np.max(np.abs(sig)) + 1e-9
    return (sig * 0.5 * 32767).astype(np.int16)


def analyze_echo(rec: np.ndarray, ref: np.ndarray, play_idx: int, noise_rms: float,
                 with_aec: bool = True) -> dict:
    """rec/ref: int16 a 16 kHz. play_idx: índice aproximado de `rec` donde empezó a sonar `ref`."""
    r, f = rec.astype(np.float64), ref.astype(np.float64)
    L = len(f)
    size = 1 << int(np.ceil(np.log2(len(r) + L)))
    c = np.fft.irfft(np.fft.rfft(r, size) * np.conj(np.fft.rfft(f, size)), size)
    lo, hi = max(0, play_idx - 1600), min(len(r) - L, play_idx + 12800)
    if hi <= lo:
        return {"echo": False, "reason": "grabación demasiado corta"}
    k = lo + int(np.argmax(c[lo:hi]))
    seg = r[k:k + L]
    rho = float(c[k] / (np.linalg.norm(f) * np.linalg.norm(seg) + 1e-9))
    out = {"echo": rho >= 0.04, "rho": rho, "delay_ms": max(0, int((k - play_idx) / 16)), "erle_db": None}
    p_ref = float(np.mean(f ** 2))
    p_echo = max(float(np.mean(seg ** 2)) - noise_rms ** 2, 1e-6)
    out["erl_db"] = 10 * np.log10(p_ref / p_echo)                 # cuánto cae el nivel del altavoz al micrófono
    out["echo_vs_noise_db"] = 10 * np.log10(p_echo / (noise_rms ** 2 + 1e-6))
    if with_aec and out["echo"]:
        ep = EchoProcessor(True, False, 60)
        if ep.available:
            far = np.zeros(len(rec), dtype=np.int16)
            fs = max(0, k - 960)                                   # la referencia precede al eco ~60 ms
            m = min(L, len(rec) - fs)
            far[fs:fs + m] = ref[:m]
            res = np.zeros(len(rec), dtype=np.int16)
            n = len(rec) // 160 * 160
            for i in range(0, n, 160):
                ep.feed_far(far[i:i + 160])
                res[i:i + 160] = ep.process(rec[i:i + 160])
            a = k + min(int(3.5 * RATE), L // 2)
            b = k + L
            pin, pout = float(np.mean(r[a:b] ** 2)), float(np.mean(res[a:b].astype(np.float64) ** 2))
            out["erle_db"] = 10 * np.log10(pin / (pout + 1e-6))
    return out


def describe(rep: dict, aec_available: bool) -> tuple[str, bool]:
    """Texto para el usuario y recomendación de activar la interrupción por voz."""
    if not rep.get("echo"):
        return ("✔ Casi no se detecta eco del altavoz en el micrófono (auriculares, volumen bajo o buen aislamiento). "
                "Puede permitir interrumpirme hablando sin problemas."), True
    lines = [f"Eco detectado: llega con ~{rep['delay_ms']} ms de retardo, "
             f"{rep['erl_db']:.0f} dB por debajo del volumen original."]
    erle = rep.get("erle_db")
    if not aec_available:
        lines.append("✖ La cancelación de eco no está disponible en este equipo: use auriculares para poder interrumpirme.")
        return "\n".join(lines), False
    if erle is None:
        lines.append("No se pudo medir la supresión.")
        return "\n".join(lines), True
    if erle >= 15:
        lines.append(f"✔ Supresión lograda: {erle:.0f} dB. Puede interrumpirme hablando aunque use parlantes.")
        return "\n".join(lines), True
    if erle >= 8:
        lines.append(f"≈ Supresión moderada: {erle:.0f} dB. Funcionará, pero con parlantes muy altos puede cortarme "
                     "por error; baje un poco el volumen o use auriculares.")
        return "\n".join(lines), True
    lines.append(f"✖ Supresión baja: {erle:.0f} dB. Use auriculares o baje el volumen de los parlantes.")
    return "\n".join(lines), False


def run_echo_test(settings, device_name: str, on_progress=lambda s: None) -> tuple[str, bool, dict]:
    """Reproduce una señal y la graba. Devuelve (texto, recomendar_interrupcion, datos)."""
    import sounddevice as sd
    from .audio_in import device_index
    ref24 = synth_speechlike(PLAY_SECONDS, OUT_SR)
    ref24 = (ref24.astype(np.float32) * max(0.3, float(settings.voice_volume))).astype(np.int16)
    rec_chunks: list = []
    t_rec0: dict = {}
    t_play0: dict = {}
    state = {"pos": 0}

    def in_cb(indata, frames, t, status):
        t_rec0.setdefault("t", time.perf_counter())
        rec_chunks.append(indata[:, 0].copy())

    def out_cb(outdata, frames, t, status):
        pos = state["pos"]
        chunk = ref24[pos:pos + frames]
        outdata[:len(chunk), 0] = chunk
        outdata[len(chunk):, 0] = 0
        if pos == 0:
            t_play0["t"] = time.perf_counter()
        state["pos"] = pos + frames

    on_progress("Prueba de eco: no hable durante unos 9 segundos…")
    ins = sd.InputStream(samplerate=RATE, channels=1, dtype="int16", device=device_index(device_name), callback=in_cb)
    ins.start()
    time.sleep(0.8)                                                  # ruido de fondo sin sonido
    from .audio_in import output_device_index
    outs = sd.OutputStream(samplerate=OUT_SR, channels=1, dtype="int16", blocksize=480, callback=out_cb,
                           device=output_device_index(getattr(settings, "output_device", "")))
    outs.start()
    time.sleep(PLAY_SECONDS + 1.2)
    outs.stop(); outs.close()
    ins.stop(); ins.close()
    rec = np.concatenate(rec_chunks) if rec_chunks else np.zeros(1, np.int16)
    if "t" not in t_play0 or "t" not in t_rec0 or len(rec) < RATE * 3:
        return "✖ No se pudo grabar la prueba (revise el micrófono).", False, {}
    play_idx = int((t_play0["t"] - t_rec0["t"]) * RATE)
    noise = float(np.sqrt(np.mean(rec[:int(0.6 * RATE)].astype(np.float64) ** 2)))
    on_progress("Analizando…")
    ref16 = resample_to(ref24, OUT_SR, RATE)
    echo = EchoProcessor(settings.echo_cancel, settings.noise_suppression, 60)
    rep = analyze_echo(rec, ref16, play_idx, noise, with_aec=settings.echo_cancel)
    text, rec_barge = describe(rep, echo.available)
    if rep.get("echo"):
        settings.aec_delay_ms = int(max(20, min(400, rep["delay_ms"] + 40)))
    return text, rec_barge, rep
