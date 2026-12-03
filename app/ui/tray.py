"""Icono de la bandeja del sistema con menú."""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ..config import resource_path


def app_icon() -> QIcon:
    return QIcon(str(resource_path("assets/jinsen.png")))


def make_icon(state: str, accent_hex: str, mic_on: bool = True, size: int = 64) -> QIcon:
    """Mini-visor del núcleo: el anillo cambia de brillo, forma y color según el estado (gris si el micrófono está apagado)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    c = QColor("#ffb020") if state == "error" else QColor(accent_hex) if mic_on else QColor("#6b7280")
    s = size
    p.setPen(Qt.NoPen); p.setBrush(QColor(12, 13, 17)); p.drawEllipse(2, 2, s - 4, s - 4)
    alpha = {"idle": .45, "listening": .95, "processing": .75, "speaking": 1.0, "error": 1.0}.get(state, .5)
    if state in ("speaking", "listening") and mic_on:
        g = QRadialGradient(QPointF(s / 2, s / 2), s * .42)
        g.setColorAt(0, QColor(c.red(), c.green(), c.blue(), int(190 if state == "speaking" else 90))); g.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(g); p.drawEllipse(6, 6, s - 12, s - 12)
    ring = QColor(c); ring.setAlphaF(alpha)
    p.setBrush(Qt.NoBrush); p.setPen(QPen(ring, s * .09))
    p.drawEllipse(int(s * .2), int(s * .2), int(s * .6), int(s * .6))
    if state == "listening" and mic_on:
        outer = QColor(c); outer.setAlphaF(.45); p.setPen(QPen(outer, s * .05)); p.drawEllipse(int(s * .1), int(s * .1), int(s * .8), int(s * .8))
    if state == "processing":
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 230)); p.drawEllipse(QPointF(s * .78, s * .5), s * .06, s * .06)
    if not mic_on:
        p.setPen(QPen(QColor("#e9ebef"), s * .07, Qt.SolidLine, Qt.RoundCap)); p.drawLine(int(s * .25), int(s * .75), int(s * .75), int(s * .25))
    p.end()
    return QIcon(pm)


STATE_TIP = {"idle": "En espera", "listening": "Escuchando", "processing": "Procesando", "speaking": "Hablando", "error": "Error"}


class Tray(QSystemTrayIcon):
    def __init__(self, parent=None):
        super().__init__(app_icon(), parent)
        self.setToolTip("JINSEN — Asistente personal inteligente")
        m = QMenu()
        self.a_show = QAction("Mostrar JINSEN", m)
        self.a_float = QAction("Ventana flotante", m)
        self.a_mic = QAction("Micrófono activo", m); self.a_mic.setCheckable(True)
        self.a_set = QAction("Configuración", m)
        self.a_stop = QAction("Detener todo", m)
        self.a_quit = QAction("Salir", m)
        for a in (self.a_show, self.a_float, self.a_mic):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_set, self.a_stop):
            m.addAction(a)
        m.addSeparator(); m.addAction(self.a_quit)
        self.setContextMenu(m)
        self._menu = m

    def set_look(self, state: str, accent_hex: str, mic_on: bool, label: str = "") -> None:
        self.setIcon(make_icon(state, accent_hex, mic_on))
        self.setToolTip(f"JINSEN — {label or STATE_TIP.get(state, state)}" + ("" if mic_on else " (micrófono apagado)"))
