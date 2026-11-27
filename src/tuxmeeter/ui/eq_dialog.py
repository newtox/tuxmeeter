from PySide6 import QtCore, QtWidgets

from ..config import default_eq
from ..i18n import tr
from ..labels import band_types, channel_name
from .widgets import EqCurve, Fader


class EqDialog(QtWidgets.QDialog):
    def __init__(self, strip):
        super().__init__(strip.window())
        self.strip = strip
        self.eq = strip.cfg["eq"]
        self.setWindowTitle(tr("EQ – {name} ({key})", name=channel_name(strip.cfg, strip.key), key=strip.key))
        root = QtWidgets.QVBoxLayout(self)

        top = QtWidgets.QHBoxLayout()
        self.enabled = QtWidgets.QCheckBox(tr("EQ enabled"))
        self.enabled.setChecked(self.eq["enabled"])
        self.enabled.toggled.connect(self.on_enabled)
        reset = QtWidgets.QPushButton(tr("Reset"))
        reset.clicked.connect(self.on_reset)
        top.addWidget(self.enabled)
        top.addStretch(1)
        top.addWidget(reset)
        root.addLayout(top)

        self.curve = EqCurve(self.eq, strip.win.engine.fs)
        root.addWidget(self.curve, 1)

        self.bands_row = QtWidgets.QHBoxLayout()
        root.addLayout(self.bands_row)
        self.build_bands()

    def build_bands(self):
        while self.bands_row.count():
            w = self.bands_row.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, band in enumerate(self.eq["bands"]):
            self.bands_row.addWidget(self.band_box(i, band))

    def band_box(self, i, band):
        box = QtWidgets.QGroupBox(tr("Band {n}", n=i + 1))
        v = QtWidgets.QVBoxLayout(box)
        on = QtWidgets.QCheckBox(tr("on"))
        on.setChecked(band.get("on", True))
        kind = QtWidgets.QComboBox()
        for label, value in band_types():
            kind.addItem(label, value)
        kind.setCurrentIndex(max(kind.findData(band["type"]), 0))
        freq = QtWidgets.QDoubleSpinBox()
        freq.setRange(20, 20000)
        freq.setDecimals(0)
        freq.setSuffix(" Hz")
        freq.setStepType(QtWidgets.QAbstractSpinBox.StepType.AdaptiveDecimalStepType)
        freq.setValue(band["freq"])
        gain = Fader(-180, 180, round(band["gain"] * 10))
        gain.setMinimumHeight(120)
        gain_label = QtWidgets.QLabel(f"{band['gain']:+.1f} dB")
        gain_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        q = QtWidgets.QDoubleSpinBox()
        q.setRange(0.1, 10.0)
        q.setSingleStep(0.1)
        q.setPrefix("Q ")
        q.setValue(band["q"])

        def sync_gain_enabled():
            gain.setEnabled(band["type"] not in ("highpass", "lowpass"))

        def set_field(field, value):
            band[field] = value
            if field == "type":
                sync_gain_enabled()
            self.changed()

        on.toggled.connect(lambda c: set_field("on", c))
        kind.currentIndexChanged.connect(lambda _: set_field("type", kind.currentData()))
        freq.valueChanged.connect(lambda val: set_field("freq", val))
        q.valueChanged.connect(lambda val: set_field("q", val))
        gain.valueChanged.connect(lambda val: (gain_label.setText(f"{val / 10:+.1f} dB"), set_field("gain", val / 10)))
        sync_gain_enabled()

        v.addWidget(on)
        v.addWidget(kind)
        v.addWidget(freq)
        v.addWidget(gain, 1, QtCore.Qt.AlignmentFlag.AlignHCenter)
        v.addWidget(gain_label)
        v.addWidget(q)
        return box

    def changed(self):
        self.strip.dsp.refresh_eq()
        self.curve.update()
        self.strip.sync_eq_button()
        self.strip.win.schedule_save()

    def on_enabled(self, on):
        self.eq["enabled"] = on
        self.changed()

    def on_reset(self):
        enabled = self.eq["enabled"]
        self.eq.clear()
        self.eq.update(default_eq())
        self.eq["enabled"] = enabled
        self.build_bands()
        self.changed()
