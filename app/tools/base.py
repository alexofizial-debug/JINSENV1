"""Sistema de herramientas independiente del modelo de IA.

La IA solo puede pedir acciones mediante herramientas con esquema definido.
Cada llamada se valida (tipos, campos obligatorios), se somete a la política de
seguridad y a confirmación del usuario cuando corresponde, y se registra.
Nunca se ejecuta código o comandos arbitrarios.
"""
from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from ..security import SecurityError

log = logging.getLogger(__name__)
MAX_RESULT = 12000

# Qué grupos de herramientas están disponibles en cada modo.
MODE_GROUPS = {
    "auto": {"memory", "computer", "research"},
    "conversation": {"memory"},
    "computer": {"memory", "computer"},
    "researcher": {"memory", "research"},
}


class ToolError(Exception):
    """Error esperado de una herramienta; se devuelve al modelo como texto legible."""


@dataclass
class ToolContext:
    settings: Any
    security: Any
    memory: Any
    confirm: Callable[[str, bool], bool]        # (pregunta, crítica) -> autorizado
    cancel: threading.Event
    notify: Callable[[str], None] = lambda s: None
    say: Callable[[str], None] = lambda s: None          # hablar (rutinas)
    vision: Callable[[bytes, str], str] | None = None   # analizar una imagen con la IA
    toast: Callable[[str], None] = lambda s: None        # notificación de la bandeja (rutinas)


@dataclass
class Tool:
    name: str
    description: str
    properties: dict
    func: Callable[[ToolContext, dict], Any]
    required: list = field(default_factory=list)
    groups: tuple = ("computer",)
    needs_confirm: Optional[Callable[[ToolContext, dict], Optional[str]]] = None
    critical: bool = False
    label: str = ""

    def schema(self) -> dict:
        return {"name": self.name, "description": self.description,
                "input_schema": {"type": "object", "properties": self.properties,
                                 "required": self.required}}


_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool,
          "array": list, "object": dict}


class ToolRegistry:
    def __init__(self):
        self.tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self.tools[tool.name] = tool

    def available(self, mode: str, exclude: set[str] | None = None) -> list[Tool]:
        groups = MODE_GROUPS.get(mode, MODE_GROUPS["auto"])
        return [t for t in self.tools.values()
                if set(t.groups) & groups and t.name not in (exclude or set())]

    # ------------------------------------------------------------------
    @staticmethod
    def _validate(tool: Tool, args: Any) -> Optional[str]:
        if not isinstance(args, dict):
            return "Los argumentos deben ser un objeto."
        for r in tool.required:
            if r not in args or args[r] in (None, ""):
                return f"Falta el parámetro obligatorio «{r}»."
        for k, v in args.items():
            spec = tool.properties.get(k)
            if spec is None:
                return f"Parámetro desconocido «{k}»."
            typ = _TYPES.get(spec.get("type", "string"))
            if typ and (not isinstance(v, typ) or (spec.get("type") in ("integer", "number") and isinstance(v, bool))):
                return f"El parámetro «{k}» debe ser de tipo {spec.get('type')}."
            if "enum" in spec and v not in spec["enum"]:
                return f"«{k}» debe ser uno de: {', '.join(map(str, spec['enum']))}."
        return None

    def execute(self, name: str, args: Any, ctx: ToolContext) -> tuple[str, bool]:
        """Ejecuta una herramienta. Devuelve (texto_resultado, es_error)."""
        tool = self.tools.get(name)
        if tool is None:
            return f"La herramienta «{name}» no existe.", True
        err = self._validate(tool, args)
        if err:
            return err, True
        if name in (getattr(ctx.settings, "disabled_tools", None) or []):
            ctx.memory.log_action(name, args, "desactivada")
            return "Esa capacidad está desactivada en Configuración → Permisos.", True
        if ctx.cancel.is_set():
            return "Operación cancelada por el usuario.", True
        try:
            prompt = tool.needs_confirm(ctx, args) if tool.needs_confirm else None
            if prompt:
                critical = tool.critical
                if name == "ui_click":                      # los clics sobre acciones destructivas exigen «confirmo»
                    from .uia_tools import danger_confirm_critical
                    critical = danger_confirm_critical(ctx, args)
                if not ctx.confirm(prompt, critical):
                    ctx.memory.log_action(name, args, "denegada")
                    return "El usuario no autorizó la acción (o no respondió). No se realizó ningún cambio.", True
            result = tool.func(ctx, args)
            text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
            ctx.memory.log_action(name, args, "ok", text[:200])
            return text[:MAX_RESULT], False
        except (ToolError, SecurityError) as e:
            ctx.memory.log_action(name, args, "bloqueada" if isinstance(e, SecurityError) else "error", str(e))
            return str(e), True
        except Exception as e:  # noqa: BLE001 - nunca debe romper la conversación
            log.exception("Fallo en herramienta %s", name)
            ctx.memory.log_action(name, args, "fallo", repr(e))
            return f"Error inesperado al ejecutar {name}: {e}", True
