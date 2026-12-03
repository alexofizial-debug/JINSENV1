"""Widget que muestra el núcleo luminoso animado."""
from __future__ import annotations

import time

from PySide6.QtCore import QRectF, QTimer
from PySide6.QtGui import QColor, QCursor, QImage, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from .core_render import CoreRenderer


class CoreWidget(QWidget):
    def __init__(self, res: int = 320, parent=None):
        super().__init__(parent)
        self.r = CoreRenderer(res)
        self.state, self.level, self.accent, self.style = "idle", 0.0, "red", "sphere"
        self.light = False
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(180, 180)
        self._t0 = time.perf_counter()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._buf = None

    # --- API pública
    def set_state(self, state: str) -> None:
        self.state = state
        self._retime()

    def set_level(self, level: float) -> None:
        self.level += (max(0.0, min(1.0, level)) - self.level) * 0.6
        self.r.level = self.level

    def set_accent(self, name: str) -> None:
        self.accent = name

    def set_style(self, name: str) -> None:
        self.style = name

    def set_light(self, on: bool) -> None:
        """En tema claro el núcleo (mezcla aditiva) se dibuja sobre un panel oscuro para seguir viéndose."""
        self.light = on
        self.update()

    def set_reduce(self, on: bool) -> None:
        self.r.reduce = on
        self._retime()

    def _retime(self) -> None:
        if self.isVisible():
            self._timer.start(100 if self.r.reduce else (42 if self.state == "idle" else 33))

    def showEvent(self, e):
        self._retime()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()                         # sin animar cuando está oculto: 0 % de CPU
        super().hideEvent(e)

    def paintEvent(self, e):
        t = time.perf_counter() - self._t0
        win = self.window()
        if win.isActiveWindow():
            p = win.mapFromGlobal(QCursor.pos())
            self.r.mx = max(-1.0, min(1.0, p.x() / max(1, win.width()) * 2 - 1))
            self.r.my = max(-1.0, min(1.0, p.y() / max(1, win.height()) * 2 - 1))
        self.r.style = self.style
        self.r.step(t, self.state, self.level if self.state != "speaking" else self.level, self.accent)
        fb = self.r.render(t)
        n = self.r.n
        self._buf = self.r.to_bgra(fb)
        img = QImage(self._buf.data, n, n, n * 4, QImage.Format_RGB32)
        bn = fb.shape[0] // 4
        bloom_buf = self.r.bloom(fb)
        bloom = QImage(bloom_buf.data, bn, bn, bn * 4, QImage.Format_RGB32)
        side = min(self.width(), self.height())
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        p = QPainter(self)
        if self.light:
            p.fillRect(self.rect(), QColor("#0d0e12"))
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        p.drawImage(rect, img)
        p.setOpacity(0.6)
        p.drawImage(rect, bloom)
        p.end()
