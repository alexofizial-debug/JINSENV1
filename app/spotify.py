"""Spotify Web API con autorización PKCE (no necesita secreto de cliente).

Requisitos del usuario: crear una app en developer.spotify.com (gratis), copiar su «Client ID» y añadir
como Redirect URI exactamente  http://127.0.0.1:8765/callback . Para controlar la reproducción Spotify exige
una cuenta Premium.  El «refresh token» se guarda en el Administrador de credenciales de Windows.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from .config import get_api_key, set_api_key

AUTH = "https://accounts.spotify.com/authorize"
TOKEN = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
PORT = 8765
REDIRECT = f"http://127.0.0.1:{PORT}/callback"
SCOPES = "user-modify-playback-state user-read-playback-state user-read-currently-playing"


class SpotifyError(Exception):
    def __init__(self, msg: str, code: str = ""):
        super().__init__(msg)
        self.code = code


def pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def auth_url(client_id: str, challenge: str, state: str) -> str:
    return AUTH + "?" + urlencode({"client_id": client_id, "response_type": "code", "redirect_uri": REDIRECT,
                                   "scope": SCOPES, "code_challenge_method": "S256", "code_challenge": challenge, "state": state})


class Spotify:
    def __init__(self, settings, http=None):
        self.s, self.http = settings, http or requests
        self._tok, self._exp = "", 0.0

    @property
    def connected(self) -> bool:
        return bool(get_api_key("spotify"))

    # ------------------------------------------------------------------ autorización
    def connect(self, open_url=webbrowser.open, timeout: float = 150.0, port: int = PORT) -> None:
        cid = self.s.spotify_client_id.strip()
        if not cid:
            raise SpotifyError("Falta el Client ID de Spotify (Configuración → Mensajes → Spotify).")
        verifier, challenge = pkce_pair()
        state = secrets.token_urlsafe(16)
        result: dict = {}

        class H(BaseHTTPRequestHandler):
            def do_GET(h):  # noqa: N805
                u = urlparse(h.path)
                q = parse_qs(u.query)
                ok = u.path == "/callback" and q.get("state", [""])[0] == state and "code" in q
                if u.path == "/callback":
                    result["code" if ok else "error"] = q.get("code", [""])[0] if ok else q.get("error", ["estado inválido"])[0]
                h.send_response(200 if ok else 400)
                h.send_header("content-type", "text/html; charset=utf-8")
                h.end_headers()
                h.wfile.write("<h2>Listo: ya puede volver a JINSEN.</h2>".encode() if ok else "<h2>No se pudo autorizar.</h2>".encode())

            def log_message(h, *a):  # noqa: N805
                pass

        srv = HTTPServer(("127.0.0.1", port), H)
        srv.timeout = 1
        try:
            open_url(auth_url(cid, challenge, state))
            t0 = time.time()
            while time.time() - t0 < timeout and not result:
                srv.handle_request()
        finally:
            srv.server_close()
        if "code" not in result:
            raise SpotifyError("No se completó la autorización de Spotify.")
        self._token_request({"grant_type": "authorization_code", "code": result["code"], "redirect_uri": REDIRECT,
                             "client_id": cid, "code_verifier": verifier})

    def _token_request(self, data: dict) -> None:
        try:
            r = self.http.post(TOKEN, data=data, timeout=15)
        except requests.RequestException as e:
            raise SpotifyError("No pude conectarme con Spotify.") from e
        if r.status_code != 200:
            raise SpotifyError(f"Spotify rechazó la autorización ({r.status_code}). Revise el Client ID y el Redirect URI.")
        j = r.json()
        self._tok, self._exp = j["access_token"], time.time() + j.get("expires_in", 3600) - 30
        if j.get("refresh_token"):
            set_api_key(j["refresh_token"], "spotify")

    def token(self) -> str:
        if self._tok and time.time() < self._exp:
            return self._tok
        rt = get_api_key("spotify")
        if not rt:
            raise SpotifyError("Spotify no está conectado. Conéctelo en Configuración → Mensajes → Spotify.", "not_connected")
        self._token_request({"grant_type": "refresh_token", "refresh_token": rt, "client_id": self.s.spotify_client_id})
        return self._tok

    # ------------------------------------------------------------------ API
    def _api(self, method: str, path: str, **kw):
        for attempt in (0, 1):
            try:
                r = self.http.request(method, API + path, headers={"Authorization": "Bearer " + self.token()}, timeout=15, **kw)
            except requests.RequestException as e:
                raise SpotifyError("No pude conectarme con Spotify.") from e
            if r.status_code == 401 and attempt == 0:
                self._tok = ""                                   # token vencido: se renueva y se reintenta una vez
                continue
            return r
        return r

    @staticmethod
    def _check(r, ok=(200, 202, 204)):
        if r.status_code in ok:
            return
        try:
            reason = r.json().get("error", {}).get("reason", "") or r.json().get("error", {}).get("message", "")
        except Exception:  # noqa: BLE001
            reason = ""
        if r.status_code == 404 or reason == "NO_ACTIVE_DEVICE":
            raise SpotifyError("No hay ningún dispositivo de Spotify activo. Abra Spotify y vuelva a intentarlo.", "no_device")
        if r.status_code == 403:
            raise SpotifyError("Spotify solo permite controlar la reproducción con una cuenta Premium.", "premium")
        raise SpotifyError(f"Spotify respondió con error {r.status_code}.")

    def search(self, query: str, kind: str = "track") -> dict | None:
        r = self._api("GET", "/search", params={"q": query, "type": kind, "limit": 1})
        self._check(r, (200,))
        items = r.json().get(kind + "s", {}).get("items", [])
        return items[0] if items else None

    def play(self, query: str, kind: str = "track") -> str:
        item = self.search(query, kind)
        if not item:
            raise SpotifyError(f"No encontré «{query}» en Spotify.")
        body = {"uris": [item["uri"]]} if kind == "track" else {"context_uri": item["uri"]}
        r = self._api("PUT", "/me/player/play", json=body)
        if r.status_code == 404:                                  # sin dispositivo activo: probar con el primero disponible
            devs = self._api("GET", "/me/player/devices").json().get("devices", [])
            if devs:
                r = self._api("PUT", "/me/player/play", params={"device_id": devs[0]["id"]}, json=body)
        self._check(r)
        artists = ", ".join(a["name"] for a in item.get("artists", []))
        return item["name"] + (f" de {artists}" if artists else "")

    def control(self, action: str, value: int | None = None) -> None:
        if action in ("pause", "play"):
            r = self._api("PUT", f"/me/player/{action}")
        elif action in ("next", "previous"):
            r = self._api("POST", f"/me/player/{action}")
        elif action == "volume":
            r = self._api("PUT", "/me/player/volume", params={"volume_percent": max(0, min(100, int(value or 0)))})
        else:
            raise SpotifyError("Acción no válida.")
        self._check(r)

    def now_playing(self) -> str:
        r = self._api("GET", "/me/player/currently-playing")
        if r.status_code == 204:
            return ""
        self._check(r, (200,))
        it = (r.json() or {}).get("item") or {}
        if not it:
            return ""
        return it.get("name", "") + (" de " + ", ".join(a["name"] for a in it.get("artists", [])) if it.get("artists") else "")
