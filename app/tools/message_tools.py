"""Mensajería: agenda de contactos y envío por WhatsApp o correo.

Seguridad: SIEMPRE se lee el mensaje y se pide confirmación. El envío automático (pulsar Enviar)
solo ocurre si la ventana correcta (WhatsApp / Gmail) está en primer plano; si no, el mensaje queda
escrito y el usuario solo debe pulsar Enviar.
"""
from __future__ import annotations

import re
import time
from urllib.parse import quote

from .. import mail
from ..config import get_api_key
from . import winapi as W
from .base import Tool, ToolError, ToolRegistry

SEND_WAIT = 5.5                  # segundos que se espera a que cargue la ventana


def normalize_phone(raw: str, country_code: str = "56") -> str:
    """Devuelve el número en formato internacional sin '+' (p. ej. 56912345678)."""
    raw = raw.strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        raise ToolError("El número no contiene dígitos.")
    if raw.startswith("+"):
        return digits
    if digits.startswith("00"):
        return digits[2:]
    digits = digits.lstrip("0")
    if digits.startswith(country_code) and len(digits) >= len(country_code) + 8:
        return digits
    return country_code + digits


def find_contact(ctx, query: str) -> dict:
    q = W.norm(query)
    q = re.sub(r"^(a |al |mi |mis |mi )", "", q).strip()
    contacts = ctx.memory.list_contacts()
    names = {}
    for c in contacts:
        names[W.norm(c["name"])] = c
        for al in (c["aliases"] or "").split(","):
            if al.strip():
                names[W.norm(al)] = c
    k = W.best_match(q, list(names), 0.8)
    if not k:
        raise ToolError(f"No tengo un contacto llamado «{query}». Dígame su número o correo y lo guardo.")
    return names[k]


def save_contact(ctx, a):
    phone = normalize_phone(a["phone"], ctx.settings.country_code) if a.get("phone") else ""
    ctx.memory.save_contact(a["name"], phone, a.get("email", ""), a.get("aliases", ""), str(a.get("telegram", "")).strip())
    return f"Contacto «{a['name']}» guardado."


def list_contacts(ctx, a):
    rows = ctx.memory.list_contacts()
    return [f"{c['name']}: {c['phone'] and '+' + c['phone']} {c['email']}".strip() for c in rows] or "La agenda está vacía."


def delete_contact(ctx, a):
    c = find_contact(ctx, a["name"])
    ctx.memory.delete_contact(c["id"])
    return f"Contacto «{c['name']}» eliminado."


def _target_full(ctx, a) -> tuple[str, str, str, str]:
    """(nombre para mostrar, teléfono, correo, chat de Telegram)."""
    to = a["to"].strip()
    if re.fullmatch(r"[+\d\s().-]{7,}", to):
        return to, normalize_phone(to, ctx.settings.country_code), "", ""
    if "@" in to and " " not in to:
        return to, "", to, ""
    c = find_contact(ctx, to)
    return c["name"], c["phone"], c["email"], c.get("telegram", "") or ""


def _target(ctx, a) -> tuple[str, str, str]:
    """(nombre para mostrar, teléfono, correo)."""
    return _target_full(ctx, a)[:3]


def _channel(a, phone: str, email: str, telegram: str = "") -> str:
    ch = a.get("channel") or ("whatsapp" if phone else "email" if email else "telegram")
    if ch == "whatsapp" and not phone:
        raise ToolError("Ese contacto no tiene número de teléfono guardado.")
    if ch == "email" and not email:
        raise ToolError("Ese contacto no tiene correo guardado.")
    if ch == "telegram" and not telegram:
        raise ToolError("Ese contacto no tiene un chat de Telegram guardado (debe haberle escrito antes al bot).")
    return ch


def send_confirm(ctx, a):
    name, phone, email, tg = _target_full(ctx, a)
    ch = _channel(a, phone, email, tg)
    via = {"whatsapp": "WhatsApp", "telegram": "Telegram"}.get(ch, "correo")
    subj = f" con asunto «{a['subject']}»" if ch == "email" and a.get("subject") else ""
    return f"¿Envío por {via} a {name}{subj}: «{a['text']}»?"


def _wait_for(title_part: str, seconds: float) -> bool:
    t0 = time.time()
    while time.time() - t0 < seconds:
        if title_part in W.norm(W.foreground_title()):
            return True
        time.sleep(0.4)
    return False


def send_message(ctx, a):
    name, phone, email, tg = _target_full(ctx, a)
    ch = _channel(a, phone, email, tg)
    text = a["text"]
    if ch == "telegram":
        try:
            mail.send_telegram(get_api_key("telegram"), tg, text)
        except mail.MailError as e:
            raise ToolError(str(e)) from e
        return f"Mensaje enviado a {name} por Telegram."
    if ch == "whatsapp":
        url = f"whatsapp://send?phone={phone}&text={quote(text)}"
        try:
            W.open_path(url)
        except OSError:                                        # sin la app de escritorio: WhatsApp Web
            import webbrowser
            webbrowser.open(f"https://wa.me/{phone}?text={quote(text)}")
            return f"Dejé el mensaje para {name} en WhatsApp Web; pulse Enviar para mandarlo."
        if ctx.settings.auto_send and W.IS_WIN and _wait_for("whatsapp", SEND_WAIT):
            time.sleep(0.8)
            W.press("enter")
            return f"Mensaje enviado a {name} por WhatsApp."
        return f"Dejé el mensaje escrito para {name} en WhatsApp; pulse Enviar para mandarlo."
    subject = a.get("subject", "")
    if ctx.settings.email_mode == "smtp":                      # envío real, sin depender de ventanas
        s = ctx.settings
        try:
            mail.send_smtp(s.smtp_host, s.smtp_port, s.smtp_user, get_api_key("mail"), email, subject, text)
        except mail.MailError as e:
            raise ToolError(str(e)) from e
        return f"Correo enviado a {name}."
    if ctx.settings.email_mode == "mailto":
        W.open_path(f"mailto:{email}?subject={quote(subject)}&body={quote(text)}")
        return f"Abrí el correo para {name} en su programa de correo; pulse Enviar."
    import webbrowser
    webbrowser.open(f"https://mail.google.com/mail/?view=cm&fs=1&to={quote(email)}&su={quote(subject)}&body={quote(text)}")
    if ctx.settings.auto_send and W.IS_WIN and _wait_for("gmail", SEND_WAIT + 3):
        time.sleep(1.0)
        W.press("ctrl", "enter")
        return f"Correo enviado a {name} desde Gmail."
    return f"Dejé el correo para {name} redactado en Gmail; pulse Enviar."


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    g = ("computer", "research")
    reg.register(Tool("send_message", "Envía un mensaje por WhatsApp, Telegram o correo a un contacto de la agenda (o a un número/correo). "
                      "Redacte usted el texto a partir de lo que pide el usuario. Siempre se confirma antes de enviar.",
                      {"to": {**S, "description": "Nombre del contacto, número de teléfono o correo"}, "text": S,
                       "channel": {**S, "enum": ["whatsapp", "email", "telegram"]}, "subject": {**S, "description": "Asunto (solo correo)"}},
                      send_message, ["to", "text"], g, send_confirm, False, "Enviando mensaje"))
    reg.register(Tool("save_contact", "Guarda o actualiza un contacto (teléfono con o sin prefijo, correo, apodos separados por coma).",
                      {"name": S, "phone": S, "email": S, "aliases": S, "telegram": {**S, "description": "ID del chat de Telegram"}}, save_contact, ["name"], g,
                      lambda c, a: f"¿Guardo el contacto «{a['name']}» {a.get('phone', '')} {a.get('email', '')}?".replace("  ", " "), False))
    reg.register(Tool("list_contacts", "Lista los contactos guardados.", {}, list_contacts, [], g))
    reg.register(Tool("delete_contact", "Elimina un contacto de la agenda.", {"name": S}, delete_contact, ["name"], g,
                      lambda c, a: f"¿Elimino el contacto «{a['name']}»?", False))
