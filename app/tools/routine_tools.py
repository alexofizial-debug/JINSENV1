"""Herramientas para crear y ejecutar rutinas por voz."""
from __future__ import annotations

from .. import routines as R
from .base import Tool, ToolError, ToolRegistry


def _find(ctx, name: str) -> dict:
    rs = ctx.memory.list_routines()
    n = R.normalize_phrase(name)
    for r in rs:
        if R.normalize_phrase(r["name"]) == n:
            return r
    hit = R.match_routine(name, rs)
    if hit:
        return hit
    raise ToolError(f"No existe una rutina llamada «{name}».")


def create_routine(ctx, a):
    triggers = a.get("triggers") or []
    if not isinstance(triggers, list):
        raise ToolError("«triggers» debe ser una lista de frases.")
    try:
        R.parse_steps(a["steps"])
    except ValueError as e:
        raise ToolError(str(e)) from e
    ctx.memory.save_routine(a["name"], [str(t) for t in triggers], a["steps"], a.get("schedule", ""), a.get("days", ""),
                            a.get("event", ""))
    when = f" Se ejecutará solo a las {a['schedule']}." if a.get("schedule") else ""
    return f"Rutina «{a['name']}» guardada." + when


def run_routine_tool(ctx, a):
    r = _find(ctx, a["name"])
    errors = R.run_routine(r, ctx_registry(ctx), ctx)
    return "Rutina completada." if not errors else "Rutina con problemas: " + "; ".join(errors)


def ctx_registry(ctx):
    from . import build_registry
    return build_registry()


def list_routines(ctx, a):
    return [f"{r['name']} (frases: {', '.join(r['triggers']) or '—'}; horario: {r['schedule'] or '—'})"
            for r in ctx.memory.list_routines()] or "No hay rutinas creadas."


def delete_routine(ctx, a):
    r = _find(ctx, a["name"])
    ctx.memory.delete_routine(r["name"])
    return f"Rutina «{r['name']}» eliminada."


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    g = ("computer", "memory")
    reg.register(Tool("create_routine", "Crea o actualiza una rutina: una frase activadora (p. ej. «comencemos») ejecuta pasos. "
                      "Pasos, uno por línea, con formato «tipo: valor». Tipos: url (varias separadas por coma), app, folder, say, "
                      "volume, wait, youtube, media, message («contacto | texto»). Pasos extra: open, wait_app, type, clipboard, browser, spotify, notify, routine, set y if/else/end (condiciones: dia, hora, app, internet, bateria, enchufado, var). Opcional: event (disparador) y schedule «HH:MM» y days "
                      "(«lun,mar», «semana», «diario»).",
                      {"name": S, "triggers": {"type": "array", "items": S}, "steps": S, "schedule": S, "days": S,
                       "event": {**S, "description": "startup, app_start:<app>, app_stop:<app>, power_plugged, power_unplugged, internet_up, internet_down"}},
                      create_routine, ["name", "steps"], g,
                      lambda c, a: f"¿Guardo la rutina «{a['name']}» con estos pasos? {a['steps'][:300]}", False))
    reg.register(Tool("run_routine", "Ejecuta una rutina guardada por su nombre.", {"name": S}, run_routine_tool, ["name"], g))
    reg.register(Tool("list_routines", "Lista las rutinas guardadas.", {}, list_routines, [], g))
    reg.register(Tool("delete_routine", "Elimina una rutina.", {"name": S}, delete_routine, ["name"], g,
                      lambda c, a: f"¿Elimino la rutina «{a['name']}»?", False))
