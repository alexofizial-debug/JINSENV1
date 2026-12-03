"""Construcción del registro con todas las herramientas disponibles."""
from . import clip_tools, file_tools, media_tools, memory_tools, message_tools, routine_tools, system_tools, web_tools
from . import inbox_tools, spotify_tools, uia_tools, vision_tools
from .base import ToolContext, ToolRegistry  # noqa: F401

# nombre -> (grupo, etiqueta). Alimenta Configuración > Permisos (activar/desactivar cada capacidad de la IA).
TOOL_INFO = {
    "open_application": ("Aplicaciones y ventanas", "Abrir aplicaciones"),
    "close_application": ("Aplicaciones y ventanas", "Cerrar aplicaciones"),
    "list_windows": ("Aplicaciones y ventanas", "Ver las ventanas abiertas"),
    "window_action": ("Aplicaciones y ventanas", "Controlar una ventana por su título"),
    "active_window": ("Aplicaciones y ventanas", "Cerrar/minimizar la ventana activa"),
    "browser_action": ("Aplicaciones y ventanas", "Controlar pestañas del navegador"),
    "type_in_app": ("Aplicaciones y ventanas", "Escribir texto en aplicaciones"),
    "open_folder": ("Archivos y carpetas", "Abrir carpetas"),
    "create_folder": ("Archivos y carpetas", "Crear carpetas"),
    "search_files": ("Archivos y carpetas", "Buscar archivos"),
    "recent_files": ("Archivos y carpetas", "Ver archivos recientes"),
    "list_directory": ("Archivos y carpetas", "Ver el contenido de una carpeta"),
    "open_file": ("Archivos y carpetas", "Abrir archivos"),
    "read_document": ("Archivos y carpetas", "Leer documentos (PDF, Word, texto)"),
    "create_text_file": ("Archivos y carpetas", "Crear documentos"),
    "copy_file": ("Archivos y carpetas", "Copiar archivos"),
    "move_file": ("Archivos y carpetas", "Mover archivos"),
    "delete_file": ("Archivos y carpetas", "Eliminar archivos (a la Papelera)"),
    "register_folder": ("Archivos y carpetas", "Registrar carpetas personalizadas"),
    "web_open_url": ("Internet", "Abrir sitios web"),
    "fetch_webpage": ("Internet", "Leer páginas web"),
    "get_weather": ("Internet", "Consultar el clima"),
    "search_web": ("Internet", "Buscar en Internet (modo local)"),
    "open_websites": ("Internet", "Abrir varias páginas en Chrome"),
    "media_control": ("Música y YouTube", "Pausa, siguiente, volumen multimedia"),
    "play_youtube": ("Música y YouTube", "Reproducir en YouTube"),
    "youtube_action": ("Música y YouTube", "Controlar el video de YouTube"),
    "spotify_play": ("Música y YouTube", "Reproducir en Spotify (API)"),
    "spotify_control": ("Música y YouTube", "Controlar Spotify (API)"),
    "spotify_now_playing": ("Música y YouTube", "Saber qué suena en Spotify"),
    "send_message": ("Mensajes y contactos", "Enviar mensajes (WhatsApp, correo)"),
    "save_contact": ("Mensajes y contactos", "Guardar contactos"),
    "list_contacts": ("Mensajes y contactos", "Ver contactos"),
    "check_telegram": ("Mensajes y contactos", "Leer mensajes de Telegram"),
    "check_email": ("Mensajes y contactos", "Revisar correos sin leer"),
    "delete_contact": ("Mensajes y contactos", "Eliminar contactos"),
    "create_routine": ("Rutinas", "Crear rutinas"),
    "run_routine": ("Rutinas", "Ejecutar rutinas"),
    "list_routines": ("Rutinas", "Ver rutinas"),
    "delete_routine": ("Rutinas", "Eliminar rutinas"),
    "remember": ("Memoria y recordatorios", "Guardar recuerdos"),
    "recall": ("Memoria y recordatorios", "Consultar recuerdos"),
    "update_memory": ("Memoria y recordatorios", "Modificar recuerdos"),
    "forget": ("Memoria y recordatorios", "Eliminar recuerdos"),
    "search_history": ("Memoria y recordatorios", "Buscar en conversaciones anteriores"),
    "set_reminder": ("Memoria y recordatorios", "Crear recordatorios"),
    "list_reminders": ("Memoria y recordatorios", "Ver recordatorios"),
    "arrange_window": ("Aplicaciones y ventanas", "Acomodar ventanas y monitores"),
    "read_clipboard": ("Portapapeles y edición", "Leer el portapapeles"),
    "set_clipboard": ("Portapapeles y edición", "Copiar texto al portapapeles"),
    "read_selection": ("Portapapeles y edición", "Leer lo seleccionado"),
    "edit_action": ("Portapapeles y edición", "Copiar, pegar, deshacer, guardar"),
    "ui_list": ("Aplicaciones y ventanas", "Ver los botones de la ventana activa"),
    "ui_click": ("Aplicaciones y ventanas", "Pulsar botones por su nombre (con confirmación)"),
    "ui_type": ("Aplicaciones y ventanas", "Escribir en campos por su nombre (con confirmación)"),
    "describe_screen": ("Visión", "Analizar la pantalla con IA (con confirmación)"),
    "describe_image": ("Visión", "Analizar imágenes con IA (con confirmación)"),
    "daily_briefing": ("Memoria y recordatorios", "Resumen del día"),
    "system_info": ("Sistema", "Consultar CPU, RAM, batería, disco, Internet"),
    "set_volume": ("Sistema", "Cambiar el volumen"),
    "take_screenshot": ("Sistema", "Tomar capturas de pantalla"),
    "power_action": ("Sistema", "Apagar o reiniciar el equipo"),
}


def build_registry() -> ToolRegistry:
    reg = ToolRegistry()
    for mod in (system_tools, file_tools, web_tools, memory_tools, media_tools, message_tools, routine_tools, clip_tools, vision_tools, inbox_tools, spotify_tools, uia_tools):
        mod.register(reg)
    return reg
