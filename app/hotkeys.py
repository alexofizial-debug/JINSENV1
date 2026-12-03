"""Atajos de teclado globales (funcionan aunque JINSEN esté en segundo plano)."""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


class Hotkeys:
    def __init__(self, mapping: dict):
        """mapping: {"<ctrl>+<alt>+j": callback, ...}"""
        self._cfg = {k: v for k, v in mapping.items() if k}
        self._l = None

    def start(self) -> bool:
        try:
            from pynput import keyboard
            self._l = keyboard.GlobalHotKeys(self._cfg)
            self._l.daemon = True
            self._l.start()
            return True
        except Exception:
            log.warning("No se pudieron registrar los atajos globales", exc_info=True)
            return False

    def stop(self) -> None:
        if self._l:
            try:
                self._l.stop()
            except Exception:
                pass
