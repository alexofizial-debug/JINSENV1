"""Informe de diagnóstico: reúne en un archivo de texto lo necesario para entender un fallo,
SIN claves ni contenido de conversaciones (las claves se ocultan y solo se citan acciones y resultados)."""
from __future__ import annotations

import logging
import os
import platform
import re
import socket
import sys
import time
from datetime import datetime
from pathlib import Path

from . import __version__
from .config import data_dir, get_api_key

log = logging.getLogger(__name__)
SECRET = re.compile(r"(sk-ant-[A-Za-z0-9_\-]+|sk-[A-Za-z0-9_\-]{20,}|Bearer\s+[A-Za-z0-9._\-]+|x-api-key[:=]\s*\S+)", re.I)


def scrub(text: str) -> str:
    return SECRET.sub("[oculto]", text)


def _check(host: str, port: int = 443) -> str:
    t0 = time.time()
    try:
        socket.create_connection((host, port), timeout=4).close()
        return f"ok ({(time.time() - t0) * 1000:.0f} ms)"
    except OSError as e:
        return f"FALLA ({e.__class__.__name__})"


def _devices() -> list[str]:
    try:
        import sounddevice as sd
        lines = []
        for i, d in enumerate(sd.query_devices()):
            kinds = ("E" if d["max_input_channels"] else "") + ("S" if d["max_output_channels"] else "")
            lines.append(f"  [{i}] {d['name']} ({kinds}) {int(d['default_samplerate'])} Hz")
        return lines or ["  (ninguno)"]
    except Exception as e:  # noqa: BLE001
        return [f"  no se pudo consultar: {e}"]


def _versions() -> list[str]:
    out = []
    for mod in ("PySide6", "anthropic", "faster_whisper", "ctranslate2", "edge_tts", "sounddevice", "numpy", "livekit", "psutil"):
        try:
            m = __import__(mod)
            v = getattr(m, "__version__", None)
            if v is None:
                from importlib.metadata import version
                v = version(mod.replace("_", "-"))
            out.append(f"  {mod}: {v}")
        except Exception:
            out.append(f"  {mod}: no disponible")
    return out


def build_report(settings, memory, state: dict | None = None, network: bool = True) -> str:
    """state: datos del controlador (eco, modelo de voz, micrófono...)."""
    st = state or {}
    L: list[str] = []
    add = L.append
    add(f"INFORME DE DIAGNÓSTICO DE JINSEN — {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("=" * 64)
    add(f"Versión: {__version__}  |  {'instalada (ejecutable)' if getattr(sys, 'frozen', False) else 'desde código'}")
    add(f"Sistema: {platform.platform()}  |  Python {platform.python_version()}")
    try:
        import psutil
        vm = psutil.virtual_memory()
        add(f"CPU: {psutil.cpu_count()} núcleos, uso {psutil.cpu_percent(interval=0.3):.0f} %  |  "
            f"RAM: {vm.total / 2**30:.1f} GB, {vm.percent:.0f} % en uso")
    except Exception:
        pass
    add("")
    add("— ESTADO —")
    for k, v in st.items():
        add(f"  {k}: {v}")
    add("")
    add("— CONFIGURACIÓN (sin secretos) —")
    add(f"  proveedor: {settings.provider}  modelo: {settings.model}  complejo: {settings.model_complex} "
        f"(selección automática: {'sí' if settings.smart_model else 'no'})")
    add(f"  clave de Anthropic configurada: {'sí' if get_api_key('anthropic') else 'NO'}")
    add(f"  micrófono: {settings.mic_device or 'predeterminado'}  sensibilidad: {settings.mic_sensitivity}  "
        f"eco: {settings.echo_cancel}  ruido: {settings.noise_suppression}  interrupción: {settings.barge_in}")
    add(f"  salida: {settings.output_device or 'predeterminada'}  voz: {settings.voice_engine}/{settings.voice_name} "
        f"vel {settings.voice_rate} tono {settings.voice_pitch}")
    add(f"  reconocimiento: {settings.stt_model}  activación: «{settings.wake_word}» (exigida: {settings.wake_enabled})")
    add(f"  herramientas desactivadas: {', '.join(settings.disabled_tools) or 'ninguna'}")
    add(f"  límite mensual: {settings.monthly_limit_usd or 'sin límite'}")
    add("")
    add("— DISPOSITIVOS DE AUDIO (E=entrada, S=salida) —")
    L.extend(_devices())
    add("")
    if network:
        add("— CONEXIONES —")
        for h in ("api.anthropic.com", "speech.platform.bing.com", "www.youtube.com", "api.open-meteo.com"):
            add(f"  {h}: {_check(h)}")
        add("")
    add("— PAQUETES —")
    L.extend(_versions())
    add("")
    try:
        from . import usage as U
        s = U.summary(memory, settings)
        add("— GASTO ESTIMADO DE LA API —")
        add(f"  hoy: {s['today']['cost']:.3f} USD ({s['today']['calls']} consultas)  mes: {s['month']['cost']:.3f} USD "
            f"({s['month']['calls']} consultas)")
    except Exception:
        pass
    add("")
    add("— LATENCIA (últimas órdenes) —")
    add(f"  {st.get('latencia', 'sin datos')}")
    add("")
    add("— DATOS —")
    add(f"  recuerdos: {len(memory.list_memories())}  contactos: {len(memory.list_contacts())}  "
        f"rutinas: {len(memory.list_routines())}  recordatorios pendientes: {len(memory.pending_reminders())}")
    add("")
    add("— ÚLTIMAS 25 ACCIONES (solo herramienta y resultado) —")
    for r in memory.recent_actions(25):
        add(f"  {datetime.fromtimestamp(r['ts']):%H:%M:%S}  {r['tool']:<18} {r['outcome']}")
    add("")
    add("— ÚLTIMAS 80 LÍNEAS DEL REGISTRO TÉCNICO —")
    try:
        lines = (data_dir() / "jinsen.log").read_text(encoding="utf-8", errors="replace").splitlines()[-80:]
        L.extend("  " + scrub(x) for x in lines)
    except OSError:
        add("  (sin registro)")
    return scrub("\n".join(L))


def save_report(text: str) -> Path:
    from .tools.winapi import known_folder
    folder = known_folder("Documents") / "JINSEN"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        folder = data_dir()
    path = folder / f"diagnostico-{datetime.now():%Y%m%d-%H%M%S}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def reveal(path: Path) -> None:
    """Abre el Explorador mostrando el archivo."""
    import subprocess
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(path)])
    else:
        from .tools.winapi import open_path
        open_path(path.parent)
