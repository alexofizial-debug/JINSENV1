"""Panel de estado: una foto legible del funcionamiento de JINSEN."""
from __future__ import annotations

import time

from . import __version__
from . import usage as U


def snapshot(ctl) -> dict:
    s = ctl.settings
    sp = U.summary(ctl.memory, s)
    lat = ctl.latency_summary()
    st, label = ctl._compute()
    d = {
        "Versión": __version__,
        "Activo desde hace": f"{(time.time() - ctl.started) / 60:.0f} min",
        "Estado": f"{st}" + (f" — {label}" if label else ""),
        "Modo": s.mode,
        "Micrófono": "activo" if (ctl.mic and ctl.mic.active) else "apagado",
        "Cancelación de eco": "activa" if ctl.echo.available else f"no disponible ({ctl.echo.error or '—'})",
        "Reconocimiento": f"{ctl.transcriber.size} en {ctl.transcriber.device_used or '?'}"
                          f"{'' if ctl._model_ready else ' (cargando…)'}",
        "Activación en dos etapas": (f"activa · omitidas {ctl.stats['prefilter_skipped']} · pasadas {ctl.stats['prefilter_passed']}"
                                     if ctl._wake_tr else "inactiva"),
        "Última frase oída": f"«{ctl.last_heard[0][:60]}» → {ctl.last_heard[1]}" if ctl.last_heard[0] else "—",
        "Modelo de IA (última orden)": ctl.agent.last_model or "—",
        "Gasto estimado": f"hoy US$ {sp['today']['cost']:.2f} · mes US$ {sp['month']['cost']:.2f}"
                          + (f" ({sp['pct']:.0f} % del límite)" if sp["limit"] > 0 else ""),
        "Latencia media": (f"{lat['total_ms']:.0f} ms hasta la 1.ª palabra (oír {lat['stt_ms']:.0f} · pensar {lat['think_ms']:.0f} · "
                           f"voz {lat['tts_ms']:.0f}) · {lat['n']} órdenes") if lat else "sin datos aún",
        "Dictado": "sí" if ctl.dictating else "no",
        "Rutinas · conectores · recordatorios": f"{len(ctl.memory.list_routines())} · "
                                                f"{len([c for c in s.connectors if c.get('enabled', True)])} · {len(ctl.memory.pending_reminders())}",
        "Seguridad": f"PIN {'sí' if s.pin_enabled else 'no'} · memoria {'cifrada' if getattr(ctl.memory, '_key', None) else 'sin cifrar'}",
    }
    try:
        import psutil
        vm = psutil.virtual_memory()
        d["Equipo"] = f"CPU {psutil.cpu_percent(interval=None):.0f} % · RAM {vm.percent:.0f} % ({vm.available / 2**30:.1f} GB libres)"
    except Exception:  # noqa: BLE001
        pass
    return d


def format_status(d: dict) -> str:
    w = max(len(k) for k in d)
    return "\n".join(f"{k:<{w}}  {v}" for k, v in d.items())
