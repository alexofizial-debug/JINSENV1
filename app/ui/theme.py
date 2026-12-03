"""Colores, iconos SVG y hoja de estilos (estética oscura minimalista)."""
from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PALETTES = {
    "dark": dict(bg="#0a0b0e", panel="#14161b", line="#252830", txt="#e9ebef", muted="#8b919d", bg2="#15171d"),
    "light": dict(bg="#f4f5f8", panel="#ffffff", line="#cfd4dc", txt="#1b1e24", muted="#5b6270", bg2="#ffffff"),
}
CONTRAST = {"dark": dict(line="#7b8190", muted="#c9cedb"), "light": dict(line="#3d4452", muted="#2c323d")}
OPTS = {"theme": "dark", "scale": 1.0, "contrast": False}
PAL = dict(PALETTES["dark"])
BG, PANEL, LINE, TXT, MUTED = PAL["bg"], PAL["panel"], PAL["line"], PAL["txt"], PAL["muted"]


def configure(theme: str = "dark", scale: float = 1.0, contrast: bool = False) -> None:
    """Aplica tema (dark|light), escala de texto y alto contraste a todo lo que se dibuje después."""
    global BG, PANEL, LINE, TXT, MUTED
    theme = theme if theme in PALETTES else "dark"
    PAL.clear()
    PAL.update(PALETTES[theme])
    if contrast:
        PAL.update(CONTRAST[theme])
    OPTS.update(theme=theme, scale=max(0.8, min(1.8, float(scale or 1.0))), contrast=bool(contrast))
    BG, PANEL, LINE, TXT, MUTED = PAL["bg"], PAL["panel"], PAL["line"], PAL["txt"], PAL["muted"]


def px(n: float) -> int:
    """Tamaño de texto en píxeles según la escala elegida."""
    return max(8, round(n * OPTS["scale"]))
ACCENTS = {"red": "#ff3040", "blue": "#2896ff", "cyan": "#1edeeb", "green": "#2ee678", "purple": "#a55fff",
           "pink": "#ff55af", "orange": "#ff781e", "gold": "#f0cd50", "white": "#9db4ff", "rainbow": "#a55fff"}
AMBER = "#ffb020"

_SVG = {
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    "wake": '<path d="M13 3 5 14h6l-1 7 8-11h-6z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/>',
    "history": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "power": '<path d="M12 3v8M6.3 6.8a8 8 0 1 0 11.4 0"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    "expand": '<path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
}


def svg_icon(name: str, color: str, size: int = 22) -> QIcon:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{_SVG[name]}</svg>')
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(scale)
    return QIcon(pm)


def accent(name: str) -> str:
    return ACCENTS.get(name, ACCENTS["red"])


def rgb(hexcolor: str) -> str:
    c = QColor(hexcolor)
    return f"{c.red()},{c.green()},{c.blue()}"


def stylesheet(acc: str) -> str:
    return f"""
* {{ font-family: 'Segoe UI', 'Inter', sans-serif; }}
QWidget {{ color: {TXT}; font-size: {px(14)}px; }}
QMainWindow, QDialog, QWizard, QWizardPage, QWidget#win, QTabWidget > QStackedWidget > QWidget {{ background: {BG}; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#status {{ color: {acc}; font-size: {px(13)}px; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QListWidget, QTableWidget, QTreeWidget {{
    background: {PANEL}; border: 1px solid {LINE}; border-radius: 10px; padding: 8px 10px;
    selection-background-color: {acc}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {acc}; }}
QComboBox QAbstractItemView {{ background: {PANEL}; selection-background-color: {acc}; border: 1px solid {LINE}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QPushButton {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 10px; padding: 8px 16px; }}
QPushButton:hover {{ border-color: {MUTED}; }}
QPushButton:focus {{ border-color: {acc}; }}
QPushButton#primary {{ background: {acc}; border-color: {acc}; color: white; }}
QPushButton#danger {{ border-color: {acc}; color: {acc}; }}
QPushButton#icon {{ border-radius: 23px; padding: 0; min-width: 46px; max-width: 46px; min-height: 46px; max-height: 46px; }}
QPushButton#icon:checked {{ border-color: {acc}; }}
QPushButton#icon[stop="true"] {{ border-color: {acc}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {LINE}; background: {PANEL}; }}
QCheckBox::indicator:checked {{ background: {acc}; border-color: {acc}; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {acc}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::sub-page:horizontal {{ background: {acc}; border-radius: 2px; }}
QTabWidget::pane {{ border: 1px solid {LINE}; border-radius: 12px; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 9px 16px; border: none; }}
QTabBar::tab:selected {{ color: {TXT}; border-bottom: 2px solid {acc}; }}
QProgressBar {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 6px; height: 10px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {acc}; border-radius: 5px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QHeaderView::section {{ background: {PANEL}; color: {MUTED}; border: none; padding: 6px; }}
QToolTip {{ background: {PANEL}; color: {TXT}; border: 1px solid {LINE}; padding: 4px; }}
QGroupBox {{ border: 1px solid {LINE}; border-radius: 10px; margin-top: 12px; padding-top: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; color: {MUTED}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QTreeWidget::item {{ padding: 3px 2px; color: {TXT}; }}
QTreeWidget::item:hover {{ background: {LINE}; }}
QTreeView::indicator, QListView::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {MUTED}; background: {PANEL}; }}
QTreeView::indicator:checked {{ background: {acc}; border-color: {acc}; }}
QTreeView::indicator:indeterminate {{ background: rgba({rgb(acc)},110); border-color: {acc}; }}
QTreeView::branch {{ background: transparent; }}
"""
