STYLE = """
QWidget { background: #1a1c22; color: #d8dbe2; font-size: 10pt; }
QFrame#strip { background: #242731; border: 1px solid #323643; border-radius: 10px; }
QFrame#strip[bus="true"] { background: #20232b; }
QLabel#section { color: #8a90a0; font-weight: bold; padding: 2px 4px; }
QLabel#sub { color: #7a8090; font-size: 8pt; background: transparent; }
QLabel#gain { font-family: monospace; background: transparent; }
QLineEdit#title { background: transparent; border: none; font-weight: bold; font-size: 11pt; }
QLineEdit#title[bus="true"] { font-size: 9.5pt; }
QLineEdit#title:focus { background: #1a1c22; border: 1px solid #3d7eff; border-radius: 4px; }
QPushButton { background: #2f333e; border: 1px solid #3b404d; border-radius: 6px; padding: 4px 6px; }
QPushButton:hover { background: #383d4a; }
QPushButton:checked { background: #3d7eff; border-color: #3d7eff; color: white; }
QPushButton#route { padding: 3px 0px; font-size: 9pt; }
QPushButton#route[virt="true"]:checked { background: #2fb67c; border-color: #2fb67c; }
QPushButton#mute:checked { background: #e5484d; border-color: #e5484d; }
QPushButton#eq[active="true"] { background: #b8860b; border-color: #d4a017; color: white; }
QComboBox { background: #2f333e; border: 1px solid #3b404d; border-radius: 6px; padding: 3px 6px; }
QComboBox QAbstractItemView { background: #2a2d36; selection-background-color: #3d7eff; }
QSlider::groove:vertical { width: 6px; background: #101216; border-radius: 3px; }
QSlider::handle:vertical { height: 28px; margin: 0 -11px; background: #cfd3dc; border-radius: 4px; }
QSlider::handle:vertical:disabled { background: #555a66; }
QGroupBox { border: 1px solid #323643; border-radius: 8px; margin-top: 14px; padding: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; color: #8a90a0; }
QDoubleSpinBox { background: #2f333e; border: 1px solid #3b404d; border-radius: 6px; padding: 2px 4px; }
QScrollArea { border: none; }
QFrame#sep { background: #323643; }
"""
