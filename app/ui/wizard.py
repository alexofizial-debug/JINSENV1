"""Asistente de configuración inicial: nombre, clave de API, micrófono, voz y activación."""
from __future__ import annotations

import threading

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
                               QVBoxLayout, QWizard, QWizardPage)

from ..config import get_api_key, set_api_key
from ..voice.tts import VOICES


def _label(text: str) -> QLabel:
    l = QLabel(text); l.setWordWrap(True); return l


class Wizard(QWizard):
    _tested = Signal(str)

    def __init__(self, ctl, parent=None):
        super().__init__(parent)
        self.ctl, self.s = ctl, ctl.settings
        self.setWindowTitle("Configuración inicial — JINSEN"); self.setWizardStyle(QWizard.ClassicStyle); self.setObjectName("win")
        self.setButtonText(QWizard.NextButton, "Siguiente"); self.setButtonText(QWizard.BackButton, "Atrás")
        self.setButtonText(QWizard.FinishButton, "Finalizar"); self.setButtonText(QWizard.CancelButton, "Omitir")
        self.resize(560, 480)
        self._level = 0.0
        self._stream = None
        # 1 bienvenida
        p = QWizardPage(); p.setTitle("Bienvenido a JINSEN")
        v = QVBoxLayout(p); v.addWidget(_label("Voy a ayudarle a dejar todo listo en un minuto. ¿Cómo debo llamarle?"))
        self.e_name = QLineEdit(self.s.user_name); self.e_name.setPlaceholderText("Su nombre")
        v.addWidget(self.e_name); self.addPage(p)
        # 2 API
        p = QWizardPage(); p.setTitle("Inteligencia artificial (Anthropic)")
        v = QVBoxLayout(p)
        v.addWidget(_label("Pegue su clave de API de Anthropic (se obtiene en console.anthropic.com → API Keys). "
                           "Se guardará de forma segura en el Administrador de credenciales de Windows."))
        self.e_key = QLineEdit(get_api_key("anthropic")); self.e_key.setEchoMode(QLineEdit.Password); self.e_key.setPlaceholderText("sk-ant-…")
        b = QPushButton("Probar conexión"); self.lbl_t = _label("")
        b.clicked.connect(self._test); self._tested.connect(self.lbl_t.setText)
        v.addWidget(self.e_key); v.addWidget(b); v.addWidget(self.lbl_t); self.addPage(p)
        # 3 micrófono
        p = QWizardPage(); p.setTitle("Micrófono")
        v = QVBoxLayout(p); v.addWidget(_label("Elija su micrófono y hable: la barra debe moverse."))
        self.c_mic = QComboBox(); self.bar = QProgressBar(); self.bar.setRange(0, 100); self.bar.setTextVisible(False)
        v.addWidget(self.c_mic); v.addWidget(self.bar)
        self.c_mic.currentIndexChanged.connect(self._start_meter); self.addPage(p)
        self._timer = QTimer(self, interval=60, timeout=lambda: self.bar.setValue(int(self._level * 100)))
        # 4 voz y activación
        p = QWizardPage(); p.setTitle("Voz y palabra de activación")
        f = QFormLayout(p)
        self.c_voice = QComboBox()
        for k, t in VOICES:
            self.c_voice.addItem(t, k)
        i = self.c_voice.findData(self.s.voice_name); self.c_voice.setCurrentIndex(max(0, i))
        tv = QPushButton("Probar voz"); tv.clicked.connect(self._try_voice)
        self.e_wake = QLineEdit(self.s.wake_word)
        self.k_auto = QCheckBox("Iniciar JINSEN con Windows"); self.k_auto.setChecked(self.s.start_with_windows)
        te = QPushButton("Probar eco (9 s)"); te.clicked.connect(self._try_echo)
        self.lbl_e = _label("Mide si sus parlantes se oyen en el micrófono, para poder interrumpirme mientras hablo. "
                            "Suba el volumen a su nivel habitual y no hable durante la prueba.")
        self.ctl.echo_report.connect(self._echo_result)
        f.addRow("Voz", self.c_voice); f.addRow(tv); f.addRow("Diga esta palabra para llamarme", self.e_wake)
        f.addRow(te); f.addRow(self.lbl_e); f.addRow(self.k_auto)
        f.addRow(_label("Detecto la palabra de activación en su equipo; el audio no se envía a Internet."))
        self.addPage(p)
        self.currentIdChanged.connect(self._page)
        self.finished.connect(self._done)

    def _page(self, i):
        if i == 2:
            self.c_mic.blockSignals(True); self.c_mic.clear(); self.c_mic.addItem("Predeterminado del sistema", "")
            try:
                from ..voice.audio_in import list_input_devices
                for _, n in list_input_devices():
                    self.c_mic.addItem(n, n)
            except Exception:
                pass
            self.c_mic.blockSignals(False); self._timer.start(); self._start_meter()
        else:
            self._stop_meter()

    def _start_meter(self):
        self._stop_meter()
        try:
            import numpy as np
            import sounddevice as sd
            from ..voice.audio_in import device_index
            def cb(indata, *a):
                self._level = min(1.0, (float(np.sqrt(np.mean(indata.astype('float32') ** 2))) / 2500) ** 0.7)
            self._stream = sd.InputStream(samplerate=16000, channels=1, dtype="int16", device=device_index(self.c_mic.currentData() or ""), callback=cb)
            self._stream.start()
        except Exception:
            self.bar.setValue(0)

    def _stop_meter(self):
        self._timer.stop()
        if self._stream is not None:
            try:
                self._stream.stop(); self._stream.close()
            except Exception:
                pass
            self._stream = None

    def _gather(self):
        s = self.s
        s.user_name = self.e_name.text().strip(); s.mic_device = self.c_mic.currentData() or ""
        s.voice_name = self.c_voice.currentData(); s.wake_word = self.e_wake.text().strip().lower() or "jinsen"
        s.start_with_windows = self.k_auto.isChecked()

    def _test(self):
        set_api_key(self.e_key.text().strip()); self.lbl_t.setText("Probando…")
        threading.Thread(target=lambda: self._tested.emit(self.ctl.test_connection()), daemon=True).start()

    def _try_echo(self):
        self._gather(); self.lbl_e.setText("Probando… no hable durante unos 9 segundos."); self.ctl.test_echo()

    def _echo_result(self, text: str, barge: bool):
        self.s.barge_in = barge                              # ajusta la interrupción por voz según el resultado
        self.lbl_e.setText(text + ("\nInterrupción por voz: activada." if barge else "\nInterrupción por voz: desactivada (puede activarla en Configuración)."))

    def _try_voice(self):
        self._gather(); self.ctl.test_voice()

    def _done(self, _):
        self._stop_meter(); self._gather()
        set_api_key(self.e_key.text().strip())
        self.s.first_run_done = True; self.s.save()
