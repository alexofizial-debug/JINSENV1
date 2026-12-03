"""Renderizador del núcleo luminoso, sin dependencias de Qt. Cinco estilos y varios colores.

Dibuja con mezcla aditiva sobre un búfer float (numpy) y devuelve una imagen RGB; es lo bastante
ligero para correr a 24-30 fps en CPU. Los estilos comparten el estado (giro, brillo, amplitud de
voz, ondas expansivas y "cometas" al procesar); cada uno solo decide cómo dibujar las partículas.
"""
from __future__ import annotations

import colorsys
import math

import numpy as np

RN = 520                      # puntos por cinta (estilo esfera)
COL = {"red": (255, 48, 64), "blue": (40, 150, 255), "cyan": (30, 222, 235), "green": (46, 230, 120),
       "purple": (165, 95, 255), "pink": (255, 85, 175), "orange": (255, 120, 30), "gold": (240, 205, 80),
       "white": (225, 236, 255), "amber": (255, 176, 32)}      # amber = color de error; "rainbow" cambia con el tiempo
COLOR_NAMES = {"red": "Rojo", "blue": "Azul eléctrico", "cyan": "Cian", "green": "Verde", "purple": "Violeta",
               "pink": "Rosado", "orange": "Naranjo", "gold": "Dorado", "white": "Blanco hielo", "rainbow": "Arcoíris"}
STYLE_NAMES = {"sphere": "Esfera de puntos", "orbits": "Órbitas (átomo)", "galaxy": "Galaxia",
               "waves": "Ondas (ecualizador)", "network": "Red neuronal"}
# estado: (velocidad de giro, brillo)
PR = {"idle": (.12, .35), "listening": (.28, .8), "processing": (1.5, .65), "speaking": (.4, .95), "error": (.1, .7)}


class CoreRenderer:
    def __init__(self, n: int = 360, seed: int = 7):
        self.n = n
        rng = np.random.default_rng(seed)
        # --- esfera de puntos
        N = 850
        i = np.arange(N)
        y = 1 - 2 * (i + .5) / N
        r = np.sqrt(1 - y * y)
        a = i * 2.39996
        self.px, self.py, self.pz = np.cos(a) * r, y, np.sin(a) * r
        self.idx = i
        D = 150
        self.d_a, self.d_r = rng.random(D) * 6.283, 1.12 + rng.random(D) * .8
        self.d_v, self.d_o = .02 + rng.random(D) * .05, rng.random(D) * 6.283
        self.rib = [dict(sp=(.5 + k * .23) * (-1 if k % 2 else 1), ph=k * 2.1, L=1.5 + k * .5, rad=1.03 + k * .028,
                         w=.035 + k * .01, r=rng.random(RN) - .5) for k in range(3)]
        # --- galaxia
        G = 1500
        self.g_u = rng.random(G) ** .62
        self.g_arm = rng.integers(0, 3, G) * 2.094
        self.g_jit = rng.normal(0, 1, G)
        self.g_tw = rng.random(G) * 6.28
        # --- órbitas: núcleo de puntos
        v = rng.normal(size=(140, 3)); v /= np.linalg.norm(v, axis=1)[:, None]
        self.nuc = v * (.16 * rng.random(140) ** (1 / 3))[:, None]
        # --- red neuronal: nodos sobre una esfera y sus 3 vecinos más cercanos
        NN = 58
        j = np.arange(NN); yy_ = 1 - 2 * (j + .5) / NN; rr_ = np.sqrt(1 - yy_ * yy_); aa = j * 2.39996
        self.nx = np.stack([np.cos(aa) * rr_, yy_, np.sin(aa) * rr_], axis=1)
        d = np.linalg.norm(self.nx[:, None] - self.nx[None], axis=2)
        np.fill_diagonal(d, 9)
        pairs = {tuple(sorted((a_, int(b_)))) for a_ in range(NN) for b_ in np.argsort(d[a_])[:3]}
        self.edges = np.array(sorted(pairs))
        # --- ondas (ecualizador)
        self.bars = np.zeros(96)
        # --- fondo luminoso
        yy, xx = np.mgrid[0:n, 0:n]
        self.Rr0 = n * .31
        dist = np.hypot(xx - n / 2 + .5, yy - n / 2 + .5) / self.Rr0
        self.glow_map = np.clip((1.8 - dist) / 1.2, 0, 1).astype(np.float32) ** 1.2
        # --- estado animado
        self.style = "sphere"
        self.state = "idle"
        self.accent = "red"
        self.spin, self.glow, self.amp, self.th, self.ca = .12, .35, 0., 0., 0.
        self.cc = np.array(COL["red"], dtype=np.float32)
        self.ripples: list = []
        self.last_rip, self.prev_amp = 0., 0.
        self.mx = self.my = self.tx = self.ty = 0.
        self.level = 0.            # nivel de audio actual (0..1) lo fija quien use el renderizador
        self.reduce = False
        self.t_last = 0.
        self._pts: list = []

    # ------------------------------------------------------------------ utilidades de dibujo
    def _splat(self, x, y, col, inten):
        """Acumula puntos (reparto bilineal); se dibujan todos juntos en _flush."""
        x = np.asarray(x, dtype=np.float32)
        col = np.asarray(col, dtype=np.float32) / 255.0
        if col.ndim == 1:
            col = np.broadcast_to(col, (len(x), 3))
        inten = np.broadcast_to(np.asarray(inten, dtype=np.float32), x.shape)
        self._pts.append((x, np.asarray(y, dtype=np.float32), col, inten))

    def _flush(self, fb):
        n = self.n
        x = np.concatenate([p[0] for p in self._pts])
        y = np.concatenate([p[1] for p in self._pts])
        col = np.concatenate([p[2] for p in self._pts])
        inten = np.concatenate([p[3] for p in self._pts])
        self._pts = []
        x0, y0 = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
        fx, fy = x - x0, y - y0
        flats, ws, cols = [], [], []
        for dx, dy, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
            xi, yi = x0 + dx, y0 + dy
            ok = (xi >= 0) & (xi < n) & (yi >= 0) & (yi < n)
            flats.append(yi[ok] * n + xi[ok])
            ws.append((w * inten)[ok])
            cols.append(col[ok])
        flat, w, col = np.concatenate(flats), np.concatenate(ws), np.concatenate(cols)
        for c in range(3):
            fb[..., c] += np.bincount(flat, weights=w * col[:, c], minlength=n * n).reshape(n, n)

    # ------------------------------------------------------------------ animación
    def step(self, t: float, state: str, level: float, accent: str) -> None:
        dt = min(.05, max(0., t - self.t_last)) if self.t_last else .033
        self.t_last = t
        k = lambda v: 1 - (1 - v) ** (dt * 60)
        self.state, self.accent = state, accent
        tsp, tg = PR[state]
        self.spin += (tsp - self.spin) * k(.04)
        self.glow += (tg - self.glow) * k(.05)
        ta = level if state in ("listening", "speaking") else (.25 if state == "processing" else 0.)
        self.amp += (ta - self.amp) * k(.45 if state == "speaking" else .2)
        if self.reduce:
            self.amp *= .3
        self.th += self.spin * dt * (.3 if self.reduce else 1)
        self.tx += ((0 if self.reduce else self.mx) * .35 - self.tx) * k(.04)
        self.ty += ((0 if self.reduce else self.my) * .18 - self.ty) * k(.04)
        self.ca += ((1. if state == "processing" else 0.) - self.ca) * k(.07)
        if state == "error":
            tgt = np.array(COL["amber"], dtype=np.float32)
        elif accent == "rainbow":
            tgt = np.array(colorsys.hsv_to_rgb((t * .045) % 1, .78, 1.0), dtype=np.float32) * 255
        else:
            tgt = np.array(COL.get(accent, COL["red"]), dtype=np.float32)
        self.cc += (tgt - self.cc) * k(.06)

    def render(self, t: float) -> np.ndarray:
        """Devuelve float32 (n, n, 3) en 0..1 (puede exceder 1; se recorta al convertir)."""
        n, m = self.n, self.n / 2
        sc = n / 440.0
        c, amp, glow = self.cc, self.amp, self.glow
        ge = min(1., glow + (amp * .4 if self.state in ("speaking", "listening") else 0))
        Rr = self.Rr0 * (1 + .012 * math.sin(t * .9) + amp * .03)
        fb = np.zeros((n, n, 3), np.float32)
        self._pts = []
        fb += (self.glow_map * (.14 * ge))[..., None] * (c / 255.0)
        getattr(self, "_draw_" + self.style, self._draw_sphere)(t, m, Rr, c, ge, amp, sc)
        # ondas que se expanden al escuchar/hablar (comunes a todos los estilos)
        if ((self.state == "listening" and self.level > .18) or
                (self.state == "speaking" and amp > .75 and self.prev_amp <= .75)) and t - self.last_rip > .22:
            self.ripples.append((t, min(1., amp + .3)))
            self.last_rip = t
        self.prev_amp = amp
        ang = np.linspace(0, 2 * np.pi, 900, endpoint=False)
        self.ripples = [q for q in self.ripples if t - q[0] < 1.4]
        for t0, s in self.ripples:
            u = (t - t0) / 1.4
            r = Rr * (1.06 + u * .6)
            self._splat(m + np.cos(ang) * r, m + np.sin(ang) * r, c, (1 - u) * .35 * s * 1.2 * sc)
        # "cometas" orbitando mientras procesa (comunes)
        if self.ca > .02:
            kq = np.arange(18)
            for i in range(3):
                rot = i * 1.05
                a = t * (2.2 + i * .4) + i * 2.1 - kq * .075
                ex, ey = np.cos(a) * Rr * 1.2, np.sin(a) * Rr * (.42 + .1 * i)
                x = ex * math.cos(rot) - ey * math.sin(rot)
                y = ex * math.sin(rot) + ey * math.cos(rot)
                ff = 1 - kq / 18
                self._splat(m + x, m + y, c, .8 * ff * ff * self.ca * (1 + 2.2 * ff) * sc)
        self._flush(fb)
        return fb

    # ================================================================== estilos
    def _draw_sphere(self, t, m, Rr, c, ge, amp, sc):
        """Esfera de puntos con cintas luminosas en el borde."""
        rr = Rr * (self.d_r + ((t * self.d_v) % .5)) * (1 + amp * .12)          # polvo
        a = self.d_a + t * self.d_v * .4
        al = (.1 + .35 * np.sin(t * 1.4 + self.d_o) ** 2) * (.5 + ge * .6)
        self._splat(m + np.cos(a) * rr, m + np.sin(a) * rr, c, al * 2.4 * sc)
        ct, st = math.cos(self.th + self.tx), math.sin(self.th + self.tx)
        tl = .45 + self.ty
        tc, ts2 = math.cos(tl), math.sin(tl)
        ws = math.sin(t * (2.4 if self.state == "processing" else .7)) * .95
        x1 = self.px * ct + self.pz * st
        z1 = -self.px * st + self.pz * ct
        y2 = self.py * tc - z1 * ts2
        z2 = self.py * ts2 + z1 * tc
        kk = 1 + amp * .07 + amp * .05 * np.sin(self.py * 9 + t * 6)
        dep = (z2 + 1) / 2
        al = ((.06 + .7 * dep * dep * ge) * (.75 + .25 * np.sin(t * 2 + self.idx)) +
              .5 * dep * np.exp(-((self.py - ws) ** 2) * 18) * ge)
        self._splat(m + x1 * Rr * kk, m + y2 * Rr * kk, c, al * (.5 + dep * 1.3) * sc * 4.2)
        for rb in self.rib:                                                        # cintas
            sg = 1 if rb["sp"] > 0 else -1
            L = rb["L"] * (1 + .25 * math.sin(t * .8 + rb["ph"]) + amp * .4)
            u = np.arange(RN) / RN
            tp = np.sin(np.pi * u)
            ang = t * rb["sp"] + rb["ph"] + sg * u * L
            f = (u if sg > 0 else 1 - u) ** 5
            w = 1 + amp * (.05 * np.sin(7 * ang + t * 3) + .05)
            r = Rr * rb["rad"] * w + rb["r"] * rb["w"] * tp * Rr * (1 + amp)
            colr = np.stack([c[0] + (255 - c[0]) * f * .85, c[1] + (255 - c[1]) * f * .85,
                             c[2] + (255 - c[2]) * f * .8], axis=1)
            alpha = (.18 + .6 * tp + .3 * f) * min(1., ge + .25)
            self._splat(m + np.cos(ang) * r, m + np.sin(ang) * r, colr, alpha * (1 + tp * 1.3) * sc * 2.4)
        ang = np.linspace(0, 2 * np.pi, 900, endpoint=False)                       # aros finos
        for kq in range(3):
            w = 1 + amp * (.05 * np.sin(7 * ang + t * (3 + kq)) + .03 * np.sin(13 * ang - t * 4) + .05)
            r = Rr * (1.01 + .014 * kq) * w
            self._splat(m + np.cos(ang) * r, m + np.sin(ang) * r, c, (.34 - .08 * kq) * min(1., ge + .2) * 1.5 * sc)

    def _draw_orbits(self, t, m, Rr, c, ge, amp, sc):
        """Átomo: tres órbitas inclinadas con electrones y un núcleo de puntos."""
        ang = np.linspace(0, 2 * np.pi, 420, endpoint=False)
        for k in range(3):
            rot = self.th * (.5 + .25 * k) + k * 2.094
            a_ = Rr * (1.04 + .03 * k) * (1 + amp * .05 * math.sin(t * 5 + k))
            b_ = a_ * (.30 + .12 * k + .07 * math.sin(t * .5 + k))
            ex, ey = np.cos(ang) * a_, np.sin(ang) * b_
            x = ex * math.cos(rot) - ey * math.sin(rot)
            y = ex * math.sin(rot) + ey * math.cos(rot)
            self._splat(m + x, m + y, c, (.36 + .15 * ge) * sc * 1.6)
            sgn = -1 if k % 2 else 1
            for e in range(2):                                                      # electrones con estela
                ph = sgn * (t * (1.1 + .4 * k + amp * 2.2) + e * math.pi) - sgn * np.arange(16) * .07
                exx, eyy = np.cos(ph) * a_, np.sin(ph) * b_
                f = 1 - np.arange(16) / 16
                colr = np.stack([c[0] + (255 - c[0]) * f * .9, c[1] + (255 - c[1]) * f * .9, c[2] + (255 - c[2]) * f * .9], axis=1)
                self._splat(m + exx * math.cos(rot) - eyy * math.sin(rot), m + exx * math.sin(rot) + eyy * math.cos(rot),
                            colr, (f ** 2) * (2.2 + amp * 3) * sc * 2.6)
        ct, st = math.cos(self.th * 1.6), math.sin(self.th * 1.6)                  # núcleo
        x = self.nuc[:, 0] * ct + self.nuc[:, 2] * st
        z = -self.nuc[:, 0] * st + self.nuc[:, 2] * ct
        pul = 1 + amp * .8 + .08 * math.sin(t * 3)
        self._splat(m + x * Rr * pul, m + self.nuc[:, 1] * Rr * pul, c, (.7 + .5 * (z + .2)) * (.6 + ge) * sc * 3.4)
        rr = Rr * .2 * (1 + amp * .6)
        self._splat(m + np.cos(ang) * rr, m + np.sin(ang) * rr, c, (.25 + amp * .4) * sc * 1.4)

    def _draw_galaxy(self, t, m, Rr, c, ge, amp, sc):
        """Galaxia espiral con rotación diferencial: el centro gira más rápido que los bordes."""
        u = self.g_u
        theta = self.g_arm + u * 5.2 + self.g_jit * (.14 * (1 - .5 * u)) + self.th * (1.35 - u) * 1.1
        rad = Rr * (.06 + 1.08 * u) * (1 + amp * .14 * np.sin(u * 9 - t * 4))
        tilt = .52 + .06 * math.sin(t * .3) + self.ty * .4
        x, y = np.cos(theta) * rad, np.sin(theta) * rad * tilt
        rot = .35 + self.tx * .8
        xr, yr = x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot)
        tw = .55 + .45 * np.sin(t * 2.2 + self.g_tw)
        al = (.12 + .85 * (1 - u) ** 1.6) * tw * (.45 + ge * .8)
        self._splat(m + xr, m + yr, c, al * 4.4 * sc)
        k = np.linspace(0, 2 * np.pi, 120, endpoint=False)                         # bulbo central brillante
        rb = Rr * .12 * (1 + amp * .9)
        for q in (1.0, .6):
            self._splat(m + np.cos(k) * rb * q * 1.3, m + np.sin(k) * rb * q * .7, c, (.5 + amp) * (.4 + ge) * sc * 1.8)

    def _draw_waves(self, t, m, Rr, c, ge, amp, sc):
        """Anillo ecualizador: barras radiales que laten con el volumen de la voz."""
        NB = len(self.bars)
        i = np.arange(NB)
        base = .35 + .65 * np.abs(np.sin(i * .33 + t * 2.1) * np.sin(i * .11 - t * 1.3) + .3 * np.sin(i * .9 + t * 4.7))
        boost = .10 + amp * 1.05 + (.22 if self.state == "processing" else 0)
        self.bars = self.bars * .55 + (base * boost) * .45
        ang = i / NB * 2 * np.pi + self.th * .2
        r0 = Rr * .62
        s = np.linspace(0, 1, 8)[:, None]
        r = r0 + s * Rr * .50 * self.bars[None, :]
        al = (.35 + .75 * s) * (.35 + ge)
        colr = np.stack([c[0] + (255 - c[0]) * s * .6 * np.ones_like(r), c[1] + (255 - c[1]) * s * .6 * np.ones_like(r),
                         c[2] + (255 - c[2]) * s * .6 * np.ones_like(r)], axis=-1).reshape(-1, 3)
        self._splat((m + np.cos(ang)[None, :] * r).ravel(), (m + np.sin(ang)[None, :] * r).ravel(), colr, (al * np.ones_like(r)).ravel() * sc * 2.6)
        k = np.linspace(0, 2 * np.pi, 640, endpoint=False)
        self._splat(m + np.cos(k) * r0, m + np.sin(k) * r0, c, (.5 + .3 * ge) * sc * 1.6)
        ro = Rr * (1.12 + .03 * math.sin(t * 1.4) + amp * .08)
        self._splat(m + np.cos(k) * ro, m + np.sin(k) * ro, c, .3 * sc * 1.5)
        rc = Rr * .16 * (1 + amp * 1.3 + .1 * math.sin(t * 3))                      # pulso central
        for q in (1.0, .66, .33):
            self._splat(m + np.cos(k[::3]) * rc * q, m + np.sin(k[::3]) * rc * q, c, (.9 - q * .4) * (.5 + ge) * sc * 2.4)

    def _draw_network(self, t, m, Rr, c, ge, amp, sc):
        """Red neuronal: nodos conectados que giran en 3D, con pulsos de luz viajando por las conexiones."""
        ct, st = math.cos(self.th + self.tx), math.sin(self.th + self.tx)
        tl = .35 + self.ty
        tc, ts2 = math.cos(tl), math.sin(tl)
        P = self.nx * (1 + amp * .06 * np.sin(self.nx[:, 1:2] * 7 + t * 5))
        x1 = P[:, 0] * ct + P[:, 2] * st
        z1 = -P[:, 0] * st + P[:, 2] * ct
        y2 = P[:, 1] * tc - z1 * ts2
        z2 = P[:, 1] * ts2 + z1 * tc
        X, Y, Z = m + x1 * Rr * .92, m + y2 * Rr * .92, (z2 + 1) / 2
        a, b = self.edges[:, 0], self.edges[:, 1]
        s = np.linspace(0, 1, 10)[:, None]
        ex, ey = X[a] * (1 - s) + X[b] * s, Y[a] * (1 - s) + Y[b] * s
        ez = Z[a] * (1 - s) + Z[b] * s
        self._splat(ex.ravel(), ey.ravel(), c, ((.07 + .42 * ez) * (.4 + ge) * sc * 1.7).ravel())
        speed = .55 + amp * 2.2 + (1.4 if self.state == "processing" else 0)
        sel = np.arange(0, len(a), 3)                                                # pulsos viajeros
        pos = ((t * speed + sel * .377) % 1.0)
        px = X[a[sel]] * (1 - pos) + X[b[sel]] * pos
        py = Y[a[sel]] * (1 - pos) + Y[b[sel]] * pos
        pz = Z[a[sel]] * (1 - pos) + Z[b[sel]] * pos
        white = np.stack([c[0] + (255 - c[0]) * .85, c[1] + (255 - c[1]) * .85, c[2] + (255 - c[2]) * .85]) * np.ones((len(sel), 1))
        self._splat(px, py, white, (.9 + 1.8 * pz) * (.4 + ge) * sc * 2.6)
        self._splat(X, Y, c, (.5 + 2.6 * Z * Z) * (.5 + ge * .9) * sc * (2.8 + amp * 2))      # nodos

    @staticmethod
    def to_bgra(fb: np.ndarray) -> np.ndarray:
        img = (np.clip(fb, 0, 1) * 255).astype(np.uint8)
        out = np.empty(img.shape[:2] + (4,), np.uint8)
        out[..., 0], out[..., 1], out[..., 2], out[..., 3] = img[..., 2], img[..., 1], img[..., 0], 255
        return out

    @staticmethod
    def bloom(fb: np.ndarray, f: int = 4) -> np.ndarray:
        n = fb.shape[0] // f * f
        small = fb[:n, :n].reshape(n // f, f, n // f, f, 3).mean(axis=(1, 3))
        return CoreRenderer.to_bgra(small * 2.6)
