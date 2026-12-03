"""Historial de conversaciones."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import QDialog, QHBoxLayout, QListWidget, QPushButton, QVBoxLayout


class HistoryDialog(QDialog):
    def __init__(self, memory, parent=None):
        super().__init__(parent)
        self.memory = memory
        self.setWindowTitle("Historial"); self.resize(560, 520)
        v = QVBoxLayout(self)
        self.list = QListWidget(); self.list.setWordWrap(True)
        v.addWidget(self.list)
        h = QHBoxLayout(); h.addStretch()
        clr = QPushButton("Borrar historial"); close = QPushButton("Cerrar"); close.setObjectName("primary")
        h.addWidget(clr); h.addWidget(close); v.addLayout(h)
        clr.clicked.connect(self._clear); close.clicked.connect(self.accept)
        self.refresh()

    def refresh(self):
        self.list.clear()
        rows = self.memory.recent_messages(200)
        if not rows:
            self.list.addItem("Aún no hay conversaciones.")
        for m in rows:
            who = "Usted" if m["role"] == "user" else "JINSEN"
            self.list.addItem(f"[{datetime.fromtimestamp(m['ts']):%d-%m %H:%M}] {who}: {m['text']}")
        self.list.scrollToBottom()

    def _clear(self):
        self.memory.clear_messages(); self.refresh()
