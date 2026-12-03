"""Ventana flotante pequeña y discreta (siempre visible, arrastrable)."""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .core_widget import CoreWidget
from .main_window import IconButton, STATE_LABEL


class FloatingWindow(QWidget):
    mic_clicked = Signal()
    expand_clicked = Signal()
    moved = Signal(int, int)

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(250)
        v = QVBoxLayout(self); v.setContentsMargins(12, 10, 12, 10); v.setSpacing(4)
        self.core = CoreWidget(200); self.core.setFixedSize(150, 150)
        v.addWidget(self.core, 0, Qt.AlignHCenter)
        self.status = QLabel("En espera"); self.status.setObjectName("status"); self.status.setAlignment(Qt.AlignCenter)
        self.text = QLabel(""); self.text.setWordWrap(True); self.text.setAlignment(Qt.AlignCenter)
        self.text.setStyleSheet(f"font-size:{theme.px(12)}px;"); self.text.setMaximumHeight(62)
        v.addWidget(self.status); v.addWidget(self.text)
        h = QHBoxLayout(); h.setSpacing(6); h.addStretch()
        self.b_mic = IconButton("mic", "Micrófono", True); self.b_exp = IconButton("expand", "Abrir ventana principal")
        self.b_hide = IconButton("close", "Ocultar")
        for b in (self.b_mic, self.b_exp, self.b_hide):
            b.setStyleSheet("QPushButton#icon{min-width:34px;max-width:34px;min-height:34px;max-height:34px;border-radius:17px;}")
            b.setIconSize(b.iconSize() * 0.8)
            h.addWidget(b)
        h.addStretch(); v.addLayout(h)
        self.b_mic.clicked.connect(self.mic_clicked); self.b_exp.clicked.connect(self.expand_clicked)
        self.b_hide.clicked.connect(self.hide)
        self._drag: QPoint | None = None

    def set_state(self, state: str, label: str = "") -> None:
        self.status.setText(label or STATE_LABEL.get(state, state)); self.core.set_state(state)

    def apply_accent(self, name: str) -> None:
        acc = theme.accent(name)
        self.setStyleSheet(theme.stylesheet(acc)); self.core.set_accent(name)
        for b in (self.b_mic, self.b_exp, self.b_hide):
            b.recolor(acc)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        bg = QColor(theme.PAL["bg"]); bg.setAlpha(238)
        p.setBrush(bg); p.setPen(QPen(QColor(theme.LINE), 1))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 18, 18)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.moved.emit(self.x(), self.y())
