"""Inicio automático con Windows (clave Run del usuario; no requiere permisos de administrador)."""
from __future__ import annotations

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pyw}" "{sys.argv[0]}" --minimized'


def set_autostart(enabled: bool) -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enabled:
                winreg.SetValueEx(k, "JINSEN", 0, winreg.REG_SZ, _command())
            else:
                try:
                    winreg.DeleteValue(k, "JINSEN")
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
