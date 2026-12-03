"""Herramientas de memoria persistente, historial y recordatorios."""
from __future__ import annotations

import time
from datetime import datetime

from .base import Tool, ToolError, ToolRegistry


def remember(ctx, a):
    mid = ctx.memory.add_memory(a["content"], a.get("category", "general"))
    return f"Recuerdo guardado (id {mid})."


def recall(ctx, a):
    rows = ctx.memory.list_memories(a.get("query", ""), 40)
    return [{"id": r["id"], "categoria": r["category"], "recuerdo": r["content"]} for r in rows] or "No hay recuerdos que coincidan."


def update_memory(ctx, a):
    if not ctx.memory.update_memory(a["id"], a["content"]):
        raise ToolError("No existe un recuerdo con ese id.")
    return "Recuerdo actualizado."


def forget(ctx, a):
    if not ctx.memory.delete_memory(a["id"]):
        raise ToolError("No existe un recuerdo con ese id.")
    return "Recuerdo eliminado."


def search_history(ctx, a):
    rows = ctx.memory.search_messages(a["query"])
    return [f"[{datetime.fromtimestamp(r['ts']):%Y-%m-%d %H:%M}] {'Usuario' if r['role']=='user' else 'JINSEN'}: {r['text'][:300]}"
            for r in rows] or "No encontré nada en el historial."


def set_reminder(ctx, a):
    if "minutes" in a:
        due = time.time() + a["minutes"] * 60
    elif a.get("at"):
        try:
            due = datetime.strptime(a["at"], "%Y-%m-%d %H:%M").timestamp()
        except ValueError as e:
            raise ToolError("Use el formato 'AAAA-MM-DD HH:MM'.") from e
    else:
        raise ToolError("Indique 'minutes' o 'at'.")
    if due < time.time() - 5:
        raise ToolError("Esa hora ya pasó.")
    ctx.memory.add_reminder(due, a["text"])
    return f"Recordatorio programado para {datetime.fromtimestamp(due):%d-%m-%Y %H:%M}."


def list_reminders(ctx, a):
    return [f"{datetime.fromtimestamp(r['due']):%d-%m %H:%M}: {r['text']}" for r in ctx.memory.pending_reminders()] or "No hay recordatorios pendientes."


def daily_briefing(ctx, a):
    """Datos para el resumen del día: fecha, recordatorios y rutinas de hoy, clima y gasto."""
    from .. import routines as R
    from .. import usage as U
    now = datetime.now()
    data = {"fecha": now.strftime("%Y-%m-%d"), "hora": now.strftime("%H:%M"), "dia_semana": now.weekday()}
    today = [f"{datetime.fromtimestamp(r['due']):%H:%M}: {r['text']}" for r in ctx.memory.pending_reminders()
             if datetime.fromtimestamp(r["due"]).date() == now.date()]
    data["recordatorios_de_hoy"] = today or "ninguno"
    data["rutinas_programadas_hoy"] = [f"{r['schedule']} {r['name']}" for r in ctx.memory.list_routines()
                                       if r.get("schedule") and now.weekday() in R.parse_days(r.get("days", ""))] or "ninguna"
    try:
        from .web_tools import get_weather
        data["clima"] = get_weather(ctx, {})
    except Exception as e:  # noqa: BLE001 - sin Internet o sin ubicación: el resumen sigue sin clima
        data["clima"] = f"no disponible ({e})"
    try:
        s = U.summary(ctx.memory, ctx.settings)
        data["gasto_api_mes_usd"] = round(s["month"]["cost"], 2)
    except Exception:  # noqa: BLE001
        pass
    return data


def register(reg: ToolRegistry) -> None:
    S, I = {"type": "string"}, {"type": "integer"}
    g = ("memory",)
    reg.register(Tool("remember", "Guarda un dato que el usuario pidió recordar o que es claramente útil (nombre, preferencias, proyectos). "
                      "Nunca contraseñas ni datos sensibles.", {"content": S, "category": {**S, "description": "p. ej. persona, preferencia, proyecto, ruta"}},
                      remember, ["content"], g))
    reg.register(Tool("recall", "Consulta los recuerdos guardados (filtro opcional).", {"query": S}, recall, [], g))
    reg.register(Tool("update_memory", "Modifica un recuerdo por su id.", {"id": I, "content": S}, update_memory, ["id", "content"], g))
    reg.register(Tool("forget", "Elimina un recuerdo por su id.", {"id": I}, forget, ["id"], g))
    reg.register(Tool("search_history", "Busca en conversaciones anteriores (p. ej. «¿en qué proyecto trabajábamos?»).",
                      {"query": S}, search_history, ["query"], g))
    reg.register(Tool("set_reminder", "Programa un recordatorio hablado, en N minutos o a una fecha-hora local.",
                      {"text": S, "minutes": {"type": "number"}, "at": {**S, "description": "AAAA-MM-DD HH:MM"}},
                      set_reminder, ["text"], g))
    reg.register(Tool("daily_briefing", "Reúne los datos del resumen del día (fecha, recordatorios y rutinas de hoy, clima, gasto) "
                      "para que usted los resuma en voz alta, de forma breve.", {}, daily_briefing, [], ("memory", "research"),
                      label="Preparando el resumen"))
    reg.register(Tool("list_reminders", "Lista recordatorios pendientes.", {}, list_reminders, [], g))
