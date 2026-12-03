"""Acceso a funciones nativas de Windows (ctypes) con alternativas para desarrollo en otros SO."""
from __future__ import annotations

import difflib
import logging
import os
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

log = logging.getLogger(__name__)
IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


# ---------------------------------------------------------------- carpetas
_FOLDER_ALIASES = {
    "documentos": "Documents", "documents": "Documents", "mis documentos": "Documents",
    "descargas": "Downloads", "downloads": "Downloads",
    "imagenes": "Pictures", "fotos": "Pictures", "pictures": "Pictures",
    "escritorio": "Desktop", "desktop": "Desktop",
    "musica": "Music", "music": "Music",
    "videos": "Movies", "peliculas": "Movies",
}


def known_folder(key: str) -> Path:
    """Carpeta estándar del usuario (respeta redirecciones de OneDrive)."""
    home = Path.home()
    fallback = {"Documents": "Documents", "Downloads": "Downloads", "Pictures": "Pictures",
                "Desktop": "Desktop", "Music": "Music", "Movies": "Videos"}[key]
    try:
        from PySide6.QtCore import QStandardPaths
        loc = {"Documents": QStandardPaths.DocumentsLocation, "Downloads": QStandardPaths.DownloadLocation,
               "Pictures": QStandardPaths.PicturesLocation, "Desktop": QStandardPaths.DesktopLocation,
               "Music": QStandardPaths.MusicLocation, "Movies": QStandardPaths.MoviesLocation}[key]
        p = QStandardPaths.writableLocation(loc)
        if p:
            return Path(p)
    except Exception:
        pass
    return home / fallback


def standard_folder_by_alias(name: str) -> Path | None:
    key = _FOLDER_ALIASES.get(norm(name))
    return known_folder(key) if key else None


def open_path(path: str | Path) -> None:
    """Abre un archivo o carpeta con el programa predeterminado."""
    p = str(path)
    if IS_WIN:
        os.startfile(p)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------------------------------------------------------------- ventanas
def list_windows() -> list[tuple[int, str]]:
    """Ventanas visibles con título (solo Windows)."""
    if not IS_WIN:
        return []
    import ctypes
    from ctypes import wintypes
    user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    out: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            cloaked = ctypes.c_int(0)
            dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)   # DWMWA_CLOAKED
            n = user32.GetWindowTextLengthW(hwnd)
            if n > 0 and not cloaked.value:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value != "Program Manager":
                    out.append((int(hwnd), buf.value))
        return True

    user32.EnumWindows(cb, 0)
    return out


def window_cmd(hwnd: int, action: str) -> None:
    import ctypes
    user32 = ctypes.windll.user32
    if action == "close":
        user32.PostMessageW(hwnd, 0x0010, 0, 0)            # WM_CLOSE (la app puede pedir guardar)
    elif action == "minimize":
        user32.ShowWindow(hwnd, 6)
    elif action == "maximize":
        user32.ShowWindow(hwnd, 3)
    elif action in ("restore", "focus"):
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)
        user32.keybd_event(0x12, 0, 0, 0)                   # truco ALT para permitir SetForegroundWindow
        user32.SetForegroundWindow(hwnd)
        user32.keybd_event(0x12, 0, 2, 0)


def close_windows_of_pids(pids: set[int]) -> int:
    """Envía WM_CLOSE a las ventanas de esos procesos. Devuelve cuántas cerró."""
    if not IS_WIN:
        return 0
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    n = [0]

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            user32.PostMessageW(hwnd, 0x0010, 0, 0)
            n[0] += 1
        return True

    user32.EnumWindows(cb, 0)
    return n[0]


# ---------------------------------------------------------------- volumen
def _vk(code: int, times: int = 1) -> None:
    import ctypes
    u = ctypes.windll.user32
    for _ in range(times):
        u.keybd_event(code, 0, 0, 0)
        u.keybd_event(code, 0, 2, 0)


def _endpoint():
    """Interfaz IAudioEndpointVolume vía pycaw (compatible con versiones nuevas y antiguas)."""
    from pycaw.pycaw import AudioUtilities
    dev = AudioUtilities.GetSpeakers()
    if hasattr(dev, "EndpointVolume"):
        return dev.EndpointVolume
    from comtypes import CLSCTX_ALL
    from ctypes import POINTER, cast
    from pycaw.pycaw import IAudioEndpointVolume
    return cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))


def get_volume() -> int | None:
    if not IS_WIN:
        return None
    try:
        return round(_endpoint().GetMasterVolumeLevelScalar() * 100)
    except Exception:
        log.warning("No se pudo leer el volumen", exc_info=True)
        return None


def set_volume(level: int) -> bool:
    level = max(0, min(100, level))
    if not IS_WIN:
        return False
    try:
        ep = _endpoint()
        ep.SetMute(0, None)
        ep.SetMasterVolumeLevelScalar(level / 100, None)
        return True
    except Exception:
        log.warning("pycaw falló; uso teclas multimedia", exc_info=True)
        _vk(0xAE, 50)                 # bajar a 0
        _vk(0xAF, level // 2)         # cada pulsación = 2 %
        return True


def set_mute(mute: bool) -> bool:
    if not IS_WIN:
        return False
    try:
        _endpoint().SetMute(1 if mute else 0, None)
    except Exception:
        _vk(0xAD)
    return True


# ---------------------------------------------------------------- menú Inicio
def start_menu_apps() -> dict[str, str]:
    """Accesos del menú Inicio y del Escritorio: nombre -> ruta (.lnk de programas y .url de juegos de Steam/Epic)."""
    apps: dict[str, str] = {}
    if not IS_WIN:
        return apps
    roots = [Path(os.environ.get("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs",
             Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
    for r in roots:
        if r.is_dir():
            for pat in ("*.lnk", "*.url"):
                for f in r.rglob(pat):
                    apps.setdefault(norm(f.stem), str(f))
    for d in (Path.home() / "Desktop", Path(os.environ.get("PUBLIC", "")) / "Desktop"):   # juegos de Steam suelen dejar un .url aquí
        if d.is_dir():
            for pat in ("*.lnk", "*.url"):
                for f in d.glob(pat):
                    apps.setdefault(norm(f.stem), str(f))
    return apps


_installed_cache: dict[str, str] | None = None


def installed_apps(refresh: bool = False) -> dict[str, str]:
    """Todas las apps instaladas (incluidas las de la Tienda de Windows) vía Get-StartApps:
    nombre -> «shell:AppsFolder\\<AppID>» (se abre con os.startfile). Se calcula una vez por sesión."""
    global _installed_cache
    if _installed_cache is not None and not refresh:
        return _installed_cache
    apps: dict[str, str] = {}
    if IS_WIN:
        try:
            import json
            out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                  "Get-StartApps | ConvertTo-Json -Compress"], capture_output=True, text=True,
                                 timeout=20, creationflags=NO_WINDOW).stdout.strip()
            data = json.loads(out) if out else []
            for e in ([data] if isinstance(data, dict) else data):
                if e.get("Name") and e.get("AppID"):
                    apps.setdefault(norm(e["Name"]), "shell:AppsFolder\\" + e["AppID"])
        except Exception:  # noqa: BLE001 - sin PowerShell o sin permiso: se sigue sin esta fuente
            log.warning("No se pudo listar las apps instaladas", exc_info=True)
    _installed_cache = apps
    return apps


def best_match(query: str, names: list[str], cutoff: float = 0.72) -> str | None:
    q = norm(query)
    if q in names:
        return q
    sub = [n for n in names if q in n or n in q]
    if sub:
        return min(sub, key=lambda n: abs(len(n) - len(q)))
    m = difflib.get_close_matches(q, names, n=1, cutoff=cutoff)
    return m[0] if m else None


# ---------------------------------------------------------------- teclado y ventana activa (1.2)
MEDIA_KEYS = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2,
              "mute": 0xAD, "volume_up": 0xAF, "volume_down": 0xAE}


def media_key(name: str, times: int = 1) -> None:
    """Pulsa una tecla multimedia global (la atiende Spotify, YouTube en Chrome, etc.)."""
    if not IS_WIN:
        raise OSError("Las teclas multimedia solo están disponibles en Windows")
    _vk(MEDIA_KEYS[name], times)


def foreground_title() -> str:
    """Título de la ventana en primer plano ('' si no se puede saber)."""
    if not IS_WIN:
        return ""
    import ctypes
    u = ctypes.windll.user32
    h = u.GetForegroundWindow()
    n = u.GetWindowTextLengthW(h)
    buf = ctypes.create_unicode_buffer(n + 1)
    u.GetWindowTextW(h, buf, n + 1)
    return buf.value


def foreground_is_self() -> bool:
    if not IS_WIN:
        return False
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value == os.getpid()


def type_text(text: str) -> None:
    """Escribe texto (con tildes, ñ, ¿, etc.) en la ventana activa mediante SendInput Unicode."""
    if not IS_WIN:
        import pyautogui
        pyautogui.write(text, interval=0.005)
        return
    import ctypes
    from ctypes import wintypes
    ULONG_PTR = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _I(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("i",)
        _fields_ = [("type", wintypes.DWORD), ("i", _I)]

    units = [int.from_bytes(text.encode("utf-16-le")[i:i + 2], "little")
             for i in range(0, len(text.encode("utf-16-le")), 2)]
    events = []
    for u in units:
        for flags in (0x0004, 0x0004 | 0x0002):              # KEYEVENTF_UNICODE, ... | KEYUP
            events.append(INPUT(type=1, ki=KEYBDINPUT(0, u, flags, 0, 0)))
    arr = (INPUT * len(events))(*events)
    ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def press(*keys: str) -> None:
    """Pulsa una tecla o combinación (p. ej. press('ctrl', 'z'))."""
    import pyautogui
    pyautogui.hotkey(*keys) if len(keys) > 1 else pyautogui.press(keys[0])


# ---------------------------------------------------------------- navegador
def find_chrome() -> str | None:
    if not IS_WIN:
        return None
    import winreg
    sub = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, sub) as k:
                p = winreg.QueryValue(k, None)
                if p and os.path.exists(p):
                    return p
        except OSError:
            pass
    for base in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
        p = os.path.join(os.environ.get(base, ""), "Google", "Chrome", "Application", "chrome.exe")
        if os.path.exists(p):
            return p
    return None


def open_urls(urls: list[str], browser: str = "chrome") -> str:
    """Abre varias páginas como pestañas de una misma ventana. Devuelve el navegador usado."""
    import webbrowser
    if browser == "chrome":
        exe = find_chrome()
        if exe:
            subprocess.Popen([exe, "--new-window", *urls])
            return "Chrome"
    for i, u in enumerate(urls):
        webbrowser.open(u, new=1 if i == 0 else 2)
    return "el navegador predeterminado"


def foreground_hwnd() -> int:
    if not IS_WIN:
        return 0
    import ctypes
    return int(ctypes.windll.user32.GetForegroundWindow())


# ---------------------------------------------------------------- portapapeles (1.4)
def get_clipboard() -> str:
    """Texto del portapapeles ('' si no hay texto)."""
    if not IS_WIN:
        return ""
    import ctypes
    from ctypes import wintypes
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.GetClipboardData.restype = wintypes.HANDLE
    k.GlobalLock.restype = wintypes.LPVOID
    k.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    for _ in range(10):                                   # otro programa puede tenerlo abierto un instante
        if u.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        return ""
    try:
        h = u.GetClipboardData(13)                         # CF_UNICODETEXT
        if not h:
            return ""
        p = k.GlobalLock(h)
        try:
            return ctypes.wstring_at(p)
        finally:
            k.GlobalUnlock(h)
    finally:
        u.CloseClipboard()


def set_clipboard(text: str) -> None:
    if not IS_WIN:
        raise OSError("El portapapeles solo está disponible en Windows")
    import ctypes
    from ctypes import wintypes
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    k.GlobalAlloc.restype = wintypes.HGLOBAL
    k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k.GlobalLock.restype = wintypes.LPVOID
    k.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    data = (text + "\0").encode("utf-16-le")
    h = k.GlobalAlloc(0x0002, len(data))                   # GMEM_MOVEABLE
    p = k.GlobalLock(h)
    ctypes.memmove(p, data, len(data))
    k.GlobalUnlock(h)
    for _ in range(10):
        if u.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        raise OSError("No pude abrir el portapapeles")
    try:
        u.EmptyClipboard()
        u.SetClipboardData(13, h)
    finally:
        u.CloseClipboard()


def copy_selection(timeout: float = 1.2) -> str:
    """Copia lo seleccionado en la ventana activa (Ctrl+C) y devuelve el texto, restaurando el portapapeles previo."""
    old = get_clipboard()
    sentinel = f"\u200b__JINSEN_{time.time()}__"
    try:
        set_clipboard(sentinel)
        press("ctrl", "c")
        t0, got = time.time(), ""
        while time.time() - t0 < timeout:
            time.sleep(0.05)
            got = get_clipboard()
            if got and got != sentinel:
                return got
        return ""
    finally:
        try:
            set_clipboard(old)
        except OSError:
            pass
