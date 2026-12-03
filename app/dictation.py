"""Dictado: lo que usted dice se escribe en la ventana activa. Aquí solo se decide QUÉ hacer con cada frase;
la escritura real la hace el controlador. Whisper ya puntúa y pone mayúsculas, así que solo se
interpretan comandos explícitos y completos («nueva línea», «deshaz», «fin del dictado»…)."""
from __future__ import annotations

import re

from .tools.winapi import norm

END = re.compile(r"^((fin|termina|terminar|finaliza|finalizar|deten|detener|deja|salir|cierra|cerrar)( de| del| el)*( el)? (dictado|dictar)"
                 r"|fin del dictado|eso es todo|ya esta el dictado)$")
NEWLINE = re.compile(r"^(nueva linea|salto de linea|enter|intro|punto y aparte|siguiente linea)$")
PARAGRAPH = re.compile(r"^(nuevo parrafo|otro parrafo)$")
SUFFIX = re.compile(r"^(.*?)[\s,.;:]*\b(nueva l[ií]nea|punto y aparte|nuevo p[aá]rrafo)\b[.!]?\s*$", re.I | re.S)
HOTKEYS = [
    (re.compile(r"^(deshaz|deshacer|deshaz eso|borra eso|borra lo ultimo|anula eso)$"), ("ctrl", "z")),
    (re.compile(r"^(borra|elimina|quita) (la )?(ultima )?palabra$"), ("ctrl", "backspace")),
    (re.compile(r"^(selecciona|seleccionar) todo$"), ("ctrl", "a")),
    (re.compile(r"^(copia|copiar)( eso)?$"), ("ctrl", "c")),
    (re.compile(r"^(pega|pegar)( eso)?$"), ("ctrl", "v")),
    (re.compile(r"^(corta|cortar)( eso)?$"), ("ctrl", "x")),
    (re.compile(r"^(guarda|guardar)( el documento| el archivo)?$"), ("ctrl", "s")),
    # formato (Word, Writer, correo…)
    (re.compile(r"^(negrita|pon negrita|activa la negrita|quita la negrita)$"), ("ctrl", "b")),
    (re.compile(r"^(cursiva|pon cursiva|activa la cursiva|quita la cursiva)$"), ("ctrl", "i")),
    (re.compile(r"^(subrayado|subraya|pon subrayado|quita el subrayado)$"), ("ctrl", "u")),
    (re.compile(r"^(titulo|encabezado) (uno|1)$"), ("ctrl", "alt", "1")),
    (re.compile(r"^(titulo|encabezado|subtitulo) (dos|2)$"), ("ctrl", "alt", "2")),
    (re.compile(r"^(titulo|encabezado) (tres|3)$"), ("ctrl", "alt", "3")),
    (re.compile(r"^(texto normal|estilo normal|formato normal)$"), ("ctrl", "shift", "n")),
    (re.compile(r"^(lista con vinetas|lista de vinetas|empieza una lista|inicia una lista)$"), ("ctrl", "shift", "l")),
    (re.compile(r"^(centra|centrar|alinea al centro|alinear al centro|centra el texto)$"), ("ctrl", "e")),
    (re.compile(r"^(alinea a la izquierda|alinear a la izquierda)$"), ("ctrl", "l")),
    (re.compile(r"^(alinea a la derecha|alinear a la derecha)$"), ("ctrl", "r")),
    (re.compile(r"^(justifica|justificar|justifica el texto)$"), ("ctrl", "j")),
    (re.compile(r"^(nueva pagina|salto de pagina)$"), ("ctrl", "enter")),
]
OPEN_MARKS, JOIN_MARKS = {"¿", "¡", "("}, {"-", "@", "/"}


def apply_spoken_punctuation(text: str, mapping: dict) -> str:
    """«hola coma cómo estás signo de interrogación» -> «hola, cómo estás?» (frases de `mapping` -> símbolo)."""
    toks = text.split()
    nmap = {norm(k): v for k, v in mapping.items() if k}
    if not nmap:
        return text
    longest = max(len(k.split()) for k in nmap)
    out, i = [], 0
    while i < len(toks):
        hit = None
        for n in range(min(longest, len(toks) - i), 0, -1):
            cand = norm(" ".join(re.sub(r"[^\w\s]", "", t) for t in toks[i:i + n]))
            if cand in nmap:
                hit = (n, nmap[cand])
                break
        if hit:
            out.append(("s", hit[1])); i += hit[0]
        else:
            out.append(("w", toks[i])); i += 1
    res, glue, cap, quote_open = "", False, False, False
    for kind, v in out:
        if kind == "w":
            if cap and v[:1].isalpha():
                v = v[0].upper() + v[1:]
            cap = False
            res += ("" if (not res or glue) else " ") + v
            glue = False
        elif v == '"':
            if not quote_open:
                res += (" " if res and not glue else "") + v; glue = True; quote_open = True
            else:
                res += v; quote_open = False
        elif v in OPEN_MARKS:
            res += (" " if res and not glue else "") + v; glue = True
        elif v in JOIN_MARKS:
            res += v; glue = True
        else:                                                    # signos de cierre: pegados a la palabra anterior
            if not res.endswith(v):
                res += v
            if v in ".?!":
                cap = True
    return res
CANCEL = re.compile(r"^(cancela|cancelar|descarta|descartar|descarta el mensaje|cancela el mensaje|cancela el dictado)$")
CLEAR = re.compile(r"^(borra todo|borrar todo|limpia todo|empieza de nuevo|borra el mensaje)$")
TRANSLATE_ON = re.compile(r"^traduce( lo que (digo|diga|dicto))? (al|a) (ingles|frances|portugues|aleman|italiano|espanol)$")
TRANSLATE_OFF = re.compile(r"^(deja de traducir|sin traduccion|no traduzcas|deten la traduccion|desactiva la traduccion)$")
PAUSE = re.compile(r"^(pausa|pausar|suspende|suspender|pon en pausa)( el)? dictado$|^pausa$|^en pausa$")
RESUME = re.compile(r"^(reanuda|reanudar|continua|continuar|retoma|retomar|sigue con)( el)? dictado$|^sigue dictando$|^seguimos$|^continuemos$")
SEND = re.compile(r"^(envia|enviar|envialo|envia el mensaje|manda|mandalo|manda el mensaje|pulsa enter)$")


def parse(text: str, punct: dict | None = None) -> list[tuple]:
    """Frase dictada -> acciones: ('type', texto) | ('newline',) | ('send',) | ('clear',) | ('cancel',) | ('hotkey', (...)) | ('end',).
    «newline» es Enter en general, pero Shift+Enter en WhatsApp (donde Enter envía el mensaje)."""
    raw = text.strip()
    n = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", norm(raw))).strip()
    if not n:
        return []
    if END.match(n):
        return [("end",)]
    if PAUSE.match(n):
        return [("pause",)]
    if RESUME.match(n):
        return [("resume",)]
    m_tr = TRANSLATE_ON.match(n)
    if m_tr:
        return [("translate", m_tr.group(4))]
    if TRANSLATE_OFF.match(n):
        return [("translate", "")]
    if CANCEL.match(n):
        return [("cancel",)]
    if CLEAR.match(n):
        return [("clear",)]
    if SEND.match(n):
        return [("send",)]
    if NEWLINE.match(n):
        return [("newline",)]
    if PARAGRAPH.match(n):
        return [("newline",), ("newline",)]
    for rx, keys in HOTKEYS:
        if rx.match(n):
            return [("hotkey", keys)]
    m = SUFFIX.match(raw)
    if m and m.group(1).strip():                       # «hola, cómo estás nueva línea»
        enters = 2 if "rrafo" in m.group(2).lower() else 1
        body = m.group(1).strip()
        return [("type", (apply_spoken_punctuation(body, punct) if punct else body) + " ")] + [("newline",)] * enters
    return [("type", (apply_spoken_punctuation(raw, punct) if punct else raw) + " ")]
