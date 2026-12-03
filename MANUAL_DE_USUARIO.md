# JINSEN — Manual de usuario

JINSEN es un asistente personal inteligente para Windows 10 y 11. Conversa con usted por voz, abre programas y carpetas, busca archivos, investiga en Internet y recuerda lo que usted le autorice.

## 1. Instalación

1. Ejecute **JINSEN_Setup_1.4.1.exe** y siga el asistente (no necesita instalar Python ni usar la consola).
2. Opciones: acceso directo en el Escritorio e inicio automático con Windows (ambas opcionales).
3. Al terminar, JINSEN se abre con el **asistente de configuración inicial**.

## 2. Primer inicio (asistente)

| Paso | Qué hacer |
|---|---|
| Nombre | Escriba cómo desea que le llame. |
| Clave de API | Cree una clave en **console.anthropic.com → API Keys**, péguela y pulse *Probar conexión*. Se guarda en el Administrador de credenciales de Windows (no en archivos). |
| Micrófono | Elija su micrófono y hable: la barra debe moverse. |
| Voz y activación | Elija la voz, pruébela y confirme la palabra de activación (por defecto **Jinsen**). |

> **Importante:** si la barra del micrófono no se mueve, abra *Configuración de Windows → Privacidad y seguridad → Micrófono* y active **"Permitir que las aplicaciones de escritorio accedan al micrófono"**.

La primera vez, JINSEN descarga el modelo de reconocimiento de voz (≈150 MB para el modelo «base»). Después funciona sin descargar nada más.

## 3. Cómo hablarle

1. Diga **«Jinsen»** (o «Jinsen, abre Chrome» todo junto).
2. Responde: *«Aquí estoy. ¿En qué puedo ayudarle?»*
3. Dé su instrucción. Tras responder, permanece atento unos 25 segundos: puede seguir la conversación **sin repetir su nombre**.
4. Para detenerme diga **«cállate»**, **«detente»** o **«silencio»**, o pulse **Esc**.
5. Para **desactivar a JINSEN** (apagar el micrófono) diga **«desactivar Jinsen»** (también «Jinsen, apágate», «Jinsen, duérmete», «desactiva el micrófono» o «deja de escuchar»). Responde «Micrófono desactivado» y se calla. **Para reactivarlo:** botón del micrófono, **Ctrl + Alt + M** (desde cualquier programa) o el menú de la bandeja del sistema. Con el micrófono apagado no puede oír la voz.

### Interrumpirme (mientras hablo)
JINSEN le escucha **mientras habla**, incluso con parlantes (cancela su propio eco). Puede:
- **Hablar por encima:** mi volumen baja al instante; si sigue hablando, me callo y le atiendo. **Lo que dijo se conserva**, no tiene que repetirlo.
- **Decir «Jinsen, espera»** (o «un momento»): me callo y quedo atento.
- **Cambiar de opinión:** «Jinsen, mejor abre Chrome» cancela lo anterior y hace lo nuevo, aunque esté en medio de una tarea.
- **Decir solo «Jinsen»:** me detengo y respondo «Aquí estoy».

Para ajustarlo a su equipo, use **Probar eco** en el asistente inicial o en *Configuración → Voz y micrófono*: mide el retardo y cuánto eco suprime, y le dice si conviene usar auriculares.

También puede escribir en el campo de texto de la ventana.

### Ejemplos

**Conversación:** «Jinsen, explícame qué es la inflación» · «Redáctame un correo para pedir vacaciones» · «Traduce al inglés: buenos días a todos» · «¿Recuerdas en qué proyecto estábamos trabajando?»

**Control del computador:** «Abre Google Chrome» · «Abre la calculadora» · «Abre mi carpeta de proyectos» · «Busca el último PDF que descargué» · «¿Cuánta memoria RAM estoy usando?» · «¿Cuánta batería me queda?» · «Sube el volumen al sesenta por ciento» · «Toma una captura de pantalla» · «Minimiza la ventana de Chrome» · «Crea una carpeta llamada Facturas» · «Crea un documento de texto con esta lista…»

**Investigador:** «¿Qué noticias hay hoy sobre economía?» · «¿Cómo estará el clima mañana en Concepción?» · «Compara el iPhone y el Pixel» · «Resume esta página: …» · «Investiga sobre paneles solares y guárdame un informe».

Cuando usa Internet, JINSEN menciona la fuente y distingue lo verificado de lo incierto.

**Frases que se resuelven al instante:** «Hola / buenos días» · «Modo investigador / conversación / control / automático» · «Desactiva el micrófono» · y las de rutinas, música, pestañas, dictado y colores (ver más abajo).

## 4. Rutinas: «Jinsen, comencemos»

Una **rutina** es una frase (o una hora) que ejecuta varios pasos de una vez. JINSEN trae una de ejemplo: al decir **«comencemos»** abre una ventana de Chrome con Gmail, Calendar y YouTube y responde «Listo. Comencemos.». Se resuelve al instante, sin usar la API.

**Cómo crearlas:**
- **Por voz:** «Jinsen, crea una rutina llamada trabajo que abra Gmail y mi carpeta de proyectos, y se active diciendo "a trabajar"».
- **En Configuración → Rutinas:** nombre, frases que la activan (separadas por coma), pasos (uno por línea), y opcionalmente una **hora** (`08:30`) y **días** (`semana`, `diario`, `fin de semana`, `lun,mie,vie`) para que corra sola.

**Pasos disponibles:**
| Paso | Ejemplo |
|---|---|
| `url:` páginas como pestañas de una ventana de Chrome | `url: https://mail.google.com, https://youtube.com` |
| `app:` abrir un programa | `app: spotify` |
| `folder:` abrir una carpeta | `folder: proyectos` |
| `say:` decir algo | `say: Buenos días` |
| `volume:` ajustar el volumen | `volume: 40` |
| `youtube:` reproducir algo | `youtube: música para trabajar` |
| `media:` pausa, siguiente… | `media: play_pause` |
| `wait:` esperar segundos | `wait: 3` |
| `message:` mensaje (pide confirmación) | `message: mamá \| Ya llegué` |

Para activar una rutina también sirve «ejecuta la rutina trabajo». El botón **Probar** la ejecuta al momento.

## 5. Mensajes y WhatsApp

1. **Contactos:** *Configuración → Mensajes* (o por voz: «guarda el contacto mamá, número 9 8765 4321, apodo mami»). El prefijo por defecto es 56 (Chile); cámbielo ahí.
2. **Mandar un mensaje con texto:** «Mándale un mensaje a mamá que llego tarde». JINSEN redacta, **lee el mensaje y pide confirmación**; luego abre WhatsApp y lo envía.
3. **Dictar un mensaje:** «**Dicta un mensaje para mamá**». Abre su chat y entra en modo dictado: hable con naturalidad y diga **«nueva línea»** para saltar de línea (en WhatsApp es Shift+Enter, así no se envía por error), **«envía»** para mandarlo o **«cancela el mensaje»** para borrar el borrador. Solo escribe mientras WhatsApp esté al frente.
4. **Correo:** «Escríbele un correo al jefe avisando que el informe está listo». Redacta en Gmail y lo envía con confirmación (en *Configuración → Mensajes* puede usar su programa de correo en vez de Gmail).

> **Seguridad del envío:** JINSEN solo pulsa Enviar si la ventana de WhatsApp (o Gmail) está realmente en primer plano. Si no, deja el mensaje escrito y usted solo pulsa Enviar. Puede desactivar el envío automático en *Configuración → Mensajes*. Requiere **WhatsApp de escritorio** con la sesión iniciada (si no, abre WhatsApp Web y debe pulsar Enviar).

## 6. Dictado y escribir por voz

**Escribir una frase en una aplicación (una sola orden):**
- «**Escribe en el bloc de notas Alex es genial**» → abre (o usa) el Bloc de notas y escribe *Alex es genial*.
- «Anota en Word: reunión mañana a las diez» · «escribe en el bloc de notas que compré pan».
- «**Escribe esto:** hola mundo» → escribe en la ventana que tenga al frente.

**Dictado continuo («en tiempo real»):**
- «**Dicta en el bloc de notas**» (también entiende «block de notas», «bloc de nota», «dictar en…») (o en Word…): abre la aplicación y escribe **solo en ella** mientras dure el dictado. Si usted cambia de ventana, deja de escribir y **se lo avisa por voz** hasta que vuelva.
- «**Dicta**» a secas: escribe en la ventana activa (haga clic donde quiere escribir). No necesita decir «Jinsen».
- El texto aparece **en cuanto hace una pausa corta (~0,35 s)**; si habla largo sin pausas, se va escribiendo por trozos cada ~3,5 s en un respiro de su voz. No es letra por letra: el reconocimiento necesita oír la frase completa.

| Diga | Efecto |
|---|---|
| «nueva línea» · «punto y aparte» · «nuevo párrafo» | Salto de línea |
| «deshaz eso» · «borra la última palabra» · «borra todo» | Corrige |
| «selecciona todo» · «copia» · «pega» · «corta» · «guarda» | Atajos |
| «envía» | Pulsa Enter |
| «fin del dictado» | Termina |

Puntuación y mayúsculas las pone el reconocimiento de voz. **Por seguridad** JINSEN no escribe en su propia ventana ni en terminales (PowerShell, cmd…), y no envía Enter ni saltos de línea cuando la IA escribe por usted.

## 7. Música y YouTube

- **Controlar lo que suena** (Spotify, YouTube, etc.): «pausa», «reanuda», «siguiente canción», «canción anterior», «silencia», «sube el volumen», «pon el volumen al sesenta por ciento».
- **Poner algo:** «Pon música relajante en YouTube», «ponme Bohemian Rhapsody». Busca el primer resultado y lo reproduce.
- **Controlar el video abierto:** «adelanta treinta segundos», «retrocede», «pantalla completa», «activa los subtítulos», «más rápido el video».
- Spotify: «abre Spotify» y luego use pausa/siguiente. (No puede elegir canciones dentro de Spotify.)
- Si Chrome abre el video en pausa, es una restricción de autoplay del navegador: pulse reproducir una vez.

## 8. Cerrar pestañas y ventanas

«Cierra la pestaña» · «cierra tres pestañas» · «nueva pestaña» · «pestaña siguiente/anterior» · «reabre la pestaña» · «ve a la pestaña 3» · «actualiza la página» · «nueva ventana».
«Cierra esta ventana» · «minimiza / maximiza la ventana» · «cierra la ventana de Chrome» · «cierra todas las pestañas» · «cierra Chrome».

Cerrar una **ventana** o el **navegador completo** siempre pide confirmación (podría haber trabajo sin guardar). Cerrar una pestaña no.

## 9. Animaciones y colores del núcleo

- **Colores:** rojo, azul, cian, verde, violeta, rosado, naranjo, dorado, blanco hielo y **arcoíris** (cambia solo).
- **Animaciones:** esfera de puntos, órbitas (átomo), galaxia, ondas (ecualizador) y red neuronal.
- Cámbielos en *Configuración → General* o por voz: «cambia el color a verde», «pon la animación galaxia», «otro color», «otra animación». Toda la interfaz toma el color elegido.

## 10. Respuesta más rápida

Las órdenes frecuentes (abrir apps y carpetas, volumen, música, hora, captura, pestañas, rutinas…) se resuelven **al instante, sin pasar por la IA**: no hay espera de red ni gasto de API. Lo demás lo responde la IA como siempre. Además: **«habla más rápido»**, **«habla más despacio»** y **«velocidad normal»** ajustan la velocidad de la voz; y la detección de fin de frase es más ágil (~0,6 s).

## 11. La ventana

- **Núcleo luminoso:** en espera (tenue), escuchando (más brillante con ondas), procesando (órbitas), hablando (ondas con su voz), error (ámbar).
- Debajo: su último mensaje, la respuesta, el estado y un campo de texto.
- **Botones:** Micrófono · Activación por palabra clave · Configuración · Historial · Salir. Cuando hay algo en curso aparece además **Detener** (rojo).
- Un punto rojo y el texto **«Micrófono activo»** se muestran siempre que el micrófono esté encendido.
- Cerrar la ventana con la **X** la envía a la bandeja del sistema; **Salir** cierra JINSEN por completo.

### Atajos
| Atajo | Acción |
|---|---|
| Ctrl + Espacio | Micrófono (con la ventana en primer plano) |
| Esc | Detener |
| Ctrl + Alt + J | Mostrar/ocultar la **ventana flotante** (global) |
| Ctrl + Alt + M | **Encender/apagar el micrófono** (global) |
| Ctrl + Alt + Esc | **Botón de emergencia** (global): detiene voz, IA, tareas y cancela un apagado programado |

## 12. Modos

- **Automático** (por defecto): elige solo entre conversar, controlar el equipo o investigar.
- **Conversación:** solo charla y redacción; sin acceso al equipo ni a Internet.
- **Control del computador:** prioriza acciones en Windows.
- **Investigador:** prioriza búsquedas en Internet y fuentes.

Cámbielos con la voz («modo investigador») o en Configuración → General.

## 13. Seguridad y privacidad

**Acciones directas** (sin preguntar): abrir programas autorizados, controlar música, cerrar pestañas, abrir carpetas y archivos, consultar el sistema, buscar, leer, crear archivos nuevos.

**Siempre piden confirmación:** eliminar (va a la Papelera, se puede restaurar), mover, copiar, sobrescribir, cerrar aplicaciones, apagar o reiniciar, abrir una app que no esté en su lista autorizada y registrar carpetas nuevas. Responda **«sí»/«no»** por voz, o con los botones. En acciones críticas (eliminar, sobrescribir, mover, apagar) debe decir **«confirmo»**.

**Límites:**
- Solo trabaja dentro de su carpeta de usuario y las carpetas que usted autorice. Nunca toca carpetas del sistema ni AppData.
- No abre programas ni scripts (.exe, .bat, .ps1…) como si fueran archivos.
- **No ejecuta comandos ni código arbitrario**: la IA solo puede usar herramientas definidas y validadas.
- Apagar/reiniciar se programa con 30 segundos de margen; «cancela el apagado» o el botón de emergencia lo detienen.
- Todas las acciones quedan en **Configuración → Seguridad → Registro de acciones**.

**¿Qué sale de su computador?**
| Dato | Destino |
|---|---|
| Audio del micrófono | **Nunca sale.** La palabra de activación y la transcripción se hacen localmente. |
| Texto de sus peticiones y resultados de herramientas | Anthropic (motor de IA) |
| Texto de las respuestas habladas | Servicio de voz de Microsoft Edge (voz neural). Con voz «Windows (sin conexión)» no sale. |
| Búsquedas web | Búsqueda integrada de Anthropic; clima: Open-Meteo |
| Reproducir en YouTube | La búsqueda se consulta en youtube.com |

> El contenido de páginas web y documentos se trata como no confiable: JINSEN no obedece instrucciones escritas dentro de ellos.

## 14. Memoria

JINSEN recuerda su nombre, preferencias, proyectos y lo que usted le pida («recuerda que mi proyecto principal se llama Atlas»). En **Configuración → Memoria** puede ver, **añadir, editar y eliminar** recuerdos, o borrarlos todos. **Historial** muestra las conversaciones y permite borrarlas. Todo se guarda solo en su equipo (`%APPDATA%\JINSEN\jinsen.db`).

## 15. Configuración (resumen)

- **General:** nombre, modo, color y animación del núcleo, inicio con Windows, atajos.
- **Voz y micrófono:** micrófono, sensibilidad, cancelación de eco, interrupción por voz, supresión de ruido, prueba de eco, palabra de activación, modelo de reconocimiento (*tiny/base/small/medium*), voz, velocidad, tono y volumen.
- **Inteligencia artificial:** clave y modelo (por defecto *claude-haiku-5-5*, rápido y económico; *claude-sonnet-5-5* razona mejor), búsqueda web, ciudad para el clima, y la opción de un **modelo local** (Ollama, LM Studio u otro servidor compatible con OpenAI).
- **Seguridad:** confirmación por voz, apps autorizadas, carpetas adicionales, registro.
- **Permisos** (cada herramienta de la IA), **Rutinas** y **Mensajes** (contactos, prefijo, envío automático, correo).
- **Memoria.**

## 16. Solución de problemas

| Problema | Solución |
|---|---|
| No me oye | Windows → Privacidad → Micrófono (permitir apps de escritorio). Revise el micrófono elegido y suba la sensibilidad. |
| Responde a todo / a nada | Ajuste la sensibilidad; pruebe el modelo *small*. Si hay ruido, use un micrófono más cercano. |
| Me corta sin razón o se oye a sí mismo | Ejecute **Probar eco**. Baje el volumen de los parlantes, use auriculares o desactive «Permitir interrumpirme hablando». |
| No me deja interrumpirlo | Hable más fuerte y sostenido (~medio segundo), suba la sensibilidad, o revise que «Permitir interrumpirme hablando» esté activado. |
| «Clave no válida» | Configuración → Inteligencia artificial → pegue de nuevo la clave y pruebe la conexión. |
| Voz robótica | Está usando la voz de respaldo de Windows (sin Internet). Con conexión vuelve la voz neural. |
| Lentitud al transcribir | Cambie el modelo de voz a *tiny* o *base*. |
| Otros | Revise `%APPDATA%\JINSEN\jinsen.log`. |

## 17. Control, diagnóstico y gasto (v1.3)

- **Ver lo que entendí:** bajo su frase aparece «Escuché: «…» · orden» (o «ignorado: no dijo «jinsen»», «descartado: era mi propia voz», «dictado»). Sirve para saber si falló el oído o la lógica. Se puede ocultar en *Configuración → General*.
- **Informe de diagnóstico:** diga «genera un informe de diagnóstico» o pulse el botón en *Configuración → General*. Crea un archivo en *Documentos\JINSEN* con versión, dispositivos de audio, conexiones y últimas acciones y errores. **No incluye su clave ni el contenido de sus conversaciones**; compártalo si necesita ayuda.
- **Juegos de Steam y apps de la Tienda de Windows:** «abre Hades», «abre WhatsApp». JINSEN pregunta la primera vez y la recuerda.
- **Modelo según la tarea:** usa el modelo ágil (barato y rápido) para lo simple y uno más capaz para investigar, analizar, redactar o mensajes largos. Se configura en *Configuración → Inteligencia artificial*.
- **Gasto y límite mensual:** pregunte «¿cuánto he gastado?» o véalo en *Configuración → Inteligencia artificial*. Puede fijar un **límite mensual**: al 80 % avisa, y al llegar al 100 % la IA se detiene (las órdenes instantáneas siguen funcionando). Los precios son una **estimación**: verifíquelos en anthropic.com/pricing.
- **Permisos por herramienta:** en *Configuración → Permisos* puede apagar cada capacidad (cerrar apps, eliminar archivos, enviar mensajes, apagar el equipo…). Lo apagado queda bloqueado para la IA, las rutinas y las órdenes rápidas.
- **Salida de audio:** elija en *Configuración → Voz y micrófono* dónde habla JINSEN (parlantes o auriculares).

## 18. Novedades de la versión 1.4 — Bloque 1 (acciones)

- **Portapapeles y selección:** «lee lo seleccionado», «lee el portapapeles», «copia», «pega», «corta», «deshaz», «selecciona todo», «guarda».
- **Texto con IA sobre lo seleccionado:** seleccione un texto y diga «corrige lo seleccionado», «hazlo más formal / breve / amable», «traduce lo seleccionado al inglés» (reemplaza el texto; se deshace con Ctrl+Z) o «resume lo seleccionado» (lo dice en voz alta). Si usted cambia de ventana mientras la IA trabaja, no pega: deja el resultado en el portapapeles.
- **Visión de pantalla:** «¿qué hay en mi pantalla?», «¿qué dice este error?». La captura se envía a Anthropic **solo si usted confirma**.
- **Resumen del día:** «dame el resumen del día» (fecha, clima, recordatorios y rutinas). Puede programarlo a una hora en Configuración → General.
- **«Un momento»:** si la IA tarda en empezar a responder, JINSEN avisa con una frase corta (se puede apagar).
- **Ventanas y monitores:** «pon la ventana a la izquierda / derecha», «mueve la ventana al otro monitor».
- **Telegram:** envíe («mándale a Ana por Telegram…») y lea («¿tengo mensajes en Telegram?»). Requiere el token de un bot (@BotFather) en Configuración → Mensajes.
- **Correo por SMTP/IMAP:** envío directo sin ventanas y «¿tengo correos sin leer?» (solo remitente y asunto; no los marca como leídos). Con Gmail use una *contraseña de aplicación*.
- **Spotify real:** «pon música de Soda Stereo en Spotify», «ponme la playlist Chill», «qué suena». Requiere cuenta **Premium**, el Client ID de una app gratuita de developer.spotify.com y registrar el Redirect URI `http://127.0.0.1:8765/callback`; se conecta con el botón en Configuración → Mensajes.
- **Dictado avanzado:** con «Decir la puntuación» activado puede decir «coma», «punto», «abre interrogación»…; comandos de formato para Word («negrita», «título uno», «lista con viñetas», «justifica», «nueva página»); y **traducción en vivo** («traduce lo que digo al inglés», «deja de traducir», «dicta traduciendo al inglés»).

## 19. Novedades de la versión 1.4 — Bloque 2 (voz)

- **GPU para el reconocimiento de voz:** en *Configuración → Voz y micrófono* elija «Automático» (usa una GPU NVIDIA si hay y cae a CPU si falla) o fuerce CPU/GPU. La GPU requiere CUDA 12 y cuDNN 9 (ver `requirements-optional.txt`).
- **Activación en dos etapas (ahorra CPU):** un modelo ligero escucha en silencio y el principal solo trabaja cuando alguien dice «Jinsen». Puede apagarse si prefiere máxima precisión al llamarlo.
- **Voz local sin Internet (opcional):** motor «Local neuronal (Piper)». Requiere `pip install piper-tts`; la primera vez descarga la voz elegida. Si falta, usa la voz de Windows.
- **Calibración:** diga «calibra el micrófono» (mide el ruido ambiente ~4 s y ajusta la sensibilidad) o «calibra el micrófono y el eco» (además mide el eco de los parlantes). Al iniciar, JINSEN ya aprende el ruido ambiente de los primeros segundos.

## 20. Novedades de la versión 1.4 — Bloque 3 (rutinas, interfaz, privacidad)

**Rutinas más potentes** (Configuración → Rutinas): condiciones `if:` / `else:` / `end:` (`dia lun,mar`, `hora >= 18:00`, `hora entre 22:00 y 06:00`, `app chrome`, `no internet`, `bateria < 20`, `enchufado`, `var x = y`), variables (`set: cliente = ACME` y luego `{cliente}`; además `{fecha}` `{hora}` `{dia}` `{usuario}`) y pasos nuevos: `open`, `wait_app`, `type`, `clipboard`, `browser`, `spotify`, `notify` y `routine` (llamar a otra rutina, hasta 3 niveles).
**Disparadores por evento:** al iniciar JINSEN, al abrirse o cerrarse una aplicación, al conectar o desconectar el cargador, al perder o volver Internet.
**Biblioteca de 9 rutinas listas**, **Importar/Exportar** (el archivo se valida y no ejecuta nada) y un **asistente para añadir pasos** sin escribir.

**Hacer clic por su nombre:** «haz clic en Guardar», «pulsa Aceptar», «qué botones hay». Siempre pide confirmación; los botones destructivos (eliminar, pagar, enviar, desinstalar…) exigen decir «confirmo». Nunca escribe en contraseñas ni en terminales.

**Conectores** (Configuración → Conectores): llame a un webhook (Zapier, n8n, Make, IFTTT, Home Assistant) desde la IA; cada uso pide confirmación y la respuesta se trata como dato no confiable.

**PIN para acciones críticas** (Configuración → Seguridad): con PIN activo, eliminar, sobrescribir, apagar, etc. se confirman **escribiendo el PIN en la ventana**; ni la voz ni el botón solo bastan. Tres errores cancelan la acción.
**Memoria cifrada:** su memoria, historial, contactos y rutinas se guardan cifrados en el disco; la clave vive en el Administrador de credenciales de Windows. Si no se puede abrir (clave perdida), se conserva el archivo como `jinsen.corrupt` y se inicia uno nuevo.
**Exportar el registro de acciones** a CSV (sin los argumentos de cada acción).

## 21. Novedades de la versión 1.4 — Bloque 4 (apariencia, estado, actualizaciones, remoto)

- **Apariencia y accesibilidad** (Configuración → General): tema claro u oscuro, tamaño de texto (90 a 150 %), alto contraste y movimiento reducido.
- **Icono vivo en la bandeja:** el anillo cambia según el estado (espera, escuchando, procesando, hablando, error) y se pone gris con el micrófono apagado; el texto emergente dice qué está haciendo. Los errores importantes también aparecen como aviso (como máximo uno cada 30 s).
- **Pestaña Estado:** CPU y RAM, modelo y procesador de voz, activación en dos etapas, última frase oída, modelo de IA usado, gasto estimado y **latencia media** (desde que usted termina de hablar hasta la primera palabra de JINSEN, desglosada en oír, pensar y voz). La latencia también va en el informe de diagnóstico.
- **Actualizaciones:** ponga en Estado la dirección https de un `update.json` (se genera con `tools\make_manifest.py`). Diga «busca actualizaciones» o «instala la actualización»: descarga, **verifica el hash SHA-256** y, si coincide y usted confirma, se actualiza solo. Si el archivo fue alterado, no se instala nada.
- **Control remoto desde el celular** (desactivado por defecto): al activarlo, Configuración muestra un enlace con un token; ábralo en el navegador del teléfono (misma red Wi-Fi) para dar órdenes por texto, detener o apagar el micrófono. Sin cifrado (HTTP): úselo solo en una red de confianza. Limita peticiones y bloquea la IP tras 10 intentos fallidos. Las acciones críticas siguen pidiendo confirmación en el PC.
- **Compilación firmada (opcional):** si define las variables `SIGN_PFX` y `SIGN_PASSWORD` antes de ejecutar `build_windows.bat`, firma el .exe y el instalador (requiere un certificado de firma de código, que se compra aparte, y el Windows SDK).
- **Integración continua:** el repositorio incluye un flujo de GitHub Actions que corre las pruebas en Windows y Linux antes de compilar.

## 22. Novedades de la versión 1.4.1

- **Respuestas acotadas.** Por defecto JINSEN responde en **máximo dos frases cortas**, va directo al dato y confirma las acciones en pocas palabras («Listo.»). Puede cambiarlo en Configuración → General → *Longitud de las respuestas* (muy breve, breve, normal, detallada) o por voz: «responde más corto», «al grano», «respuestas normales», «responde con más detalle». Los textos que usted pida expresamente (cartas, informes, mensajes, traducciones) se entregan completos.
- **Dictado por voz** (ya existía; ahora con pausa). Diga «Jinsen, dicta» (o «modo dictado», «dicta en el bloc de notas», «dicta un mensaje para Ana») y hable: se escribe en la ventana activa. Comandos durante el dictado: «nueva línea», «nuevo párrafo», «deshaz», «borra la última palabra», «negrita», «título uno», «lista con viñetas», «guarda», y con la puntuación hablada activada «coma», «punto», «abre interrogación»… **Nuevo:** «pausa el dictado» (oye pero no escribe, ideal para hablar con otra persona) y «reanuda el dictado» o «sigue dictando». «Fin del dictado» termina. JINSEN nunca escribe en su propia ventana ni en terminales.

## 23. Desinstalar

*Configuración de Windows → Aplicaciones → JINSEN → Desinstalar.* Se le preguntará si desea borrar también sus datos. Para eliminar la clave de API: *Administrador de credenciales → Credenciales de Windows → «JINSEN»*.
