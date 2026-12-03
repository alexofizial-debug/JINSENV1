"""Herramientas de aplicaciones, ventanas y sistema (RAM, CPU, volumen, capturas, energía)."""
from __future__ import annotations

import difflib
import re
import socket
import subprocess
import time
from dataclasses import dataclass, field

import psutil

from . import winapi as W
from .base import Tool, ToolContext, ToolError, ToolRegistry


@dataclass
class AppSpec:
    key: str
    aliases: list
    launch: str                                  # lo que recibe os.startfile
    procs: list = field(default_factory=list)    # nombres de proceso para cerrar
    win: list = field(default_factory=list)      # cómo termina el título de su ventana («… - Bloc de notas»)


KNOWN_APPS = [
    AppSpec("google chrome", ["chrome", "google chrome", "navegador"], "chrome", ["chrome.exe"], ["google chrome"]),
    AppSpec("microsoft edge", ["edge", "microsoft edge"], "msedge", ["msedge.exe"], ["microsoft edge"]),
    AppSpec("microsoft word", ["word", "microsoft word"], "winword", ["winword.exe"], ["word"]),
    AppSpec("microsoft excel", ["excel", "microsoft excel"], "excel", ["excel.exe"], ["excel"]),
    AppSpec("microsoft powerpoint", ["powerpoint", "power point"], "powerpnt", ["powerpnt.exe"], ["powerpoint"]),
    AppSpec("outlook", ["outlook", "correo de outlook"], "outlook", ["outlook.exe"], ["outlook"]),
    AppSpec("calculadora", ["calculadora", "calculator", "calc"], "calc.exe", ["calculatorapp.exe", "calculator.exe", "calc.exe"], ["calculadora", "calculator"]),
    AppSpec("bloc de notas", ["bloc de notas", "bloc de nota", "block de notas", "block de nota", "blog de notas", "bloque de notas",
                            "bloc notas", "notepad", "notas"], "notepad.exe", ["notepad.exe"], ["bloc de notas", "notepad"]),
    AppSpec("paint", ["paint"], "mspaint.exe", ["mspaint.exe"], ["paint"]),
    AppSpec("explorador de archivos", ["explorador", "explorador de archivos", "explorer"], "explorer.exe", []),
    AppSpec("administrador de tareas", ["administrador de tareas", "task manager"], "taskmgr.exe", ["taskmgr.exe"]),
    AppSpec("configuracion", ["configuracion", "ajustes", "settings"], "ms-settings:", []),
    AppSpec("visual studio code", ["vscode", "visual studio code", "code"], "code", ["code.exe"], ["visual studio code"]),
    AppSpec("spotify", ["spotify"], "spotify", ["spotify.exe"]),
]


def clean_app_name(name: str) -> str:
    """«el juego Hades» -> «hades»; «la aplicación WhatsApp» -> «whatsapp»."""
    n = re.sub(r"^(el |la |mi )?(juego|aplicacion|programa|app)( de| del)? ", "", W.norm(name)).strip()
    return n or W.norm(name)


def resolve_app(ctx: ToolContext, name: str):
    """Devuelve (spec_o_None, destino, autorizada). destino=None si no existe."""
    n = clean_app_name(name)
    for spec in KNOWN_APPS:
        if n in [W.norm(a) for a in spec.aliases] or n == W.norm(spec.key):
            return spec, spec.launch, True
    if len(n) >= 5:                                        # variantes habladas/transcritas: «block de notas», «bloc de nota»…
        alias_map = {W.norm(a): sp for sp in KNOWN_APPS for a in [*sp.aliases, sp.key]}
        close = difflib.get_close_matches(n, list(alias_map), n=1, cutoff=0.84)
        if close:
            spec = alias_map[close[0]]
            return spec, spec.launch, True
    user = {W.norm(k): v for k, v in ctx.security.user_apps().items()}
    k = W.best_match(n, list(user), 0.85)
    if k:
        return None, user[k], True
    sm = W.start_menu_apps()
    k = W.best_match(n, list(sm))
    if k:
        return None, sm[k], False
    ia = W.installed_apps()                                  # Tienda de Windows y demás apps instaladas
    k = W.best_match(n, list(ia))
    if k:
        return None, ia[k], False
    return None, None, False


def _open_app_confirm(ctx, a):
    spec, target, allowed = resolve_app(ctx, a["name"])
    if target and not allowed:
        return (f"«{a['name']}» no está en su lista de aplicaciones autorizadas. "
                f"¿Desea abrirla y agregarla a la lista?")
    return None


def open_application(ctx, a):
    spec, target, allowed = resolve_app(ctx, a["name"])
    if not target:
        raise ToolError(f"No encontré ninguna aplicación llamada «{a['name']}» en este equipo.")
    if not allowed:                                  # llegó aquí porque el usuario confirmó
        ctx.security.allow_app(clean_app_name(a["name"]), target)
    try:
        W.open_path(target)
    except OSError as e:
        sm = W.start_menu_apps()
        k = W.best_match(spec.key if spec else a["name"], list(sm))
        if not k:
            raise ToolError(f"No pude iniciar «{a['name']}»; ¿está instalada? ({e})") from e
        try:
            W.open_path(sm[k])
        except OSError as e2:
            raise ToolError(f"No pude iniciar «{a['name']}»: {e2}") from e2
    return f"Aplicación «{a['name']}» iniciada."


def _find_procs(ctx, name):
    spec, _, _ = resolve_app(ctx, name)
    names = {p.lower() for p in (spec.procs if spec else [])}
    if not names:
        n = W.norm(name)
        names = {p.info["name"].lower() for p in psutil.process_iter(["name"])
                 if p.info["name"] and n.replace(" ", "") in p.info["name"].lower().replace(".exe", "")}
    return [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in names]


def close_application(ctx, a):
    procs = _find_procs(ctx, a["name"])
    if not procs:
        raise ToolError(f"«{a['name']}» no parece estar en ejecución.")
    pids = {p.pid for p in procs}
    if W.IS_WIN and W.close_windows_of_pids(pids):
        return f"Solicité el cierre de «{a['name']}» (la aplicación pedirá guardar si hay cambios)."
    for p in procs:
        try:
            p.terminate()
        except psutil.Error:
            pass
    return f"Se cerró «{a['name']}»."


def list_windows(ctx, a):
    ws = W.list_windows()
    if not ws:
        return "No pude listar las ventanas (solo disponible en Windows)."
    return [t for _, t in ws][:30]


def window_action(ctx, a):
    act = a["action"]
    if act == "switch_next":
        import pyautogui
        pyautogui.hotkey("alt", "tab")
        return "Cambié a la ventana siguiente."
    if not W.IS_WIN:
        raise ToolError("El control de ventanas solo está disponible en Windows.")
    q = W.norm(a.get("title", ""))
    if not q:
        raise ToolError("Indique el título (o parte) de la ventana.")
    cands = [(h, t) for h, t in W.list_windows() if q in W.norm(t)]
    if not cands:
        raise ToolError(f"No hay ninguna ventana cuyo título contenga «{a['title']}».")
    h, t = cands[0]
    W.window_cmd(h, act)
    return f"Ventana «{t}»: {act} realizado."


TERMINAL_HINTS = ("powershell", "simbolo del sistema", "command prompt", "cmd.exe", "terminal", "bash", "wsl", "putty", "git bash")


def window_hints(spec, name: str) -> list[str]:
    """Cómo termina el título de la ventana de esa app (no coincidencias sueltas como «notas»)."""
    if spec and spec.win:
        return [W.norm(x) for x in spec.win]
    return [W.norm(name)] if W.norm(name) else []


def title_matches(title: str, hints: list[str]) -> bool:
    """«Sin título - Bloc de notas» coincide con «bloc de notas»; «Notas de la versión - Chrome» no."""
    nt = W.norm(title).lstrip("*•● ").strip()
    return any(nt == h or nt.endswith(" - " + h) or nt.endswith(" — " + h) for h in hints)


def find_app_window(hints: list[str]):
    for h, t in W.list_windows():
        if title_matches(t, hints):
            return h, t
    return None


def ensure_app_window(ctx, name: str, wait: float = 9.0) -> tuple[int, str]:
    """Abre la aplicación si hace falta y la deja en primer plano. Devuelve (hwnd, título)."""
    spec, target, allowed = resolve_app(ctx, name)
    if not target:
        raise ToolError(f"No encontré ninguna aplicación llamada «{name}».")
    hints = window_hints(spec, name)
    hit = find_app_window(hints)
    if not hit:
        if not allowed:                                      # llegó aquí porque el usuario confirmó
            ctx.security.allow_app(name, target)
        try:
            W.open_path(target)
        except OSError as e:
            raise ToolError(f"No pude abrir «{name}»: {e}") from e
        t0 = time.time()
        while time.time() - t0 < wait and not hit and not ctx.cancel.is_set():
            time.sleep(0.4)
            hit = find_app_window(hints)
        if not hit:
            raise ToolError(f"Abrí «{name}», pero no apareció su ventana a tiempo. Vuelva a intentarlo.")
        time.sleep(0.8)
    W.window_cmd(hit[0], "focus")
    time.sleep(0.4)
    if W.IS_WIN and W.foreground_hwnd() != hit[0]:
        raise ToolError(f"No pude poner «{name}» en primer plano. Haga clic en su ventana y repita la orden.")
    return hit


def _clean_typed(text: str) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)              # sin saltos ni teclas de control
    return re.sub(r" {2,}", " ", text).strip()[:2000]


def type_in_app(ctx, a):
    """Escribe texto en una aplicación (la abre si hace falta) o en la ventana activa."""
    text = _clean_typed(a["text"])
    if not text:
        raise ToolError("No hay texto que escribir.")
    if a.get("app"):
        _, title = ensure_app_window(ctx, a["app"])
    else:
        if W.foreground_is_self():
            raise ToolError("La ventana activa es JINSEN: haga clic donde quiere escribir.")
        title = W.foreground_title()
    if any(h in W.norm(title) for h in TERMINAL_HINTS):
        raise ToolError("Por seguridad no escribo en una terminal o consola.")
    W.type_text(text)
    return f"Escribí «{text[:60]}» en {title[:40] or 'la ventana activa'}."


def _type_confirm(ctx, a):
    return _open_app_confirm(ctx, {"name": a["app"]}) if a.get("app") else None


BROWSERS = ("google chrome", "microsoft edge", "mozilla firefox", "brave", "opera", "vivaldi")
BROWSER_KEYS = {"close_tab": ("ctrl", "w"), "new_tab": ("ctrl", "t"), "reopen_tab": ("ctrl", "shift", "t"),
                "next_tab": ("ctrl", "tab"), "previous_tab": ("ctrl", "shift", "tab"), "refresh": ("f5",),
                "back": ("alt", "left"), "forward": ("alt", "right"), "new_window": ("ctrl", "n"),
                "close_window": ("ctrl", "shift", "w")}


def _focus_browser() -> bool:
    if any(b in W.norm(W.foreground_title()) for b in BROWSERS):
        return True
    for h, t in W.list_windows():
        if any(b in W.norm(t) for b in BROWSERS):
            W.window_cmd(h, "focus")
            time.sleep(0.35)
            return True
    return False


def browser_action(ctx, a):
    act = a["action"]
    if not _focus_browser():
        raise ToolError("No veo ningún navegador abierto.")
    if act == "go_to_tab":
        n = int(a.get("tab", 1))
        if not 1 <= n <= 9:
            raise ToolError("Indique una pestaña entre 1 y 9.")
        W.press("ctrl", str(n))
        return f"Pestaña {n}."
    times = max(1, min(15, int(a.get("times", 1))))
    for _ in range(times):
        W.press(*BROWSER_KEYS[act])
        time.sleep(0.12)
    return f"Navegador: {act.replace('_', ' ')}" + (f" ×{times}." if times > 1 else ".")


SNAP_KEYS = {"left": ("win", "left"), "right": ("win", "right"), "maximize": ("win", "up"), "restore": ("win", "down"),
             "next_monitor": ("win", "shift", "right"), "previous_monitor": ("win", "shift", "left")}


def arrange_window(ctx, a):
    """Acomoda la ventana activa: mitad izquierda/derecha, maximizar, o pasarla a otro monitor."""
    if W.foreground_is_self():
        raise ToolError("La ventana activa es JINSEN: haga clic en la ventana que quiere mover.")
    if not W.foreground_title():
        raise ToolError("No detecto una ventana activa.")
    W.press(*SNAP_KEYS[a["position"]])
    return f"Ventana: {a['position'].replace('_', ' ')}."


def _active_confirm(ctx, a):
    if a["action"] != "close":
        return None
    if W.foreground_is_self():
        raise ToolError("La ventana activa es JINSEN: haga clic en la ventana que quiere cerrar.")
    a["_hwnd"] = W.foreground_hwnd()                       # se fija ahora: JINSEN puede pasar al frente al preguntar
    a["_title"] = W.foreground_title()
    return f"¿Cierro la ventana «{a['_title'][:60]}»?"


def active_window(ctx, a):
    """Actúa sobre la ventana que el usuario tiene en primer plano (cerrar, minimizar, maximizar, restaurar)."""
    if W.foreground_is_self() and not a.get("_hwnd"):
        raise ToolError("La ventana activa es JINSEN: haga clic en la ventana que quiere controlar.")
    hwnd = a.get("_hwnd") or W.foreground_hwnd()
    title = a.get("_title") or W.foreground_title()
    if not hwnd or not title or title == "Program Manager":
        raise ToolError("No detecto una ventana activa.")
    W.window_cmd(hwnd, a["action"])
    return f"Ventana «{title[:50]}»: {a['action']}."


def system_info(ctx, a):
    ram = psutil.virtual_memory()
    info = {
        "cpu_uso_porcentaje": psutil.cpu_percent(interval=0.6),
        "cpu_nucleos": psutil.cpu_count(logical=True),
        "ram_total_gb": round(ram.total / 2**30, 1),
        "ram_usada_porcentaje": ram.percent,
        "ram_libre_gb": round(ram.available / 2**30, 1),
        "discos": [],
    }
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or not part.fstype:
            continue
        try:
            u = psutil.disk_usage(part.mountpoint)
            info["discos"].append({"unidad": part.mountpoint, "total_gb": round(u.total / 2**30),
                                   "libre_gb": round(u.free / 2**30), "usado_porcentaje": u.percent})
        except OSError:
            pass
    bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    info["bateria"] = ({"porcentaje": round(bat.percent), "cargando": bat.power_plugged}
                       if bat else "sin batería (equipo de escritorio)")
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=2).close()
        info["internet"] = "conectado"
    except OSError:
        info["internet"] = "sin conexión"
    info["encendido_hace_horas"] = round((time.time() - psutil.boot_time()) / 3600, 1)
    v = W.get_volume()
    if v is not None:
        info["volumen_porcentaje"] = v
    return info


def set_volume(ctx, a):
    if not W.IS_WIN:
        raise ToolError("El control de volumen solo está disponible en Windows.")
    act = a["action"]
    cur = W.get_volume()
    if act == "mute":
        W.set_mute(True); return "Audio silenciado."
    if act == "unmute":
        W.set_mute(False); return "Audio reactivado."
    if act == "set":
        if "level" not in a:
            raise ToolError("Indique el nivel (0 a 100).")
        target = a["level"]
    else:
        step = a.get("level", 10)
        target = (cur if cur is not None else 50) + (step if act == "up" else -step)
    W.set_volume(int(target))
    return f"Volumen ajustado al {max(0, min(100, int(target)))} por ciento."


def take_screenshot(ctx, a):
    import pyautogui
    from datetime import datetime
    out_dir = W.known_folder("Pictures") / "JINSEN"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"captura-{datetime.now():%Y%m%d-%H%M%S}.png"
    pyautogui.screenshot().save(path)
    return f"Captura guardada en {path}"


_power_pending = {"on": False}


def power_confirm(ctx, a):
    if a["action"] == "cancel":
        return None
    verb = "apagar" if a["action"] == "shutdown" else "reiniciar"
    return f"¿Confirma que desea {verb} el computador? Guarde su trabajo antes de continuar."


def power_action(ctx, a):
    if not W.IS_WIN:
        raise ToolError("Apagado y reinicio solo disponibles en Windows.")
    act = a["action"]
    if act == "cancel":
        subprocess.run(["shutdown", "/a"], creationflags=W.NO_WINDOW, check=False)
        _power_pending["on"] = False
        return "Apagado cancelado."
    flag = "/s" if act == "shutdown" else "/r"
    subprocess.run(["shutdown", flag, "/t", "30", "/c", "JINSEN: acción solicitada por el usuario"],
                   creationflags=W.NO_WINDOW, check=True)
    _power_pending["on"] = True
    return "Programado en 30 segundos. Dígame «cancela el apagado» o pulse Detener para abortar."


def abort_pending_power() -> None:
    """Llamado por el botón de emergencia."""
    if _power_pending["on"] and W.IS_WIN:
        subprocess.run(["shutdown", "/a"], creationflags=W.NO_WINDOW, check=False)
        _power_pending["on"] = False


def register(reg: ToolRegistry) -> None:
    S = {"type": "string"}
    reg.register(Tool("open_application", "Abre un programa instalado (Chrome, Word, Excel, calculadora, etc.).",
                      {"name": {**S, "description": "Nombre de la aplicación"}}, open_application, ["name"],
                      ("computer",), _open_app_confirm, False, "Abriendo aplicación"))
    reg.register(Tool("close_application", "Cierra una aplicación en ejecución (pide guardar cambios si los hay).",
                      {"name": S}, close_application, ["name"], ("computer",),
                      lambda c, a: f"¿Desea que cierre «{a['name']}»? Podría perder cambios sin guardar.", False, "Cerrando aplicación"))
    reg.register(Tool("list_windows", "Lista los títulos de las ventanas abiertas.", {}, list_windows, [], ("computer",)))
    reg.register(Tool("window_action", "Cambia, minimiza, maximiza, restaura o cierra una ventana por parte de su título; "
                      "'switch_next' alterna a la ventana siguiente.",
                      {"action": {**S, "enum": ["focus", "minimize", "maximize", "restore", "close", "switch_next"]},
                       "title": {**S, "description": "Parte del título de la ventana"}},
                      window_action, ["action"], ("computer",),
                      lambda c, a: (f"¿Desea cerrar la ventana «{a.get('title','')}»?" if a["action"] == "close" else None)))
    reg.register(Tool("arrange_window", "Acomoda la ventana activa: mitad izquierda o derecha, maximizar, restaurar o moverla al "
                      "monitor siguiente/anterior.", {"position": {**S, "enum": list(SNAP_KEYS)}}, arrange_window, ["position"],
                      ("computer",)))
    reg.register(Tool("type_in_app", "Escribe un texto en una aplicación (p. ej. el Bloc de notas o Word; la abre si no está abierta) "
                      "o, sin «app», en la ventana que el usuario tiene al frente. No escribe en terminales ni envía Enter.",
                      {"text": S, "app": {**S, "description": "Aplicación destino (opcional)"}}, type_in_app, ["text"],
                      ("computer",), _type_confirm, False, "Escribiendo"))
    reg.register(Tool("browser_action", "Controla el navegador abierto (Chrome, Edge, Firefox): cerrar/abrir/cambiar pestañas, reabrir la "
                      "última cerrada, ir a la pestaña N, actualizar, atrás/adelante, nueva ventana, cerrar la ventana.",
                      {"action": {**S, "enum": list(BROWSER_KEYS) + ["go_to_tab"]}, "times": {"type": "integer"},
                       "tab": {"type": "integer", "description": "Número de pestaña 1-9 (go_to_tab)"}},
                      browser_action, ["action"], ("computer",),
                      lambda c, a: ("¿Cierro la ventana del navegador con todas sus pestañas?" if a["action"] == "close_window" else None)))
    reg.register(Tool("active_window", "Cierra, minimiza, maximiza o restaura la ventana que el usuario tiene en primer plano. "
                      "Cerrar siempre pide confirmación.", {"action": {**S, "enum": ["close", "minimize", "maximize", "restore"]}},
                      active_window, ["action"], ("computer",), _active_confirm))
    reg.register(Tool("system_info", "Consulta CPU, memoria RAM, almacenamiento, batería, Internet y volumen del equipo.",
                      {}, system_info, [], ("computer",), label="Consultando el sistema"))
    reg.register(Tool("set_volume", "Controla el volumen general de Windows.",
                      {"action": {**S, "enum": ["set", "up", "down", "mute", "unmute"]},
                       "level": {"type": "integer", "description": "Nivel 0-100 (o paso para up/down)"}},
                      set_volume, ["action"], ("computer",)))
    reg.register(Tool("take_screenshot", "Toma una captura de pantalla y la guarda en Imágenes/JINSEN.",
                      {}, take_screenshot, [], ("computer",), label="Tomando captura"))
    reg.register(Tool("power_action", "Apaga o reinicia el computador (con 30 s para cancelar) o cancela un apagado pendiente.",
                      {"action": {**S, "enum": ["shutdown", "restart", "cancel"]}},
                      power_action, ["action"], ("computer",), power_confirm, True))
