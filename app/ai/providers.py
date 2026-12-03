"""Proveedores de IA intercambiables.

El agente trabaja con mensajes NEUTRALES; cada proveedor los traduce a su formato:
  {"role":"user","text":str}
  {"role":"assistant","text":str,"tool_calls":[ToolCall],"native":<contenido nativo opcional>}
  {"role":"tool","results":[{"id","name","content","is_error"}]}
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Callable

import requests

log = logging.getLogger(__name__)


class AIError(Exception):
    """Error del motor de IA con mensaje apto para el usuario."""


class Cancelled(Exception):
    """El usuario detuvo la operación."""


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class TurnResult:
    text: str = ""
    tool_calls: list = field(default_factory=list)
    stop_reason: str = ""
    native: object = None
    usage: dict = field(default_factory=dict)      # input, output, cache_read, cache_write, searches
    model: str = ""


class Provider:
    web_search_builtin = False

    def run_turn(self, system: tuple[str, str], messages: list, tools: list, on_text: Callable[[str], None],
                 cancel, model: str | None = None) -> TurnResult:
        raise NotImplementedError

    def ping(self) -> str:
        raise NotImplementedError

    def ask_text(self, system: str, user: str, model: str | None = None, max_tokens: int = 1024) -> tuple[str, dict, str]:
        """Pregunta simple (sin herramientas, sin streaming). Devuelve (texto, uso, modelo)."""
        raise NotImplementedError

    def ask_image(self, image_b64: str, media_type: str, prompt: str, model: str | None = None) -> tuple[str, dict, str]:
        raise AIError("Este modelo no admite imágenes.")


# =============================================================================
class AnthropicProvider(Provider):
    def __init__(self, api_key: str, model: str, max_tokens: int = 1500, web_search: bool = True, base_url: str | None = None):
        if not api_key:
            raise AIError("Aún no hay una clave de Anthropic configurada. Agréguela en Configuración.")
        import anthropic
        self._a = anthropic
        self.client = anthropic.Anthropic(api_key=api_key, base_url=base_url, max_retries=2, timeout=60.0)
        self.model, self.max_tokens = model, max_tokens
        self.web_search_builtin = self.web_search = web_search

    # ---- neutral -> nativo
    @staticmethod
    def _native(messages: list) -> list:
        out = []
        for m in messages:
            if m["role"] == "user":
                out.append({"role": "user", "content": m["text"]})
            elif m["role"] == "assistant":
                if m.get("native") is not None:
                    out.append({"role": "assistant", "content": m["native"]})
                else:
                    blocks = ([{"type": "text", "text": m["text"]}] if m.get("text") else [])
                    blocks += [{"type": "tool_use", "id": t.id, "name": t.name, "input": t.input} for t in m.get("tool_calls", [])]
                    out.append({"role": "assistant", "content": blocks or m.get("text", "")})
            else:
                out.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": r["id"], "content": r["content"], "is_error": r["is_error"]}
                    for r in m["results"]]})
        return out

    def _tools(self, tools: list) -> list:
        defs = [t.schema() for t in tools]
        if self.web_search:
            defs.append({"type": "web_search_20250305", "name": "web_search", "max_uses": 3})
        return defs

    def run_turn(self, system, messages, tools, on_text, cancel, model=None) -> TurnResult:
        a = self._a
        sys_blocks = [{"type": "text", "text": system[0], "cache_control": {"type": "ephemeral"}},
                      {"type": "text", "text": system[1]}]
        used_model = model or self.model
        kwargs = dict(model=used_model, max_tokens=self.max_tokens, system=sys_blocks,
                      messages=self._native(messages), tools=self._tools(tools))
        try:
            try:
                final = self._stream(kwargs, on_text, cancel)
            except a.BadRequestError as e:
                if self.web_search and "web_search" in str(e).lower():     # no habilitada en la cuenta
                    log.warning("web_search no disponible; se desactiva: %s", e)
                    self.web_search = False
                    kwargs["tools"] = self._tools(tools)
                    final = self._stream(kwargs, on_text, cancel)
                else:
                    raise
        except a.AuthenticationError as e:
            raise AIError("La clave de Anthropic no es válida. Revísela en Configuración.") from e
        except a.PermissionDeniedError as e:
            raise AIError("La clave no tiene permiso para usar ese modelo.") from e
        except a.RateLimitError as e:
            raise AIError("Se alcanzó el límite de uso de la API. Intente de nuevo en un momento.") from e
        except a.NotFoundError as e:
            raise AIError(f"El modelo «{used_model}» no existe o no está disponible para su cuenta.") from e
        except a.APIConnectionError as e:
            raise AIError("No pude conectarme con Anthropic. Revise su conexión a Internet.") from e
        except a.BadRequestError as e:
            raise AIError(f"La API rechazó la solicitud: {getattr(e, 'message', e)}") from e
        except a.APIStatusError as e:
            raise AIError(f"Error del servicio de IA ({e.status_code}).") from e
        text = "".join(b.text for b in final.content if b.type == "text")
        calls = [ToolCall(b.id, b.name, dict(b.input)) for b in final.content if b.type == "tool_use"]
        usage = self._usage_of(final.usage)
        return TurnResult(text, calls, final.stop_reason or "", final.content, usage, used_model)

    def _stream(self, kwargs, on_text, cancel):
        with self.client.messages.stream(**kwargs) as stream:
            for ev in stream:
                if cancel.is_set():
                    raise Cancelled()
                if ev.type == "content_block_delta" and getattr(ev.delta, "type", "") == "text_delta":
                    on_text(ev.delta.text)
            return stream.get_final_message()

    @staticmethod
    def _usage_of(u) -> dict:
        st = getattr(u, "server_tool_use", None)
        return {"input": getattr(u, "input_tokens", 0) or 0, "output": getattr(u, "output_tokens", 0) or 0,
                "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
                "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
                "searches": (getattr(st, "web_search_requests", 0) or 0) if st else 0}

    def _simple(self, model, max_tokens, system, content) -> tuple[str, dict, str]:
        a = self._a
        try:
            kw = {"system": system} if system else {}
            r = self.client.messages.create(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": content}], **kw)
        except a.AuthenticationError as e:
            raise AIError("La clave de Anthropic no es válida. Revísela en Configuración.") from e
        except a.APIConnectionError as e:
            raise AIError("No pude conectarme con Anthropic. Revise su conexión a Internet.") from e
        except a.RateLimitError as e:
            raise AIError("Se alcanzó el límite de uso de la API. Intente de nuevo en un momento.") from e
        except a.APIStatusError as e:
            raise AIError(f"Error del servicio de IA ({e.status_code}): {getattr(e, 'message', e)}") from e
        return "".join(b.text for b in r.content if b.type == "text").strip(), self._usage_of(r.usage), model

    def ask_text(self, system, user, model=None, max_tokens=1024):
        return self._simple(model or self.model, max_tokens, system, user)

    def ask_image(self, image_b64, media_type, prompt, model=None):
        content = [{"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_b64}},
                   {"type": "text", "text": prompt}]
        return self._simple(model or self.model, 1024, "", content)

    def ping(self) -> str:
        try:
            r = self.client.messages.create(model=self.model, max_tokens=16,
                                            messages=[{"role": "user", "content": "Responde solo: listo"}])
            return "".join(b.text for b in r.content if b.type == "text").strip() or "ok"
        except self._a.AuthenticationError as e:
            raise AIError("Clave no válida.") from e
        except self._a.NotFoundError as e:
            raise AIError(f"El modelo «{self.model}» no existe para su cuenta.") from e
        except self._a.APIConnectionError as e:
            raise AIError("Sin conexión con Anthropic.") from e
        except self._a.APIStatusError as e:
            raise AIError(f"Error {e.status_code}: {getattr(e, 'message', e)}") from e


# =============================================================================
class OpenAICompatProvider(Provider):
    """Modelos locales (Ollama, LM Studio, llama.cpp…) o cualquier API compatible con OpenAI."""

    def __init__(self, base_url: str, model: str, api_key: str = "", max_tokens: int = 1500):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model, self.max_tokens = model, max_tokens
        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key}"

    @staticmethod
    def _native(system: str, messages: list) -> list:
        out = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "user":
                out.append({"role": "user", "content": m["text"]})
            elif m["role"] == "assistant":
                msg = {"role": "assistant", "content": m.get("text") or None}
                if m.get("tool_calls"):
                    msg["tool_calls"] = [{"id": t.id, "type": "function",
                                          "function": {"name": t.name, "arguments": json.dumps(t.input)}}
                                         for t in m["tool_calls"]]
                out.append(msg)
            else:
                out += [{"role": "tool", "tool_call_id": r["id"], "content": r["content"]} for r in m["results"]]
        return out

    def run_turn(self, system, messages, tools, on_text, cancel, model=None) -> TurnResult:
        body = {"model": self.model, "stream": True, "max_tokens": self.max_tokens,
                "messages": self._native(system[0] + "\n\n" + system[1], messages)}
        if tools:
            body["tools"] = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                              "parameters": t.schema()["input_schema"]}} for t in tools]
        try:
            r = requests.post(self.url, headers=self.headers, json=body, stream=True, timeout=(10, 120))
        except requests.RequestException as e:
            raise AIError("No pude conectarme con el modelo local. ¿Está en ejecución?") from e
        if r.status_code != 200:
            raise AIError(f"El modelo local respondió con error {r.status_code}: {r.text[:200]}")
        text, calls, finish = "", {}, ""
        for line in r.iter_lines(decode_unicode=True):
            if cancel.is_set():
                r.close()
                raise Cancelled()
            if not line or not line.startswith("data:") or "[DONE]" in line:
                continue
            try:
                ch = json.loads(line[5:])["choices"][0]
            except (ValueError, KeyError, IndexError):
                continue
            d = ch.get("delta", {})
            if d.get("content"):
                text += d["content"]
                on_text(d["content"])
            for tc in d.get("tool_calls") or []:
                c = calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "args": ""})
                c["id"] = tc.get("id") or c["id"]
                f = tc.get("function", {})
                c["name"] += f.get("name") or ""
                c["args"] += f.get("arguments") or ""
            finish = ch.get("finish_reason") or finish
        tcs = []
        for i, c in sorted(calls.items()):
            try:
                args = json.loads(c["args"] or "{}")
            except ValueError:
                args = {}
            tcs.append(ToolCall(c["id"] or f"call_{i}", c["name"], args))
        return TurnResult(text, tcs, "tool_use" if tcs else (finish or "end_turn"))

    def ask_text(self, system, user, model=None, max_tokens=1024):
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        try:
            r = requests.post(self.url, headers=self.headers, timeout=60,
                              json={"model": model or self.model, "max_tokens": max_tokens, "messages": msgs})
        except requests.RequestException as e:
            raise AIError("No hay respuesta del servidor local.") from e
        if r.status_code != 200:
            raise AIError(f"Error {r.status_code}: {r.text[:150]}")
        return r.json()["choices"][0]["message"]["content"].strip(), {}, model or self.model

    def ping(self) -> str:
        try:
            r = requests.post(self.url, headers=self.headers, timeout=30, json={
                "model": self.model, "max_tokens": 8, "messages": [{"role": "user", "content": "di listo"}]})
        except requests.RequestException as e:
            raise AIError("No hay respuesta del servidor local.") from e
        if r.status_code != 200:
            raise AIError(f"Error {r.status_code}: {r.text[:150]}")
        return "ok"
