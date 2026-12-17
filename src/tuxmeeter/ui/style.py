from pathlib import Path
from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

RESOURCES = (Path(__file__).resolve().parent.parent / "resources").as_posix()

THEMES = {
    "dark": {
        "window": "#17181f",
        "base": "#1f2029",
        "alt": "#242531",
        "card": "#1d1e27",
        "text": "#ececf3",
        "muted": "#9c9db0",
        "border": "#33354a",
        "strong": "#444763",
        "field": "#4b4e6a",
        "button": "#272838",
        "hover": "#30324a",
        "accent": "#8b6cff",
        "accent2": "#22c3ff",
        "green": "#2fd08a",
        "amber": "#ffb547",
        "danger": "#ef4b5c",
        "selection": "rgba(139, 108, 255, 0.35)",
        "selected": "#ffffff",
        "meter": "#13141a",
        "tick": "#5a5d78",
        "grid": "#2a2e38",
        "zero": "#4a5060",
        "axis": "#7a8090",
        "off": "#6b7080",
        "idle": "#5a6070",
    },
    "light": {
        "window": "#f3f4fb",
        "base": "#ffffff",
        "alt": "#f7f7fd",
        "card": "#ffffff",
        "text": "#1c1d29",
        "muted": "#6b6d80",
        "border": "#dcdeec",
        "strong": "#bdb3f5",
        "field": "#c4c6dc",
        "button": "#ffffff",
        "hover": "#eceaff",
        "accent": "#6a4cff",
        "accent2": "#0aa7e6",
        "green": "#1fa86c",
        "amber": "#e0920f",
        "danger": "#e03e50",
        "selection": "rgba(106, 76, 255, 0.18)",
        "selected": "#1c1d29",
        "meter": "#e3e4ef",
        "tick": "#a5a8c0",
        "grid": "#e8e9f2",
        "zero": "#c3c5d6",
        "axis": "#6b6d80",
        "off": "#a5a8bc",
        "idle": "#a0a3b5",
    },
}

COLORS = dict(THEMES["dark"])
SECTIONS = {"hw_in": "accent", "virt_in": "accent2", "hw_bus": "green", "virt_bus": "amber"}


def section_color(kind):
    """The accent color of a mixer section, e.g. hw_in."""
    return COLORS[SECTIONS[kind]]


STYLE = Template("""
QMainWindow, QDialog { background: $window; }
QWidget { color: $text; font-size: 10pt; }
QScrollArea, QScrollArea > QWidget > QWidget { background: $window; border: none; }
QLabel { background: transparent; }
QLabel#sub { color: $muted; font-size: 8pt; }
QLabel#gain { font-family: monospace; font-weight: 600; }
QLabel#section { font-weight: 800; font-size: 9pt; padding: 2px 0; }
QLabel#panelTitle { font-size: 14pt; font-weight: 800; }
QLabel#warn { color: $amber; }
QLabel#status { color: $muted; }

QFrame#strip { background: $card; border: 1px solid $border; border-radius: 14px; }
QFrame#strip:hover { border-color: $strong; }
QFrame#strip[section="hw_in"] { border-top: 3px solid $accent; }
QFrame#strip[section="virt_in"] { border-top: 3px solid $accent2; }
QFrame#strip[section="hw_bus"] { border-top: 3px solid $green; }
QFrame#strip[section="virt_bus"] { border-top: 3px solid $amber; }
QFrame#sep { background: $border; border: none; }

QLineEdit#title { background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 2px;
    font-weight: 800; font-size: 11pt; }
QLineEdit#title[bus="true"] { font-size: 10pt; }
QLineEdit#title:hover { background: $hover; }
QLineEdit#title:focus { background: $base; border-color: $accent; }

QPushButton { background: $button; color: $text; border: 1px solid $border; border-radius: 9px;
    padding: 5px 10px; min-height: 18px; }
QPushButton:hover { border-color: $accent; background: $hover; }
QPushButton:pressed { background: $accent; color: white; }
QPushButton:disabled { color: $muted; }
QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent, stop:1 $accent2);
    color: white; border: none; font-weight: 700; padding: 7px 18px; }
QPushButton#primary:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #9b82ff, stop:1 #4dd0ff); }
QPushButton#tool { font-weight: 600; padding: 6px 14px; }
QToolBar { background: $window; border: none; padding: 6px 10px 2px 10px; spacing: 8px; }
QToolBar QToolButton { background: $button; color: $text; border: 1px solid $border; border-radius: 9px;
    padding: 6px 12px; font-weight: 600; }
QToolBar QToolButton:hover { border-color: $accent; background: $hover; }
QToolBar QToolButton:pressed { background: $accent; color: white; }
QToolBar QToolButton#qt_toolbar_ext_button { padding: 2px; min-width: 18px; }
QToolButton#reload[state="busy"] { color: $accent2; border-color: $accent2; }
QToolButton#reload[state="ok"] { background: rgba(47, 208, 138, 0.18); border-color: $green; color: $green; }
QToolButton#reload[state="error"] { background: rgba(239, 75, 92, 0.18); border-color: $danger; color: $danger; }
QStatusBar { background: $window; color: $muted; }
QStatusBar::item { border: none; }
QStatusBar QLabel { color: $muted; font-size: 8.5pt; padding: 0 6px; }
QPushButton#small { padding: 3px 4px; border-radius: 8px; }

QPushButton#route { padding: 0; border-radius: 6px; font-size: 8.5pt; font-weight: 700; color: $muted; }
QPushButton#route:hover { color: $text; }
QPushButton#route:checked { background: $accent; border-color: $accent; color: white; }
QPushButton#route[virt="true"]:checked { background: $green; border-color: $green; color: #0d2b1e; }

QPushButton#eq, QPushButton#fx { font-weight: 700; padding: 3px 0; }
QPushButton#eq[active="true"] { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ff9f43, stop:1 $amber);
    border: none; color: #2b1a00; }
QPushButton#fx[active="true"] { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent, stop:1 $accent2);
    border: none; color: white; }
QPushButton#mute { font-weight: 800; }
QPushButton#mute:checked { background: $danger; border-color: $danger; color: white; }
QPushButton#monitor { padding: 0; }
QPushButton#solo { padding: 0; font-weight: 800; }
QPushButton#solo:checked { background: $amber; border-color: $amber; color: #1c1d29; }
QPushButton#mute[silenced="true"] { border-color: $amber; color: $amber; }
QPushButton#monitor:checked { background: $accent2; border-color: $accent2; }
QFrame#monitorBox { background: $card; border: 1px solid $border; border-radius: 10px; }
QPushButton#default { padding: 3px 2px; }
QPushButton#default[active="true"] { background: rgba(47, 208, 138, 0.18); border-color: $green; color: $green;
    font-weight: 700; }

QToolButton { background: $button; color: $text; border: 1px solid $border; border-radius: 8px; padding: 3px 9px; }
QToolButton:hover { border-color: $accent; background: $hover; }
QToolButton:pressed { background: $accent; color: white; }
QToolButton#add { font-size: 13pt; font-weight: 800; padding: 0; }
QToolButton#add:hover { background: $accent; color: white; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: $base; color: $text; border: 1px solid $border;
    border-radius: 8px; padding: 4px 8px; selection-background-color: $accent; }
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover { border-color: $field; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: $accent; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox::down-arrow { image: url($res/chevron-down.svg); width: 10px; height: 10px; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {
    border: none; width: 16px; background: transparent; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url($res/chevron-up.svg); width: 9px; height: 9px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url($res/chevron-down.svg); width: 9px; height: 9px; }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::down-button:hover { background: $hover; border-radius: 4px; }
QComboBox QAbstractItemView { background: $base; color: $text; border: 1px solid $border; padding: 4px;
    selection-background-color: $accent; selection-color: white; outline: 0; }
QComboBox QAbstractItemView::item { min-height: 24px; padding: 2px 6px; }
QComboBox QAbstractItemView::item:hover { background: $hover; }

QSlider::groove:vertical { width: 6px; background: $base; border: 1px solid $border; border-radius: 3px; }
QSlider::add-page:vertical { border-radius: 3px;
    background: qlineargradient(x1:0, y1:1, x2:0, y2:0, stop:0 $accent, stop:1 $accent2); }
QSlider::sub-page:vertical { background: transparent; }
QSlider::handle:vertical { background: white; border: 3px solid $accent; height: 12px; width: 18px;
    margin: 0 -9px; border-radius: 8px; }
QSlider::handle:vertical:hover { border-color: $accent2; }
QSlider::handle:vertical:disabled { background: $muted; border-color: $border; }
QSlider::add-page:vertical:disabled { background: $border; }
QSlider::groove:horizontal { height: 6px; background: $border; border-radius: 3px; }
QSlider::sub-page:horizontal { border-radius: 3px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent, stop:1 $accent2); }
QSlider::handle:horizontal { background: white; border: 3px solid $accent; width: 12px; height: 12px;
    margin: -6px 0; border-radius: 9px; }
QSlider::handle:horizontal:hover { border-color: $accent2; }

QCheckBox { spacing: 8px; }
QCheckBox::indicator, QListWidget::indicator { width: 16px; height: 16px; border-radius: 5px;
    border: 1px solid $border; background: $base; }
QCheckBox::indicator:hover, QListWidget::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked, QListWidget::indicator:checked { background: $accent; border-color: $accent; }

QListWidget { background: $base; color: $text; border: 1px solid $border; border-radius: 12px; padding: 4px;
    outline: 0; }
QListWidget::item { padding: 6px; border-radius: 8px; }
QListWidget::item:hover { background: $hover; }
QListWidget::item:selected { background: $selection; color: $selected; }
QListWidget#pickerList::item:selected { background: $hover; }
QDialog#picker { background: $window; border: 1px solid $accent; border-radius: 12px; }

QGroupBox { border: 1px solid $border; border-radius: 12px; margin-top: 16px; padding: 12px 8px 8px 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 6px; color: $accent; font-weight: 700; }

QMenuBar { background: $window; color: $text; padding: 2px; }
QMenuBar::item { padding: 5px 10px; border-radius: 6px; background: transparent; }
QMenuBar::item:selected { background: $hover; }
QMenuBar::item:pressed { background: $accent; color: white; }
QMenu { background: $base; color: $text; border: 1px solid $border; border-radius: 10px; padding: 5px; }
QMenu::item { padding: 6px 22px 6px 14px; border-radius: 6px; background: transparent; }
QMenu::item:selected { background: $accent; color: white; }
QMenu::item:disabled { color: $muted; }
QMenu::separator { height: 1px; background: $border; margin: 5px 8px; }
QMenu::indicator { width: 14px; height: 14px; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $border; border-radius: 4px; min-height: 30px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: $border; border-radius: 4px; min-width: 30px; }
QScrollBar::handle:hover { background: $accent; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {
    width: 0; height: 0; background: none; }
QToolTip { background: $base; color: $text; border: 1px solid $accent; border-radius: 6px; padding: 4px; }
QMessageBox QLabel { color: $text; }
""")


def resolve_theme(name, app=None):
    """The theme to use: dark or light as named, or for system the desktop's color scheme.
    Falls back to dark if Qt can't tell.
    """
    if name in THEMES:
        return name
    app = app or QApplication.instance()
    hints = app.styleHints() if app is not None else None
    if not hasattr(hints, "colorScheme"):
        return "dark"
    return "light" if hints.colorScheme() == Qt.ColorScheme.Light else "dark"


def apply_theme(app, name="dark"):
    """Applies the theme's colors to the palette and the stylesheet of the whole app."""
    COLORS.clear()
    COLORS.update(THEMES[resolve_theme(name, app)])
    app.setStyle("Fusion")
    p = QPalette()
    roles = {
        QPalette.ColorRole.Window: COLORS["window"],
        QPalette.ColorRole.WindowText: COLORS["text"],
        QPalette.ColorRole.Base: COLORS["base"],
        QPalette.ColorRole.AlternateBase: COLORS["alt"],
        QPalette.ColorRole.Text: COLORS["text"],
        QPalette.ColorRole.Button: COLORS["button"],
        QPalette.ColorRole.ButtonText: COLORS["text"],
        QPalette.ColorRole.Highlight: COLORS["accent"],
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.ToolTipBase: COLORS["base"],
        QPalette.ColorRole.ToolTipText: COLORS["text"],
        QPalette.ColorRole.PlaceholderText: COLORS["muted"],
        QPalette.ColorRole.Link: COLORS["accent"],
        QPalette.ColorRole.Mid: COLORS["border"],
    }
    for role, value in roles.items():
        p.setColor(role, QColor(value))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor(COLORS["muted"]))
    app.setPalette(p)
    app.setStyleSheet(STYLE.substitute(COLORS, res=RESOURCES))
