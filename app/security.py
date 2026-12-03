"""Sistema de permisos: validación de rutas, aplicaciones autorizadas y tipos peligrosos.

Principios:
* Solo se opera dentro de carpetas autorizadas (perfil del usuario + las que él añada).
* Nunca se tocan carpetas del sistema, AppData ni los datos del propio JINSEN.
* Los ejecutables/scripts no se abren como "archivos": se usan las aplicaciones autorizadas.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path
from typing import Iterable

from .config import data_dir


class SecurityError(Exception):
    """Acción bloqueada por la política de seguridad (mensaje apto para el usuario)."""


EXECUTABLE_EXT = {".exe", ".bat", ".cmd", ".com", ".msi", ".msp", ".ps1", ".psm1", ".vbs", ".vbe",
                  ".js", ".jse", ".wsf", ".wsh", ".scr", ".pif", ".lnk", ".reg", ".dll", ".jar",
                  ".hta", ".cpl", ".appx", ".msix", ".gadget"}
TEXT_WRITE_EXT = {".txt", ".md", ".csv", ".json", ".docx", ".html", ".log"}


def _norm(p: str | Path) -> str:
    return os.path.normcase(os.path.normpath(str(p)))


def is_within(child: str | Path, parent: str | Path) -> bool:
    c, p = _norm(child), _norm(parent)
    return c == p or c.startswith(p.rstrip("\\/") + os.sep)


class Security:
    def __init__(self, settings, home: Path | None = None):
        self.settings = settings
        self.home = Path(home) if home else Path.home()

    # ---------------- rutas ----------------
    def roots(self) -> list[Path]:
        roots = [self.home]
        roots += [Path(p) for p in self.settings.extra_roots]
        roots += [Path(p) for p in self.settings.custom_folders.values()]
        return [Path(os.path.realpath(r)) for r in roots]

    def denied(self) -> list[Path]:
        d: list[Path] = [self.home / "AppData", self.home / ".ssh", self.home / ".aws",
                         self.home / ".gnupg", self.home / ".config", data_dir()]
        for var in ("WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "SystemRoot"):
            v = os.environ.get(var)
            if v:
                d.append(Path(v))
        return [Path(os.path.realpath(x)) for x in d]

    def check_path(self, path: str | Path, write: bool = False) -> Path:
        """Devuelve la ruta real si es segura; si no, lanza SecurityError."""
        raw = os.path.expandvars(os.path.expanduser(str(path).strip().strip('"')))
        if not raw:
            raise SecurityError("Ruta vacía.")
        p = Path(raw)
        if not p.is_absolute():
            raise SecurityError("La ruta debe ser absoluta.")
        real = Path(os.path.realpath(p))
        for d in self.denied():
            if is_within(real, d):
                raise SecurityError("Esa ubicación está protegida y no puedo acceder a ella.")
        if not any(is_within(real, r) for r in self.roots()):
            raise SecurityError("Esa ubicación está fuera de las carpetas autorizadas. "
                                "Puede autorizarla en Configuración > Seguridad.")
        return real

    @staticmethod
    def is_executable(path: str | Path) -> bool:
        return Path(path).suffix.lower() in EXECUTABLE_EXT

    # ---------------- aplicaciones ----------------
    def user_apps(self) -> dict:
        return dict(self.settings.allowed_apps)

    def allow_app(self, name: str, target: str) -> None:
        self.settings.allowed_apps[name.strip().lower()] = target
        self.settings.save()

    def disallow_app(self, name: str) -> None:
        self.settings.allowed_apps.pop(name.strip().lower(), None)
        self.settings.save()

    @staticmethod
    def clean_filename(name: str) -> str:
        bad = '<>:"/\\|?*'
        out = "".join("_" if c in bad or ord(c) < 32 else c for c in name).strip(" .")
        if not out:
            raise SecurityError("Nombre de archivo no válido.")
        return out[:150]


def hash_pin(pin: str, salt_hex: str | None = None) -> tuple[str, str]:
    """PIN -> (sal, hash) con PBKDF2-HMAC-SHA256 (nunca se guarda el PIN)."""
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    return salt.hex(), hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 200_000).hex()


def verify_pin(pin: str, salt_hex: str, hash_hex: str) -> bool:
    if not (salt_hex and hash_hex):
        return False
    return hmac.compare_digest(hash_pin(pin, salt_hex)[1], hash_hex)


def valid_pin_format(pin: str) -> bool:
    return bool(re.fullmatch(r"\d{4,12}", pin or ""))


def human_size(n: float) -> str:
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024
    return str(n)


def iter_unique(items: Iterable):
    seen = set()
    for i in items:
        if i not in seen:
            seen.add(i)
            yield i
