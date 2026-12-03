"""Automatización por interfaz (UI Automation de Windows): listar y pulsar controles por su nombre.

Seguridad: cada clic o escritura pide confirmación mostrando la ventana y el control; los nombres que suenan
destructivos (eliminar, pagar, enviar, desinstalar…) exigen «confirmo». Nunca escribe en campos de contraseña ni
en terminales, ni actúa sobre la propia ventana de JINSEN.
"""
from __future__ import annotations

import difflib
import re

from . import winapi as W
from .base import Tool, ToolError, ToolRegistry
from .system_tools import TERMINAL_HINTS

DANGEROUS = re.compile(r"\b(eliminar|borrar|suprimir|quitar todo|vaciar|formatear|desinstalar|pagar|comprar|confirmar (pedido|compra)|"
                       r"enviar|send|delete|remove|erase|format|uninstall|buy|purchase|pay|apagar|reiniciar|cerrar sesion|sign out)\b")
CLICKABLE = ("ButtonControl", "MenuItemControl", "TabItemControl", "CheckBoxControl", "HyperlinkControl",
             "ListItemControl", "RadioButtonControl", "SplitButtonControl", "TreeItemControl")
EDITABLE = ("EditControl", "ComboBoxControl")
MAX_NODES = 700


class Ctl:
    """Un control de la interfaz (abstracción para poder probar sin Windows)."""

    def __init__(self, name: str, kind: str, invoke=None, set_value=None, password: bool = False):
        self.name, self.kind, self.invoke, self.set_value, self.password = name, kind, invoke, set_value, password


class Backend:
    """Acceso real a UI Automation (paquete `uiautomation`, solo Windows)."""

    def foreground(self) -> tuple[str, list[Ctl]]:
        try:
            import uiautomation as auto
        except ImportError as e:
            raise ToolError("La automatización por interfaz necesita el paquete «uiautomation» (solo Windows).") from e
        win = auto.GetForegroundControl().GetTopLevelControl()
        out, count = [], [0]

        def walk(c, depth):
            if depth > 14 or count[0] > MAX_NODES:
                return
            for ch in c.GetChildren():
                count[0] += 1
                kind, name = ch.ControlTypeName, (ch.Name or "").strip()
                if name and kind in CLICKABLE + EDITABLE and not ch.IsOffscreen:
                    def invoke(ch=ch):
                        try:
                            ch.GetInvokePattern().Invoke()
                        except Exception:  # noqa: BLE001
                            ch.Click(simulateMove=False)

                    def set_value(text, ch=ch):
                        ch.GetValuePattern().SetValue(text)
                    out.append(Ctl(name, kind, invoke, set_value, bool(getattr(ch, "IsPassword", False))))
                walk(ch, depth + 1)

        walk(win, 0)
        return win.Name or "", out


_backend = Backend


def _controls(a):
    if W.foreground_is_self():
        raise ToolError("La ventana activa es JINSEN: haga clic en el programa que quiere controlar.")
    title, ctls = _backend().foreground()
    if any(h in W.norm(title) for h in TERMINAL_HINTS):
        raise ToolError("Por seguridad no controlo terminales ni consolas.")
    return title, ctls


def find_control(ctls: list[Ctl], name: str, kinds: tuple[str, ...]) -> Ctl | None:
    q = W.norm(name).strip()
    pool = [c for c in ctls if c.kind in kinds]
    names = {W.norm(c.name): c for c in reversed(pool)}
    if q in names:
        return names[q]
    sub = [n for n in names if q and (q in n or n in q) and len(n) > 1]
    if sub:
        return names[min(sub, key=lambda n: abs(len(n) - len(q)))]
    m = difflib.get_close_matches(q, list(names), n=1, cutoff=0.78)
    return names[m[0]] if m else None


def ui_list(ctx, a):
    title, ctls = _controls(a)
    seen, items = set(), []
    for c in ctls:
        if c.kind in CLICKABLE and c.name not in seen:
            seen.add(c.name)
            items.append(c.name)
    return {"ventana": title, "controles": items[:60]} if items else f"No encontré controles pulsables en «{title}»."


def _click_confirm(ctx, a):
    title, ctls = _controls(a)
    c = find_control(ctls, a["name"], CLICKABLE)
    if c is None:
        raise ToolError(f"No encuentro un control llamado «{a['name']}» en «{title[:40]}».")
    a["_resolved"] = c.name
    return f"¿Pulso «{c.name}» en la ventana «{title[:40]}»?"


def ui_click(ctx, a):
    title, ctls = _controls(a)
    c = find_control(ctls, a.get("_resolved") or a["name"], CLICKABLE)
    if c is None:
        raise ToolError(f"No encuentro un control llamado «{a['name']}».")
    c.invoke()
    return f"Pulsé «{c.name}»."


def _type_confirm(ctx, a):
    title, ctls = _controls(a)
    c = find_control(ctls, a["field"], EDITABLE)
    if c is None:
        raise ToolError(f"No encuentro un campo llamado «{a['field']}» en «{title[:40]}».")
    if c.password:
        raise ToolError("Por seguridad no escribo en campos de contraseña.")
    a["_resolved"] = c.name
    return f"¿Escribo «{a['text'][:60]}» en el campo «{c.name}»?"


def ui_type(ctx, a):
    title, ctls = _controls(a)
    c = find_control(ctls, a.get("_resolved") or a["field"], EDITABLE)
    if c is None or c.password:
        raise ToolError("No puedo escribir en ese campo.")
    c.set_value(re.sub(r"[\x00-\x1f\x7f]+", " ", a["text"])[:2000])
    return f"Escribí en «{c.name}»."


def danger_confirm_critical(ctx, a) -> bool:
    return bool(DANGEROUS.search(W.norm(a.get("_resolved") or a.get("name", ""))))


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    reg.register(Tool("ui_list", "Lista los botones, pestañas, casillas y enlaces visibles de la ventana activa (para saber qué se puede pulsar).",
                      {}, ui_list, [], ("computer",), label="Mirando la ventana"))
    reg.register(Tool("ui_click", "Pulsa un botón, pestaña, casilla o enlace de la ventana activa por su nombre. Siempre pide confirmación.",
                      {"name": {**S, "description": "Texto del control"}}, ui_click, ["name"], ("computer",), _click_confirm, False, "Pulsando"))
    reg.register(Tool("ui_type", "Escribe texto en un campo de la ventana activa por su nombre (nunca en contraseñas). Pide confirmación.",
                      {"field": S, "text": S}, ui_type, ["field", "text"], ("computer",), _type_confirm, False, "Escribiendo"))
