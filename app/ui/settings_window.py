"""Ventana de configuración independiente (opciones avanzadas)."""
from __future__ import annotations

import threading
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QScrollArea, QCheckBox, QDialog, QDoubleSpinBox, QTreeWidget, QTreeWidgetItem, QMessageBox, QPlainTextEdit, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QPushButton, QSlider, QSpinBox, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ..config import get_api_key, set_api_key
from ..voice.tts import VOICES


def slider(lo, hi, val):
    s = QSlider(Qt.Horizontal); s.setRange(lo, hi); s.setValue(val); return s


class SettingsWindow(QWidget):
    applied = Signal()
    _test_done = Signal(str)

    def __init__(self, ctl):
        super().__init__(None, Qt.Window)
        self.ctl, self.s = ctl, ctl.settings
        self.setObjectName("win"); self.setWindowTitle("Configuración — JINSEN"); self.resize(820, 640); self.setMinimumSize(620, 440)
        v = QVBoxLayout(self)
        self.tabs = QTabWidget(); v.addWidget(self.tabs)
        self._build_general(); self._build_voice(); self._build_ai(); self._build_routines(); self._build_contacts()
        self._build_perms(); self._build_connectors(); self._build_security(); self._build_memory(); self._build_status()
        self._make_tabs_scrollable()
        self.tabs.currentChanged.connect(lambda _i: self._refresh_status())      # al abrir la pestaña Estado se llena al instante
        h = QHBoxLayout(); h.addStretch()
        close = QPushButton("Cerrar"); ok = QPushButton("Guardar y aplicar"); ok.setObjectName("primary")
        h.addWidget(close); h.addWidget(ok); v.addLayout(h)
        close.clicked.connect(self.hide); ok.clicked.connect(self.apply)
        self._test_done.connect(lambda t: self.test_lbl.setText(t))
        self.ctl.diagnostic_ready.connect(self._diag_done)
        self.ctl.usage_changed.connect(self._fill_spend)

    def _make_tabs_scrollable(self) -> None:
        """Cada pestaña se desplaza por sí sola: así la ventana cabe en pantallas pequeñas aunque haya muchas opciones."""
        for i in range(self.tabs.count()):
            page, text = self.tabs.widget(i), self.tabs.tabText(i)
            sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QScrollArea.NoFrame)
            sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.tabs.removeTab(i); sa.setWidget(page); self.tabs.insertTab(i, sa, text)
            if page is getattr(self, "_status_tab", None):
                self._status_tab = sa                                  # el panel de estado compara con la pestaña visible

    @staticmethod
    def _tab(form=True):
        w = QWidget(); f = QFormLayout(w); f.setLabelAlignment(Qt.AlignLeft); f.setSpacing(12); f.setContentsMargins(16, 16, 16, 16)
        return w, f

    # ------------------------------------------------------------ pestañas
    def _build_general(self):
        w, f = self._tab()
        self.e_name = QLineEdit(); self.c_mode = QComboBox()
        for k, t in (("auto", "Automático"), ("conversation", "Conversación"), ("computer", "Control del computador"), ("researcher", "Investigador")):
            self.c_mode.addItem(t, k)
        from .core_render import COLOR_NAMES, STYLE_NAMES
        self.c_accent = QComboBox(); self.c_style = QComboBox()
        for k, v in COLOR_NAMES.items():
            self.c_accent.addItem(v, k)
        for k, v in STYLE_NAMES.items():
            self.c_style.addItem(v, k)
        self.k_listen = QCheckBox("Activar el micrófono al iniciar"); self.k_greet = QCheckBox("Saludar al iniciar")
        self.k_auto = QCheckBox("Iniciar con Windows"); self.k_min = QCheckBox("Iniciar minimizado en la bandeja")
        self.e_hk = QLineEdit(); self.e_hs = QLineEdit(); self.e_hm = QLineEdit()
        f.addRow("Su nombre (cómo debo llamarle)", self.e_name); f.addRow("Modo", self.c_mode); f.addRow("Color del núcleo", self.c_accent)
        f.addRow("Animación del núcleo", self.c_style)
        f.addRow(self.k_listen); f.addRow(self.k_greet); f.addRow(self.k_auto); f.addRow(self.k_min)
        f.addRow("Atajo mostrar/ocultar flotante", self.e_hk); f.addRow("Atajo detener todo", self.e_hs); f.addRow("Atajo micrófono (global)", self.e_hm)
        self.k_heard = QCheckBox("Mostrar en pantalla lo que entendí (y qué hice con ello)")
        bd = QPushButton("Generar informe de diagnóstico"); bd.clicked.connect(self._diag)
        self.lbl_diag = QLabel(""); self.lbl_diag.setWordWrap(True); self.lbl_diag.setObjectName("muted")
        self.c_theme = QComboBox(); self.c_theme.addItem("Oscuro", "dark"); self.c_theme.addItem("Claro", "light")
        self.c_scale = QComboBox()
        for lab, val in (("Pequeño (90 %)", 0.9), ("Normal (100 %)", 1.0), ("Grande (125 %)", 1.25), ("Muy grande (150 %)", 1.5)):
            self.c_scale.addItem(lab, val)
        self.k_hc = QCheckBox("Alto contraste (bordes y textos más marcados)")
        self.k_rm = QCheckBox("Reducir movimiento (animación del núcleo más tranquila y ligera)")
        f.addRow("Tema", self.c_theme); f.addRow("Tamaño del texto", self.c_scale); f.addRow(self.k_hc); f.addRow(self.k_rm)
        self.k_remote = QCheckBox("Control remoto desde el celular (red local, con token)")
        self.lbl_remote = QLabel(""); self.lbl_remote.setWordWrap(True); self.lbl_remote.setObjectName("muted")
        self.lbl_remote.setTextInteractionFlags(Qt.TextSelectableByMouse)
        b_tok = QPushButton("Regenerar token"); b_tok.clicked.connect(self._remote_token)
        f.addRow(self.k_remote); f.addRow(self.lbl_remote); f.addRow(b_tok)
        b_tok.setVisible(False); self.k_remote.toggled.connect(b_tok.setVisible)
        self.c_style = QComboBox()
        for lab, val in (("Muy breve (una frase)", "muy_breve"), ("Breve (dos frases)", "breve"), ("Normal", "normal"), ("Detallada", "detallado")):
            self.c_style.addItem(lab, val)
        f.addRow("Longitud de las respuestas", self.c_style)
        self.k_punct = QCheckBox("Decir la puntuación al dictar («coma», «punto», «abre paréntesis»…)")
        self.k_filler = QCheckBox("Decir «Un momento.» si la IA tarda en empezar a responder")
        self.e_brief = QLineEdit(); self.e_brief.setPlaceholderText("HH:MM (vacío = desactivado)")
        f.addRow(self.k_heard); f.addRow(self.k_punct); f.addRow(self.k_filler)
        f.addRow("Resumen del día automático (hora)", self.e_brief)
        f.addRow(bd); f.addRow(self.lbl_diag)
        f.addRow(QLabel("Formato de atajos: <ctrl>+<alt>+j  (requiere reiniciar JINSEN para cambiar)"))
        self.tabs.addTab(w, "General")

    def _build_voice(self):
        w, f = self._tab()
        self.c_out = QComboBox()
        self.c_mic = QComboBox(); rf = QPushButton("Actualizar"); rf.clicked.connect(self._fill_mics)
        hb = QHBoxLayout(); hb.addWidget(self.c_mic, 1); hb.addWidget(rf)
        self.sp_chunk = QDoubleSpinBox(); self.sp_chunk.setRange(1.5, 8.0); self.sp_chunk.setSingleStep(0.5); self.sp_chunk.setSuffix(" s")
        self.sl_sens = slider(1, 10, 5); self.k_barge = QCheckBox("Permitir interrumpirme hablando (mientras el asistente habla)")
        self.k_aec = QCheckBox("Cancelación de eco: oírme mientras habla, incluso con parlantes (recomendado)")
        self.k_ns = QCheckBox("Supresión de ruido del micrófono")
        self.lbl_aec = QLabel(""); self.lbl_aec.setObjectName("muted"); self.lbl_aec.setWordWrap(True)
        techo = QPushButton("Probar eco (9 s)"); techo.clicked.connect(self._try_echo)
        self.lbl_echo = QLabel(""); self.lbl_echo.setWordWrap(True)
        self.ctl.echo_report.connect(lambda t, b: self.lbl_echo.setText(t))
        self.e_wake = QLineEdit(); self.k_wake = QCheckBox("Exigir la palabra de activación")
        self.c_stt = QComboBox()
        for k, t in (("tiny", "tiny — muy rápido, menos preciso"), ("base", "base — equilibrado (recomendado)"),
                     ("small", "small — más preciso, más lento"), ("medium", "medium — máxima precisión, exige buen PC")):
            self.c_stt.addItem(t, k)
        self.c_eng = QComboBox(); self.c_eng.addItem("Neural (edge-tts, requiere Internet)", "edge"); self.c_eng.addItem("Windows (sin conexión)", "windows")
        self.c_eng.addItem("Local neuronal (Piper, sin Internet; paquete opcional)", "piper")
        from ..voice.piper_tts import LABELS as PIPER_LABELS
        self.c_pv = QComboBox()
        for k, v in PIPER_LABELS.items():
            self.c_pv.addItem(v, k)
        self.c_dev = QComboBox(); self.c_dev.addItem("Automático (GPU NVIDIA si hay, si no CPU)", "auto"); self.c_dev.addItem("Solo CPU", "cpu")
        self.c_dev.addItem("GPU NVIDIA (CUDA)", "cuda")
        self.k_pre = QCheckBox("Activación en dos etapas: un modelo ligero escucha y el principal solo trabaja si me llaman (ahorra CPU)")
        bcal = QPushButton("Calibrar el micrófono"); bcal.clicked.connect(lambda: (self._gather(), self.ctl.calibrate()))
        self.c_voice = QComboBox()
        for k, t in VOICES:
            self.c_voice.addItem(t, k)
        self.sl_rate = slider(-30, 30, -3); self.sl_pitch = slider(-40, 20, -8); self.sl_vol = slider(20, 100, 100)
        tb = QPushButton("Probar voz"); tb.clicked.connect(self._try_voice)
        f.addRow("Micrófono", hb); f.addRow("Salida de audio (donde habla JINSEN)", self.c_out)
        f.addRow("Sensibilidad del micrófono", self.sl_sens); f.addRow("Dictado: escribir por trozos cada", self.sp_chunk)
        f.addRow(self.k_aec); f.addRow(self.k_barge); f.addRow(self.k_ns); f.addRow(self.lbl_aec)
        f.addRow(techo); f.addRow(self.lbl_echo)
        f.addRow("Palabra de activación", self.e_wake); f.addRow(self.k_wake); f.addRow("Reconocimiento de voz", self.c_stt)
        f.addRow("Procesador del reconocimiento de voz", self.c_dev); f.addRow(self.k_pre); f.addRow(bcal)
        f.addRow("Motor de voz", self.c_eng); f.addRow("Voz (neural en línea)", self.c_voice); f.addRow("Voz local (Piper)", self.c_pv); f.addRow("Velocidad", self.sl_rate)
        f.addRow("Tono (más grave a la izquierda)", self.sl_pitch); f.addRow("Volumen de la voz", self.sl_vol); f.addRow(tb)
        self.tabs.addTab(w, "Voz y micrófono")

    def _build_ai(self):
        w, f = self._tab()
        self.c_prov = QComboBox(); self.c_prov.addItem("Anthropic (Claude)", "anthropic"); self.c_prov.addItem("Modelo local (compatible OpenAI)", "openai_compat")
        self.e_key = QLineEdit(); self.e_key.setEchoMode(QLineEdit.Password); self.e_key.setPlaceholderText("sk-ant-…")
        self.c_model = QComboBox(); self.c_model.setEditable(True)
        self.c_model.addItems(["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"])
        self.sp_tok = QSpinBox(); self.sp_tok.setRange(256, 8000); self.k_ws = QCheckBox("Permitir búsqueda web integrada de Anthropic")
        self.e_url = QLineEdit(); self.e_lm = QLineEdit(); self.e_city = QLineEdit()
        tb = QPushButton("Probar conexión"); tb.clicked.connect(self._test_conn); self.test_lbl = QLabel(""); self.test_lbl.setWordWrap(True)
        self.k_sm = QCheckBox("Elegir el modelo según la tarea (ágil para lo simple, más capaz para lo complejo)")
        self.c_mc = QComboBox(); self.c_mc.setEditable(True); self.c_mc.addItems(["claude-sonnet-5-5", "claude-opus-5-5"])
        self.sp_lim = QDoubleSpinBox(); self.sp_lim.setRange(0, 10000); self.sp_lim.setDecimals(2); self.sp_lim.setPrefix("US$ ")
        self.sp_lim.setSpecialValueText("Sin límite")
        self.lbl_spend = QLabel(""); self.lbl_spend.setWordWrap(True)
        b_rs = QPushButton("Reiniciar contador de gasto"); b_rs.clicked.connect(self._reset_spend)
        f.addRow("Proveedor", self.c_prov); f.addRow("Clave de API de Anthropic", self.e_key)
        f.addRow(QLabel("La clave se guarda en el Administrador de credenciales de Windows, no en archivos."))
        f.addRow("Modelo (ágil, por defecto)", self.c_model); f.addRow(self.k_sm); f.addRow("Modelo para tareas complejas", self.c_mc)
        f.addRow("Máx. de respuesta (tokens)", self.sp_tok); f.addRow(self.k_ws)
        f.addRow("Límite mensual de gasto (estimado)", self.sp_lim); f.addRow(self.lbl_spend); f.addRow(b_rs)
        f.addRow("URL del modelo local", self.e_url); f.addRow("Nombre del modelo local", self.e_lm)
        f.addRow("Ciudad para el clima (opcional)", self.e_city); f.addRow(tb); f.addRow(self.test_lbl)
        self.tabs.addTab(w, "Inteligencia artificial")

    # ---- rutinas
    def _build_routines(self):
        w = QWidget(); h = QHBoxLayout(w)
        left = QVBoxLayout(); self.l_rt = QListWidget(); self.l_rt.setMaximumWidth(170); left.addWidget(self.l_rt, 1)
        b_new = QPushButton("Nueva"); b_new.clicked.connect(self._rt_new); left.addWidget(b_new)
        h.addLayout(left)
        form = QVBoxLayout()
        self.e_rn = QLineEdit(); self.e_rn.setPlaceholderText("Nombre, p. ej. comenzar")
        self.e_rt = QLineEdit(); self.e_rt.setPlaceholderText("Frases que la activan, separadas por coma: comencemos, empecemos")
        self.e_rs = QPlainTextEdit(); self.e_rs.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.e_rh = QLineEdit(); self.e_rh.setPlaceholderText("Hora opcional HH:MM (se ejecuta sola), p. ej. 08:30")
        self.e_rd = QLineEdit(); self.e_rd.setPlaceholderText("Días (con hora): semana, diario, fin de semana, o lun,mie,vie")
        help_ = QLabel("Un paso por línea:  url: https://mail.google.com, https://youtube.com  ·  app: spotify  ·  folder: proyectos  ·  "
                       "say: Buenos días  ·  volume: 40  ·  wait: 2  ·  youtube: música para trabajar  ·  media: play_pause  ·  "
                       "message: mamá | Ya llegué")
        help_.setWordWrap(True); help_.setObjectName("muted")
        self.lbl_rt = QLabel(""); self.lbl_rt.setWordWrap(True)
        from ..routines import EVENTS, STEP_KINDS
        self.c_ev = QComboBox()
        for k, v in EVENTS.items():
            self.c_ev.addItem(v, k)
        self.e_evp = QLineEdit(); self.e_evp.setPlaceholderText("App para «al abrirse/cerrarse» (p. ej. spotify)")
        evrow = QHBoxLayout(); evrow.addWidget(self.c_ev, 1); evrow.addWidget(self.e_evp, 1)
        self.c_stk = QComboBox(); self.c_stk.addItems([k for k in STEP_KINDS if k not in ("else", "end")])
        self.e_stv = QLineEdit(); self.e_stv.setPlaceholderText("Valor del paso")
        b_add = QPushButton("Añadir paso"); b_add.clicked.connect(self._rt_add_step)
        b_else = QPushButton("else"); b_else.clicked.connect(lambda: self.e_rs.appendPlainText("else:"))
        b_end = QPushButton("end"); b_end.clicked.connect(lambda: self.e_rs.appendPlainText("end:"))
        strow = QHBoxLayout()
        for w_, st in ((self.c_stk, 0), (self.e_stv, 1), (b_add, 0), (b_else, 0), (b_end, 0)):
            strow.addWidget(w_, st)
        row = QHBoxLayout()
        for t, fn in (("Guardar", self._rt_save), ("Probar", self._rt_test), ("Eliminar", self._rt_del), ("Biblioteca…", self._rt_library),
                      ("Importar…", self._rt_import), ("Exportar…", self._rt_export)):
            b = QPushButton(t); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch()
        form.addWidget(self.e_rn); form.addWidget(self.e_rt); form.addLayout(strow); form.addWidget(self.e_rs, 1)
        form.addWidget(self.e_rh); form.addWidget(self.e_rd); form.addLayout(evrow); form.addWidget(help_); form.addWidget(self.lbl_rt)
        form.addLayout(row); h.addLayout(form, 1)
        self.l_rt.currentRowChanged.connect(self._rt_select)
        self.tabs.addTab(w, "Rutinas")

    def _fill_rt(self, select: str = ""):
        self._rts = self.ctl.memory.list_routines()
        self.l_rt.blockSignals(True); self.l_rt.clear()
        for r in self._rts:
            self.l_rt.addItem(r["name"])
        self.l_rt.blockSignals(False)
        idx = next((i for i, r in enumerate(self._rts) if r["name"] == select), 0 if self._rts else -1)
        self.l_rt.setCurrentRow(idx)
        if idx < 0:
            self._rt_new()

    def _rt_select(self, i: int):
        if 0 <= i < len(self._rts):
            r = self._rts[i]
            self.e_rn.setText(r["name"]); self.e_rt.setText(", ".join(r["triggers"])); self.e_rs.setPlainText(r["steps"])
            self.e_rh.setText(r["schedule"]); self.e_rd.setText(r["days"]); self.lbl_rt.setText("")
            kind, _, param = (r.get("event") or "").partition(":")
            self._sel(self.c_ev, kind); self.e_evp.setText(param)

    def _rt_new(self):
        self.l_rt.blockSignals(True); self.l_rt.setCurrentRow(-1); self.l_rt.blockSignals(False)
        for e in (self.e_rn, self.e_rt, self.e_rh, self.e_rd, self.e_evp):
            e.clear()
        self.c_ev.setCurrentIndex(0)
        self.e_rs.setPlainText("url: https://www.youtube.com\nsay: Listo.")

    def _rt_save(self):
        from .. import routines as R
        name = self.e_rn.text().strip()
        try:
            if not name:
                raise ValueError("Escriba un nombre para la rutina.")
            R.parse_steps(self.e_rs.toPlainText())
            sch = self.e_rh.text().strip()
            if sch and not __import__("re").fullmatch(r"\d{1,2}:\d{2}", sch):
                raise ValueError("La hora debe ser HH:MM, por ejemplo 08:30.")
        except ValueError as e:
            self.lbl_rt.setText(f"✖ {e}"); return
        trig = [t.strip() for t in self.e_rt.text().split(",") if t.strip()]
        ev = self.c_ev.currentData() or ""
        if ev in ("app_start", "app_stop"):
            if not self.e_evp.text().strip():
                self.lbl_rt.setText("✖ Indique la aplicación para ese evento."); return
            ev += ":" + self.e_evp.text().strip().lower()
        self.ctl.memory.save_routine(name, trig, self.e_rs.toPlainText(), self.e_rh.text(), self.e_rd.text(), ev)
        self._fill_rt(name); self.lbl_rt.setText("✔ Rutina guardada.")

    def _rt_add_step(self):
        v = self.e_stv.text().strip()
        if v:
            self.e_rs.appendPlainText(f"{self.c_stk.currentText()}: {v}"); self.e_stv.clear()

    def _rt_library(self):
        from ..routines import LIBRARY
        d = QDialog(self); d.setWindowTitle("Biblioteca de rutinas"); d.resize(520, 420); v = QVBoxLayout(d)
        lst = QListWidget(); [lst.addItem(f"{r['name']} — {r['description']}") for r in LIBRARY]; v.addWidget(lst)
        b = QPushButton("Añadir la seleccionada"); b.setObjectName("primary"); v.addWidget(b)
        def add():
            i = lst.currentRow()
            if i >= 0:
                r = LIBRARY[i]; name, n = r["name"], 2
                have = {x["name"].lower() for x in self.ctl.memory.list_routines()}
                while name.lower() in have:
                    name, n = f"{r['name']} ({n})", n + 1
                self.ctl.memory.save_routine(name, r["triggers"], r["steps"], r.get("schedule", ""), r.get("days", ""), r.get("event", ""))
                self._fill_rt(name); d.accept()
        b.clicked.connect(add); d.exec()

    def _rt_export(self):
        from ..routines import export_routines
        path, _ = QFileDialog.getSaveFileName(self, "Exportar rutinas", "rutinas-jinsen.json", "JSON (*.json)")
        if path:
            open(path, "w", encoding="utf-8").write(export_routines(self.ctl.memory.list_routines()))
            self.lbl_rt.setText(f"✔ Exportadas a {path}")

    def _rt_import(self):
        from ..routines import import_routines
        path, _ = QFileDialog.getOpenFileName(self, "Importar rutinas", "", "JSON (*.json)")
        if not path:
            return
        text = open(path, encoding="utf-8", errors="replace").read(1_000_001)
        items, errs = import_routines(text, {r["name"] for r in self.ctl.memory.list_routines()})
        if not items:
            self.lbl_rt.setText("✖ " + " ".join(errs)); return
        names = "\n".join(f"• {r['name']} ({len(r['steps'].splitlines())} líneas)" for r in items)
        if QMessageBox.question(self, "Importar rutinas", f"Se importarán {len(items)} rutinas.\nRevise sus pasos antes de usarlas:\n\n{names}") == QMessageBox.Yes:
            for r in items:
                self.ctl.memory.save_routine(r["name"], r["triggers"], r["steps"], r["schedule"], r["days"], r["event"])
            self._fill_rt(); self.lbl_rt.setText(f"✔ {len(items)} rutinas importadas." + (" " + " ".join(errs) if errs else ""))

    def _rt_test(self):
        self._rt_save()
        if self.e_rn.text().strip():
            self.ctl.run_routine_by_name(self.e_rn.text().strip())

    def _rt_del(self):
        i = self.l_rt.currentRow()
        if i >= 0 and QMessageBox.question(self, "Eliminar", f"¿Eliminar la rutina «{self._rts[i]['name']}»?") == QMessageBox.Yes:
            self.ctl.memory.delete_routine(self._rts[i]["name"]); self._fill_rt()

    # ---- contactos y mensajería
    def _build_contacts(self):
        w = QWidget(); v = QVBoxLayout(w)
        f = QFormLayout()
        self.e_cc = QLineEdit(); self.e_cc.setMaximumWidth(80)
        self.k_as = QCheckBox("Enviar automáticamente (pulsa Enviar solo si WhatsApp/Gmail está en primer plano)")
        self.c_em = QComboBox(); self.c_em.addItem("Gmail en el navegador", "gmail"); self.c_em.addItem("Programa de correo predeterminado", "mailto")
        self.c_em.addItem("SMTP (envío directo, sin ventanas)", "smtp")
        self.e_tg = QLineEdit(); self.e_tg.setEchoMode(QLineEdit.Password); self.e_tg.setPlaceholderText("Token del bot (de @BotFather)")
        self.e_sh = QLineEdit(); self.e_sh.setPlaceholderText("smtp.gmail.com"); self.sp_sp = QSpinBox(); self.sp_sp.setRange(1, 65535)
        self.e_su = QLineEdit(); self.e_sp = QLineEdit(); self.e_sp.setEchoMode(QLineEdit.Password)
        self.e_sp.setPlaceholderText("Contraseña de aplicación"); self.e_ih = QLineEdit(); self.e_ih.setPlaceholderText("imap.gmail.com")
        self.e_cid = QLineEdit(); self.e_cid.setPlaceholderText("Client ID de Spotify (developer.spotify.com)")
        b_sp = QPushButton("Conectar Spotify"); b_sp.clicked.connect(self._sp_connect)
        self.lbl_sp = QLabel("Redirect URI a registrar en su app de Spotify: http://127.0.0.1:8765/callback  ·  requiere Premium")
        self.lbl_sp.setWordWrap(True); self.lbl_sp.setObjectName("muted")
        self.ctl.spotify_done.connect(lambda m: self.lbl_sp.setText(m))
        f.addRow("Prefijo telefónico por defecto (56 = Chile)", self.e_cc); f.addRow("Correo", self.c_em); f.addRow(self.k_as)
        f.addRow("Telegram: token del bot", self.e_tg)
        f.addRow("Correo: servidor SMTP", self.e_sh); f.addRow("Puerto SMTP", self.sp_sp); f.addRow("Usuario (correo)", self.e_su)
        f.addRow("Contraseña de aplicación", self.e_sp); f.addRow("Servidor IMAP (leer correos)", self.e_ih)
        f.addRow("Spotify: Client ID", self.e_cid); f.addRow(b_sp); f.addRow(self.lbl_sp)
        v.addLayout(f)
        v.addWidget(QLabel("Siempre se lee el mensaje y se pide confirmación antes de enviarlo. Contactos:"))
        self.t_ct = QTableWidget(0, 5); self.t_ct.setHorizontalHeaderLabels(["Nombre", "Teléfono", "Correo", "Apodos", "Telegram"])
        self.t_ct.horizontalHeader().setStretchLastSection(True); self.t_ct.setEditTriggers(QTableWidget.NoEditTriggers)
        self.t_ct.verticalHeader().hide(); self.t_ct.setSelectionBehavior(QTableWidget.SelectRows)
        v.addWidget(self.t_ct, 1)
        h = QHBoxLayout()
        for t, fn in (("Añadir", self._ct_add), ("Editar", self._ct_edit), ("Eliminar", self._ct_del)):
            b = QPushButton(t); b.clicked.connect(fn); h.addWidget(b)
        h.addStretch(); v.addLayout(h)
        self.tabs.addTab(w, "Mensajes")

    def _sp_connect(self):
        self.s.spotify_client_id = self.e_cid.text().strip(); self.s.save()
        self.lbl_sp.setText("Se abrió el navegador: autorice a JINSEN en Spotify…")
        self.ctl.spotify_connect()

    def _fill_ct(self):
        self._cts = self.ctl.memory.list_contacts(); self.t_ct.setRowCount(len(self._cts))
        for i, c in enumerate(self._cts):
            for j, val in enumerate((c["name"], ("+" + c["phone"]) if c["phone"] else "", c["email"], c["aliases"], c.get("telegram", ""))):
                self.t_ct.setItem(i, j, QTableWidgetItem(val))
        self.t_ct.resizeColumnsToContents()

    def _ct_dialog(self, c=None):
        d = QDialog(self); d.setWindowTitle("Contacto"); f = QFormLayout(d)
        es = [QLineEdit((c.get(k) or "") if c else "") for k in ("name", "phone", "email", "aliases", "telegram")]
        for lab, e in zip(("Nombre", "Teléfono (con o sin prefijo)", "Correo", "Apodos separados por coma", "ID de chat de Telegram"), es):
            f.addRow(lab, e)
        ok = QPushButton("Guardar"); ok.setObjectName("primary"); ok.clicked.connect(d.accept); f.addRow(ok)
        if d.exec() and es[0].text().strip():
            from ..tools.message_tools import normalize_phone
            try:
                phone = normalize_phone(es[1].text(), self.s.country_code) if es[1].text().strip() else ""
            except Exception:
                QMessageBox.warning(self, "Contacto", "El teléfono no es válido."); return
            self.ctl.memory.save_contact(es[0].text(), phone, es[2].text().strip(), es[3].text().strip(), es[4].text().strip()); self._fill_ct()

    def _ct_add(self):
        self._ct_dialog()

    def _ct_edit(self):
        i = self.t_ct.currentRow()
        if i >= 0:
            self._ct_dialog(self._cts[i])

    def _ct_del(self):
        i = self.t_ct.currentRow()
        if i >= 0 and QMessageBox.question(self, "Eliminar", f"¿Eliminar a {self._cts[i]['name']}?") == QMessageBox.Yes:
            self.ctl.memory.delete_contact(self._cts[i]["id"]); self._fill_ct()

    # ---- permisos por herramienta
    def _build_perms(self):
        from ..tools import TOOL_INFO
        w = QWidget(); v = QVBoxLayout(w)
        v.addWidget(QLabel("Elija qué puede hacer JINSEN. Lo que desmarque queda bloqueado para la IA, las rutinas y las órdenes rápidas."))
        self.tree = QTreeWidget(); self.tree.setHeaderHidden(True)
        groups: dict[str, QTreeWidgetItem] = {}
        for name, (grp, label) in TOOL_INFO.items():
            if grp not in groups:
                g = QTreeWidgetItem([grp]); g.setFlags(g.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
                self.tree.addTopLevelItem(g); groups[grp] = g
            it = QTreeWidgetItem([label]); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setData(0, Qt.UserRole, name); it.setCheckState(0, Qt.Checked); groups[grp].addChild(it)
        self.tree.expandAll(); v.addWidget(self.tree, 1)
        h = QHBoxLayout(); b = QPushButton("Activar todo"); b.clicked.connect(lambda: self._perms_all(True))
        b2 = QPushButton("Desactivar todo"); b2.clicked.connect(lambda: self._perms_all(False)); h.addWidget(b); h.addWidget(b2); h.addStretch()
        v.addLayout(h); self.tabs.addTab(w, "Permisos")

    def _perm_items(self):
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            for j in range(g.childCount()):
                yield g.child(j)

    def _perms_all(self, on: bool):
        for it in self._perm_items():
            it.setCheckState(0, Qt.Checked if on else Qt.Unchecked)

    # ---- estado
    def _build_status(self):
        from PySide6.QtCore import QTimer
        w = QWidget(); v = QVBoxLayout(w)
        self.txt_status = QPlainTextEdit(); self.txt_status.setReadOnly(True)
        self.txt_status.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        v.addWidget(self.txt_status, 1)
        self.e_upd = QLineEdit(); self.e_upd.setPlaceholderText("URL https del manifiesto de actualizaciones (update.json) — opcional")
        h = QHBoxLayout(); h.addWidget(self.e_upd, 1)
        b = QPushButton("Buscar actualizaciones"); b.clicked.connect(lambda: (self._gather(), self.s.save(), self.ctl.check_updates(announce=True)))
        h.addWidget(b); v.addLayout(h)
        self._status_tab = w; self.tabs.addTab(w, "Estado")
        self._st_timer = QTimer(self, interval=2000, timeout=self._refresh_status)

    def _refresh_status(self):
        if self.isVisible() and self.tabs.currentWidget() is self._status_tab:
            from ..status import format_status
            self.txt_status.setPlainText(format_status(self.ctl.status_snapshot()))

    def showEvent(self, e):
        self._st_timer.start(); self._refresh_status(); self.load(); super().showEvent(e)

    def hideEvent(self, e):
        self._st_timer.stop(); super().hideEvent(e)

    # ---- conectores (webhooks)
    def _build_connectors(self):
        w = QWidget(); v = QVBoxLayout(w)
        v.addWidget(QLabel("Un conector es un webhook (Zapier, n8n, Make, IFTTT, Home Assistant…) que la IA puede llamar. "
                           "Cada uso pide su confirmación y la respuesta se trata como dato no confiable."))
        self.t_cn = QTableWidget(0, 4); self.t_cn.setHorizontalHeaderLabels(["Nombre", "Descripción", "URL", "Método"])
        self.t_cn.horizontalHeader().setStretchLastSection(True); self.t_cn.setEditTriggers(QTableWidget.NoEditTriggers)
        self.t_cn.verticalHeader().hide(); self.t_cn.setSelectionBehavior(QTableWidget.SelectRows); v.addWidget(self.t_cn, 1)
        h = QHBoxLayout()
        for t, fn in (("Añadir", self._cn_add), ("Editar", self._cn_edit), ("Eliminar", self._cn_del)):
            b = QPushButton(t); b.clicked.connect(fn); h.addWidget(b)
        h.addStretch(); v.addLayout(h); self.lbl_cn = QLabel(""); self.lbl_cn.setWordWrap(True); v.addWidget(self.lbl_cn)
        self.tabs.addTab(w, "Conectores")

    def _fill_cn(self):
        self.t_cn.setRowCount(len(self.s.connectors))
        for i, c in enumerate(self.s.connectors):
            for j, val in enumerate((c.get("name", ""), c.get("description", ""), c.get("url", ""), c.get("method", "POST"))):
                self.t_cn.setItem(i, j, QTableWidgetItem(val))
        self.t_cn.resizeColumnsToContents()

    def _cn_dialog(self, c=None):
        from .. import connectors as CN
        d = QDialog(self); d.setWindowTitle("Conector"); f = QFormLayout(d)
        es = [QLineEdit((c or {}).get(k, "")) for k in ("name", "description", "url", "header")]
        m = QComboBox(); m.addItems(["POST", "GET"]); m.setCurrentText((c or {}).get("method", "POST"))
        sec = QLineEdit(); sec.setEchoMode(QLineEdit.Password); sec.setPlaceholderText("(opcional) clave o token")
        for lab, e in zip(("Nombre", "Qué hace (lo lee la IA)", "URL del webhook", "Cabecera de la clave (p. ej. Authorization)"), es):
            f.addRow(lab, e)
        f.addRow("Método", m); f.addRow("Clave", sec)
        ok = QPushButton("Guardar"); ok.setObjectName("primary"); ok.clicked.connect(d.accept); f.addRow(ok)
        if d.exec():
            new = {"name": es[0].text().strip(), "description": es[1].text().strip(), "url": es[2].text().strip(),
                   "header": es[3].text().strip() or "Authorization", "method": m.currentText(), "enabled": True}
            err = CN.validate(new)
            if err:
                self.lbl_cn.setText("✖ " + err); return
            if sec.text().strip():
                set_api_key(sec.text().strip(), "connector_" + CN.slug(new["name"]))
            if c in self.s.connectors:
                self.s.connectors[self.s.connectors.index(c)] = new
            else:
                self.s.connectors.append(new)
            self.s.save(); CN.sync(self.ctl.registry, self.s); self._fill_cn(); self.lbl_cn.setText("✔ Conector guardado.")

    def _cn_add(self):
        self._cn_dialog()

    def _cn_edit(self):
        i = self.t_cn.currentRow()
        if i >= 0:
            self._cn_dialog(self.s.connectors[i])

    def _cn_del(self):
        from .. import connectors as CN
        i = self.t_cn.currentRow()
        if i >= 0 and QMessageBox.question(self, "Eliminar", "¿Eliminar este conector?") == QMessageBox.Yes:
            del self.s.connectors[i]; self.s.save(); CN.sync(self.ctl.registry, self.s); self._fill_cn()

    # ---- gasto y diagnóstico
    def _fill_spend(self):
        from .. import usage as U
        s = U.summary(self.ctl.memory, self.s)
        t = (f"Gasto estimado — hoy: US$ {s['today']['cost']:.2f} ({s['today']['calls']} consultas) · "
             f"este mes: US$ {s['month']['cost']:.2f} ({s['month']['calls']} consultas)")
        if s["limit"] > 0:
            t += f" · {s['pct']:.0f} % del límite"
        self.lbl_spend.setText(t + ".  Los precios son una estimación; verifíquelos en anthropic.com/pricing.")

    def _reset_spend(self):
        if QMessageBox.question(self, "Gasto", "¿Reiniciar el contador de gasto?") == QMessageBox.Yes:
            self.ctl.memory.clear_usage(); self._fill_spend()

    def _diag(self):
        self.lbl_diag.setText("Generando el informe…"); self.ctl.run_diagnostic()

    def _diag_done(self, path: str):
        self.lbl_diag.setText("No se pudo generar el informe." if path.startswith("ERROR")
                              else f"Informe guardado en: {path}  (compártalo si necesita ayuda; no contiene claves)")

    def _build_security(self):
        w = QWidget(); v = QVBoxLayout(w)
        self.k_vc = QCheckBox("Permitir confirmar acciones por voz («sí», «confirmo»)")
        v.addWidget(self.k_vc)
        self.k_enc = QCheckBox("Cifrar la memoria en el disco (la clave se guarda en Windows; requiere reiniciar JINSEN)")
        v.addWidget(self.k_enc)
        hp = QHBoxLayout(); self.lbl_pin = QLabel(""); hp.addWidget(self.lbl_pin, 1)
        for t, fn in (("Configurar PIN…", self._pin_set), ("Quitar PIN", self._pin_clear), ("Exportar registro (CSV)…", self._export_log)):
            b = QPushButton(t); b.clicked.connect(fn); hp.addWidget(b)
        v.addLayout(hp)
        v.addWidget(QLabel("Aplicaciones autorizadas añadidas por usted (las básicas —Chrome, Word, Excel…— ya vienen incluidas):"))
        self.l_apps = QListWidget(); self.l_apps.setMaximumHeight(90); v.addWidget(self.l_apps)
        h = QHBoxLayout(); b1 = QPushButton("Quitar app seleccionada"); h.addWidget(b1); h.addStretch(); v.addLayout(h)
        b1.clicked.connect(self._rm_app)
        v.addWidget(QLabel("Carpetas adicionales autorizadas (además de su perfil de usuario):"))
        self.l_roots = QListWidget(); self.l_roots.setMaximumHeight(90); v.addWidget(self.l_roots)
        h = QHBoxLayout(); b2 = QPushButton("Añadir carpeta…"); b3 = QPushButton("Quitar"); h.addWidget(b2); h.addWidget(b3); h.addStretch(); v.addLayout(h)
        b2.clicked.connect(self._add_root); b3.clicked.connect(self._rm_root)
        v.addWidget(QLabel("Registro de acciones:"))
        self.t_log = QTableWidget(0, 4); self.t_log.setHorizontalHeaderLabels(["Hora", "Acción", "Resultado", "Detalle"])
        self.t_log.horizontalHeader().setStretchLastSection(True); self.t_log.setEditTriggers(QTableWidget.NoEditTriggers); self.t_log.verticalHeader().hide()
        v.addWidget(self.t_log, 1)
        b4 = QPushButton("Actualizar registro"); b4.clicked.connect(self._fill_log); v.addWidget(b4, 0, Qt.AlignLeft)
        self.tabs.addTab(w, "Seguridad")

    def _build_memory(self):
        w = QWidget(); v = QVBoxLayout(w)
        v.addWidget(QLabel("Lo que JINSEN recuerda de usted. Puede añadir, editar o eliminar cualquier recuerdo."))
        self.l_mem = QListWidget(); v.addWidget(self.l_mem, 1)
        h = QHBoxLayout()
        for t, fn in (("Añadir", self._mem_add), ("Editar", self._mem_edit), ("Eliminar", self._mem_del), ("Borrar todo", self._mem_clear)):
            b = QPushButton(t); b.clicked.connect(fn); h.addWidget(b)
        h.addStretch(); v.addLayout(h)
        self.tabs.addTab(w, "Memoria")

    # ------------------------------------------------------------ carga / aplicación
    def _fill_mics(self):
        self.c_out.clear(); self.c_out.addItem("Predeterminada del sistema", "")
        try:
            from ..voice.audio_in import list_output_devices
            for _, n in list_output_devices():
                self.c_out.addItem(n, n)
        except Exception:
            pass
        self.c_mic.clear(); self.c_mic.addItem("Predeterminado del sistema", "")
        try:
            from ..voice.audio_in import list_input_devices
            for _, n in list_input_devices():
                self.c_mic.addItem(n, n)
        except Exception:
            self.c_mic.addItem("(no se pudo listar los micrófonos)", "")

    @staticmethod
    def _sel(combo, value):
        i = combo.findData(value)
        if i >= 0:
            combo.setCurrentIndex(i)

    def load(self):
        s = self.s
        self.e_name.setText(s.user_name); self._sel(self.c_mode, s.mode); self._sel(self.c_accent, s.accent); self._sel(self.c_style, s.core_style)
        self.k_listen.setChecked(s.listen_on_start); self.k_greet.setChecked(s.greet_on_start)
        self.k_auto.setChecked(s.start_with_windows); self.k_min.setChecked(s.start_minimized)
        self.e_hk.setText(s.hotkey_toggle); self.e_hs.setText(s.hotkey_stop); self.e_hm.setText(s.hotkey_mic)
        self._fill_mics(); self._sel(self.c_mic, s.mic_device); self.sl_sens.setValue(s.mic_sensitivity)
        self.k_barge.setChecked(s.barge_in); self.k_aec.setChecked(s.echo_cancel); self.k_ns.setChecked(s.noise_suppression)
        e = self.ctl.echo
        self.lbl_aec.setText("Motor de eco: activo (WebRTC AEC3)." if e.available else f"Motor de eco: no activo ({e.error or 'sin detalle'}).")
        self.e_wake.setText(s.wake_word); self.k_wake.setChecked(s.wake_enabled)
        self._sel(self.c_stt, s.stt_model); self._sel(self.c_eng, s.voice_engine); self._sel(self.c_voice, s.voice_name)
        self.sl_rate.setValue(s.voice_rate); self.sl_pitch.setValue(s.voice_pitch); self.sl_vol.setValue(int(s.voice_volume * 100))
        self._sel(self.c_prov, s.provider); self.e_key.setText(get_api_key("anthropic")); self.c_model.setCurrentText(s.model)
        self.sp_tok.setValue(s.max_tokens); self.k_ws.setChecked(s.web_search)
        self.e_url.setText(s.local_base_url); self.e_lm.setText(s.local_model); self.e_city.setText(s.weather_city)
        self.k_vc.setChecked(s.voice_confirm); self.k_enc.setChecked(s.encrypt_db); self._pin_status()
        self.e_cc.setText(s.country_code); self.k_as.setChecked(s.auto_send); self._sel(self.c_em, s.email_mode)
        self._fill_rt(); self._fill_ct(); self._fill_cn()
        self.k_heard.setChecked(s.show_heard); self._sel(self.c_out, s.output_device)
        self.k_sm.setChecked(s.smart_model); self.c_mc.setCurrentText(s.model_complex); self.sp_lim.setValue(s.monthly_limit_usd)
        for it in self._perm_items():
            it.setCheckState(0, Qt.Unchecked if it.data(0, Qt.UserRole) in s.disabled_tools else Qt.Checked)
        self._fill_spend()
        self.e_upd.setText(s.update_url)
        self._sel(self.c_dev, s.stt_device); self._sel(self.c_pv, s.piper_voice); self.k_pre.setChecked(s.wake_prefilter)
        self.k_remote.setChecked(s.remote_enabled); self.lbl_remote.setText(self._remote_text() if s.remote_enabled else "")
        self._sel(self.c_theme, s.theme); self.c_scale.setCurrentIndex(max(0, self.c_scale.findData(s.font_scale)))
        self.k_hc.setChecked(s.high_contrast); self.k_rm.setChecked(s.reduce_motion)
        self._sel(self.c_style, s.answer_style)
        self.k_punct.setChecked(s.dictation_punct); self.k_filler.setChecked(s.filler); self.e_brief.setText(s.briefing_time)
        self.sp_chunk.setValue(s.dictation_chunk_s)
        self.e_tg.setText(get_api_key("telegram")); self.e_sh.setText(s.smtp_host); self.sp_sp.setValue(s.smtp_port)
        self.e_su.setText(s.smtp_user); self.e_sp.setText(get_api_key("mail")); self.e_ih.setText(s.imap_host)
        self.e_cid.setText(s.spotify_client_id)
        self.l_apps.clear(); self.l_apps.addItems([f"{k}  →  {v}" for k, v in s.allowed_apps.items()])
        self.l_roots.clear(); self.l_roots.addItems(s.extra_roots)
        self._fill_log(); self._fill_mem()

    def _gather(self):
        s = self.s
        s.user_name = self.e_name.text().strip(); s.mode = self.c_mode.currentData(); s.accent = self.c_accent.currentData(); s.core_style = self.c_style.currentData()
        s.listen_on_start = self.k_listen.isChecked(); s.greet_on_start = self.k_greet.isChecked()
        s.start_with_windows = self.k_auto.isChecked(); s.start_minimized = self.k_min.isChecked()
        s.hotkey_toggle = self.e_hk.text().strip() or s.hotkey_toggle; s.hotkey_stop = self.e_hs.text().strip() or s.hotkey_stop
        s.hotkey_mic = self.e_hm.text().strip() or s.hotkey_mic
        s.mic_device = self.c_mic.currentData() or ""; s.mic_sensitivity = self.sl_sens.value(); s.barge_in = self.k_barge.isChecked()
        s.echo_cancel = self.k_aec.isChecked(); s.noise_suppression = self.k_ns.isChecked()
        s.wake_word = self.e_wake.text().strip().lower() or "jinsen"; s.wake_enabled = self.k_wake.isChecked()
        s.stt_model = self.c_stt.currentData(); s.voice_engine = self.c_eng.currentData(); s.voice_name = self.c_voice.currentData()
        s.voice_rate = self.sl_rate.value(); s.voice_pitch = self.sl_pitch.value(); s.voice_volume = self.sl_vol.value() / 100
        s.provider = self.c_prov.currentData(); s.model = self.c_model.currentText().strip() or s.model
        s.max_tokens = self.sp_tok.value(); s.web_search = self.k_ws.isChecked()
        s.local_base_url = self.e_url.text().strip(); s.local_model = self.e_lm.text().strip(); s.weather_city = self.e_city.text().strip()
        s.voice_confirm = self.k_vc.isChecked(); s.encrypt_db = self.k_enc.isChecked()
        s.update_url = self.e_upd.text().strip()
        s.stt_device = self.c_dev.currentData(); s.piper_voice = self.c_pv.currentData(); s.wake_prefilter = self.k_pre.isChecked()
        s.remote_enabled = self.k_remote.isChecked()
        s.theme = self.c_theme.currentData(); s.font_scale = float(self.c_scale.currentData() or 1.0)
        s.high_contrast = self.k_hc.isChecked(); s.reduce_motion = self.k_rm.isChecked()
        s.answer_style = self.c_style.currentData()
        s.dictation_punct = self.k_punct.isChecked(); s.filler = self.k_filler.isChecked()
        b = self.e_brief.text().strip(); s.briefing_time = b if __import__("re").fullmatch(r"\d{1,2}:\d{2}", b) else ""
        s.dictation_chunk_s = float(self.sp_chunk.value())
        s.smtp_host = self.e_sh.text().strip(); s.smtp_port = self.sp_sp.value(); s.smtp_user = self.e_su.text().strip()
        s.imap_host = self.e_ih.text().strip(); s.spotify_client_id = self.e_cid.text().strip()
        s.show_heard = self.k_heard.isChecked(); s.output_device = self.c_out.currentData() or ""
        s.smart_model = self.k_sm.isChecked(); s.model_complex = self.c_mc.currentText().strip() or s.model_complex
        s.monthly_limit_usd = float(self.sp_lim.value())
        s.disabled_tools = [it.data(0, Qt.UserRole) for it in self._perm_items() if it.checkState(0) == Qt.Unchecked]
        s.country_code = "".join(ch for ch in self.e_cc.text() if ch.isdigit()) or "56"
        s.auto_send = self.k_as.isChecked(); s.email_mode = self.c_em.currentData()

    def apply(self):
        self._gather()
        ok = set_api_key(self.e_key.text().strip())
        set_api_key(self.e_tg.text().strip(), "telegram"); set_api_key(self.e_sp.text().strip(), "mail")
        self.s.save()
        self.applied.emit()
        if not ok:
            self.test_lbl.setText("No se pudo guardar la clave en el Administrador de credenciales.")

    # ------------------------------------------------------------ acciones
    def _try_voice(self):
        self._gather(); self.ctl.test_voice()

    def _try_echo(self):
        self._gather(); self.lbl_echo.setText("Probando… no hable ni toque nada durante unos 9 segundos."); self.ctl.test_echo()

    def _test_conn(self):
        self._gather(); set_api_key(self.e_key.text().strip())
        self.test_lbl.setText("Probando…")
        threading.Thread(target=lambda: self._test_done.emit(self.ctl.test_connection()), daemon=True).start()

    def _remote_url(self) -> str:
        from ..remote import lan_ip
        return f"http://{lan_ip()}:{self.s.remote_port}/?t={self.s.remote_token or '(se genera al guardar)'}"

    def _remote_token(self):
        import secrets
        self.s.remote_token = secrets.token_urlsafe(16); self.s.save(); self.lbl_remote.setText(self._remote_text())

    def _remote_text(self) -> str:
        return ("Abra en el navegador del celular (misma red Wi-Fi): " + self._remote_url() +
                "\n⚠ Sin cifrado (HTTP): úselo solo en una red de confianza; quien tenga el token puede darle órdenes a JINSEN.")

    def _pin_status(self):
        self.lbl_pin.setText("PIN para acciones críticas: " + ("ACTIVADO (solo se escribe en la ventana)" if self.s.pin_enabled else "desactivado"))

    def _pin_set(self):
        from PySide6.QtWidgets import QInputDialog
        p1, ok = QInputDialog.getText(self, "PIN", "Nuevo PIN (4 a 12 dígitos):", QLineEdit.Password)
        if not ok:
            return
        p2, ok = QInputDialog.getText(self, "PIN", "Repítalo:", QLineEdit.Password)
        if not ok or p1 != p2 or not self.ctl.set_pin(p1):
            QMessageBox.warning(self, "PIN", "Los PIN no coinciden o no son de 4 a 12 dígitos."); return
        self._pin_status()

    def _pin_clear(self):
        from PySide6.QtWidgets import QInputDialog
        cur = ""
        if self.s.pin_enabled:
            cur, ok = QInputDialog.getText(self, "PIN", "PIN actual:", QLineEdit.Password)
            if not ok:
                return
        if not self.ctl.clear_pin(cur):
            QMessageBox.warning(self, "PIN", "PIN incorrecto."); return
        self._pin_status()

    def _export_log(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exportar registro de acciones", "registro-jinsen.csv", "CSV (*.csv)")
        if path:
            n = self.ctl.memory.export_actions_csv(path)
            QMessageBox.information(self, "Registro", f"Se exportaron {n} acciones.")

    def _rm_app(self):
        it = self.l_apps.currentItem()
        if it:
            self.ctl.security.disallow_app(it.text().split("  →  ")[0]); self.l_apps.takeItem(self.l_apps.row(it))

    def _add_root(self):
        d = QFileDialog.getExistingDirectory(self, "Elija la carpeta a autorizar")
        if d and d not in self.s.extra_roots:
            self.s.extra_roots.append(d); self.s.save(); self.l_roots.addItem(d)

    def _rm_root(self):
        it = self.l_roots.currentItem()
        if it:
            self.s.extra_roots.remove(it.text()); self.s.save(); self.l_roots.takeItem(self.l_roots.row(it))

    def _fill_log(self):
        rows = self.ctl.memory.recent_actions(100)
        self.t_log.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, val in enumerate((datetime.fromtimestamp(r["ts"]).strftime("%d-%m %H:%M:%S"), r["tool"], r["outcome"], r["detail"] or r["args"])):
                self.t_log.setItem(i, j, QTableWidgetItem(str(val)))
        self.t_log.resizeColumnsToContents()

    def _fill_mem(self):
        self.l_mem.clear(); self._mems = self.ctl.memory.list_memories()
        for m in self._mems:
            self.l_mem.addItem(f"[{m['category']}] {m['content']}")

    def _mem_add(self):
        t, ok = QInputDialog.getText(self, "Nuevo recuerdo", "Contenido:")
        if ok and t.strip():
            self.ctl.memory.add_memory(t, "general"); self._fill_mem()

    def _mem_edit(self):
        i = self.l_mem.currentRow()
        if i < 0:
            return
        m = self._mems[i]
        t, ok = QInputDialog.getText(self, "Editar recuerdo", "Contenido:", text=m["content"])
        if ok and t.strip():
            self.ctl.memory.update_memory(m["id"], t); self._fill_mem()

    def _mem_del(self):
        i = self.l_mem.currentRow()
        if i >= 0:
            self.ctl.memory.delete_memory(self._mems[i]["id"]); self._fill_mem()

    def _mem_clear(self):
        from PySide6.QtWidgets import QMessageBox
        if QMessageBox.question(self, "Borrar memoria", "¿Eliminar TODOS los recuerdos?") == QMessageBox.Yes:
            self.ctl.memory.clear_memories(); self._fill_mem()
