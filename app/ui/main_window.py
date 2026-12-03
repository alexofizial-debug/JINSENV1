"""Ventana principal: núcleo central, zona de conversación mínima y cinco controles."""
from __future__ import annotations

import math
import sys
import time

from PySide6.QtCore import QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QRadialGradient, QShortcut
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from . import theme
from .core_widget import CoreWidget

STATE_LABEL = {"idle": "En espera", "listening": "Escuchando", "processing": "Procesando",
               "speaking": "Hablando", "error": "Error"}


class Background(QWidget):
    def paintEvent(self, e):
        p = QPainter(self)
        g = QRadialGradient(QPointF(self.width() * .5, self.height() * .35), max(self.width(), self.height()) * .7)
        g.setColorAt(0, QColor(theme.PAL["bg2"]))
        g.setColorAt(1, QColor(theme.PAL["bg"]))
        p.fillRect(self.rect(), g)


class MicDot(QWidget):
    """Indicador permanente de micrófono activo (punto que palpita + texto)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.color = QColor("#ff3040")
        self.setFixedSize(160, 22)
        self._t = QTimer(self, interval=60, timeout=self.update)
        self.hide()

    def set_color(self, c: str) -> None:
        self.color = QColor(c)

    def showEvent(self, e):
        self._t.start()

    def hideEvent(self, e):
        self._t.stop()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        a = .35 + .65 * (.5 + .5 * math.sin(time.time() * 4.5))
        c = QColor(self.color); c.setAlphaF(a)
        p.setBrush(c); p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(8, 11), 4.5, 4.5)
        p.setPen(self.color)
        f = QFont(self.font()); f.setPixelSize(13); p.setFont(f)
        p.drawText(22, 16, "Micrófono activo")


class IconButton(QPushButton):
    def __init__(self, icon: str, tip: str, checkable=False):
        super().__init__()
        self.icon_name = icon
        self.setObjectName("icon")
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCheckable(checkable)
        self.setIconSize(QSize(21, 21))
        self.setCursor(Qt.PointingHandCursor)
        self.toggled.connect(lambda _: self.recolor())
        self._acc = theme.ACCENTS["red"]
        self.recolor()

    def recolor(self, acc: str | None = None) -> None:
        self._acc = acc or self._acc
        self.setIcon(theme.svg_icon(self.icon_name, self._acc if (self.isChecked() or self.property("stop")) else theme.TXT))


class MainWindow(QMainWindow):
    send_text = Signal(str)
    mic_clicked = Signal()
    wake_clicked = Signal()
    settings_clicked = Signal()
    history_clicked = Signal()
    quit_clicked = Signal()
    stop_clicked = Signal()
    confirm_answer = Signal(bool)
    pin_submitted = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("JINSEN")
        self.setMinimumSize(460, 700)
        self.resize(520, 800)
        self._label, self._accname = "En espera", "red"
        bg = Background()
        self.setCentralWidget(bg)
        root = QVBoxLayout(bg)
        root.setContentsMargins(18, 14, 18, 18)
        root.setSpacing(8)

        self.core = CoreWidget(320)
        root.addWidget(self.core, 5)

        title = QLabel("JINSEN")
        f = QFont("Segoe UI Light", 26); f.setWeight(QFont.Light); f.setLetterSpacing(QFont.AbsoluteSpacing, 10)
        title.setFont(f); title.setAlignment(Qt.AlignCenter)
        sub = QLabel("Asistente personal inteligente"); sub.setObjectName("muted"); sub.setAlignment(Qt.AlignCenter)
        root.addWidget(title); root.addWidget(sub)

        col = QWidget(); col.setMaximumWidth(560)
        cl = QVBoxLayout(col); cl.setContentsMargins(0, 8, 0, 0); cl.setSpacing(6)
        self.user_lbl = QLabel(""); self.user_lbl.setObjectName("muted"); self.user_lbl.setAlignment(Qt.AlignCenter)
        self.user_lbl.setWordWrap(True)
        self.heard_lbl = QLabel(""); self.heard_lbl.setAlignment(Qt.AlignCenter); self.heard_lbl.setWordWrap(True)
        self.heard_lbl.hide()
        self.ans_lbl = QLabel(""); self.ans_lbl.setWordWrap(True); self.ans_lbl.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.ans_lbl.setStyleSheet(f"font-size:{theme.px(17)}px;"); self.ans_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setWidget(self.ans_lbl)
        self.scroll.viewport().setAutoFillBackground(False); self.ans_lbl.setAutoFillBackground(False)
        self.scroll.setStyleSheet('QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }')
        self.scroll.setMinimumHeight(70); self.scroll.setMaximumHeight(170)
        self.status = QLabel("En espera"); self.status.setObjectName("status"); self.status.setAlignment(Qt.AlignCenter)
        cl.addWidget(self.user_lbl); cl.addWidget(self.heard_lbl); cl.addWidget(self.scroll); cl.addWidget(self.status)

        # confirmación inline
        self.confirm_box = QWidget(); cb = QVBoxLayout(self.confirm_box); cb.setContentsMargins(0, 4, 0, 4)
        self.confirm_lbl = QLabel(""); self.confirm_lbl.setWordWrap(True); self.confirm_lbl.setAlignment(Qt.AlignCenter)
        self.confirm_hint = QLabel(""); self.confirm_hint.setObjectName("muted"); self.confirm_hint.setAlignment(Qt.AlignCenter)
        br = QHBoxLayout(); br.addStretch()
        self.btn_no = QPushButton("Cancelar"); self.btn_yes = QPushButton("Confirmar"); self.btn_yes.setObjectName("primary")
        br.addWidget(self.btn_no); br.addWidget(self.btn_yes); br.addStretch()
        cb.addWidget(self.confirm_lbl); cb.addLayout(br); cb.addWidget(self.confirm_hint)
        self.confirm_box.hide()
        cl.addWidget(self.confirm_box)
        self.pin_edit = QLineEdit(); self.pin_edit.setEchoMode(QLineEdit.Password); self.pin_edit.setPlaceholderText("PIN")
        self.pin_edit.setMaximumWidth(160); self.pin_edit.hide(); self._pin_mode = False
        cb.insertWidget(1, self.pin_edit, 0, Qt.AlignHCenter)
        self.pin_edit.returnPressed.connect(self._yes)
        self.btn_yes.clicked.connect(self._yes)
        self.btn_no.clicked.connect(lambda: self.confirm_answer.emit(False))

        row = QHBoxLayout()
        self.input = QLineEdit(); self.input.setPlaceholderText("Escriba una instrucción…")
        send = QPushButton("Enviar"); send.setObjectName("primary")
        row.addWidget(self.input); row.addWidget(send)
        cl.addLayout(row)
        send.clicked.connect(self._submit); self.input.returnPressed.connect(self._submit)

        wrap = QHBoxLayout(); wrap.addStretch(); wrap.addWidget(col, 1); wrap.addStretch()
        root.addLayout(wrap)

        bar = QHBoxLayout(); bar.setSpacing(10); bar.addStretch()
        self.b_mic = IconButton("mic", "Micrófono (Ctrl+Espacio)", True)
        self.b_wake = IconButton("wake", "Activación por palabra clave", True)
        self.b_set = IconButton("settings", "Configuración")
        self.b_hist = IconButton("history", "Historial")
        self.b_quit = IconButton("power", "Detener todo y salir")
        self.b_stop = IconButton("stop", "Detener (Esc o Ctrl+Alt+Esc)")
        self.b_stop.setProperty("stop", True); self.b_stop.recolor(); self.b_stop.hide()
        for b in (self.b_stop, self.b_mic, self.b_wake, self.b_set, self.b_hist, self.b_quit):
            bar.addWidget(b)
        bar.addStretch()
        root.addLayout(bar)

        self.dot = MicDot(bg); self.dot.move(16, 12)
        self.b_mic.clicked.connect(self.mic_clicked); self.b_wake.clicked.connect(self.wake_clicked)
        self.b_set.clicked.connect(self.settings_clicked); self.b_hist.clicked.connect(self.history_clicked)
        self.b_quit.clicked.connect(self.quit_clicked); self.b_stop.clicked.connect(self.stop_clicked)
        QShortcut(QKeySequence("Ctrl+Space"), self, activated=self.mic_clicked.emit)
        QShortcut(QKeySequence("Esc"), self, activated=self.stop_clicked.emit)
        self._notice_t = QTimer(self, singleShot=True, timeout=lambda: self.status.setText(self._label))

    def apply_accessibility(self, light: bool, reduce: bool) -> None:
        self.core.set_light(light); self.core.set_reduce(reduce)
        self.centralWidget().update()

    def set_pin_mode(self) -> None:
        self._pin_mode = True

    def _yes(self) -> None:
        if self._pin_mode:
            pin, _ = self.pin_edit.text(), self.pin_edit.clear()
            self.pin_submitted.emit(pin)
        else:
            self.confirm_answer.emit(True)

    def pin_failed(self, left: int) -> None:
        self.confirm_hint.setText(f"PIN incorrecto. Intentos restantes: {left}." if left else "Acción cancelada.")

    # ------------------------------------------------------------------ API
    def _submit(self):
        t = self.input.text().strip()
        self.input.clear()
        if t:
            self.send_text.emit(t)

    def set_state(self, state: str, label: str = "") -> None:
        self._label = label or STATE_LABEL.get(state, state)
        self.status.setText(self._label)
        self.core.set_state(state)

    def notice(self, text: str, ms: int = 3500) -> None:
        self.status.setText(text)
        self._notice_t.start(ms)

    def set_user(self, t: str) -> None:
        self.user_lbl.setText(t)

    def set_heard(self, text: str, verdict: str) -> None:
        """Muestra lo que JINSEN entendió y qué hizo con ello (para saber si falló el oído o la lógica)."""
        ok = verdict in ("orden", "dictado", "respuesta")
        color = theme.PAL["muted"] if ok else "#c9a24a"
        t = text if len(text) < 140 else text[:137] + "…"
        self.heard_lbl.setStyleSheet(f"font-size:{theme.px(12)}px; color:{color};")
        self.heard_lbl.setText(f"Escuché: «{t}» · {verdict}")
        self.heard_lbl.show()

    def set_heard_visible(self, on: bool) -> None:
        if not on:
            self.heard_lbl.hide()

    def set_assistant(self, t: str) -> None:
        self.ans_lbl.setText(t)
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))

    def set_level(self, v: float) -> None:
        self.core.set_level(v)

    def set_mic(self, on: bool) -> None:
        self.b_mic.setChecked(on); self.dot.setVisible(on); self.dot.raise_()

    def set_wake(self, on: bool) -> None:
        self.b_wake.setChecked(on)

    def set_busy(self, busy: bool) -> None:
        self.b_stop.setVisible(busy)

    def show_confirm(self, text: str, critical: bool, voice: bool) -> None:
        self.confirm_lbl.setText(text)
        hint = ("Diga «confirmo» o pulse Confirmar." if critical else "Diga «sí» o «no», o use los botones.") if voice \
            else "Use los botones para responder."
        if self._pin_mode:
            hint = "Escriba su PIN y pulse Confirmar."
        self.confirm_hint.setText(hint)
        self.pin_edit.setVisible(self._pin_mode)
        self.confirm_box.show()
        self.btn_yes.setFocus()

    def hide_confirm(self) -> None:
        self._pin_mode = False
        self.pin_edit.clear(); self.pin_edit.hide()
        self.confirm_box.hide()

    def apply_accent(self, name: str) -> None:
        self._accname = name
        acc = theme.accent(name)
        self.setStyleSheet(theme.stylesheet(acc))
        self.ans_lbl.setStyleSheet(f"font-size:{theme.px(17)}px;")
        self.core.set_accent(name)
        self.dot.set_color(acc)
        for b in (self.b_mic, self.b_wake, self.b_set, self.b_hist, self.b_quit, self.b_stop):
            b.recolor(acc)

    # cierre con la X: se oculta a la bandeja (la acción Salir cierra de verdad)
    def closeEvent(self, e):
        e.ignore()
        self.hide()

    def showEvent(self, e):
        super().showEvent(e)
        if sys.platform == "win32":                    # barra de título oscura
            try:
                import ctypes
                v = ctypes.c_int(1)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.winId()), 20, ctypes.byref(v), 4)
            except Exception:
                pass
