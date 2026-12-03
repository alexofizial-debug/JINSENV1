"""Spotify: reproducir canciones/artistas/listas por nombre, controlar y saber qué suena."""
from __future__ import annotations

import time

from ..spotify import Spotify, SpotifyError
from . import winapi as W
from .base import Tool, ToolError, ToolRegistry

_inst: dict = {}


def client(ctx) -> Spotify:
    if _inst.get("s") is not ctx.settings:
        _inst["s"], _inst["c"] = ctx.settings, Spotify(ctx.settings)
    return _inst["c"]


def spotify_play(ctx, a):
    sp = client(ctx)
    kind = a.get("kind", "track")
    try:
        try:
            name = sp.play(a["query"], kind)
        except SpotifyError as e:
            if e.code != "no_device":
                raise
            W.open_path("spotify:")                               # abre la app de escritorio y reintenta una vez
            time.sleep(4)
            name = sp.play(a["query"], kind)
    except SpotifyError as e:
        raise ToolError(str(e)) from e
    except OSError as e:
        raise ToolError("No pude abrir Spotify en este equipo.") from e
    return f"Reproduciendo en Spotify: {name}"


def spotify_control(ctx, a):
    try:
        client(ctx).control(a["action"], a.get("value"))
    except SpotifyError as e:
        raise ToolError(str(e)) from e
    return "Listo."


def spotify_now_playing(ctx, a):
    try:
        t = client(ctx).now_playing()
    except SpotifyError as e:
        raise ToolError(str(e)) from e
    return f"Está sonando: {t}" if t else "No hay nada sonando en Spotify."


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    g = ("computer", "research")
    reg.register(Tool("spotify_play", "Reproduce en Spotify una canción, artista, álbum o lista por su nombre (requiere Spotify conectado y Premium).",
                      {"query": S, "kind": {**S, "enum": ["track", "artist", "album", "playlist"]}}, spotify_play, ["query"], g,
                      label="Buscando en Spotify"))
    reg.register(Tool("spotify_control", "Controla Spotify: pausa, reanudar, siguiente, anterior o volumen (0-100).",
                      {"action": {**S, "enum": ["pause", "play", "next", "previous", "volume"]}, "value": {"type": "integer"}},
                      spotify_control, ["action"], g))
    reg.register(Tool("spotify_now_playing", "Dice qué canción está sonando en Spotify.", {}, spotify_now_playing, [], g))
