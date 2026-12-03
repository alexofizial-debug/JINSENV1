"""Actualizaciones: consulta un manifiesto https, descarga el instalador, verifica su SHA-256 y lo ejecuta en silencio.

Manifiesto (JSON):  {"version": "1.5.0", "url": "https://.../JINSEN_Setup_1.5.0.exe", "sha256": "...", "notes": "..."}
Se genera con tools/make_manifest.py. Solo se aceptan URLs https; si el hash no coincide, NO se ejecuta nada.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import requests

MAX_BYTES = 400 * 1024 * 1024


class UpdateError(Exception):
    pass


def vtuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4]) or (0,)


def is_newer(remote: str, local: str) -> bool:
    a, b = vtuple(remote), vtuple(local)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def _https(url: str) -> None:
    if urlparse(url).scheme != "https":
        raise UpdateError("Solo se aceptan direcciones https:// para las actualizaciones.")


def check(manifest_url: str, current: str, http=requests) -> dict | None:
    """Devuelve el manifiesto si hay una versión más nueva; None si no."""
    _https(manifest_url)
    try:
        r = http.get(manifest_url, timeout=15, headers={"User-Agent": "JINSEN-updater"})
        r.raise_for_status()
        m = r.json()
    except (requests.RequestException, ValueError) as e:
        raise UpdateError(f"No pude consultar las actualizaciones: {e.__class__.__name__}") from e
    try:
        _https(m["url"])
        if not re.fullmatch(r"[0-9a-fA-F]{64}", m["sha256"]) or not m["version"]:
            raise KeyError
    except (KeyError, TypeError) as e:
        raise UpdateError("El manifiesto de actualización no es válido.") from e
    return m if is_newer(m["version"], current) else None


def download(manifest: dict, dest_dir: str | Path | None = None, http=requests, progress=lambda pct: None) -> Path:
    """Descarga el instalador y verifica su SHA-256. Lanza UpdateError si no coincide."""
    _https(manifest["url"])
    d = Path(dest_dir or tempfile.mkdtemp(prefix="jinsen-update-"))
    d.mkdir(parents=True, exist_ok=True)
    path = d / Path(urlparse(manifest["url"]).path).name
    h, got = hashlib.sha256(), 0
    try:
        with http.get(manifest["url"], stream=True, timeout=30) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length") or 0)
            with open(path, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    got += len(chunk)
                    if got > MAX_BYTES:
                        raise UpdateError("El instalador es demasiado grande.")
                    h.update(chunk)
                    f.write(chunk)
                    if total:
                        progress(int(got * 100 / total))
    except requests.RequestException as e:
        path.unlink(missing_ok=True)
        raise UpdateError(f"No pude descargar la actualización: {e.__class__.__name__}") from e
    except UpdateError:
        path.unlink(missing_ok=True)
        raise
    if h.hexdigest().lower() != manifest["sha256"].lower():
        path.unlink(missing_ok=True)
        raise UpdateError("La descarga está dañada o fue alterada (el hash no coincide); no se instaló.")
    return path


def launch_installer(path: Path) -> None:
    """Ejecuta el instalador en silencio (cierra JINSEN y lo reabre al terminar)."""
    subprocess.Popen([str(path), "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"], close_fds=True)
