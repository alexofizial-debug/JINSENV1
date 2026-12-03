"""JINSEN — punto de entrada."""
import sys

from app import APP_NAME, __version__


def main() -> int:
    from PySide6.QtCore import QObject, QSharedMemory, Qt, Signal
    from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

    if sys.platform == "win32":
        try:                                   # icono propio en la barra de tareas
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JINSEN.Assistant.1")
        except Exception:
            pass

    from app.config import Settings, data_dir
    from app.logger import setup_logging
    setup_logging(debug="--debug" in sys.argv)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")

    lock = QSharedMemory("JINSEN_single_instance")
    if not lock.create(1):
        QMessageBox.information(None, APP_NAME, "JINSEN ya está en ejecución (revise la bandeja del sistema).")
        return 0

    from app.controller import Controller
    from app.hotkeys import Hotkeys
    from app.memory import Memory
    from app.security import Security
    from app.tools import build_registry
    from app.ui import theme
    from app.ui.floating import FloatingWindow
    from app.ui.history_dialog import HistoryDialog
    from app.ui.main_window import MainWindow
    from app.ui.settings_window import SettingsWindow
    from app.ui.tray import Tray, app_icon
    from app.ui.wizard import Wizard

    settings = Settings.load()
    from app import vault
    key = vault.get_db_key() if settings.encrypt_db else None           # memoria cifrada en el disco (clave en Windows)
    memory = Memory(data_dir() / "jinsen.db", key)
    if memory.recovered:
        QMessageBox.warning(None, APP_NAME, "No pude abrir su memoria cifrada (¿cambió la clave de Windows?). "
                            "Se conservó el archivo anterior como jinsen.corrupt y se inició una memoria nueva.")
    ctl = Controller(settings, memory, Security(settings), build_registry())
    app.setWindowIcon(app_icon())

    win, flt = MainWindow(), FloatingWindow()
    sw = SettingsWindow(ctl)
    tray = Tray()

    def accent():
        theme.configure(settings.theme, settings.font_scale, settings.high_contrast)
        app.setStyleSheet(theme.stylesheet(theme.accent(settings.accent)))
        win.apply_accent(settings.accent); flt.apply_accent(settings.accent)
        win.core.set_style(settings.core_style); flt.core.set_style(settings.core_style)
        light = settings.theme == "light"
        win.apply_accessibility(light, settings.reduce_motion)
        flt.core.set_light(light); flt.core.set_reduce(settings.reduce_motion)
    accent()

    # --- controlador -> interfaz
    for w in (win, flt):
        ctl.state.connect(w.set_state)
    ctl.level.connect(win.set_level); ctl.level.connect(flt.core.set_level)
    ctl.user_said.connect(win.set_user)
    ctl.heard.connect(lambda t, v: win.set_heard(t, v) if settings.show_heard else win.set_heard_visible(False))
    ctl.assistant_said.connect(win.set_assistant)
    ctl.assistant_said.connect(lambda t: flt.text.setText(t[-160:]))
    ctl.confirm_asked.connect(lambda t, c, v: (win.show_confirm(t, c, v), win.show(), win.raise_()))
    ctl.confirm_closed.connect(win.hide_confirm)
    ctl.pin_needed.connect(win.set_pin_mode); ctl.pin_wrong.connect(win.pin_failed); win.pin_submitted.connect(ctl.submit_pin)
    look = {"state": "idle", "label": "", "mic": False}
    def refresh_tray():
        tray.set_look(look["state"], theme.accent(settings.accent), look["mic"], look["label"])
    ctl.state.connect(lambda st, lab: (look.update(state=st, label=lab), refresh_tray()))
    ctl.mic_changed.connect(lambda on: (win.set_mic(on), flt.b_mic.setChecked(on), tray.a_mic.setChecked(on), look.update(mic=on), refresh_tray()))
    ctl.wake_changed.connect(win.set_wake)
    ctl.busy_changed.connect(win.set_busy)
    ctl.notice.connect(win.notice)
    ctl.toast.connect(lambda t, m: tray.showMessage(t, m, QSystemTrayIcon.Information, 6000))
    ctl.update_available.connect(lambda v, n: (tray.showMessage("JINSEN — actualización", f"Versión {v} disponible. Diga «instala la actualización».", QSystemTrayIcon.Information, 10000), win.notice(f"Actualización {v} disponible", 8000)))
    ctl.quit_requested.connect(lambda: quit_app())
    ctl.reminder.connect(lambda t: tray.showMessage("Recordatorio", t, QSystemTrayIcon.Information, 8000))
    ctl.settings_applied.connect(accent)
    sw.applied.connect(ctl.apply_settings)

    # --- interfaz -> controlador
    win.send_text.connect(ctl.submit_text)
    win.mic_clicked.connect(ctl.toggle_mic); flt.mic_clicked.connect(ctl.toggle_mic)
    win.wake_clicked.connect(ctl.toggle_wake)
    win.stop_clicked.connect(ctl.stop_all)
    win.confirm_answer.connect(ctl.resolve_confirm)

    def show_main():
        win.show(); win.setWindowState(win.windowState() & ~Qt.WindowMinimized); win.raise_(); win.activateWindow()

    def toggle_float():
        if flt.isVisible():
            flt.hide()
        else:
            if len(settings.float_pos) == 2:
                flt.move(*settings.float_pos)
            else:
                g = app.primaryScreen().availableGeometry(); flt.move(g.right() - flt.width() - 24, g.bottom() - 340)
            flt.show()

    def show_settings():
        sw.show(); sw.raise_(); sw.activateWindow()

    hist = {}
    def show_history():
        d = HistoryDialog(memory, win); hist["d"] = d; d.exec()

    def quit_app():
        if remote_srv["s"]:
            remote_srv["s"].stop()
        ctl.shutdown(); hk.stop(); tray.hide(); memory.close(); app.quit()

    win.settings_clicked.connect(show_settings); win.history_clicked.connect(show_history)
    win.quit_clicked.connect(quit_app)
    flt.expand_clicked.connect(show_main)
    flt.moved.connect(lambda x, y: (settings.float_pos.__setitem__(slice(None), [x, y]), settings.save()))
    tray.a_show.triggered.connect(show_main); tray.a_float.triggered.connect(toggle_float)
    tray.a_mic.triggered.connect(lambda _=False: ctl.toggle_mic()); tray.a_set.triggered.connect(show_settings)
    tray.a_stop.triggered.connect(ctl.stop_all); tray.a_quit.triggered.connect(quit_app)
    tray.activated.connect(lambda r: show_main() if r == QSystemTrayIcon.Trigger else None)

    class Bridge(QObject):
        toggle, stop, mic = Signal(), Signal(), Signal()
    br = Bridge(); br.toggle.connect(toggle_float); br.stop.connect(ctl.stop_all); br.mic.connect(ctl.toggle_mic)
    hk = Hotkeys({settings.hotkey_toggle: br.toggle.emit, settings.hotkey_stop: br.stop.emit, settings.hotkey_mic: br.mic.emit})
    hk.start()

    # --- control remoto desde el celular (desactivado por defecto)
    from app import remote
    class RB(QObject):
        say = Signal(str)
    rb = RB(); rb.say.connect(ctl.submit_text)
    remote_srv = {"s": None}
    def apply_remote():
        if remote_srv["s"]:
            remote_srv["s"].stop(); remote_srv["s"] = None
        if settings.remote_enabled:
            if not settings.remote_token:
                import secrets
                settings.remote_token = secrets.token_urlsafe(16); settings.save()
            srv = remote.RemoteServer(settings.remote_token, rb.say.emit, ctl.stop_all, ctl.toggle_mic, ctl.remote_status)
            try:
                srv.start("0.0.0.0", settings.remote_port); remote_srv["s"] = srv
            except OSError as e:
                win.notice(f"No pude iniciar el control remoto: {e}", 6000)
    apply_remote(); ctl.settings_applied.connect(apply_remote)

    if QSystemTrayIcon.isSystemTrayAvailable():
        tray.show()

    minimized = "--minimized" in sys.argv or settings.start_minimized
    if not settings.first_run_done:
        Wizard(ctl, win).exec()
    if minimized and tray.isVisible():
        toggle_float()
    else:
        win.show()
    ctl.start(greet=not minimized)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
