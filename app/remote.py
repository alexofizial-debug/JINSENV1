"""Control remoto desde el celular: una página web en su red local (sin instalar nada en el teléfono).

DESACTIVADO por defecto. Seguridad: token secreto obligatorio en cada petición (comparación en tiempo constante), límite de
peticiones por IP, bloqueo tras intentos fallidos, cuerpo máximo de 4 KB y sin cifrado (HTTP): úselo solo en una red de
confianza. Las acciones críticas siguen pidiendo confirmación en el PC (el teléfono no puede confirmarlas).
"""
from __future__ import annotations

import hmac
import json
import logging
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

log = logging.getLogger(__name__)
MAX_BODY = 4096
RATE = (30, 60)            # 30 peticiones por minuto y por IP
BLOCK = (10, 600)          # 10 fallos de token en 10 minutos => bloqueo de 10 minutos

PAGE = """<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>JINSEN</title><style>
body{margin:0;background:#0a0b0e;color:#e9ebef;font:17px system-ui,sans-serif;padding:18px;max-width:520px;margin:auto}
h1{font-weight:300;letter-spacing:.3em;text-align:center;color:#ff3040}#st{text-align:center;color:#8b919d;min-height:1.4em}
#ans{margin:14px 0;min-height:3em;text-align:center}input{width:100%;box-sizing:border-box;padding:14px;border-radius:12px;border:1px solid #252830;background:#14161b;color:#e9ebef;font-size:17px}
button{padding:13px 16px;margin:5px 4px;border-radius:12px;border:1px solid #252830;background:#14161b;color:#e9ebef;font-size:16px}
.p{background:#ff3040;border-color:#ff3040;color:#fff;width:100%;margin:8px 0}.r{border-color:#ff3040;color:#ff3040}.c{text-align:center}
</style><h1>JINSEN</h1><div id="st">conectando…</div><div id="ans"></div>
<input id="t" placeholder="Escriba una orden…" autocomplete="off"><button class="p" id="go">Enviar</button>
<div class="c"><button class="r" id="stop">Detener</button><button id="mic">Micrófono</button></div>
<div class="c" id="q"></div><script>
const T=new URLSearchParams(location.search).get('t')||'';const H={'X-Token':T,'Content-Type':'application/json'};
async function api(p,b){const r=await fetch(p,{method:b?'POST':'GET',headers:H,body:b?JSON.stringify(b):undefined});if(!r.ok)throw r.status;return r.json()}
async function poll(){try{const s=await api('/api/status');st.textContent=s.state+(s.mic?' · micrófono activo':' · micrófono apagado');ans.textContent=s.answer||''}catch(e){st.textContent=e==401?'token incorrecto':'sin conexión'}}
go.onclick=async()=>{const v=t.value.trim();if(!v)return;t.value='';try{await api('/api/say',{text:v})}catch(e){}poll()};
t.onkeydown=e=>{if(e.key=='Enter')go.onclick()};stop.onclick=()=>api('/api/stop',{}).then(poll);mic.onclick=()=>api('/api/mic',{}).then(poll);
['comencemos','pausa','siguiente canción','sube el volumen','baja el volumen','qué hora es'].forEach(x=>{const b=document.createElement('button');b.textContent=x;b.onclick=()=>api('/api/say',{text:x}).then(poll);q.appendChild(b)});
poll();setInterval(poll,2000)</script></html>"""


class RemoteServer:
    def __init__(self, token: str, say, stop, toggle_mic, status):
        self.token = token
        self.handlers = {"say": say, "stop": stop, "mic": toggle_mic, "status": status}
        self._srv: ThreadingHTTPServer | None = None
        self._hits: dict[str, deque] = defaultdict(deque)
        self._fails: dict[str, deque] = defaultdict(deque)
        self._blocked: dict[str, float] = {}
        self._lock = threading.Lock()

    @property
    def port(self) -> int:
        return self._srv.server_port if self._srv else 0

    def start(self, host: str = "0.0.0.0", port: int = 8780) -> int:
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(h, *a):  # noqa: N805
                pass

            def _send(h, code, body, ctype="application/json; charset=utf-8"):  # noqa: N805
                data = body if isinstance(body, bytes) else body.encode("utf-8")
                h.send_response(code)
                h.send_header("Content-Type", ctype)
                h.send_header("Content-Length", str(len(data)))
                h.send_header("Cache-Control", "no-store")
                h.send_header("X-Content-Type-Options", "nosniff")
                h.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")
                h.end_headers()
                h.wfile.write(data)

            def _auth(h) -> bool:  # noqa: N805
                ip = h.client_address[0]
                now = time.time()
                with outer._lock:
                    if outer._blocked.get(ip, 0) > now:
                        h._send(429, '{"error":"bloqueado temporalmente"}'); return False
                    q = outer._hits[ip]
                    while q and q[0] < now - RATE[1]:
                        q.popleft()
                    q.append(now)
                    if len(q) > RATE[0]:
                        h._send(429, '{"error":"demasiadas peticiones"}'); return False
                tok = h.headers.get("X-Token") or parse_qs(urlparse(h.path).query).get("t", [""])[0]
                if not (tok and hmac.compare_digest(tok.encode(), outer.token.encode())):
                    with outer._lock:
                        f = outer._fails[ip]
                        while f and f[0] < now - BLOCK[1]:
                            f.popleft()
                        f.append(now)
                        if len(f) >= BLOCK[0]:
                            outer._blocked[ip] = now + BLOCK[1]
                            log.warning("Control remoto: IP %s bloqueada por intentos fallidos", ip)
                    h._send(401, '{"error":"token incorrecto"}')
                    return False
                return True

            def do_GET(h):  # noqa: N805
                path = urlparse(h.path).path
                if path == "/":
                    if h._auth():
                        h._send(200, PAGE, "text/html; charset=utf-8")
                elif path == "/api/status":
                    if h._auth():
                        h._send(200, json.dumps(outer.handlers["status"](), ensure_ascii=False))
                else:
                    h._send(404, '{"error":"no existe"}')

            def do_POST(h):  # noqa: N805
                path = urlparse(h.path).path
                if path not in ("/api/say", "/api/stop", "/api/mic"):
                    h._send(404, '{"error":"no existe"}'); return
                n = int(h.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    h._send(413, '{"error":"cuerpo demasiado grande"}'); return
                if not h._auth():
                    return
                try:
                    body = json.loads(h.rfile.read(n) or b"{}")
                except ValueError:
                    h._send(400, '{"error":"JSON inválido"}'); return
                if path == "/api/say":
                    text = str(body.get("text", "")).strip()[:500]
                    if not text:
                        h._send(400, '{"error":"falta el texto"}'); return
                    outer.handlers["say"](text)
                elif path == "/api/stop":
                    outer.handlers["stop"]()
                else:
                    outer.handlers["mic"]()
                h._send(200, '{"ok":true}')

        self._srv = ThreadingHTTPServer((host, port), H)
        threading.Thread(target=self._srv.serve_forever, name="control-remoto", daemon=True).start()
        log.info("Control remoto activo en %s:%s", host, self._srv.server_port)
        return self._srv.server_port

    def stop(self) -> None:
        if self._srv:
            self._srv.shutdown()
            self._srv.server_close()
            self._srv = None


def lan_ip() -> str:
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
