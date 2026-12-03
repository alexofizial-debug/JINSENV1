"""Mensajería por APIs oficiales: Telegram (bot) y correo (SMTP para enviar, IMAP para leer)."""
from __future__ import annotations

import email as email_lib
import email.policy
import imaplib
import re
import smtplib
import ssl
from email.header import decode_header, make_header
from email.message import EmailMessage

import requests


class MailError(Exception):
    """Error con mensaje apto para el usuario."""


# ---------------------------------------------------------------- Telegram
def _tg(token: str, method: str, **kw):
    if not token:
        raise MailError("Falta el token del bot de Telegram (Configuración → Mensajes).")
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/{method}", json=kw, timeout=20)
    except requests.RequestException as e:
        raise MailError("No pude conectarme con Telegram. Revise su conexión.") from e
    if r.status_code == 401:
        raise MailError("El token del bot de Telegram no es válido.")
    data = r.json() if r.content else {}
    if not data.get("ok"):
        raise MailError(f"Telegram rechazó la solicitud: {data.get('description', r.status_code)}")
    return data["result"]


def send_telegram(token: str, chat_id: str, text: str) -> None:
    _tg(token, "sendMessage", chat_id=chat_id, text=text[:4000])


def telegram_updates(token: str, offset: int = 0) -> tuple[list[dict], int]:
    """Mensajes de texto nuevos recibidos por el bot. Devuelve (mensajes, nuevo_offset)."""
    res = _tg(token, "getUpdates", offset=offset or None, timeout=0, allowed_updates=["message"])
    msgs, new = [], offset
    for u in res:
        new = max(new, u["update_id"] + 1)
        m = u.get("message") or {}
        if m.get("text"):
            who = m.get("from", {})
            msgs.append({"chat_id": str(m["chat"]["id"]), "name": who.get("first_name") or who.get("username") or "?",
                         "text": m["text"]})
    return msgs, new


# ---------------------------------------------------------------- SMTP / IMAP
def send_smtp(host: str, port: int, user: str, password: str, to: str, subject: str, body: str, sender: str = "") -> None:
    if not (host and user and password):
        raise MailError("Falta configurar el servidor SMTP, el usuario o la contraseña (Configuración → Mensajes).")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender or user, to, subject or "(sin asunto)"
    msg.set_content(body)
    try:
        if int(port) == 465:
            with smtplib.SMTP_SSL(host, int(port), timeout=20, context=ssl.create_default_context()) as s:
                s.login(user, password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, int(port), timeout=20) as s:
                s.starttls(context=ssl.create_default_context())
                s.login(user, password)
                s.send_message(msg)
    except smtplib.SMTPAuthenticationError as e:
        raise MailError("El servidor rechazó el usuario o la contraseña (con Gmail use una «contraseña de aplicación»).") from e
    except (smtplib.SMTPException, OSError) as e:
        raise MailError(f"No pude enviar el correo: {e}") from e


_ENC_WORD = re.compile(r"=\?[^?\s]+\?[bBqQ]\?[^?\s]*\?=")


def _dec(v) -> str:
    """Decodifica cabeceras con palabras codificadas (RFC 2047), incluso mezcladas con UTF-8 sin codificar."""
    s = str(v or "")
    try:
        s = s.encode("utf-8", "surrogateescape").decode("utf-8", "replace")      # bytes 8-bit sin codificar
    except Exception:  # noqa: BLE001
        pass
    s = re.sub(r"(\?=)\s+(=\?)", r"\1\2", s)                                       # los espacios entre palabras codificadas se ignoran

    def one(m):
        try:
            return str(make_header(decode_header(m.group(0))))
        except Exception:  # noqa: BLE001
            return m.group(0)
    return _ENC_WORD.sub(one, s)


def imap_unseen(host: str, user: str, password: str, limit: int = 5) -> tuple[int, list[dict]]:
    """Correos sin leer (solo remitente, asunto y fecha; NO se marcan como leídos). Devuelve (total, últimos)."""
    if not (host and user and password):
        raise MailError("Falta configurar el servidor IMAP, el usuario o la contraseña (Configuración → Mensajes).")
    try:
        with imaplib.IMAP4_SSL(host, timeout=20) as m:
            m.login(user, password)
            m.select("INBOX", readonly=True)
            typ, data = m.search(None, "UNSEEN")
            ids = data[0].split() if typ == "OK" and data and data[0] else []
            out = []
            for i in reversed(ids[-limit:]):
                typ, parts = m.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                if typ == "OK" and parts and parts[0]:
                    msg = email_lib.message_from_bytes(parts[0][1], policy=email.policy.default)   # decodifica UTF-8 y RFC 2047
                    out.append({"de": _dec(str(msg["From"] or "")), "asunto": _dec(str(msg["Subject"] or "")),
                                "fecha": str(msg["Date"] or "")})
            return len(ids), out
    except imaplib.IMAP4.error as e:
        raise MailError("El servidor de correo rechazó el acceso (con Gmail use una «contraseña de aplicación»).") from e
    except OSError as e:
        raise MailError(f"No pude conectarme al correo: {e}") from e
