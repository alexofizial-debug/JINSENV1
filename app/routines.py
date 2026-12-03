"""Rutinas: una frase («comencemos») o una hora ejecuta una lista de pasos.

Formato de los pasos (uno por línea; «#» comenta):
    url: https://mail.google.com, https://www.youtube.com    -> pestañas en una ventana de Chrome
    app: spotify
    folder: proyectos
    say: Buenos días, comencemos.
    volume: 40
    wait: 2
    youtube: música para trabajar
    media: play_pause            (play_pause, next, previous, mute, volume_up, volume_down)
    message: mamá | Ya estoy en el trabajo
    open: D:\\Trabajo\\informe.docx      (archivo o carpeta)       wait_app: spotify
    type: bloc de notas | Texto a escribir                  clipboard: texto      browser: new_tab
    spotify: Soda Stereo         notify: Aviso en la bandeja       routine: otra-rutina
    set: cliente = ACME          (luego {cliente}; también {fecha} {hora} {dia} {usuario})
    if: dia lun,mar,mie | hora >= 18:00 | app chrome | no app spotify | internet | bateria < 20 | enchufado | var x = y
    ...pasos...
    else:
    ...pasos...
    end:
Los pasos se ejecutan con las mismas herramientas validadas (seguridad y confirmaciones incluidas).
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from difflib import SequenceMatcher

from .tools.winapi import norm

STEP_KINDS = ("url", "app", "folder", "say", "volume", "wait", "youtube", "media", "message",
              "open", "wait_app", "type", "clipboard", "browser", "routine", "notify", "spotify", "set", "if", "else", "end")
NO_ARG = ("else", "end")
MEDIA_ALIASES = {"pause": "play_pause", "pausa": "play_pause", "play": "play_pause", "reanudar": "play_pause",
                 "reproducir": "play_pause", "siguiente": "next", "anterior": "previous", "silenciar": "mute",
                 "subir": "volume_up", "bajar": "volume_down"}      # «pause» alterna pausa/reproducción (teclas multimedia)
DAY_NAMES = {"lun": 0, "mar": 1, "mie": 2, "jue": 3, "vie": 4, "sab": 5, "dom": 6}
EXAMPLE_STEPS = """# Rutina de ejemplo: edítela en Configuración > Rutinas
url: https://mail.google.com, https://calendar.google.com, https://www.youtube.com
say: Listo. Comencemos."""


def parse_steps(text: str) -> list[tuple[str, str]]:
    """Valida y devuelve la lista plana de pasos [(tipo, argumento)], con if/else/end balanceados."""
    steps, open_ifs = [], []
    for i, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        kind, sep, arg = line.partition(":")
        kind, arg = kind.strip().lower(), arg.strip()
        if kind in NO_ARG and not arg:
            pass
        elif not sep or kind not in STEP_KINDS or not arg:
            raise ValueError(f"Línea {i}: «{line}». Use «tipo: valor» con tipo en {', '.join(STEP_KINDS)}.")
        if kind == "if":
            open_ifs.append(i)
        elif kind in NO_ARG and not open_ifs:
            raise ValueError(f"Línea {i}: «{kind}:» sin un «if:» anterior.")
        elif kind == "end":
            open_ifs.pop()
        steps.append((kind, arg))
    if open_ifs:
        raise ValueError(f"Falta «end:» para el «if:» de la línea {open_ifs[-1]}.")
    if not steps:
        raise ValueError("La rutina no tiene pasos.")
    return steps


def step_call(kind: str, arg: str):
    """Paso -> (herramienta, argumentos) para los pasos que son una sola herramienta."""
    if kind == "url":
        urls = [u for u in re.split(r"[,\s]+", arg) if u]
        return "open_websites", {"urls": urls, "browser": "chrome"}
    if kind == "app":
        return "open_application", {"name": arg}
    if kind == "folder":
        return "open_folder", {"folder": arg}
    if kind == "volume":
        return "set_volume", {"action": "set", "level": int(re.sub(r"\D", "", arg) or 0)}
    if kind == "youtube":
        return "play_youtube", {"query": arg}
    if kind == "spotify":
        return "spotify_play", {"query": arg}
    if kind == "media":
        a = arg.strip().lower()
        return "media_control", {"action": MEDIA_ALIASES.get(a, a)}
    if kind == "message":
        to, _, text = arg.partition("|")
        return "send_message", {"to": to.strip(), "text": text.strip()}
    if kind == "type":
        app, _, text = arg.partition("|")
        return "type_in_app", ({"app": app.strip(), "text": text.strip()} if text else {"text": app.strip()})
    if kind == "clipboard":
        return "set_clipboard", {"text": arg}
    if kind == "browser":
        return "browser_action", {"action": arg.strip().lower()}
    raise ValueError(kind)


# ---------------------------------------------------------------- entorno y condiciones
class RoutineEnv:
    """Estado del equipo que consultan las condiciones (inyectable en pruebas)."""

    def __init__(self, settings=None, now=None, running=None, internet=None, battery=None):
        self.settings, self._now, self._running, self._internet, self._battery = settings, now, running, internet, battery

    def now(self) -> datetime:
        return self._now() if callable(self._now) else (self._now or datetime.now())

    def running(self) -> set[str]:
        if self._running:
            return {norm(x).removesuffix(".exe") for x in self._running()}
        import psutil
        return {norm(p.info["name"] or "").removesuffix(".exe") for p in psutil.process_iter(["name"])}

    def internet(self) -> bool:
        if self._internet:
            return bool(self._internet())
        import socket
        try:
            socket.create_connection(("1.1.1.1", 53), timeout=2).close()
            return True
        except OSError:
            return False

    def battery(self):
        """(porcentaje, enchufado) o None si es un equipo de escritorio."""
        if self._battery:
            return self._battery()
        import psutil
        b = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        return (b.percent, bool(b.power_plugged)) if b else None


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def eval_condition(cond: str, env: RoutineEnv, variables: dict) -> bool:
    c = norm(cond).strip()
    neg = c.startswith("no ")
    if neg:
        c = c[3:].strip()
    now = env.now()
    nm = now.hour * 60 + now.minute
    if (m := re.match(r"^dia (.+)$", c)):
        r = now.weekday() in parse_days(m.group(1))
    elif (m := re.match(r"^hora entre (\d{1,2}:\d{2}) y (\d{1,2}:\d{2})$", c)):
        a, b = _hm(m.group(1)), _hm(m.group(2))
        r = (a <= nm <= b) if a <= b else (nm >= a or nm <= b)          # admite rangos que cruzan la medianoche
    elif (m := re.match(r"^hora (>=|<=|>|<|=) ?(\d{1,2}:\d{2})$", c)):
        t = _hm(m.group(2))
        r = {">=": nm >= t, "<=": nm <= t, ">": nm > t, "<": nm < t, "=": nm == t}[m.group(1)]
    elif (m := re.match(r"^app (.+)$", c)):
        want = m.group(1).replace(" ", "")
        r = any(want in x.replace(" ", "") for x in env.running())
    elif c == "internet":
        r = env.internet()
    elif c == "enchufado":
        b = env.battery()
        r = True if b is None else b[1]                                   # un equipo de escritorio siempre está enchufado
    elif (m := re.match(r"^bateria (>=|<=|>|<) ?(\d+)$", c)):
        b = env.battery()
        r = False if b is None else {">=": b[0] >= int(m.group(2)), "<=": b[0] <= int(m.group(2)),
                                     ">": b[0] > int(m.group(2)), "<": b[0] < int(m.group(2))}[m.group(1)]
    elif (m := re.match(r"^var (\w+) ?(!=|=) ?(.+)$", c)):
        have = norm(str(variables.get(m.group(1), "")))
        r = (have == norm(m.group(3))) == (m.group(2) == "=")
    else:
        raise ValueError(f"Condición no válida: «{cond}»")
    return (not r) if neg else r


def substitute(text: str, variables: dict, env: RoutineEnv, settings=None) -> str:
    now = env.now()
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    built = {"fecha": now.strftime("%d-%m-%Y"), "hora": now.strftime("%H:%M"), "dia": dias[now.weekday()],
             "usuario": getattr(settings, "title", "")}
    return re.sub(r"\{(\w+)\}", lambda m: str({**built, **variables}.get(m.group(1), m.group(0))), text)


def run_routine(routine: dict, registry, ctx, env: RoutineEnv | None = None, depth: int = 0) -> list[str]:
    """Ejecuta la rutina (con if/else y variables). Devuelve la lista de errores (vacía si todo salió bien)."""
    errors: list[str] = []
    env = env or RoutineEnv(ctx.settings)
    variables: dict = {}
    stack: list[dict] = []

    def active() -> bool:
        return not stack or (stack[-1]["parent"] and stack[-1]["cond"] != stack[-1]["els"])

    for kind, arg in parse_steps(routine["steps"]):
        if ctx.cancel.is_set():
            errors.append("Rutina detenida por el usuario.")
            break
        if kind == "if":
            parent = active()
            cond = False
            if parent:
                try:
                    cond = eval_condition(substitute(arg, variables, env, ctx.settings), env, variables)
                except ValueError as e:
                    errors.append(str(e))
            stack.append({"parent": parent, "cond": cond, "els": False})
            continue
        if kind == "else":
            stack[-1]["els"] = True
            continue
        if kind == "end":
            stack.pop()
            continue
        if not active():
            continue
        arg = substitute(arg, variables, env, ctx.settings)
        if kind == "set":
            k, _, v = arg.partition("=")
            variables[k.strip()] = v.strip()
        elif kind == "say":
            ctx.say(arg)
        elif kind == "notify":
            ctx.toast(arg)
        elif kind == "wait":
            try:
                end = time.time() + min(30.0, float(arg.replace(",", ".")))
            except ValueError:
                errors.append(f"Espera no válida: {arg}")
                continue
            while time.time() < end and not ctx.cancel.is_set():
                time.sleep(0.1)
        elif kind == "wait_app":
            from .tools import system_tools as ST
            spec, _, _ = ST.resolve_app(ctx, arg)
            hints = ST.window_hints(spec, arg)
            end = time.time() + 30
            while time.time() < end and not ST.find_app_window(hints) and not ctx.cancel.is_set():
                time.sleep(0.4)
            if not ST.find_app_window(hints):
                errors.append(f"wait_app «{arg[:40]}»: la ventana no apareció en 30 s")
        elif kind == "routine":
            if depth >= 3:
                errors.append("routine: demasiado anidado (máximo 3 niveles)")
                continue
            sub = next((r for r in ctx.memory.list_routines() if norm(r["name"]) == norm(arg)), None)
            if sub is None:
                errors.append(f"routine «{arg[:40]}»: no existe")
            else:
                errors += [f"{sub['name']}: {e}" for e in run_routine(sub, registry, ctx, env, depth + 1)]
        elif kind == "open":
            out, err = registry.execute("open_folder", {"folder": arg}, ctx)
            if err:
                out, err = registry.execute("open_file", {"path": arg}, ctx)
            if err:
                errors.append(f"open «{arg[:40]}»: {out}")
        else:
            tool, args = step_call(kind, arg)
            out, err = registry.execute(tool, args, ctx)
            if err:
                errors.append(f"{kind} «{arg[:40]}»: {out}")
        time.sleep(0.25)                                   # respiro entre aperturas
    return errors


def normalize_phrase(s: str, wake: str = "") -> str:
    n = re.sub(r"[^\w\s]", " ", norm(s))
    n = re.sub(r"\b(por favor|porfa|jinsen)\b", " ", n)
    if wake:
        n = re.sub(rf"\b{re.escape(norm(wake))}\b", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def match_routine(text: str, routines: list[dict], wake: str = "") -> dict | None:
    """Devuelve la rutina cuya frase activadora coincide con lo dicho."""
    n = normalize_phrase(text, wake)
    if not n:
        return None
    m = re.match(r"^(ejecuta|inicia|activa|lanza|corre|haz|empieza)( la| mi| el)? rutina( de| del)? (.+)$", n)
    if m:
        want = m.group(4)
        for r in routines:
            if normalize_phrase(r["name"]) == want or SequenceMatcher(None, normalize_phrase(r["name"]), want).ratio() > .85:
                return r
        return None
    for r in routines:
        for t in list(r["triggers"]) + [r["name"]]:
            nt = normalize_phrase(t, wake)
            if nt and (n == nt or (len(nt) >= 6 and SequenceMatcher(None, n, nt).ratio() >= 0.88)):
                return r
    return None


def parse_days(s: str) -> set[int]:
    n = norm(s)
    if not n or re.search(r"diario|todos|cada dia", n):
        return set(range(7))
    if re.search(r"fin de semana|finde", n):
        return {5, 6}
    if re.search(r"semana|laboral|lunes a viernes", n):
        return set(range(5))
    return {DAY_NAMES[t[:3]] for t in re.split(r"[\s,;/y]+", n) if t[:3] in DAY_NAMES} or set(range(7))


def due_routines(routines: list[dict], now: datetime) -> list[dict]:
    """Rutinas con horario que tocan ahora y aún no se ejecutaron hoy."""
    out = []
    for r in routines:
        sch = (r.get("schedule") or "").strip()
        if not re.fullmatch(r"\d{1,2}:\d{2}", sch):
            continue
        h, m = map(int, sch.split(":"))
        if (now.hour, now.minute) == (h, m) and now.weekday() in parse_days(r.get("days", "")) \
                and r.get("last_run") != now.strftime("%Y-%m-%d"):
            out.append(r)
    return out


def seed_defaults(memory, settings) -> None:
    if settings.routines_seeded:
        return
    if not memory.list_routines():
        memory.save_routine("comenzar", ["comencemos", "comenzar", "empecemos", "empezar el dia", "iniciar el dia"],
                            EXAMPLE_STEPS)
    settings.routines_seeded = True
    settings.save()


# ---------------------------------------------------------------- disparadores por evento
EVENTS = {"": "Sin evento (solo por frase u hora)", "startup": "Al iniciar JINSEN", "app_start": "Al abrirse una aplicación",
          "app_stop": "Al cerrarse una aplicación", "power_plugged": "Al conectar el cargador",
          "power_unplugged": "Al desconectar el cargador", "internet_up": "Al volver Internet", "internet_down": "Al perder Internet"}


class EventMonitor:
    """Compara el estado del equipo entre consultas y devuelve los eventos ocurridos."""

    def __init__(self, env: RoutineEnv, want_internet: bool = False):
        self.env, self.want_internet = env, want_internet
        self.prev_apps = self.prev_plug = self.prev_net = None

    def poll(self) -> list[str]:
        fired: list[str] = []
        apps = self.env.running()
        if self.prev_apps is not None:
            fired += ["app_start:" + a for a in sorted(apps - self.prev_apps)]
            fired += ["app_stop:" + a for a in sorted(self.prev_apps - apps)]
        self.prev_apps = apps
        bat = self.env.battery()
        if bat is not None:
            if self.prev_plug is not None and bat[1] != self.prev_plug:
                fired.append("power_plugged" if bat[1] else "power_unplugged")
            self.prev_plug = bat[1]
        if self.want_internet:
            net = self.env.internet()
            if self.prev_net is not None and net != self.prev_net:
                fired.append("internet_up" if net else "internet_down")
            self.prev_net = net
        return fired


def event_matches(routine_event: str, fired: list[str], resolver=None) -> bool:
    """«app_start:spotify» coincide con el evento «app_start:spotify» (y con los procesos de esa app)."""
    ev = (routine_event or "").strip().lower()
    if not ev:
        return False
    kind, _, param = ev.partition(":")
    for f in fired:
        fk, _, fp = f.partition(":")
        if fk != kind:
            continue
        if not param:
            return True
        names = {norm(param).replace(" ", "")} | {norm(x).replace(" ", "") for x in (resolver(param) if resolver else [])}
        if any(n and n in fp.replace(" ", "") for n in names):
            return True
    return False


# ---------------------------------------------------------------- biblioteca, importar y exportar
LIBRARY = [
    {"name": "Modo trabajo", "description": "Abre correo y calendario, baja el volumen y avisa.", "triggers": ["modo trabajo", "a trabajar"],
     "steps": "url: https://mail.google.com, https://calendar.google.com\nvolume: 30\nsay: Modo trabajo activado, {usuario}."},
    {"name": "Modo estudio", "description": "Música para estudiar a volumen bajo.", "triggers": ["modo estudio", "a estudiar"],
     "steps": "volume: 25\nyoutube: música para estudiar\nsay: Modo estudio activado. Éxito, {usuario}."},
    {"name": "Buenas noches", "description": "Pausa la música, baja el volumen y se despide.", "triggers": ["buenas noches", "me voy a dormir"],
     "steps": "media: pause\nvolume: 15\nsay: Buenas noches, {usuario}. Que descanse."},
    {"name": "En reunión", "description": "Pausa y silencia para una reunión.", "triggers": ["modo reunión", "voy a una reunión"],
     "steps": "media: pause\nvolume: 0\nsay: Modo reunión. Todo en silencio."},
    {"name": "Resumen de la mañana", "description": "Cada día de semana a las 8:00: saluda y abre el correo.", "triggers": [],
     "steps": "say: Buenos días, {usuario}. Hoy es {dia} {fecha}.\nurl: https://mail.google.com", "schedule": "08:00", "days": "semana"},
    {"name": "Fin de jornada", "description": "Pausa la música y avisa; distingue si es viernes.", "triggers": ["fin de jornada", "terminé por hoy"],
     "steps": "media: pause\nif: dia vie\nsay: Terminó la semana, {usuario}. Buen fin de semana.\nelse:\nsay: Fin de la jornada. Hasta mañana.\nend:"},
    {"name": "Cargador conectado", "description": "Avisa cuando conecta el cargador.", "triggers": [], "event": "power_plugged",
     "steps": "notify: Cargador conectado"},
    {"name": "Al abrir Spotify", "description": "Ajusta el volumen cuando abre Spotify.", "triggers": [], "event": "app_start:spotify",
     "steps": "volume: 40\nsay: Spotify abierto."},
    {"name": "Sin Internet", "description": "Avisa cuando se pierde la conexión.", "triggers": [], "event": "internet_down",
     "steps": "notify: Se perdió la conexión a Internet"},
]


def export_routines(routines: list[dict]) -> str:
    import json
    keep = ("name", "triggers", "steps", "schedule", "days", "event")
    return json.dumps({"jinsen_routines": 1, "routines": [{k: r.get(k, "") for k in keep} for r in routines]},
                      ensure_ascii=False, indent=2)


def import_routines(text: str, existing: set[str] | None = None) -> tuple[list[dict], list[str]]:
    """Valida un archivo exportado. Devuelve (rutinas válidas, errores). Nunca ejecuta nada: solo valida el texto."""
    import json
    errors: list[str] = []
    if len(text) > 1_000_000:
        return [], ["El archivo es demasiado grande (máximo 1 MB)."]
    try:
        data = json.loads(text)
        items = data["routines"] if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return [], ["El archivo no es una exportación válida de rutinas."]
    taken = {norm(n) for n in (existing or set())}
    out: list[dict] = []
    for idx, it in enumerate(items[:50], 1):
        try:
            name = str(it["name"]).strip()[:60]
            steps = str(it["steps"])[:5000]
            triggers = [str(t).strip()[:80] for t in (it.get("triggers") or []) if str(t).strip()][:10]
            if not name:
                raise ValueError("sin nombre")
            parse_steps(steps)
            event = str(it.get("event", "")).strip().lower()[:60]
            if event and event.partition(":")[0] not in EVENTS:
                raise ValueError(f"evento no válido «{event}»")
        except (KeyError, TypeError, AttributeError, ValueError) as e:
            errors.append(f"Rutina {idx}: {e}")
            continue
        base, n = name, 2
        while norm(name) in taken:
            name, n = f"{base} ({n})", n + 1
        taken.add(norm(name))
        out.append({"name": name, "triggers": triggers, "steps": steps, "schedule": str(it.get("schedule", ""))[:5],
                    "days": str(it.get("days", ""))[:40], "event": event})
    if len(items) > 50:
        errors.append("Solo se importan las primeras 50 rutinas.")
    return out, errors
