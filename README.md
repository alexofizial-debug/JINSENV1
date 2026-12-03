# JINSEN — asistente personal inteligente para Windows

Aplicación de escritorio (Python + PySide6) con voz, memoria y control de Windows mediante herramientas validadas. Motor de IA: **Anthropic (Claude)**, con soporte opcional de modelos locales compatibles con OpenAI.

## Cómo obtener el instalador (.exe)

En un PC con **Windows 10/11 de 64 bits**:

1. Instale **Python 3.12** (python.org, marque *Add to PATH*) e **Inno Setup 6** (jrsoftware.org/isdl.php).
2. Haga doble clic en **`build_windows.bat`**. Instala dependencias, ejecuta las pruebas, genera iconos y manual, crea el ejecutable y el instalador.
3. Resultado: `dist\JINSEN\JINSEN.exe` y `dist\installer\JINSEN_Setup_1.4.1.exe`.

Alternativa sin instalar nada: suba la carpeta a GitHub y ejecute el flujo **Build JINSEN (Windows)** (`.github/workflows`); descargue el instalador como artefacto.

Para probarlo sin compilar: `run_dev.bat`.

## Nueva versión
Cambie `__version__` en `app/__init__.py` y `AppVersion` en `installer/jinsen.iss` (y el nombre en `build_windows.bat`), y vuelva a ejecutar `build_windows.bat`.

## Arquitectura
```
main.py                  punto de entrada y cableado
app/routines.py           rutinas (frase u hora -> pasos con las herramientas validadas)
app/intents.py            órdenes frecuentes resueltas al instante, sin IA
app/dictation.py          dictado (comandos de voz -> acciones de teclado)
app/controller.py        orquesta voz ⇄ IA ⇄ herramientas ⇄ UI (hilos + señales Qt)
app/config.py            ajustes JSON + clave de API en Credential Manager (keyring)
app/memory.py            SQLite: recuerdos, historial, registro de acciones, recordatorios
app/security.py          rutas permitidas/denegadas, apps autorizadas, tipos bloqueados
app/ai/                  providers.py (Anthropic / OpenAI-compat) · agent.py (bucle de herramientas, prompt)
app/tools/               base.py (registro, validación, confirmación, log) + system/file/web/memory_tools
app/voice/               audio_in (micrófono+VAD) · stt (faster-whisper) · wake · tts (edge-tts / SAPI)
app/ui/                  núcleo (core_render/core_widget), ventana principal, flotante, config, asistente
installer/jinsen.iss     instalador Inno Setup · jinsen.spec  empaquetado PyInstaller
tests/                   pruebas (pytest)
```
**Añadir una herramienta:** crear una función `f(ctx, args)` y registrarla con `Tool(...)` en el módulo correspondiente (`needs_confirm` decide si pide autorización). Queda disponible para cualquier proveedor de IA sin más cambios.

## Novedades 1.2
- **Rutinas** (`routines.py`, pestaña Rutinas): «comencemos» abre Chrome con páginas predeterminadas, etc.; también por hora y días.
- **Mensajes**: agenda de contactos (SQLite), WhatsApp (`whatsapp://send`, con respaldo a WhatsApp Web) y correo (Gmail/mailto). Siempre se lee y confirma; el envío automático solo ocurre si la ventana correcta está en primer plano.
- **Dictado** con `SendInput` Unicode (tildes, ñ, ¿) y modo «dicta un mensaje para X» que nunca escribe fuera de WhatsApp; Shift+Enter para nuevas líneas allí.
- **Música/YouTube** (`media_tools.py`): teclas multimedia globales, búsqueda del primer resultado de YouTube y atajos del reproductor.
- **Pestañas y ventanas** (`browser_action`, `active_window`): la ventana a cerrar se fija ANTES de preguntar, para no cerrar JINSEN por error.
- **Núcleo**: 5 animaciones y 10 colores (`core_render.py`), cambiables por voz.
- **Intenciones rápidas** (`intents.py`): ~60 órdenes sin pasar por el modelo.

## Novedades 1.2.1
- **Escribir por voz en una app**: «escribe en el bloc de notas Alex es genial» (`type_in_app`): abre/enfoca la app, comprueba que quedó en primer plano antes de escribir, bloquea terminales y la propia ventana de JINSEN, y elimina saltos de línea/teclas de control del texto que envía la IA.
- **Dictado casi en tiempo real**: fin de frase de ~0,35 s y corte de frases largas cada ~3,5 s en el punto más silencioso (`audio_in.py`, `on_chunk`); los trozos se unen sin mayúsculas ni puntos intermedios. «Dicta en el bloc de notas» fija la ventana destino.
- Hilo del micrófono autorreiniciable ante errores imprevistos.

## Novedades 1.2.2
- **Dictado en apps**: «dicta/escribe en el block de notas» ahora entiende variantes habladas o mal transcritas (block, bloc de nota, blog, bloque, «dictar») con resolución aproximada de nombres; antes pasaban a la IA, que solo abría o creaba el archivo. Las ventanas se reconocen por el final del título («… - Bloc de notas»), no por coincidencias sueltas; y si el dictado no puede escribir, ahora lo dice por voz.
- **«Desactivar Jinsen»** (y «apágate», «duérmete», «desactiva el micrófono», «deja de escuchar») apaga el micrófono tras confirmar por voz. Atajo global **Ctrl+Alt+M** para reactivarlo.

## Novedades 1.3 (Fase 1 de la hoja de ruta)
- **Lo entendido** (`heard`): cada transcripción se muestra con su veredicto (orden, ignorado, eco, dictado).
- **Diagnóstico** (`diagnostics.py`): informe sin secretos (claves ocultas, solo herramienta+resultado de las acciones).
- **Steam / Tienda**: `.url` del menú Inicio y Escritorio + `Get-StartApps` (`shell:AppsFolder\\<AppID>`), precargado en segundo plano.
- **Modelo por tarea** (`ai/agent.py: pick_model`) y **gasto** (`usage.py`, tabla `usage`, límite mensual, aviso al 80 %). Precios configurables (`settings.prices`), por defecto una estimación.
- **Permisos por herramienta** (`TOOL_INFO`, `settings.disabled_tools`): se aplican en el registro (IA, rutinas e intenciones).
- **Salida de audio** configurable (`output_device`).

## Novedades 1.4 · Bloque 1 (Fase 2)
Portapapeles y selección (`clip_tools`), visión de pantalla (`vision_tools`), texto con IA (`textops`), resumen del día, acuse «Un momento»,
Telegram/SMTP/IMAP (`mail.py`, `inbox_tools`), Spotify por API con PKCE (`spotify.py`) y dictado avanzado (puntuación hablada, formato, traducción en vivo).

## Novedades 1.4 · Bloque 2 (Fase 3, voz)
GPU con respaldo a CPU (`stt.py`), activación en dos etapas (`controller._stt_loop`), voz local Piper opcional (`piper_tts.py`, `requirements-optional.txt`)
y calibración automática del micrófono (`suggest_sensitivity`, comando «calibra el micrófono»).

## Novedades 1.4 · Bloque 3 (Fase 4)
Rutinas con if/else, variables, pasos nuevos, eventos y biblioteca (`routines.py`); automatización por interfaz (`uia_tools.py`); conectores webhook (`connectors.py`);
PIN con PBKDF2 (`security.py`); memoria cifrada con Fernet (`vault.py`, `memory.py`).

## Novedades 1.4 · Bloque 4
Temas y accesibilidad (`ui/theme.py`), icono de bandeja dinámico (`ui/tray.py`), panel de estado y latencia (`status.py`, `controller._lat_*`),
actualizador con SHA-256 (`updater.py`, `tools/make_manifest.py`), control remoto web (`remote.py`), firma opcional en `build_windows.bat`
y CI con pruebas en Windows y Linux (`.github/workflows`, `tools/check_version.py`).

## Decisiones de diseño
- **Palabra de activación local:** el micrófono se segmenta con un VAD adaptativo y solo las frases con voz se transcriben con Whisper (local, CPU); se busca «jinsen» (con variantes fonéticas y coincidencia aproximada) en el texto. El audio nunca sale del equipo y no hay consumo de CPU en silencio. No es un detector acústico dedicado (como Porcupine): una frase ajena con voz sí gasta un poco de CPU.
- **Voz:** edge-tts (neural, es-CL-LorenzoNeural por defecto, grave y pausada) con respaldo sin conexión vía voces de Windows.
- **Cancelación de eco (1.1):** el altavoz entrega al cancelador WebRTC AEC3 (paquete `livekit`) exactamente lo que suena (flujo de salida continuo por callback), y el micrófono pasa por él antes del VAD. Probado con eco simulado: 30-44 dB de supresión y ~1 % de CPU. Si el motor no carga, JINSEN sigue funcionando con umbrales más altos (modo de respaldo) y lo indica en Configuración.
- **Interrupciones (1.1):** al hablar por encima, el volumen del asistente baja (ducking); si la voz es sostenida (~0,3 s) se confirma, se calla y **lo dicho se conserva** y se transcribe. Una orden nueva cancela la anterior; «Jinsen, espera» pausa; un filtro por texto descarta el eco residual transcrito. Siempre disponible: botón Detener, Esc, Ctrl+Alt+Esc.
- **Sin ejecución arbitraria:** no existe herramienta de comandos/terminal; archivos solo dentro de rutas autorizadas; ejecutables bloqueados; contenido web/documentos marcado como no confiable; fetch bloquea direcciones de red local.

## Pruebas
`python -m pytest tests -q` — 307 pruebas (seguridad, herramientas, bucle del agente con el SDK real de Anthropic contra un servidor simulado, segmentación de voz e interrupciones, cancelación de eco, controlador, confirmaciones y parada de emergencia).
