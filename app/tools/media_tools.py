"""Música y YouTube: teclas multimedia globales, reproducir un video concreto y controlar el reproductor."""
from __future__ import annotations

import json
import re
import time
from urllib.parse import quote_plus

import requests

from . import winapi as W
from .base import Tool, ToolError, ToolRegistry
from .web_tools import UA, _public_url

MEDIA_LABEL = {"play_pause": "Reproducción alternada", "next": "Siguiente", "previous": "Anterior", "stop": "Detenido",
               "mute": "Sonido alternado", "volume_up": "Volumen arriba", "volume_down": "Volumen abajo"}


def media_control(ctx, a):
    act = a["action"]
    times = max(1, min(10, int(a.get("times", 1))))
    try:
        W.media_key(act, times)
    except OSError as e:
        raise ToolError(str(e)) from e
    return MEDIA_LABEL[act] + "."


def parse_first_video(html: str) -> tuple[str, str] | None:
    """Primer resultado real (no anuncio ni lista) de la página de búsqueda de YouTube -> (id, título)."""
    m = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', html)
    if not m:
        return None
    vid = m.group(1)
    t = re.search(r'"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', html[m.end():m.end() + 3000])
    title = ""
    if t:
        try:
            title = json.loads(f'"{t.group(1)}"')
        except ValueError:
            title = t.group(1)
    return vid, title


def play_youtube(ctx, a):
    q = a["query"].strip()
    url_search = "https://www.youtube.com/results?search_query=" + quote_plus(q)
    video = None
    try:
        r = requests.get(url_search, headers={**UA, "Accept-Language": "es-CL,es;q=0.9"},
                         cookies={"CONSENT": "YES+1"}, timeout=10)
        video = parse_first_video(r.text)
    except requests.RequestException:
        pass
    if video:
        url = f"https://www.youtube.com/watch?v={video[0]}"
        W.open_urls([url], a.get("browser", "chrome"))
        return f"Reproduciendo en YouTube: {video[1] or q}"
    W.open_urls([url_search], a.get("browser", "chrome"))
    return f"No pude elegir un video automáticamente; abrí los resultados de YouTube para «{q}»."


YT_KEYS = {"seek_forward": ("l",), "seek_back": ("j",), "fullscreen": ("f",), "exit_fullscreen": ("f",),
           "captions": ("c",), "speed_up": ("shift", "."), "speed_down": ("shift", ","), "next_video": ("shift", "n"),
           "previous_video": ("shift", "p"), "mute": ("m",), "play_pause": ("k",)}


def youtube_action(ctx, a):
    act = a["action"]
    cands = [(h, t) for h, t in W.list_windows() if "youtube" in W.norm(t)]
    if not cands:
        raise ToolError("No veo ninguna ventana de YouTube abierta.")
    W.window_cmd(cands[0][0], "focus")
    time.sleep(0.35)
    n = 1
    if act in ("seek_forward", "seek_back"):
        n = max(1, round(int(a.get("seconds", 10)) / 10))          # cada pulsación mueve 10 s
    for _ in range(min(n, 30)):
        W.press(*YT_KEYS[act])
    return f"YouTube: {act.replace('_', ' ')}."


def open_websites(ctx, a):
    urls = a["urls"]
    if not isinstance(urls, list) or not urls or not all(isinstance(u, str) for u in urls):
        raise ToolError("«urls» debe ser una lista de direcciones.")
    clean = [_public_url(u.strip()) for u in urls[:12]]
    used = W.open_urls(clean, a.get("browser", "chrome"))
    return f"Abrí {len(clean)} página(s) en {used}."


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    g = ("computer", "research")
    reg.register(Tool("media_control", "Controla la música/video que esté sonando (Spotify, YouTube, etc.): pausa o reanuda, siguiente, "
                      "anterior, silenciar, volumen.",
                      {"action": {**S, "enum": list(MEDIA_LABEL)}, "times": {"type": "integer"}},
                      media_control, ["action"], ("computer",)))
    reg.register(Tool("play_youtube", "Busca en YouTube y reproduce el primer resultado (canción, video, música para trabajar…).",
                      {"query": S, "browser": {**S, "enum": ["chrome", "default"]}}, play_youtube, ["query"], g,
                      label="Buscando en YouTube"))
    reg.register(Tool("youtube_action", "Controla el video de YouTube que está abierto: adelantar/retroceder, pantalla completa, "
                      "subtítulos, velocidad, siguiente/anterior.",
                      {"action": {**S, "enum": list(YT_KEYS)}, "seconds": {"type": "integer"}},
                      youtube_action, ["action"], ("computer",)))
    reg.register(Tool("open_websites", "Abre una o varias páginas web como pestañas de una ventana de Chrome.",
                      {"urls": {"type": "array", "items": S}, "browser": {**S, "enum": ["chrome", "default"]}},
                      open_websites, ["urls"], g, label="Abriendo páginas"))
