"""Configuración persistente, rutas de datos y gestión segura de la clave de API.

* Las preferencias se guardan en JSON dentro de %APPDATA%\\JINSEN.
* La clave de API NUNCA se guarda en ese JSON: se almacena en el Administrador
  de credenciales de Windows mediante `keyring` (o en la variable de entorno
  ANTHROPIC_API_KEY como alternativa).
"""
from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import APP_NAME

log = logging.getLogger(__name__)
KEYRING_SERVICE = APP_NAME


def data_dir() -> Path:
    """Carpeta de datos del usuario (se puede forzar con JINSEN_HOME)."""
    forced = os.environ.get("JINSEN_HOME")
    if forced:
        p = Path(forced)
    elif sys.platform == "win32" and os.environ.get("APPDATA"):
        p = Path(os.environ["APPDATA"]) / APP_NAME
    else:
        p = Path.home() / ".jinsen"
    p.mkdir(parents=True, exist_ok=True)
    return p


def models_dir() -> Path:
    p = data_dir() / "models"
    p.mkdir(parents=True, exist_ok=True)
    return p


def resource_path(rel: str) -> Path:
    """Ruta a un recurso empaquetado (funciona en desarrollo y con PyInstaller)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / rel


@dataclass
class Settings:
    # --- Usuario y modo ---
    user_name: str = ""
    mode: str = "auto"                   # auto | conversation | computer | researcher
    first_run_done: bool = False
    # --- Activación y micrófono ---
    wake_word: str = "jinsen"
    wake_enabled: bool = True
    listen_on_start: bool = True
    mic_device: str = ""                 # nombre del dispositivo ("" = predeterminado)
    mic_sensitivity: int = 5             # 1 (poco sensible) .. 10 (muy sensible)
    barge_in: bool = True                # permitir interrumpir al asistente hablando
    echo_cancel: bool = True             # cancelación de eco (WebRTC AEC3)
    noise_suppression: bool = False      # supresión de ruido del micrófono
    aec_delay_ms: int = 120              # retardo altavoz->micrófono (lo mide la prueba de eco)
    stt_model: str = "base"              # tiny | base | small | medium
    # --- Voz ---
    voice_engine: str = "edge"           # edge (neural) | windows (sin conexión)
    voice_name: str = "es-CL-LorenzoNeural"
    voice_rate: int = -3                 # porcentaje
    voice_pitch: int = -8                # Hz (negativo = más grave)
    voice_volume: float = 1.0
    greet_on_start: bool = True
    # --- IA ---
    provider: str = "anthropic"          # anthropic | openai_compat (modelo local)
    model: str = "claude-haiku-5-5"
    max_tokens: int = 1500
    web_search: bool = True              # herramienta de búsqueda web de Anthropic
    local_base_url: str = "http://localhost:11434/v1"
    local_model: str = "llama3.1"
    weather_city: str = ""
    # --- Apariencia / sistema ---
    accent: str = "red"                  # red|blue|cyan|green|purple|pink|orange|gold|white|rainbow
    core_style: str = "sphere"           # sphere|orbits|galaxy|waves|network
    start_with_windows: bool = False
    start_minimized: bool = False
    hotkey_toggle: str = "<ctrl>+<alt>+j"
    hotkey_stop: str = "<ctrl>+<alt>+<esc>"
    hotkey_mic: str = "<ctrl>+<alt>+m"          # enciende/apaga el micrófono desde cualquier programa
    float_pos: list = field(default_factory=list)
    # --- Seguridad ---
    extra_roots: list = field(default_factory=list)       # carpetas autorizadas adicionales
    allowed_apps: dict = field(default_factory=dict)      # nombre -> ruta/comando (añadidas por el usuario)
    custom_folders: dict = field(default_factory=dict)    # alias -> ruta ("mis proyectos")
    voice_confirm: bool = True
    # --- 1.3: pulido
    show_heard: bool = True              # mostrar en pantalla lo que se entendió
    smart_model: bool = True             # modelo ágil para lo simple y uno más capaz para lo complejo
    model_complex: str = "claude-sonnet-5-5"
    monthly_limit_usd: float = 0.0       # 0 = sin límite
    prices: dict = field(default_factory=lambda: {"haiku": [1.0, 5.0], "sonnet": [3.0, 15.0], "opus": [5.0, 25.0]})
    disabled_tools: list = field(default_factory=list)    # herramientas que el usuario apagó (Configuración > Permisos)
    output_device: str = ""              # salida de audio ("" = predeterminada)
    # --- 1.4: fases 2-4
    answer_style: str = "breve"          # muy_breve | breve | normal | detallado (longitud de lo que dice en voz alta)
    filler: bool = True                  # «Un momento.» si la IA tarda en empezar a responder
    briefing_time: str = ""              # HH:MM: resumen del día automático
    briefing_last: str = ""
    dictation_punct: bool = False        # decir «coma», «punto»… al dictar
    dictation_commands: dict = field(default_factory=lambda: {
        "punto y coma": ";", "dos puntos": ":", "coma": ",", "punto": ".", "signo de interrogación": "?",
        "abre interrogación": "¿", "cierra interrogación": "?", "abre exclamación": "¡", "cierra exclamación": "!",
        "abre paréntesis": "(", "cierra paréntesis": ")", "comillas": '"', "guion": "-", "arroba": "@", "barra": "/"})
    dictation_chunk_s: float = 3.5       # el dictado corta las frases largas cada N segundos
    telegram_offset: int = 0
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    imap_host: str = ""
    spotify_client_id: str = ""
    stt_device: str = "auto"             # auto | cpu | cuda
    wake_prefilter: bool = True          # activación en dos etapas: modelo ligero primero, el principal solo si me llaman
    piper_voice: str = "es_MX-claude-high"
    pin_enabled: bool = False
    pin_salt: str = ""
    pin_hash: str = ""
    theme: str = "dark"                  # dark | light
    font_scale: float = 1.0
    high_contrast: bool = False
    reduce_motion: bool = False
    remote_enabled: bool = False
    remote_port: int = 8780
    remote_token: str = ""
    update_url: str = ""                 # URL https del manifiesto de actualizaciones
    update_last: str = ""
    connectors: list = field(default_factory=list)   # webhooks definidos por el usuario
    encrypt_db: bool = True
    # --- mensajería, rutinas y dictado (1.2)
    country_code: str = "56"             # prefijo telefónico por defecto (Chile)
    auto_send: bool = True               # pulsar Enviar solo si la ventana correcta está en primer plano
    email_mode: str = "gmail"            # gmail (redacta en el navegador) | mailto (cliente predeterminado)
    routines_seeded: bool = False
    settings_version: int = 3

    # ------------------------------------------------------------------
    @classmethod
    def load(cls) -> "Settings":
        path = data_dir() / "settings.json"
        s = cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            names = {f.name for f in fields(cls)}
            for k, v in raw.items():
                if k in names:
                    setattr(s, k, v)
            if raw.get("settings_version", 1) < 2:      # migración 1.0 -> 1.1: la interrupción por voz ya es segura
                s.barge_in, s.echo_cancel, s.settings_version = True, True, 2
        except FileNotFoundError:
            pass
        except Exception:  # archivo corrupto: se conserva copia y se parte de cero
            log.exception("settings.json inválido")
            try:
                path.rename(path.with_suffix(".bad"))
            except OSError:
                pass
        return s

    def save(self) -> None:
        path = data_dir() / "settings.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)

    @property
    def title(self) -> str:
        """Tratamiento hacia el usuario."""
        return self.user_name.strip() or "Señor"


# ----------------------------------------------------------------------
# Credenciales
# ----------------------------------------------------------------------
def get_api_key(name: str = "anthropic") -> str:
    try:
        import keyring
        v = keyring.get_password(KEYRING_SERVICE, f"{name}_api_key")
        if v:
            return v
    except Exception:
        log.warning("keyring no disponible", exc_info=True)
    return os.environ.get("ANTHROPIC_API_KEY", "") if name == "anthropic" else ""


def set_api_key(value: str, name: str = "anthropic") -> bool:
    """Guarda (o borra si está vacía) la clave. Devuelve False si no se pudo."""
    try:
        import keyring
        if value:
            keyring.set_password(KEYRING_SERVICE, f"{name}_api_key", value.strip())
        else:
            try:
                keyring.delete_password(KEYRING_SERVICE, f"{name}_api_key")
            except Exception:
                pass
        return True
    except Exception:
        log.exception("No se pudo guardar la clave")
        return False
