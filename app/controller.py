"""Controlador: une voz, IA, herramientas, seguridad e interfaz.

Hilos:  UI (principal) · captura de micrófono · transcripción (Whisper) · agente (IA + herramientas)
        · síntesis y reproducción de voz.  Todo hacia la UI viaja por señales de Qt.
"""
from __future__ import annotations

import logging
import queue
import random
import re
import sys
import threading
import time
from collections import deque
from datetime import datetime
from difflib import SequenceMatcher

from PySide6.QtCore import QObject, QTimer, Signal

from . import APP_NAME, connectors, dictation, intents, routines, textops
from . import usage as usage_mod
from .ai import AIError, Cancelled, make_provider
from .ai.agent import Agent
from .autostart import set_autostart
from .config import get_api_key
from .tools import ToolContext
from .tools.system_tools import abort_pending_power
from . import security
from . import status as status_mod
from . import updater
from .tools import winapi as W
from .tools.winapi import norm
from .voice.aec import EchoProcessor
from .voice.stt import Transcriber
from .voice.tts import Speaker
from .voice.wake import find_wake

log = logging.getLogger(__name__)
AWAKE_SECONDS = 25
STOP_WORDS = {"callate", "detente", "silencio", "basta", "para", "cancela", "cancelar", "alto", "detener", "ya basta"}
YES_WORDS = {"si", "confirmo", "adelante", "hazlo", "claro", "dale", "procede", "de acuerdo", "afirmativo", "correcto", "ok", "okey", "por favor", "si por favor"}
NO_WORDS = {"no", "negativo", "cancela", "cancelar", "mejor no", "nada", "detente", "para", "no gracias", "nope"}
WAIT_WORDS = {"espera", "espera un momento", "un momento", "momento", "aguarda", "un segundo", "esperame",
              "ya entendi", "entendido", "ya", "listo"}
INTERRUPT_NOTE = "(Nota: el usuario te interrumpió mientras hablabas; no escuchó el resto de tu respuesta anterior.) "
DEACT_ANY = re.compile(r"^(desactiva|desactivar|apaga|apagar|silencia|silenciar)( el| la)? (microfono|escucha)$|^deja de escuchar$|^modo silencio$")
DEACT_NAME = re.compile(r"^(desactiva|desactivar|desactivate|apaga|apagar|apagate|duerme|dormir|duermete|cierrate)$")


def is_deactivate(n: str, wake: str) -> bool:
    """«Desactivar Jinsen», «Jinsen, apágate», «desactiva el micrófono», «deja de escuchar»…  (n: texto normalizado)."""
    w = norm(wake)
    words = n.split()
    core = " ".join(x for x in words if x != w)
    return bool(DEACT_ANY.match(core) or (w in words and DEACT_NAME.match(core)))


BRIEFING_PROMPT = ("Dame el resumen del día: usa daily_briefing y resúmelo en pocas frases habladas "
                   "(fecha, clima, recordatorios y rutinas de hoy).")
FILLERS = ("Un momento.", "Enseguida.", "Déjeme ver.", "Lo reviso.")
MODES = {"investigador": "researcher", "conversacion": "conversation", "control": "computer",
         "computador": "computer", "automatico": "auto"}
MODE_NAMES = {"researcher": "investigador", "conversation": "conversación", "computer": "control del computador", "auto": "automático"}


def greeting_word() -> str:
    h = datetime.now().hour
    return "Buenos días" if h < 12 else "Buenas tardes" if h < 20 else "Buenas noches"


class Controller(QObject):
    # --- hacia la interfaz
    state = Signal(str, str)
    user_said = Signal(str)
    assistant_said = Signal(str)
    level = Signal(float)
    confirm_asked = Signal(str, bool, bool)
    confirm_closed = Signal()
    mic_changed = Signal(bool)
    wake_changed = Signal(bool)
    busy_changed = Signal(bool)
    notice = Signal(str)
    reminder = Signal(str)
    settings_applied = Signal()
    echo_report = Signal(str, bool)
    heard = Signal(str, str)                 # (texto entendido, veredicto)
    diagnostic_ready = Signal(str)
    spotify_done = Signal(str)
    pin_needed = Signal()                    # la confirmación crítica pide PIN (solo se escribe en la ventana)
    pin_wrong = Signal(int)                  # intentos restantes
    update_available = Signal(str, str)      # (versión, notas)
    quit_requested = Signal()
    toast = Signal(str, str)                 # (título, mensaje) para la bandeja del sistema
    usage_changed = Signal()
    # --- internas (de otros hilos al hilo principal)
    _transcript = Signal(str, int)
    _refresh = Signal()
    _fail = Signal(str)
    _idle = Signal()
    _echo_done = Signal(str, bool)
    _say_sig = Signal(str)                   # decir algo desde un hilo de trabajo (vuelve al hilo principal)

    def __init__(self, settings, memory, security, registry):
        super().__init__()
        self.settings, self.memory, self.security, self.registry = settings, memory, security, registry
        self.agent = Agent(lambda: make_provider(self.settings), registry, settings, memory)
        self.echo = EchoProcessor(settings.echo_cancel, settings.noise_suppression, settings.aec_delay_ms)
        self.started = time.time()
        self._now = time.perf_counter
        self._lat: dict | None = None
        self._lat_hist: deque = deque(maxlen=50)
        self._last_stt_marks = (None, None)
        self.last_heard = ("", "")
        self.last_state, self.last_user, self.last_answer = "En espera", "", ""
        self.state.connect(lambda st, lab: setattr(self, "last_state", lab or {"idle": "En espera", "listening": "Escuchando",
                                                                              "processing": "Procesando", "speaking": "Hablando", "error": "Error"}.get(st, st)))
        self.user_said.connect(lambda t: setattr(self, "last_user", t))
        self.assistant_said.connect(lambda t: setattr(self, "last_answer", t))
        self._update_manifest: dict | None = None
        self.speaker = Speaker(settings, on_level=self.level.emit, on_start=self._on_speaker_start,
                               on_idle=self._on_speaker_idle, on_error=self._fail.emit, echo=self.echo)
        self.transcriber = Transcriber(settings.stt_model, on_status=lambda s: self.notice.emit(s) if s else None,
                                       device=settings.stt_device)
        self._wake_tr: Transcriber | None = None          # modelo ligero para la 1.ª etapa de la activación
        self.stats = {"prefilter_skipped": 0, "prefilter_passed": 0}
        self.mic = None
        self.busy = False
        self._status = ""
        self._err_text, self._err_until = "", 0.0
        self._awake_until = 0.0
        self._last_spoke_end = 0.0
        self._queued: str | None = None             # orden nueva que espera a que termine la anterior (se cancela)
        self._interrupted_at = 0.0
        self.dictating = False
        self._dict_hwnd = 0                          # ventana fija cuando se dicta «en el Bloc de notas»
        self._dict_hints: list = []
        self._last_warn = 0.0
        self._deactivate_pending = False
        self._diag_announce = False
        self._echo_speak = False
        self._last_filler = ""
        self._translate_to = ""                         # idioma de traducción en vivo al dictar
        self._dict_paused = False                       # «pausa el dictado»: se oye todo pero no se escribe nada
        self._monitor = None
        self._startup_pending = True
        self._event_last: dict = {}
        self._tr_q: queue.Queue = queue.Queue()
        self._warned_month = ""
        self._msg_target: str | None = None          # contacto cuando se dicta un mensaje de WhatsApp
        self._probe_ctx = ToolContext(settings, security, memory, lambda t, c: False, threading.Event())
        self._spoken: deque = deque(maxlen=8)       # lo último que dijo el asistente (filtro de eco por texto)
        self._cancel = threading.Event()
        self._pending = None                       # (Event, dict, critical)
        self._pin_pending, self._pin_tries = False, 0
        self._stt_q: queue.Queue = queue.Queue(maxsize=3)
        self._model_ready = False
        self._transcript.connect(self._on_transcript)
        self._refresh.connect(self.refresh_state)
        self._fail.connect(self.fail)
        self._idle.connect(self._on_idle_main)
        self._echo_done.connect(self._on_echo_done)
        self._say_sig.connect(lambda t: self.say_direct(t, log_it=False))
        self.diagnostic_ready.connect(self._on_diag_ready)
        self._rem_timer = QTimer(self, interval=20000, timeout=self._tick_reminders)

    # ------------------------------------------------------------------ ciclo de vida
    def start(self, greet: bool = True) -> None:
        threading.Thread(target=self._stt_loop, name="stt", daemon=True).start()
        threading.Thread(target=self._translate_worker, name="traduccion", daemon=True).start()
        threading.Thread(target=self._load_model, name="stt-load", daemon=True).start()
        connectors.sync(self.registry, self.settings)
        routines.seed_defaults(self.memory, self.settings)
        if W.IS_WIN:                                            # precarga la lista de apps instaladas (Tienda, juegos)
            threading.Thread(target=W.installed_apps, name="apps-warmup", daemon=True).start()
        self._rem_timer.start()
        self.wake_changed.emit(self.settings.wake_enabled)
        if self.settings.listen_on_start:
            self.mic_start()
        if greet and self.settings.greet_on_start:
            g = f"{greeting_word()}. {APP_NAME.capitalize()} está en línea. Estoy a su disposición, {self.settings.title}."
            if self.settings.provider == "anthropic" and not get_api_key("anthropic"):
                g += " Aún falta configurar su clave de Anthropic en Configuración."
            self.say_direct(g)
        self.refresh_state()

    def shutdown(self) -> None:
        self.stop_all()
        self.mic_stop()
        self.speaker.close()
        self._rem_timer.stop()

    def _load_model(self) -> None:
        try:
            self.transcriber.load()
            if self.settings.wake_prefilter and self.transcriber.size != "tiny":
                self._wake_tr = Transcriber("tiny", device=self.settings.stt_device)
                try:
                    self._wake_tr.load()
                except Exception:  # noqa: BLE001 - sin el modelo ligero se transcribe todo con el principal
                    log.warning("No se pudo cargar el modelo ligero de activación", exc_info=True)
                    self._wake_tr = None
            self._model_ready = True
            self.notice.emit("Modelo de voz listo")
        except Exception as e:
            log.exception("No se pudo cargar Whisper")
            self._fail.emit(f"No pude cargar el reconocimiento de voz: {e}")

    # ------------------------------------------------------------------ estado visual
    def _compute(self) -> tuple[str, str]:
        if time.time() < self._err_until:
            return "error", self._err_text
        if self.speaker.busy:
            return "speaking", ""
        if self.busy:
            return "processing", self._status
        if self.mic and self.mic.active:
            s = self.settings
            if self.dictating:
                return "listening", (f"Dictando mensaje para {self._msg_target} · «envía» o «cancela»"
                                     if self._msg_target else "Dictando · diga «fin del dictado»")
            if s.wake_enabled and time.time() > self._awake_until:
                return "listening", f"Esperando «{s.wake_word}»"
            return "listening", ""
        return "idle", ""

    def refresh_state(self) -> None:
        st, label = self._compute()
        self.state.emit(st, label)

    def fail(self, msg: str) -> None:
        self._err_text, self._err_until = msg, time.time() + 4
        if msg and time.time() - getattr(self, "_last_toast", 0) > 30:
            self._last_toast = time.time()
            self.toast.emit("JINSEN — aviso", msg)
        self.refresh_state()
        QTimer.singleShot(4100, self.refresh_state)

    # ------------------------------------------------------------------ micrófono
    def mic_start(self) -> None:
        if self.mic and self.mic.active:
            return
        from .voice.audio_in import Microphone
        s = self.settings
        self.mic = Microphone(s.mic_device, s.mic_sensitivity, self._on_utterance, self._on_mic_level,
                              lambda: self.speaker.busy, self.echo, s.barge_in, self.speaker.duck,
                              self._on_barge_in, self._fail.emit, on_chunk=self._on_chunk)
        self._tune_mic_for_dictation()
        try:
            self.mic.start()
        except Exception:
            log.exception("Micrófono")
            self.mic = None
            self._fail.emit("No pude abrir el micrófono. Revise su selección en Configuración.")
            self.mic_changed.emit(False)
            return
        self.mic_changed.emit(True)
        self.refresh_state()

    def mic_stop(self) -> None:
        if self.mic:
            self.mic.stop()
        self.mic = None
        self._awake_until = 0
        self.mic_changed.emit(False)
        self.refresh_state()

    def toggle_mic(self) -> None:
        self.mic_stop() if (self.mic and self.mic.active) else self.mic_start()

    def toggle_wake(self) -> None:
        self.settings.wake_enabled = not self.settings.wake_enabled
        self._awake_until = 0
        self.settings.save()
        self.wake_changed.emit(self.settings.wake_enabled)
        self.notice.emit(f"Activación por «{self.settings.wake_word}» " + ("encendida" if self.settings.wake_enabled
                                                                          else "apagada: escucho todo"))
        self.refresh_state()

    def _on_mic_level(self, v: float) -> None:
        if not self.speaker.busy:
            self.level.emit(v)

    def _on_barge_in(self) -> None:
        """El usuario habló por encima del asistente de forma sostenida: se calla y se le escucha."""
        self._interrupted_at = time.time()
        if self._pending is None and self.busy:        # no cancelar una pregunta de confirmación en curso
            self._cancel.set()
        self.speaker.stop()

    def _on_speaker_idle(self) -> None:
        self._last_spoke_end = time.time()
        self._idle.emit()

    def _deactivate(self) -> None:
        """«Desactivar Jinsen»: avisa y apaga el micrófono cuando termina de hablar (se reactiva con el botón o Ctrl+Alt+M)."""
        self.dictating = False
        self._msg_target = None
        self._dict_hwnd = 0
        self._tune_mic_for_dictation()
        self._deactivate_pending = True
        self.say_direct("Micrófono desactivado. Para reactivarme use el botón del micrófono, o Control Alt M.", log_it=False)
        QTimer.singleShot(7000, self._finish_deactivate)               # por si el audio no puede reproducirse

    def _finish_deactivate(self) -> None:
        if self._deactivate_pending:
            self._deactivate_pending = False
            self.mic_stop()

    def _on_idle_main(self) -> None:
        if self._deactivate_pending and not self.busy and not self.speaker.busy:
            self._finish_deactivate()
            return
        if not self.busy:
            if self._queued:                           # había una orden nueva esperando: la anterior ya se canceló
                q, self._queued = self._queued, None
                self._dispatch(q)
                return
            self._awake_until = max(self._awake_until, time.time() + AWAKE_SECONDS)
        self.refresh_state()

    # ------------------------------------------------------------------ voz -> texto
    def _on_utterance(self, audio) -> None:
        self._on_chunk(audio, 0)

    def _on_chunk(self, audio, flags: int) -> None:
        try:
            self._stt_q.put_nowait((audio, flags, self._now()))
        except queue.Full:
            pass

    def _tune_mic_for_dictation(self) -> None:
        """Dictando: fin de frase más corto (~0,35 s) y frases largas cortadas cada ~3,5 s => el texto aparece enseguida."""
        if self.mic:
            from .voice.audio_in import END_SILENCE
            self.mic.end_silence = 11 if self.dictating else END_SILENCE
            self.mic.chunk_frames = int(float(self.settings.dictation_chunk_s) / 0.03) if self.dictating else None

    def _stt_loop(self) -> None:
        while True:
            item = self._stt_q.get()
            audio, flags = item[0], item[1]
            t_utt = item[2] if len(item) > 2 else None
            if not self._model_ready:
                continue
            hint = f"{self.settings.wake_word.capitalize()}, abre Chrome."
            try:
                if self._wake_tr is not None and self.settings.wake_prefilter and self._need_wake() and not flags:
                    quick = self._wake_tr.transcribe(audio, hint)          # 1.ª etapa: modelo ligero (barato)
                    if not find_wake(quick, self.settings.wake_word)[0]:
                        self.stats["prefilter_skipped"] += 1               # nadie me llamó: no se gasta el modelo principal
                        if quick:
                            self.heard.emit(quick, f"ignorado: no dijo «{self.settings.wake_word}»")
                        continue
                    self.stats["prefilter_passed"] += 1
                text = self.transcriber.transcribe(audio, hint)             # 2.ª etapa: modelo principal (preciso)
            except Exception:
                log.exception("Transcripción")
                continue
            if text:
                self._last_stt_marks = (t_utt, self._now())
                self._transcript.emit(text, flags)

    # ---- latencia de extremo a extremo (fin de la frase -> primera palabra hablada)
    def _lat_begin(self) -> None:
        t_utt, t_stt = self._last_stt_marks
        now = self._now()
        self._lat = {"t_utt": t_utt or now, "t_stt": t_stt or now, "t_cmd": now}

    def _mark(self, key: str) -> None:
        if self._lat is not None and key not in self._lat:
            self._lat[key] = self._now()

    def _on_speaker_start(self) -> None:
        self._refresh.emit()
        l = self._lat
        if l is not None and "t_audio" not in l:
            l["t_audio"] = self._now()
            sent, job = l.get("t_sent", l["t_audio"]), l.get("t_job", l["t_cmd"])
            self._lat_hist.append({"stt_ms": (l["t_stt"] - l["t_utt"]) * 1000, "think_ms": max(0, sent - job) * 1000,
                                   "tts_ms": max(0, l["t_audio"] - sent) * 1000, "total_ms": (l["t_audio"] - l["t_utt"]) * 1000})
            self._lat = None

    def latency_summary(self) -> dict:
        h = list(self._lat_hist)
        if not h:
            return {}
        avg = lambda k: sum(x[k] for x in h) / len(h)
        return {"n": len(h), "stt_ms": avg("stt_ms"), "think_ms": avg("think_ms"), "tts_ms": avg("tts_ms"), "total_ms": avg("total_ms")}

    def remote_status(self) -> dict:
        return {"state": self.last_state, "mic": bool(self.mic and self.mic.active), "busy": self.busy,
                "user": self.last_user, "answer": self.last_answer[-400:]}

    def status_snapshot(self) -> dict:
        return status_mod.snapshot(self)

    def _heard(self, text: str, verdict: str) -> None:
        self.last_heard = (text, verdict)
        log.info("Escuché «%s» → %s", text, verdict)
        self.heard.emit(text, verdict)

    def _remember_spoken(self, text: str) -> None:
        self._spoken.append((time.time(), re.sub(r"\W+", " ", norm(text)).strip()))

    def _is_echo(self, text: str) -> bool:
        """True si lo "oído" es en realidad lo que el propio asistente acaba de decir (eco residual)."""
        now = time.time()
        if not (self.speaker.busy or now - self._last_spoke_end < 3.0):
            return False
        n = re.sub(r"\W+", " ", norm(text)).strip()
        if len(n) < 8:
            return False
        recent = [t for ts, t in self._spoken if now - ts < 60]
        joined = " ".join(recent[-3:])
        return any(n in t or SequenceMatcher(None, n, t).ratio() > 0.75 for t in recent + [joined])

    def _need_wake(self) -> bool:
        """¿Hace falta la palabra de activación ahora? (si no, todo lo que se oiga es para JINSEN)."""
        return bool(self.settings.wake_enabled and time.time() > self._awake_until and not self.dictating
                    and self._pending is None and not self.busy)

    def _on_transcript(self, text: str, flags: int = 0) -> None:
        text = text.strip()
        if not text:
            return
        if self._is_echo(text):
            log.info("Descartado por eco: %s", text)
            self._heard(text, "descartado: era mi propia voz")
            return
        if self._pending is not None:
            self._heard(text, "respuesta")
            self._answer_by_voice(text)
            return
        n_full = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", norm(text))).strip()
        if is_deactivate(n_full, self.settings.wake_word):
            named = norm(self.settings.wake_word) in n_full.split()
            gated = self.settings.wake_enabled and time.time() > self._awake_until and not named
            if not gated and not (self.dictating and not named):      # dictando solo vale si nombra a Jinsen
                self._heard(text, "orden")
                self._deactivate()
                return
        if self.dictating:
            self._heard(text, "dictado")
            self._dictate(text, flags)
            return
        found, cmd = find_wake(text, self.settings.wake_word)
        body = cmd if found else text
        n = norm(re.sub(r"[^\w\s]", " ", body)).strip()
        now = time.time()
        if self.settings.wake_enabled and now > self._awake_until and not found:
            self._heard(text, f"ignorado: no dijo «{self.settings.wake_word}»")
            return                                          # nadie me llamó: se ignora
        if self.busy and not found and len(n.split()) < 3 and n not in STOP_WORDS | WAIT_WORDS:
            self._heard(text, "ignorado: comentario suelto mientras trabajo")
            return                                          # comentario suelto: no cancela la tarea en curso
        self._heard(text, "orden")
        self._lat_begin()
        self._awake_until = now + AWAKE_SECONDS
        if found and not body:                              # solo «Jinsen»: detiene lo que haga y escucha
            if self.busy or self.speaker.busy:
                self.stop_all()
            self.say_direct("Aquí estoy. ¿En qué puedo ayudarle?")
            return
        if n in STOP_WORDS:
            self.stop_all()
            return
        if n in WAIT_WORDS:                                 # «Jinsen, espera»: se calla y queda atento
            self.stop_all()
            self.say_direct("Entendido.", log_it=False)
            return
        self._submit(body)

    def _submit(self, text: str) -> None:
        """Una orden nueva cancela la anterior si aún está en curso."""
        text = text.strip()
        if not text:
            return
        if self.busy:
            self._queued = text
            self.user_said.emit(text)
            self._cancel.set()
            self.speaker.stop()
            return
        self._dispatch(text)

    # ------------------------------------------------------------------ comandos
    def submit_text(self, text: str) -> None:
        if self._pending is not None:
            self._answer_by_voice(text)
        else:
            self._submit(text)

    def _dispatch(self, text: str) -> None:
        if not text:
            return
        if self.busy:                                       # carrera improbable: se encola
            self._queued = text
            return
        self.user_said.emit(text)
        n = norm(re.sub(r"[^\w\s]", " ", text)).strip()
        if n in STOP_WORDS:
            self.stop_all()
            return
        if re.fullmatch(r"(hola|buen(os|as) (dias|tardes|noches))( jinsen)?", n):
            self.memory.add_message("user", text)
            self.say_direct(f"{greeting_word()}. Me encuentro operativo. ¿En qué puedo ayudarle hoy?", log_it=True)
            return
        m = re.search(r"modo (investigador|conversacion|control|computador|automatico)", n)
        if m:
            self.settings.mode = MODES[m.group(1)]
            self.settings.save()
            self.settings_applied.emit()
            self.say_direct(f"Modo {MODE_NAMES[self.settings.mode]} activado.")
            return
        if is_deactivate(n, self.settings.wake_word) or re.search(r"(desactiva|apaga|deja de usar) (el )?microfono", n):
            self._deactivate()
            return
        wake = self.settings.wake_word
        rt = routines.match_routine(text, self.memory.list_routines(), wake)
        if rt:                                              # «comencemos» -> rutina (sin IA, sin costo)
            self.memory.add_message("user", text)
            self._run_routine(rt)
            return
        it = intents.match(text, self._probe_ctx, wake)
        if it:                                              # órdenes frecuentes: respuesta inmediata
            self._run_intent(it, text)
            return
        note = INTERRUPT_NOTE if time.time() - self._interrupted_at < 30 else ""
        self._interrupted_at = 0.0
        self._start_agent(text, note)

    def say_direct(self, text: str, log_it: bool = True) -> None:
        self.assistant_said.emit(text)
        if log_it:
            self.memory.add_message("assistant", text)
        self._remember_spoken(text)
        self.speaker.say(text)
        self.refresh_state()

    def _start_agent(self, text: str, note: str = "") -> None:
        state = {"spoken": False}

        def on_sentence(s: str, cancel) -> None:
            state["spoken"] = True
            self._speak(s, cancel)

        def run(ctx, cancel):
            timer = None
            if self.settings.filler:                            # «Un momento.» si la IA tarda en empezar a responder
                def filler():
                    if self.busy and not state["spoken"] and not cancel.is_set() and self._pending is None:
                        state["spoken"] = True
                        f = random.choice([x for x in FILLERS if x != self._last_filler])
                        self._last_filler = f
                        self._speak(f, cancel)
                timer = threading.Timer(1.3, filler)
                timer.daemon = True
                timer.start()
            try:
                return self.agent.run(text, ctx, on_text=self.assistant_said.emit, on_sentence=lambda s: on_sentence(s, cancel),
                                      on_status=self._set_status, note=note)
            finally:
                if timer:
                    timer.cancel()
                self._usage_notice()
        self._start_job(run)

    def _usage_notice(self) -> None:
        try:
            s = usage_mod.summary(self.memory, self.settings)
        except Exception:  # noqa: BLE001
            return
        self.usage_changed.emit()
        key = datetime.now().strftime("%Y-%m")
        if s["limit"] > 0 and s["pct"] >= 80 and self._warned_month != key:
            self._warned_month = key
            self.notice.emit(f"Gasto del mes: {s['pct']:.0f} % de su límite")

    def _start_job(self, fn) -> None:
        """Ejecuta fn(ctx, cancel) en un hilo con estado «ocupado», cancelación y manejo de errores."""
        self._cancel = threading.Event()
        cancel = self._cancel
        self._mark("t_job")
        self.busy = True
        self._status = ""
        self.busy_changed.emit(True)
        self.assistant_said.emit("")
        self.refresh_state()

        def say(sentence: str) -> None:
            if not cancel.is_set():
                self.assistant_said.emit(sentence)
                self._speak(sentence, cancel)

        ctx = ToolContext(self.settings, self.security, self.memory,
                          confirm=lambda t, c: self._confirm(t, c, cancel), cancel=cancel,
                          notify=self._set_status, say=say, vision=lambda img, q: self.agent.vision(img, q),
                          toast=lambda t: self.toast.emit("JINSEN", t))
        threading.Thread(target=self._job_thread, args=(fn, ctx, cancel), name="job", daemon=True).start()

    def _set_status(self, s: str) -> None:
        self._status = s
        self._refresh.emit()

    def _job_thread(self, fn, ctx, cancel) -> None:
        try:
            fn(ctx, cancel)
        except Cancelled:
            pass
        except AIError as e:
            self.assistant_said.emit(str(e))
            self._fail.emit("Error de IA")
            self.speaker.say(str(e))
        except Exception:
            log.exception("Fallo de la tarea")
            msg = "Ha ocurrido un error inesperado. Puede revisar el archivo de registro."
            self.assistant_said.emit(msg)
            self._fail.emit("Error")
            self.speaker.say(msg)
        finally:
            self.busy = False
            self._status = ""
            self.busy_changed.emit(False)
            self._idle.emit()

    # ------------------------------------------------------------------ intenciones, rutinas, dictado
    def _run_intent(self, it, text: str) -> None:
        if it.special:
            self.memory.add_message("user", text)
            self._special(it.special, it.args)
            return

        def job(ctx, cancel):
            self.memory.add_message("user", text)
            spoken: list[str] = []

            def say(s: str) -> None:
                spoken.append(s)
                self.assistant_said.emit(" ".join(spoken))
                self._speak(s, cancel)

            if it.ack:
                say(it.ack)
            if it.tool:
                out, err = self.registry.execute(it.tool, it.args, ctx)
                if err:
                    say(out[:220])
                elif it.result:
                    say(it.result(out))
            self.memory.add_message("assistant", " ".join(spoken))

        self._start_job(job)

    def _run_routine(self, rt: dict) -> None:
        def job(ctx, cancel):
            self.memory.mark_routine_run(rt["name"], datetime.now().strftime("%Y-%m-%d"))
            try:
                errors = routines.run_routine(rt, self.registry, ctx)
            except ValueError as e:
                ctx.say(f"La rutina «{rt['name']}» tiene un error: {e}")
                return
            if errors and not cancel.is_set():
                ctx.say(f"Terminé la rutina {rt['name']}, pero hubo un problema: {errors[0]}")

        self._start_job(job)

    def run_routine_by_name(self, name: str) -> None:
        for r in self.memory.list_routines():
            if r["name"].lower() == name.lower() and not self.busy:
                self.user_said.emit(f"Rutina: {r['name']}")
                self._run_routine(r)

    def _read_aloud(self, text: str, cancel) -> None:
        from .ai.agent import SentenceStreamer
        text = text.strip()[:2500]
        self.assistant_said.emit(text if len(text) < 300 else text[:300] + "…")
        st = SentenceStreamer(lambda s: self._speak(s, cancel), min_len=60)
        st.add(text)
        st.flush()

    def _text_job(self, kind: str) -> None:
        """Leer, corregir, formalizar, resumir o traducir lo seleccionado (o el portapapeles)."""
        def job(ctx, cancel):
            try:
                if kind == "read_clipboard":
                    text = W.get_clipboard()
                else:
                    if W.foreground_is_self():
                        ctx.say("Seleccione el texto en otro programa y repita la orden.")
                        return
                    text = W.copy_selection()
            except OSError as e:
                ctx.say(str(e))
                return
            text = (text or "").strip()
            if not text:
                ctx.say("El portapapeles está vacío." if kind == "read_clipboard" else "No encontré texto seleccionado.")
                return
            if kind in ("read_selection", "read_clipboard"):
                self._read_aloud(text, cancel)
                return
            if kind == "summarize_sel":
                self._read_aloud(self.agent.complete(textops.STYLES["resumir"], text[:12000]), cancel)
                return
            hwnd0 = W.foreground_hwnd()
            prompt = textops.STYLES[kind.split(":", 1)[1]] if kind.startswith("polish:") else textops.translate_prompt(kind.split(":", 1)[1])
            out = self.agent.complete(prompt, text[:12000], max_tokens=2048)
            if cancel.is_set():
                return
            old = W.get_clipboard()
            W.set_clipboard(out)
            if W.foreground_hwnd() != hwnd0:                    # cambió de ventana mientras la IA trabajaba
                ctx.say("Cambió de ventana; dejé el resultado en el portapapeles.")
                return
            time.sleep(0.05)
            W.press("ctrl", "v")
            time.sleep(0.4)
            W.set_clipboard(old)
            ctx.say("Listo. Puede deshacerlo con Control Z.")

        self._start_job(job)

    def _special(self, kind: str, args: dict | None = None) -> None:
        if kind.startswith("answer_len:"):
            st = kind.split(":", 1)[1]
            self.settings.answer_style = st
            self.settings.save()
            self.say_direct({"muy_breve": "De acuerdo, respuestas muy breves.", "breve": "Entendido, respuestas breves.",
                             "normal": "Entendido, respuestas normales.", "detallado": "De acuerdo, daré más detalle."}[st], log_it=False)
            return
        if kind in ("read_selection", "read_clipboard", "summarize_sel") or kind.startswith(("polish:", "translate_sel:")):
            self._text_job(kind)
            return
        if kind == "briefing":
            self._start_agent(BRIEFING_PROMPT)
            return
        if kind == "dictate":
            self._start_dictation()
            return
        if kind.startswith("dictate_tr:"):
            self._start_dictation()
            self._translate_to = kind.split(":", 1)[1]
            return
        if kind == "update_check":
            self.check_updates(announce=True)
            return
        if kind == "update_install":
            self.install_update()
            return
        if kind in ("calibrate", "calibrate_full"):
            self.calibrate(full=kind == "calibrate_full")
            return
        if kind == "diagnostic":
            self.run_diagnostic(announce=True)
            return
        if kind == "spend":
            self.say_direct(usage_mod.spoken(self.memory, self.settings), log_it=False)
            return
        if kind == "dictate_app":
            self._start_app_dictation((args or {}).get("app", ""))
            return
        if kind == "dictate_message":
            self._start_message_dictation((args or {}).get("to") or None)
            return
        if kind.startswith(("color:", "style:")) or kind in ("next_color", "next_style"):
            self._set_look(kind)
            return
        rate = 0 if kind == "speed_normal" else max(-30, min(45, self.settings.voice_rate + (12 if kind == "speed_up" else -12)))
        self.settings.voice_rate = rate
        self.settings.save()
        self.say_direct({"speed_up": "De acuerdo, hablaré más rápido.", "speed_down": "De acuerdo, hablaré más despacio.",
                         "speed_normal": "Velocidad normal restablecida."}[kind], log_it=False)

    def _set_look(self, kind: str) -> None:
        from .ui.core_render import COLOR_NAMES, STYLE_NAMES
        s = self.settings
        if kind.startswith("color:") or kind == "next_color":
            keys = list(COLOR_NAMES)
            s.accent = kind.split(":", 1)[1] if ":" in kind else keys[(keys.index(s.accent) + 1) % len(keys)]
            msg = f"Color {intents.COLOR_LABEL.get(s.accent, s.accent)}."
        else:
            keys = list(STYLE_NAMES)
            s.core_style = kind.split(":", 1)[1] if ":" in kind else keys[(keys.index(s.core_style) + 1) % len(keys)]
            msg = f"Animación {intents.STYLE_LABEL.get(s.core_style, s.core_style)}."
        s.save()
        self.settings_applied.emit()
        self.say_direct(msg, log_it=False)

    def _start_dictation(self) -> None:
        if not (self.mic and self.mic.active):
            self.mic_start()
        self.dictating = True
        self._dict_paused = False
        self._msg_target = None
        self._dict_hwnd = 0
        self._tune_mic_for_dictation()
        self.say_direct("Dictado activado. Diga «fin del dictado» para terminar.", log_it=False)

    def _warn(self, msg: str) -> None:
        """Avisa en pantalla y, como mucho cada 15 s, también por voz (para que un fallo nunca sea silencioso)."""
        self.notice.emit(msg)
        if time.time() - self._last_warn > 15:
            self._last_warn = time.time()
            self.say_direct(msg, log_it=False)

    def _dict_guard_ok(self) -> bool:
        """¿Sigue siendo seguro escribir? (no es JINSEN, es la ventana fijada y, si se dicta un mensaje, es WhatsApp)."""
        if W.foreground_is_self():
            return False
        if self._dict_hwnd:
            from .tools.system_tools import title_matches
            if W.foreground_hwnd() != self._dict_hwnd and not title_matches(W.foreground_title(), self._dict_hints):
                return False
        if self._msg_target and "whatsapp" not in norm(W.foreground_title()):
            return False
        return True

    def _translate_worker(self) -> None:
        """Traduce y escribe los trozos en orden (un solo hilo, para no desordenar el texto)."""
        while True:
            txt = self._tr_q.get()
            lang = self._translate_to
            try:
                out = self.agent.complete(textops.translate_prompt(lang), txt.strip(), 600) if lang else txt
            except Exception:  # noqa: BLE001 - sin IA: se escribe el original
                log.exception("Traducción en vivo")
                self.notice.emit("No pude traducir; escribí el texto original")
                out = txt
            try:
                if self.dictating and self._dict_guard_ok():
                    W.type_text(out.strip() + " ")
                    self.user_said.emit(out.strip())
            except Exception:  # noqa: BLE001
                log.exception("Escritura traducida")

    def _end_dictation(self, msg: str) -> None:
        self._dict_paused = False
        self._translate_to = ""
        self.dictating = False
        self._msg_target = None
        self._dict_hwnd = 0
        self._tune_mic_for_dictation()
        self.say_direct(msg, log_it=False)

    def _start_app_dictation(self, app: str) -> None:
        """«Dicta en el Bloc de notas»: abre/enfoca la aplicación y escribe SOLO en ella mientras dure el dictado."""
        def job(ctx, cancel):
            from .security import SecurityError
            from .tools.base import ToolError
            from .tools.system_tools import ensure_app_window
            try:
                hwnd, title = ensure_app_window(ctx, app)
            except (ToolError, SecurityError) as e:
                ctx.say(str(e))
                return
            from .tools.system_tools import resolve_app, window_hints
            self._dict_hwnd = hwnd
            self._dict_hints = window_hints(resolve_app(ctx, app)[0], app)
            self.dictating = True
            self._msg_target = None
            self._tune_mic_for_dictation()
            log.info("Dictado fijado a la ventana %s «%s»", hwnd, title)
            ctx.say(f"Dictando en {app}. Hable; diga «fin del dictado» para terminar.")

        self._start_job(job)

    def _start_message_dictation(self, to: str | None) -> None:
        """«Dicta un mensaje para mamá»: abre su chat de WhatsApp y entra en dictado hasta «envía» o «cancela»."""
        def job(ctx, cancel):
            from .security import SecurityError
            from .tools import message_tools as MT
            from .tools.base import ToolError
            name = "WhatsApp"
            try:
                if to:
                    name, phone, _ = MT._target(ctx, {"to": to})
                    if not phone:
                        raise ToolError(f"{name} no tiene número de teléfono guardado.")
                    try:
                        W.open_path(f"whatsapp://send?phone={phone}")
                    except OSError:
                        import webbrowser
                        webbrowser.open(f"https://wa.me/{phone}")
                else:
                    wins = [h for h, t in W.list_windows() if "whatsapp" in norm(t)]
                    if not wins:
                        raise ToolError("No veo WhatsApp abierto. Diga «dicta un mensaje para» y el nombre del contacto.")
                    W.window_cmd(wins[0], "focus")
                if not MT._wait_for("whatsapp", 7):
                    raise ToolError("No pude poner WhatsApp en primer plano. Ábralo y vuelva a intentarlo.")
            except (ToolError, SecurityError) as e:
                ctx.say(str(e))
                return
            time.sleep(0.8)
            self._msg_target = name
            self.dictating = True
            ctx.say(f"Dictando mensaje para {name}. Hable, y diga «envía» para mandarlo o «cancela» para descartarlo.")

        self._start_job(job)

    def _dictate(self, text: str, flags: int = 0) -> None:
        found, cmd = find_wake(text, self.settings.wake_word)
        body = (cmd if found else text).strip()
        if not body:
            return
        target = self._msg_target
        try:
            punct = self.settings.dictation_commands if self.settings.dictation_punct else None
            for act in dictation.parse(body, punct):
                kind = act[0]
                if kind == "translate":
                    self._translate_to = act[1]
                    self.say_direct(f"Traduciré lo que dicte al {textops.LANGS.get(act[1], act[1])}." if act[1] else "Traducción desactivada.",
                                    log_it=False)
                    continue
                if kind == "pause":
                    self._dict_paused = True
                    self.say_direct("Dictado en pausa. Diga «reanuda el dictado» para seguir.", log_it=False)
                    continue
                if kind == "resume":
                    self._dict_paused = False
                    self.say_direct("Continúo con el dictado.", log_it=False)
                    continue
                if self._dict_paused and kind not in ("end", "cancel"):
                    log.info("Dictado en pausa: se ignora «%s»", body[:40])        # conversación con otras personas: no se escribe
                    continue
                if kind == "end":
                    self._end_dictation("Mensaje descartado." if target else "Dictado finalizado.")
                    return
                if kind == "cancel":
                    if target and "whatsapp" in norm(W.foreground_title()):
                        W.press("ctrl", "a")
                        W.press("backspace")                 # borra el borrador
                    self._end_dictation("Mensaje descartado." if target else "Dictado cancelado.")
                    return
                if W.foreground_is_self():
                    self._warn("Haga clic en el programa donde quiero escribir.")
                    return
                if self._dict_hwnd:
                    from .tools.system_tools import title_matches
                    fg = W.foreground_title()
                    if W.foreground_hwnd() != self._dict_hwnd and not title_matches(fg, self._dict_hints):
                        log.info("Dictado en pausa: la ventana activa es «%s»", fg)
                        self._warn("No veo la aplicación donde dicto. Haga clic en ella para continuar.")
                        return
                in_wa = "whatsapp" in norm(W.foreground_title())
                if target and not in_wa:
                    self._warn("No veo WhatsApp al frente. Haga clic en él para continuar.")
                    return
                if kind == "type":
                    txt = act[1]
                    if flags & 1 and txt[:1].isupper() and not txt[1:2].isupper():
                        txt = txt[0].lower() + txt[1:]                 # sigue una frase cortada: sin mayúscula inicial
                    if flags & 2:
                        txt = txt.rstrip().rstrip(".,;:!?…") + " "      # se cortó a mitad de frase: sin punto final
                    if self._translate_to:
                        self._tr_q.put(txt)                       # se traduce en segundo plano y se escribe en orden
                        continue
                    W.type_text(txt)
                    log.info("Dictado: escribí %d caracteres en «%s»", len(txt), W.foreground_title())
                    self.user_said.emit(txt.strip())
                elif kind == "newline":
                    W.press("shift", "enter") if in_wa else W.press("enter")     # en WhatsApp Enter envía
                elif kind == "send":
                    W.press("enter")
                    if target:
                        self._end_dictation(f"Mensaje enviado a {target}.")
                        return
                elif kind == "clear":
                    W.press("ctrl", "a")
                    W.press("backspace")
                elif kind == "hotkey":
                    W.press(*act[1])
        except Exception:  # noqa: BLE001
            log.exception("Dictado")
            self._fail.emit("No pude escribir en esa ventana")

    def _speak(self, sentence: str, cancel: threading.Event) -> None:
        self._mark("t_sent")
        if not cancel.is_set():
            self._remember_spoken(sentence)
            self.speaker.say(sentence)

    # ------------------------------------------------------------------ confirmaciones
    def _confirm(self, text: str, critical: bool, cancel: threading.Event) -> bool:
        if cancel.is_set():
            return False
        ev, box = threading.Event(), {"v": False}
        self._pending = (ev, box, critical)
        need_pin = bool(critical and self.settings.pin_enabled)
        self._pin_pending, self._pin_tries = need_pin, 0
        voice = bool(self.settings.voice_confirm and self.mic and self.mic.active) and not need_pin
        if need_pin:
            self.pin_needed.emit()
        self.confirm_asked.emit(text, critical, voice)
        q = text + (" Escriba su PIN en la ventana para continuar." if need_pin
                    else " Diga «confirmo» para continuar." if critical and voice else "")
        self._remember_spoken(q)
        self.speaker.say(q)
        ok = ev.wait(60) and box["v"] and not cancel.is_set()
        self._pending = None
        self.confirm_closed.emit()
        return ok

    def submit_pin(self, pin: str) -> None:
        """PIN escrito en la ventana. Tres errores cancelan la acción."""
        if not (self._pending and self._pin_pending):
            return
        s = self.settings
        if security.verify_pin(pin, s.pin_salt, s.pin_hash):
            self._pin_pending = False
            self.resolve_confirm(True)
            return
        self._pin_tries += 1
        left = 3 - self._pin_tries
        self.memory.log_action("pin", {}, "incorrecto", f"intento {self._pin_tries}")
        self.pin_wrong.emit(max(0, left))
        self.notice.emit("PIN incorrecto" if left > 0 else "Demasiados intentos: acción cancelada")
        if left <= 0:
            self._pin_pending = False
            self.resolve_confirm(False)

    def set_pin(self, pin: str) -> bool:
        if not security.valid_pin_format(pin):
            return False
        self.settings.pin_salt, self.settings.pin_hash = security.hash_pin(pin)
        self.settings.pin_enabled = True
        self.settings.save()
        return True

    def clear_pin(self, current: str) -> bool:
        s = self.settings
        if s.pin_enabled and not security.verify_pin(current, s.pin_salt, s.pin_hash):
            return False
        s.pin_enabled, s.pin_salt, s.pin_hash = False, "", ""
        s.save()
        return True

    def resolve_confirm(self, ok: bool) -> None:
        if ok and self._pin_pending:                    # con PIN activo, «sí» desde un botón no basta
            return
        if self._pending:
            ev, box, _ = self._pending
            box["v"] = ok
            ev.set()

    def _answer_by_voice(self, text: str) -> None:
        if not self._pending:
            return
        if self._pin_pending:                           # el PIN jamás se dice en voz alta
            self._warn("Esta acción requiere su PIN: escríbalo en la ventana.")
            return
        ev, box, critical = self._pending
        n = norm(re.sub(r"[^\w\s]", " ", find_wake(text, self.settings.wake_word)[1])).strip()
        if n in NO_WORDS or n.startswith("no "):
            self.resolve_confirm(False)
        elif "confirmo" in n or (not critical and (n in YES_WORDS or n.startswith("si "))):
            self.resolve_confirm(True)
        elif critical and (n in YES_WORDS or n.startswith("si")):
            self.speaker.say("Es una acción delicada. Diga «confirmo» para continuar o «cancela».")

    # ------------------------------------------------------------------ emergencia
    def stop_all(self) -> None:
        """Botón de emergencia: detiene voz, IA, herramientas en curso y confirmaciones."""
        self._cancel.set()
        self.dictating = False
        self._dict_paused = False
        self._translate_to = ""
        self._msg_target = None
        self._dict_hwnd = 0
        self._tune_mic_for_dictation()
        self.speaker.stop()
        self.resolve_confirm(False)
        abort_pending_power()
        self.notice.emit("Operaciones detenidas")
        self.refresh_state()

    # ------------------------------------------------------------------ recordatorios
    def _proc_names(self, param: str) -> list[str]:
        try:
            from .tools.system_tools import resolve_app
            spec = resolve_app(self._probe_ctx, param)[0]
            return [p.lower().removesuffix(".exe") for p in (spec.procs if spec else [])]
        except Exception:  # noqa: BLE001
            return []

    def _tick_events(self) -> bool:
        """Dispara las rutinas con evento (abrir/cerrar app, cargador, Internet, inicio). True si lanzó una."""
        rts = [r for r in self.memory.list_routines() if r.get("event")]
        if not rts:
            self._monitor = None
            return False
        if self._monitor is None:
            self._monitor = routines.EventMonitor(routines.RoutineEnv(self.settings),
                                                  any(r["event"].startswith("internet") for r in rts))
        fired = self._monitor.poll()
        if self._startup_pending:
            self._startup_pending = False
            fired.append("startup")
        for r in rts:
            if routines.event_matches(r["event"], fired, self._proc_names) and time.time() - self._event_last.get(r["name"], 0) > 60:
                self._event_last[r["name"]] = time.time()
                self.notice.emit(f"Evento «{r['event']}»: ejecutando «{r['name']}»")
                self._run_routine(r)
                return True
        return False

    def _tick_reminders(self) -> None:
        if self.busy or self.speaker.busy or self._pending or self.dictating:
            return
        now = datetime.now()
        bt = (self.settings.briefing_time or "").strip()
        if re.fullmatch(r"\d{1,2}:\d{2}", bt) and (now.hour, now.minute) == tuple(map(int, bt.split(":"))) \
                and self.settings.briefing_last != now.strftime("%Y-%m-%d"):
            self.settings.briefing_last = now.strftime("%Y-%m-%d")             # resumen del día programado
            self.settings.save()
            self._start_agent(BRIEFING_PROMPT)
            return
        if self.settings.update_url and self.settings.update_last != now.strftime("%Y-%m-%d") and now.hour >= 9:
            self.settings.update_last = now.strftime("%Y-%m-%d")               # una consulta diaria
            self.check_updates()
        if self._tick_events():                                                # rutinas por evento
            return
        for r in routines.due_routines(self.memory.list_routines(), now):      # rutinas programadas por hora
            self.notice.emit(f"Ejecutando la rutina «{r['name']}»")
            self._run_routine(r)
            return
        for r in self.memory.due_reminders():
            self.memory.finish_reminder(r["id"])
            self.reminder.emit(r["text"])
            self.say_direct(f"Recordatorio, {self.settings.title}: {r['text']}.")

    # ------------------------------------------------------------------ ajustes
    def apply_settings(self) -> None:
        s = self.settings
        set_autostart(s.start_with_windows)
        if s.stt_model != self.transcriber.size or s.stt_device != self.transcriber.device:
            self._model_ready = False
            self.transcriber = Transcriber(s.stt_model, on_status=lambda t: self.notice.emit(t) if t else None, device=s.stt_device)
            threading.Thread(target=self._load_model, daemon=True).start()
        self.agent.reload_provider()
        connectors.sync(self.registry, s)
        self.echo = EchoProcessor(s.echo_cancel, s.noise_suppression, s.aec_delay_ms)
        self.speaker.echo = self.echo
        self.speaker.reset_stream()                              # toma la salida de audio elegida
        if self.mic and self.mic.active:
            self.mic_stop()
            self.mic_start()
        self.wake_changed.emit(s.wake_enabled)
        self.settings_applied.emit()
        self.refresh_state()

    def test_voice(self) -> None:
        self.speaker.say(f"Buenos días. Me encuentro operativo, {self.settings.title}.")

    def diagnostic_state(self) -> dict:
        s = self.settings
        return {"micrófono activo": bool(self.mic and self.mic.active),
                "cancelación de eco": "activa" if self.echo.available else f"no disponible ({self.echo.error or 'sin detalle'})",
                "modelo de voz": f"{self.transcriber.size} en {self.transcriber.device_used or '?'} "
                                 f"({'cargado' if self._model_ready else 'NO cargado'})",
                "activación en dos etapas": f"{'activa' if self._wake_tr else 'inactiva'} (omitidas: "
                                            f"{self.stats['prefilter_skipped']}, pasadas: {self.stats['prefilter_passed']})",
                "modelo de IA usado en la última orden": self.agent.last_model or "(ninguna aún)",
                "latencia": ("{total_ms:.0f} ms hasta la 1.ª palabra (oír {stt_ms:.0f}, pensar {think_ms:.0f}, voz {tts_ms:.0f}; {n} órdenes)"
                             .format(**self.latency_summary()) if self.latency_summary() else "sin datos"),
                "ocupado": self.busy, "dictando": self.dictating, "motor de voz": s.voice_engine}

    def run_diagnostic(self, announce: bool = False) -> None:
        """Genera el informe en segundo plano; al terminar emite diagnostic_ready(ruta)."""
        self._diag_announce = announce

        def work():
            from . import diagnostics
            try:
                path = diagnostics.save_report(diagnostics.build_report(self.settings, self.memory, self.diagnostic_state()))
            except Exception as e:  # noqa: BLE001
                log.exception("Informe de diagnóstico")
                self.diagnostic_ready.emit(f"ERROR: {e}")
                return
            self.diagnostic_ready.emit(str(path))
            try:
                diagnostics.reveal(path)
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=work, name="diagnostico", daemon=True).start()

    def _on_diag_ready(self, path: str) -> None:
        if path.startswith("ERROR"):
            self.notice.emit("No pude generar el informe")
            if self._diag_announce:
                self.say_direct("No pude generar el informe de diagnóstico.", log_it=False)
        else:
            self.notice.emit("Informe de diagnóstico guardado")
            if self._diag_announce:
                self.say_direct("Informe de diagnóstico guardado en la carpeta Documentos, JINSEN.", log_it=False)

    def check_updates(self, announce: bool = False) -> None:
        """Consulta el manifiesto en segundo plano. Si hay versión nueva emite update_available."""
        url = (self.settings.update_url or "").strip()

        def work():
            from . import __version__
            if not url:
                if announce:
                    self._say_later("No hay una dirección de actualizaciones configurada.")
                return
            try:
                m = updater.check(url, __version__)
            except updater.UpdateError as e:
                log.warning("Actualizaciones: %s", e)
                if announce:
                    self._say_later(str(e))
                return
            self.settings.update_last = datetime.now().strftime("%Y-%m-%d")
            self.settings.save()
            if m:
                self._update_manifest = m
                self.update_available.emit(m["version"], m.get("notes", ""))
                if announce:
                    self._say_later(f"Hay una versión nueva: la {m['version']}. Diga «instala la actualización» para instalarla.")
            elif announce:
                self._say_later("JINSEN está al día.")

        threading.Thread(target=work, name="actualizaciones", daemon=True).start()

    def _say_later(self, text: str) -> None:
        self._say_sig.emit(text)

    def install_update(self) -> None:
        """Descarga, verifica el hash y ejecuta el instalador (con confirmación). JINSEN se cierra para actualizarse."""
        def job(ctx, cancel):
            m = self._update_manifest
            if not m:
                ctx.say("No hay ninguna actualización pendiente. Diga «busca actualizaciones».")
                return
            if not ctx.confirm(f"¿Descargo e instalo la versión {m['version']}? JINSEN se cerrará y volverá a abrirse.", False):
                ctx.say("Entendido, no instalo nada.")
                return
            ctx.say("Descargando la actualización.")
            try:
                path = updater.download(m)
            except updater.UpdateError as e:
                ctx.say(str(e))
                return
            if not getattr(sys, "frozen", False):
                ctx.say(f"Descargada y verificada en {path}. En modo desarrollo no la ejecuto.")
                return
            updater.launch_installer(path)
            self.quit_requested.emit()

        self._start_job(job)

    def spotify_connect(self) -> None:
        """Abre el navegador para autorizar Spotify (PKCE) y espera el resultado en segundo plano."""
        def work():
            from .spotify import Spotify, SpotifyError
            try:
                Spotify(self.settings).connect()
                msg = "✔ Spotify conectado."
            except SpotifyError as e:
                msg = f"✖ {e}"
            except Exception as e:  # noqa: BLE001
                log.exception("Spotify")
                msg = f"✖ Error: {e}"
            self.spotify_done.emit(msg)
            self.notice.emit(msg)

        threading.Thread(target=work, name="spotify-auth", daemon=True).start()

    def calibrate(self, full: bool = False) -> None:
        """Mide el ruido ambiente ~4 s y ajusta la sensibilidad; con full=True también mide el eco de los parlantes."""
        def job(ctx, cancel):
            from .voice.audio_in import suggest_sensitivity
            if not (self.mic and self.mic.active):
                ctx.say("Active primero el micrófono.")
                return
            ctx.say("Calibrando. Guarde silencio unos segundos.")
            time.sleep(1.5)
            while self.speaker.busy and not cancel.is_set():
                time.sleep(0.1)
            time.sleep(3.5)
            floor = self.mic.floor if self.mic else 200.0
            sens = suggest_sensitivity(floor)
            self.settings.mic_sensitivity = sens
            self.settings.save()
            if self.mic:
                self.mic.factor = 3.5 - 0.22 * sens
            ctx.say(f"Listo: ruido ambiente {'bajo' if floor < 200 else 'moderado' if floor < 700 else 'alto'}; "
                    f"sensibilidad ajustada a {sens} de 10.")
            if full:
                self._echo_speak = True
                self.test_echo()

        self._start_job(job)

    def test_echo(self) -> None:
        """Prueba de eco (≈9 s). Pausa el micrófono mientras dura y publica el resultado en echo_report."""
        was_on = bool(self.mic and self.mic.active)
        if was_on:
            self.mic_stop()
        self.speaker.stop()

        def work():
            from .voice.echo_test import run_echo_test
            try:
                text, barge, rep = run_echo_test(self.settings, self.settings.mic_device,
                                                 lambda m: self.notice.emit(m))
            except Exception as e:  # noqa: BLE001
                log.exception("Prueba de eco")
                text, barge = f"✖ La prueba falló: {e}", False
            self._echo_done.emit(text, barge)
            if was_on:
                self._echo_done.emit("__restore_mic__", False)

        threading.Thread(target=work, name="echo-test", daemon=True).start()

    def _on_echo_done(self, text: str, barge: bool) -> None:
        if text == "__restore_mic__":
            self.mic_start()
            return
        self.settings.save()
        self.echo_report.emit(text, barge)
        if self._echo_speak:
            self._echo_speak = False
            self.say_direct(text.split("\n")[-1].lstrip("✔✖≈ ").strip() or "Prueba de eco terminada.", log_it=False)

    def test_connection(self) -> str:
        """Se ejecuta en un hilo auxiliar. Devuelve un mensaje para el usuario."""
        try:
            p = make_provider(self.settings)
            p.ping()
            return "✔ Conexión correcta."
        except AIError as e:
            return f"✖ {e}"
        except Exception as e:  # noqa: BLE001
            return f"✖ Error: {e}"
