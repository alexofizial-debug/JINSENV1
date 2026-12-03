"""Intenciones rápidas: órdenes frecuentes que se resuelven al instante, sin pasar por la IA
(sin red, sin costo y sin esperar). Todo lo que no calce aquí va al modelo de lenguaje."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional

from .tools.winapi import norm

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
UNITS = {"cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
         "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
         "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiuno": 21,
         "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26,
         "veintisiete": 27, "veintiocho": 28, "veintinueve": 29}
TENS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90}


@dataclass
class Intent:
    tool: Optional[str] = None
    args: dict = field(default_factory=dict)
    ack: str = ""                                  # se dice ANTES de ejecutar
    result: Optional[Callable[[str], str]] = None  # convierte el resultado de la herramienta en frase hablada
    special: str = ""                              # acción que resuelve el controlador (dictado, velocidad)


def parse_number(s: str) -> Optional[int]:
    s = norm(s).replace("%", " ")
    m = re.search(r"\d+", s)
    if m:
        return int(m.group())
    total, hit = 0, False
    for tok in re.split(r"\s+|\by\b", s):
        if tok in UNITS:
            total += UNITS[tok]; hit = True
        elif tok in TENS:
            total += TENS[tok]; hit = True
        elif tok in ("cien", "ciento"):
            total += 100; hit = True
    return total if hit else None


def _sys(kind: str) -> Callable[[str], str]:
    def f(out: str) -> str:
        try:
            d = json.loads(out)
        except ValueError:
            return out
        if kind == "battery":
            b = d.get("bateria")
            return (f"Le queda {b['porcentaje']} por ciento{', y está cargando' if b['cargando'] else ''}."
                    if isinstance(b, dict) else "No detecto batería: parece un equipo de escritorio.")
        if kind == "ram":
            return f"Está usando {d['ram_usada_porcentaje']:.0f} por ciento de {d['ram_total_gb']} gigas, y quedan {d['ram_libre_gb']} libres."
        if kind == "cpu":
            return f"El procesador está al {d['cpu_uso_porcentaje']:.0f} por ciento."
        return "Está conectado a Internet." if d.get("internet") == "conectado" else "No hay conexión a Internet."
    return f


def _time_text(now: datetime) -> str:
    return f"Son las {now:%H:%M}."


def _date_text(now: datetime) -> str:
    return f"Hoy es {DIAS[now.weekday()]} {now.day} de {MESES[now.month - 1]} de {now.year}."


COLOR_WORDS = {"rojo": "red", "roja": "red", "azul": "blue", "cian": "cyan", "celeste": "cyan", "turquesa": "cyan",
               "verde": "green", "morado": "purple", "violeta": "purple", "purpura": "purple", "lila": "purple",
               "rosado": "pink", "rosa": "pink", "fucsia": "pink", "naranjo": "orange", "naranja": "orange",
               "dorado": "gold", "amarillo": "gold", "oro": "gold", "blanco": "white", "hielo": "white",
               "arcoiris": "rainbow", "multicolor": "rainbow"}
STYLE_WORDS = {"esfera": "sphere", "puntos": "sphere", "orbitas": "orbits", "atomo": "orbits", "galaxia": "galaxy",
               "espiral": "galaxy", "ondas": "waves", "ecualizador": "waves", "espectro": "waves", "neuronal": "network",
               "neuronas": "network", "malla": "network", "red": "network"}
COLOR_LABEL = {"red": "rojo", "blue": "azul", "cyan": "cian", "green": "verde", "purple": "violeta", "pink": "rosado",
               "orange": "naranjo", "gold": "dorado", "white": "blanco", "rainbow": "arcoíris"}
STYLE_LABEL = {"sphere": "esfera", "orbits": "órbitas", "galaxy": "galaxia", "waves": "ondas", "network": "red neuronal"}


def _look_intent(n: str) -> Optional[Intent]:
    """«cambia el color a azul», «pon la animación galaxia», «otro color»…"""
    if not re.match(r"^(cambia|cambiar|pon|ponle|usa|quiero|activa|elige|muestrame|otra|otro|siguiente)\b", n):
        return None
    toks = n.split()
    if re.search(r"\b(color|colores|bola|nucleo|esfera|luz)\b", n):
        for w in toks:
            if w in COLOR_WORDS:
                return Intent(special="color:" + COLOR_WORDS[w])
        if re.search(r"\b(otro|siguiente|cambia|cambiar)\b", n) and _words(n) <= 6:
            return Intent(special="next_color")
    if re.search(r"\b(animacion|estilo|efecto|forma|diseno|bola|nucleo)\b", n):
        for w in toks:
            if w in STYLE_WORDS:
                return Intent(special="style:" + STYLE_WORDS[w])
        if re.search(r"\b(otra|otro|siguiente|cambia|cambiar)\b", n) and _words(n) <= 6:
            return Intent(special="next_style")
    return None


def _words(n: str) -> int:
    return len(n.split())


def _cap(s: str) -> str:
    s = s.strip()
    return s[:1].upper() + s[1:] if s[:1].isalpha() else s


def _write_intent(text: str, ctx, wake: str) -> Optional[Intent]:
    """«escribe en el bloc de notas Alex es genial» · «escribe esto: …» · «dicta en Word» (conserva mayúsculas y tildes)."""
    toks = text.split()
    nts = [re.sub(r"[^\w%]", "", norm(t)) for t in toks]
    skip = {"jinsen", norm(wake) if wake else "jinsen", "oye", "por", "favor", "porfa", "puedes", "podrias", "ya", "ahora"}
    i = 0
    while i < len(nts) and nts[i] in skip:
        i += 1
    verbs = {"escribe", "escribeme", "anota", "apunta", "teclea", "redacta", "dicta", "dictame", "dictar", "escribir", "anotar"}
    if i >= len(nts) or nts[i] not in verbs:
        return None
    verb, i = nts[i], i + 1
    if i < len(nts) and nts[i] in ("esto", "aqui", "ahi") and verb in ("escribe", "teclea", "anota", "apunta"):
        rest = " ".join(toks[i + 1:]).strip(" :,")
        return Intent("type_in_app", {"text": _cap(rest)}, "") if rest else None
    if i >= len(nts) or nts[i] != "en":                     # el destino exige «en»
        return None
    i += 1
    while i < len(nts) and nts[i] in ("el", "la", "mi", "un", "una", "los"):
        i += 1
    if ctx is None:
        return None
    from .tools import system_tools
    for k in (3, 2, 1):
        cand = " ".join(nts[i:i + k])
        if len(nts[i:i + k]) < k or not cand:
            continue
        try:
            _, target, allowed = system_tools.resolve_app(ctx, cand)
        except Exception:  # noqa: BLE001
            continue
        if target and allowed:                             # solo apps conocidas o ya autorizadas
            rest = re.sub(r"^(que|lo siguiente|esto)\b[:,]?\s*", "", " ".join(toks[i + k:]).strip(" :,"), flags=re.I)
            if rest:
                return Intent("type_in_app", {"app": cand, "text": _cap(rest)}, f"Escribiendo en {cand}.")
            if verb in ("dicta", "dictame", "dictar", "escribe", "escribir", "redacta"):
                return Intent(special="dictate_app", args={"app": cand})
            return None
    return None


def match(text: str, ctx, wake: str = "", now: Optional[datetime] = None) -> Optional[Intent]:
    """Devuelve una Intent o None (entonces responde la IA). ctx se usa solo para resolver apps y carpetas."""
    now = now or datetime.now()
    w = _write_intent(text, ctx, wake)
    if w:
        return w
    n = re.sub(r"[^\w\s%]", " ", norm(text))
    n = re.sub(r"\b(por favor|porfa|jinsen)\b", " ", n)
    if wake:
        n = re.sub(rf"\b{re.escape(norm(wake))}\b", " ", n)
    n = re.sub(r"^(puedes|podrias|quiero que|necesito que|oye|ya|ahora|bueno)\s+", "", re.sub(r"\s+", " ", n).strip())
    n = re.sub(r"\s+(por favor)$", "", n).strip()
    if not n or _words(n) > 9:
        return None

    mt = re.match(r"^(dicta|dictame|dictar) (traduciendo )?(al|en) (ingles|frances|portugues|aleman|italiano)$", n)
    if mt:
        return Intent(special="dictate_tr:" + mt.group(4))

    # ---- dictar un mensaje de WhatsApp (con o sin contacto)
    m = re.match(r"^(dicta|dictale|dictame|dictar|escribe|escribele|redacta|redactale|manda|mandale|envia|enviale)( un)? "
                 r"(mensaje|whatsapp|wasap|wsp|guasap)( de| por)?( whatsapp| wasap| wsp| guasap)?( a| para| al)? ?(.*?)( por (whatsapp|wsp|wasap))?$", n)
    if m and re.search(r"^(dicta|dictale|dictame|dictar|escribe|escribele|redacta|redactale|manda|mandale|envia|enviale)", n):
        who = (m.group(7) or "").strip()
        if not re.search(r"\b(que|diciendo|dile|dicien)\b", who) and _words(who) <= 3 and (who or re.match(r"^(dicta|dictar|dictame)", n)):
            return Intent(special="dictate_message", args={"to": who})

    # ---- dictado y velocidad de la voz
    if re.search(r"^(modo dictado|dicta|dictame|dictar|(empieza|empecemos|vamos|comienza|inicia|activa|quiero)( a| el| de)* (dictar|dictado)|vamos a escribir)$", n):
        return Intent(special="dictate")
    if re.match(r"^(habla|hablame|di|dilo|leeme|lee)( un poco)? (mas )?(rapido|deprisa|de prisa)$|^(mas rapido por favor|hablas muy lento)$", n):
        return Intent(special="speed_up")
    if re.match(r"^(habla|hablame|di|dilo|leeme|lee)( un poco)? (mas )?(despacio|lento)$|^(mas lento|hablas muy rapido)$", n):
        return Intent(special="speed_down")
    if re.match(r"^(velocidad normal|habla normal|voz normal)$", n):
        return Intent(special="speed_normal")

    # ---- portapapeles, selección, edición y texto con IA
    if re.match(r"^(lee|leeme|leer|lee en voz alta)( lo| el texto)?( que esta)? (seleccionado|esto|la seleccion)$", n):
        return Intent(special="read_selection")
    if re.match(r"^((lee|leeme|leer)( el)? portapapeles|que (hay|tengo) en el portapapeles)$", n):
        return Intent(special="read_clipboard")
    if re.match(r"^(corrige|corregir|revisa|arregla|mejora)( la ortografia)?( de)?( lo| el texto| esto)?( seleccionado)?$", n):
        return Intent(special="polish:corregir")
    if re.match(r"^(hazlo|ponlo|redactalo|escribelo)( mas)? (formal|profesional)$|^formaliza( lo seleccionado| esto)?$", n):
        return Intent(special="polish:formal")
    if re.match(r"^(hazlo|ponlo|resumelo|acortalo)( mas)? (breve|corto)$|^acorta( lo seleccionado| esto)?$", n):
        return Intent(special="polish:breve")
    if re.match(r"^(hazlo|ponlo|redactalo)( mas)? (amable|cordial|cercano)$", n):
        return Intent(special="polish:amable")
    if re.match(r"^resume( lo seleccionado| esto)$", n):
        return Intent(special="summarize_sel")
    m = re.match(r"^traduce( lo seleccionado| esto)? al (ingles|frances|portugues|aleman|italiano|espanol)$", n)
    if m:
        return Intent(special="translate_sel:" + m.group(2))
    for rx, act, ack in ((r"^(copia|copiar)( esto| lo seleccionado)?$", "copy", "Copiado."),
                         (r"^(pega|pegar)( aqui| esto| lo copiado)?$", "paste", "Pegado."),
                         (r"^(corta|cortar)( esto| lo seleccionado)?$", "cut", "Cortado."),
                         (r"^(deshaz|deshacer)( eso| lo ultimo)?$", "undo", "Deshecho."),
                         (r"^(rehaz|rehacer)( eso)?$", "redo", "Rehecho."),
                         (r"^(selecciona|seleccionar) todo$", "select_all", "Todo seleccionado."),
                         (r"^(guarda|guardar)( el documento| el archivo| esto)?$", "save", "Guardado.")):
        if re.match(rx, n):
            return Intent("edit_action", {"action": act}, ack)
    # ---- acomodar ventanas y monitores
    m = re.match(r"^(pon|mueve|lleva|manda|acomoda)( la)? ventana (a la |hacia la |en la )?(izquierda|derecha)$", n)
    if m:
        return Intent("arrange_window", {"position": "left" if m.group(4) == "izquierda" else "right"}, "Listo.")
    if re.match(r"^(mueve|pasa|lleva|manda|cambia)( la)? ventana (al|a otro|al otro|al siguiente|a la otra) (monitor|pantalla)( siguiente)?$", n):
        return Intent("arrange_window", {"position": "next_monitor"}, "Listo.")
    if re.match(r"^(mueve|pasa|lleva|manda)( la)? ventana al monitor anterior$", n):
        return Intent("arrange_window", {"position": "previous_monitor"}, "Listo.")
    # ---- resumen del día
    if re.match(r"^((dame|hazme|quiero|preparame) )?(el |un )?(resumen)( del dia| de hoy| matutino)?$|^que (tengo|hay) (para )?hoy$|^panorama de hoy$", n):
        return Intent(special="briefing")

    if re.match(r"^calibra( el| mi)? (microfono|audio|sonido)( y (el )?eco)?$|^calibracion completa$", n):
        return Intent(special="calibrate_full" if re.search(r"\b(eco|completa)\b", n) else "calibrate")

    if re.match(r"^(busca|buscar|hay|revisa|comprueba)( si hay)?( nuevas)? actualizaciones?$|^hay (una )?(nueva )?(version|actualizacion)$", n):
        return Intent(special="update_check")
    if re.match(r"^(instala|instalar|descarga|aplica)( la| esa)?( nueva)? (actualizacion|version)$|^actualiza jinsen$", n):
        return Intent(special="update_install")

    # ---- longitud de las respuestas
    if re.match(r"^(responde|contesta|habla|hablame|dame respuestas?|quiero respuestas?)( de forma| de manera)? (muy (breves?|cortas?|corto)|en una (sola )?frase)$|^(dame |quiero |usa )?respuestas? muy (breves?|cortas?)$|^(al grano|una sola frase)$", n):
        return Intent(special="answer_len:muy_breve")
    if re.match(r"^(se |ser )?(mas )?(breve|conciso|directo)$|^(responde|contesta|habla|hablame)( de forma| de manera)?( mas)? (corto|cortas|breve|breves|conciso|directo)$"
                r"|^(dame |quiero |usa )?respuestas?( mas)? (cortas?|breves?|concisas?)$|^(mas|menos) (corto|breve|palabras)$|^menos palabras$", n):
        return Intent(special="answer_len:breve")
    if re.match(r"^(respuestas? normales?|(responde|contesta) normal|longitud normal)$", n):
        return Intent(special="answer_len:normal")
    if re.match(r"^(responde|contesta|explica|habla|hablame)( de forma| de manera)?( mas)? (largo|extenso|detallado|en detalle|con (mas )?detalle)$"
                r"|^(dame |quiero |usa )?respuestas?( mas)? (largas?|detalladas?|extensas?)$|^(dame )?mas detalle$", n):
        return Intent(special="answer_len:detallado")

    # ---- diagnóstico y gasto
    if re.match(r"^((genera|crea|haz|hazme|dame|prepara)( un| el)? )?(informe|reporte)( de)? (diagnostico|errores|problemas)$|^diagnostico( del sistema)?$", n):
        return Intent(special="diagnostic")
    if re.match(r"^(cuanto (he|hemos|llevo|llevamos) gastado( este mes| hoy)?|cuanto (gaste|gastamos)( este mes| hoy)?|"
                r"(el )?gasto( de la api| del mes| de hoy| de la ia)?|cuanto va (el )?gasto|cuanto me ha costado( esto)?)$", n):
        return Intent(special="spend")

    # ---- color y animación del núcleo
    look = _look_intent(n)
    if look:
        return look

    # ---- hora y fecha
    if re.match(r"^(que hora es|dime la hora|la hora|me dices la hora|que horas son)$", n):
        return Intent(ack=_time_text(now))
    if re.match(r"^(que dia es( hoy)?|que fecha es( hoy)?|dime la fecha|la fecha|a cuanto estamos)$", n):
        return Intent(ack=_date_text(now))

    # ---- música y volumen
    if re.match(r"^(pausa|pausar|pon pausa|dale pausa|(pausa|deten|para|detén) (la |el )?(musica|cancion|video|reproduccion))$", n):
        return Intent("media_control", {"action": "play_pause"}, "Listo.")
    if re.match(r"^(reanuda|reanudar|dale play|play|(reanuda|continua|sigue con|reproduce|pon) (la |el )?(musica|cancion|video|reproduccion))$", n):
        return Intent("media_control", {"action": "play_pause"}, "Listo.")
    if re.match(r"^(siguiente|la siguiente|proxima|la proxima|pasa a la siguiente|salta|salta esta|pasa la cancion|"
                r"(siguiente|proxima) (cancion|tema|pista|video)|next)$", n):
        return Intent("media_control", {"action": "next"}, "Siguiente.")
    if re.match(r"^(anterior|la anterior|cancion anterior|vuelve a la anterior|la cancion de antes|previous)$", n):
        return Intent("media_control", {"action": "previous"}, "Anterior.")
    if re.match(r"^(silencia|silenciar|mutea|mutear|quita el sonido|apaga el sonido)( el audio| el sonido)?$", n):
        return Intent("set_volume", {"action": "mute"}, "Silenciado.")
    if re.match(r"^((activa|reactiva|pon|devuelve) (el )?(sonido|audio)|quita el silencio|desmutea)$", n):
        return Intent("set_volume", {"action": "unmute"}, "Sonido activado.")
    if re.match(r"^(sube|subir|aumenta|aumentar|mas|sube un poco)( el)? volumen( un poco)?$", n):
        return Intent("set_volume", {"action": "up", "level": 10}, "Subiendo el volumen.")
    if re.match(r"^(baja|bajar|disminuye|reduce|menos|baja un poco)( el)? volumen( un poco)?$", n):
        return Intent("set_volume", {"action": "down", "level": 10}, "Bajando el volumen.")
    m = re.match(r"^(pon|sube|baja|ajusta|deja|cambia)( el)? volumen (al|a|en|hasta|hasta el)( el)? (.+)$", n)
    if m:
        if re.search(r"maximo", m.group(5)):
            lvl = 100
        elif re.search(r"minimo", m.group(5)):
            lvl = 10
        else:
            lvl = parse_number(re.sub(r"\b(por ciento|porciento|percent)\b", "", m.group(5)))
        if lvl is not None:
            return Intent("set_volume", {"action": "set", "level": min(100, lvl)}, f"Volumen al {min(100, lvl)} por ciento.")

    # ---- control del video de YouTube abierto
    m = re.match(r"^(adelanta|avanza)( el video| la cancion)?( (.+?) segundos?)?$", n)
    if m:
        secs = parse_number(m.group(4) or "") or 10
        return Intent("youtube_action", {"action": "seek_forward", "seconds": secs}, f"Adelantando {secs} segundos.")
    m = re.match(r"^(retrocede|atrasa|retrasa|vuelve atras|devuelve)( el video| la cancion)?( (.+?) segundos?)?$", n)
    if m:
        secs = parse_number(m.group(4) or "") or 10
        return Intent("youtube_action", {"action": "seek_back", "seconds": secs}, f"Retrocediendo {secs} segundos.")
    if re.match(r"^((pon )?(el video )?(en )?pantalla completa)$", n):
        return Intent("youtube_action", {"action": "fullscreen"}, "Pantalla completa.")
    if re.match(r"^(sal|salir|sale) de (la )?pantalla completa$", n):
        return Intent("youtube_action", {"action": "exit_fullscreen"}, "Listo.")
    if re.match(r"^(activa|pon|quita|desactiva|muestra|oculta)( los)? subtitulos$", n):
        return Intent("youtube_action", {"action": "captions"}, "Listo.")
    if re.match(r"^(mas rapido el video|acelera( el video)?|video mas rapido)$", n):
        return Intent("youtube_action", {"action": "speed_up"}, "Más rápido.")
    if re.match(r"^(mas lento el video|ralentiza( el video)?|video mas lento)$", n):
        return Intent("youtube_action", {"action": "speed_down"}, "Más lento.")

    # ---- Spotify (por API; requiere conectarlo en Configuración)
    ms = re.match(r"^(pon|ponme|reproduce|reproduceme|toca)( en spotify)? (.+?)( en spotify)?$", n)
    if ms and (ms.group(2) or ms.group(4)):
        q = ms.group(3).strip()
        kind = "track"
        for rx, k in ((r"^(la )?(playlist|lista)( de| de reproduccion)? ", "playlist"), (r"^(el )?(album|disco)( de)? ", "album"),
                      (r"^(musica|canciones|temas|exitos) (de|del)? ?", "artist")):
            mm = re.match(rx, q)
            if mm:
                kind, q = k, q[mm.end():].strip()
                break
        if q and not re.match(r"^(el volumen|volumen|pausa|silencio)\b", q):
            return Intent("spotify_play", {"query": q, "kind": kind}, f"Buscando {q} en Spotify.",
                          result=lambda o: o.replace("Reproduciendo en Spotify: ", "Reproduciendo "))
    if re.match(r"^(que (suena|esta sonando|cancion es esta|cancion suena|estoy escuchando)|como se llama esta cancion)$", n):
        return Intent("spotify_now_playing", {}, "", result=lambda o: o)

    # ---- reproducir en YouTube
    o = re.sub(r"\s+", " ", re.sub(r"[^\w\s%]", " ", text.lower())).strip()      # con tildes: mejor para buscar
    o = re.sub(r"\b(por favor|porfa|jinsen)\b", " ", o)
    o = re.sub(r"\s+", " ", re.sub(rf"\b{re.escape(wake.lower())}\b", " ", o) if wake else o).strip()
    o = re.sub(r"^(puedes|podrias|podrías|quiero que|necesito que|oye|ya|ahora|bueno)\s+", "", o)
    m = re.match(r"^(pon|ponme|reproduce|reproduceme|reprodúceme|toca|ponga)( en youtube)? (.+?)( en youtube)?$", o)
    if m:
        rest = m.group(3).strip()
        if not re.match(r"^(el volumen|volumen|pausa|silencio|el sonido|sonido|un recordatorio|recordatorio|una alarma|alarma|"
                        r"un temporizador|temporizador|la rutina|mi rutina|modo|el modo|la hora|la fecha|algo)\b", norm(rest)) \
                and "spotify" not in rest:
            return Intent("play_youtube", {"query": rest}, f"Buscando {rest} en YouTube.", result=lambda o: o.replace("Reproduciendo en YouTube: ", "Reproduciendo "))

    # ---- sistema
    if re.match(r"^(toma|tomar|saca|haz)( una)? (captura|screenshot|pantallazo)( de pantalla)?$", n):
        return Intent("take_screenshot", {}, "Tomando la captura.", result=lambda o: "Captura guardada en la carpeta Imágenes, JINSEN.")
    if _words(n) <= 7 and re.search(r"\bbateria\b", n) and re.match(r"^(cuanta|cuanto|que|como|dime|nivel|estado)", n):
        return Intent("system_info", {}, "", result=_sys("battery"))
    if _words(n) <= 7 and re.search(r"\b(ram|memoria)\b", n) and re.match(r"^(cuanta|cuanto|que|como|dime|nivel|estado)", n):
        return Intent("system_info", {}, "", result=_sys("ram"))
    if _words(n) <= 7 and re.search(r"\b(cpu|procesador)\b", n) and re.match(r"^(cuanta|cuanto|que|como|dime|nivel|estado)", n):
        return Intent("system_info", {}, "", result=_sys("cpu"))
    if re.match(r"^(hay|tengo|estoy con|estamos con|tenemos) (conexion a )?internet$|^estoy conectado$", n):
        return Intent("system_info", {}, "", result=_sys("net"))

    m = re.match(r"^(haz clic en|haz click en|click en|clic en|pulsa|presiona|aprieta)( el boton| la pestana| el enlace| la opcion)? (.+)$", n)
    if m and not re.match(r"^(enter|tecla|play|pausa)\b", m.group(3)):
        return Intent("ui_click", {"name": m.group(3).strip()}, "")
    if re.match(r"^(que (botones|controles|opciones) (hay|veo)|que puedo (pulsar|presionar)|lista (los )?(botones|controles))$", n):
        return Intent("ui_list", {}, "", result=lambda o: o)

    # ---- navegador y ventanas
    num = r"(\d+|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)"
    m = re.match(rf"^(cierra|cerrar)( la| esta| las| \d+)? ?{num}? ?pestanas?( actual| activa)?$", n)
    if m:
        times = parse_number(m.group(3) or (m.group(2) or "")) or 1
        return Intent("browser_action", {"action": "close_tab", "times": times}, "Cerrando " + ("la pestaña." if times == 1 else f"{times} pestañas."))
    if re.match(r"^(cierra|cerrar)( todas las pestanas| el navegador| la ventana del navegador)$", n):
        return Intent("browser_action", {"action": "close_window"}, "")
    if re.match(r"^((abre|crea|pon|haz)( una)? )?nueva pestana( nueva)?$", n):
        return Intent("browser_action", {"action": "new_tab"}, "Nueva pestaña.")
    if re.match(r"^((abre|crea|pon)( una)? )?nueva ventana( del navegador)?$", n):
        return Intent("browser_action", {"action": "new_window"}, "Nueva ventana.")
    if re.match(r"^(pestana siguiente|siguiente pestana|proxima pestana|cambia de pestana|pasa a la siguiente pestana)$", n):
        return Intent("browser_action", {"action": "next_tab"}, "Siguiente pestaña.")
    if re.match(r"^(pestana anterior|anterior pestana|pestana de antes|vuelve a la pestana anterior)$", n):
        return Intent("browser_action", {"action": "previous_tab"}, "Pestaña anterior.")
    if re.match(r"^(reabre|reabrir|restaura|recupera|abre de nuevo)( la)?( ultima)? pestana( cerrada)?$", n):
        return Intent("browser_action", {"action": "reopen_tab"}, "Reabriendo la pestaña.")
    m = re.match(rf"^(ve a|ir a|cambia a|pasa a) (la )?pestana {num}$", n)
    if m and parse_number(m.group(3)):
        return Intent("browser_action", {"action": "go_to_tab", "tab": parse_number(m.group(3))}, f"Pestaña {parse_number(m.group(3))}.")
    if re.match(r"^(actualiza|recarga|refresca|actualizar|recargar)( la)?( pagina)?$", n):
        return Intent("browser_action", {"action": "refresh"}, "Actualizando.")
    if re.match(r"^(ve atras|vuelve atras en el navegador|pagina anterior|retrocede una pagina)$", n):
        return Intent("browser_action", {"action": "back"}, "Atrás.")
    if re.match(r"^(cierra|cerrar)( esta| la)? (ventana|aplicacion|programa)( actual| activa)?$", n):
        return Intent("active_window", {"action": "close"}, "")
    m = re.match(r"^(minimiza|minimizar|maximiza|maximizar|restaura|restaurar)( esta| la)?( ventana| aplicacion| programa)?( actual| activa)?$", n)
    if m:
        act = {"mi": "minimize", "ma": "maximize", "re": "restore"}[m.group(1)[:2]]
        return Intent("active_window", {"action": act}, {"minimize": "Minimizada.", "maximize": "Maximizada.", "restore": "Restaurada."}[act])
    m = re.match(r"^(cierra|minimiza|maximiza|restaura)( la)? ventana de (.+)$", n)
    if m:
        act = {"ci": "close", "mi": "minimize", "ma": "maximize", "re": "restore"}[m.group(1)[:2]]
        return Intent("window_action", {"action": act, "title": m.group(3).strip()}, "" if act == "close" else "Listo.")

    # ---- abrir / cerrar (solo si resuelven a una carpeta o app conocida; si no, responde la IA)
    m = re.match(r"^(abre|abrir|abreme|ejecuta|inicia|lanza|arranca)( la| el| mi| mis| las| los| una| un)? (.+)$", n)
    if m and ctx is not None:
        t = m.group(3).strip()
        if not re.search(r"ultim|archivo|pdf|documento\b|foto|imagen|reciente|pagina|sitio|web|con ", t):
            from .tools import file_tools, system_tools
            t = system_tools.clean_app_name(t) if system_tools.resolve_app(ctx, t)[1] else t
            try:
                file_tools.resolve_folder(ctx, t)
                return Intent("open_folder", {"folder": t}, f"Abriendo {t}.")
            except Exception:  # noqa: BLE001 - no es una carpeta conocida
                pass
            try:
                if system_tools.resolve_app(ctx, t)[1]:
                    return Intent("open_application", {"name": t}, f"Abriendo {t}.")
            except Exception:  # noqa: BLE001
                pass
    m = re.match(r"^(cierra|cerrar)( la| el)? (.+)$", n)
    if m and ctx is not None:
        t = m.group(3).strip()
        from .tools import system_tools
        try:
            if system_tools.resolve_app(ctx, t)[1]:
                return Intent("close_application", {"name": t}, "")
        except Exception:  # noqa: BLE001
            pass
    return None
