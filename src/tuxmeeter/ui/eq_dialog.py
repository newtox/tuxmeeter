from PySide6 import QtCore, QtWidgets

from ..config import MAX_BANDS, default_eq, new_band
from ..i18n import tr
from ..labels import band_types, channel_name
from ..presets import PresetError, export_eq, import_eq
from .files import ask_open, ask_save, safe_name
from .widgets import EqCurve, Fader

GAINLESS = ("highpass", "lowpass", "bandpass", "notch")


class EqDialog(QtWidgets.QDialog):
    def __init__(self, strip):
        super().__init__(strip.window())
        self.strip = strip
        self.eq = strip.cfg["eq"]
        self.resize(1000, 640)
        root = QtWidgets.QVBoxLayout(self)

        top = QtWidgets.QHBoxLayout()
        self.enabled = QtWidgets.QCheckBox(tr("EQ enabled"))
        self.enabled.setChecked(self.eq["enabled"])
        self.enabled.toggled.connect(self.on_enabled)
        top.addWidget(self.enabled)
        top.addSpacing(16)
        top.addWidget(QtWidgets.QLabel(tr("Preamp")))
        self.preamp = QtWidgets.QDoubleSpinBox()
        self.preamp.setRange(-30, 30)
        self.preamp.setDecimals(1)
        self.preamp.setSingleStep(0.5)
        self.preamp.setSuffix(" dB")
        self.preamp.setValue(self.eq.get("preamp", 0.0))
        self.preamp.valueChanged.connect(self.on_preamp)
        top.addWidget(self.preamp)
        top.addStretch(1)
        for label, slot in ((tr("Import …"), self.on_import), (tr("Export …"), self.on_export),
                            (tr("Reset"), self.on_reset)):
            btn = QtWidgets.QPushButton(label)
            btn.clicked.connect(slot)
            top.addWidget(btn)
        root.addLayout(top)

        self.curve = EqCurve(self.eq, strip.win.engine.fs)
        root.addWidget(self.curve, 1)

        bar = QtWidgets.QHBoxLayout()
        self.count = QtWidgets.QLabel()
        self.count.setObjectName("sub")
        self.add_btn = QtWidgets.QPushButton(tr("+ Band"))
        self.add_btn.clicked.connect(self.on_add_band)
        bar.addWidget(self.count)
        bar.addStretch(1)
        bar.addWidget(self.add_btn)
        root.addLayout(bar)

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumHeight(330)
        self.scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(self.scroll)
        self.build_bands()
        self.retitle()

    def retitle(self):
        self.setWindowTitle(tr("EQ – {name} ({key})", name=channel_name(self.strip.cfg, self.strip.key),
                               key=self.strip.key))

    def build_bands(self):
        """Rebuilds the row of band controls and the band counter, e.g. after adding or removing a band."""
        holder = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        for i, band in enumerate(self.eq["bands"]):
            row.addWidget(self.band_box(i, band))
        row.addStretch(1)
        self.scroll.setWidget(holder)
        self.count.setText(tr("{n} of {max} bands", n=len(self.eq["bands"]), max=MAX_BANDS))
        self.add_btn.setEnabled(len(self.eq["bands"]) < MAX_BANDS)

    def band_box(self, i, band):
        """Builds the controls of one band. Changes are written straight into the band's config.
        Filter types without gain disable the gain fader.
        """
        box = QtWidgets.QGroupBox(tr("Band {n}", n=i + 1))
        box.setFixedWidth(140)
        v = QtWidgets.QVBoxLayout(box)
        head = QtWidgets.QHBoxLayout()
        on = QtWidgets.QCheckBox(tr("on"))
        on.setChecked(band.get("on", True))
        remove = QtWidgets.QToolButton()
        remove.setText("×")
        remove.setToolTip(tr("Remove band"))
        remove.clicked.connect(lambda: self.on_remove_band(band))
        head.addWidget(on)
        head.addStretch(1)
        head.addWidget(remove)
        kind = QtWidgets.QComboBox()
        for label, value in band_types():
            kind.addItem(label, value)
        kind.setCurrentIndex(max(kind.findData(band["type"]), 0))
        freq = QtWidgets.QDoubleSpinBox()
        freq.setRange(10, 22000)
        freq.setDecimals(0)
        freq.setSuffix(" Hz")
        freq.setStepType(QtWidgets.QAbstractSpinBox.StepType.AdaptiveDecimalStepType)
        freq.setValue(band["freq"])
        gain = Fader(-300, 300, round(band["gain"] * 10))
        gain.setMinimumHeight(110)
        gain_label = QtWidgets.QLabel(f"{band['gain']:+.1f} dB")
        gain_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        q = QtWidgets.QDoubleSpinBox()
        q.setRange(0.05, 30.0)
        q.setDecimals(2)
        q.setSingleStep(0.1)
        q.setPrefix("Q ")
        q.setValue(band["q"])

        def sync_gain_enabled():
            gain.setEnabled(band["type"] not in GAINLESS)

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

        v.addLayout(head)
        v.addWidget(kind)
        v.addWidget(freq)
        v.addWidget(gain, 1, QtCore.Qt.AlignmentFlag.AlignHCenter)
        v.addWidget(gain_label)
        v.addWidget(q)
        return box

    def changed(self):
        """Applies an EQ change to the audio, redraws the curve and saves the config soon."""
        self.strip.dsp.refresh_eq()
        self.curve.update()
        self.strip.sync_eq_button()
        self.strip.win.schedule_save()

    def replace_eq(self, eq):
        """Replaces the whole EQ, e.g. with an imported preset, and updates all controls.
        The EQ dict itself stays the same object, because the channel config points to it.
        """
        self.eq.clear()
        self.eq.update(eq)
        self.enabled.blockSignals(True)
        self.enabled.setChecked(self.eq["enabled"])
        self.enabled.blockSignals(False)
        self.preamp.blockSignals(True)
        self.preamp.setValue(self.eq["preamp"])
        self.preamp.blockSignals(False)
        self.build_bands()
        self.changed()

    def on_enabled(self, on):
        """Switches the EQ on or off and updates the EQ entry in the effects dialog too."""
        self.eq["enabled"] = on
        self.changed()
        if self.strip.fx_dialog is not None:
            self.strip.fx_dialog.sync_eq_item()

    def sync_enabled(self):
        """Updates the checkbox after the EQ was switched on or off elsewhere."""
        self.enabled.blockSignals(True)
        self.enabled.setChecked(self.eq["enabled"])
        self.enabled.blockSignals(False)
        self.curve.update()

    def on_preamp(self, value):
        self.eq["preamp"] = value
        self.changed()

    def on_add_band(self):
        """Adds a band in the middle of the largest frequency gap, so it doesn't land on an existing one."""
        bands = self.eq["bands"]
        if len(bands) >= MAX_BANDS:
            return
        freqs = sorted(b["freq"] for b in bands)
        freq = 1000.0
        if freqs:
            gaps = [(b / a, (a * b) ** 0.5) for a, b in zip([20.0, *freqs], [*freqs, 20000.0], strict=True)]
            freq = round(max(gaps)[1])
        bands.append(new_band("peak", freq))
        bands.sort(key=lambda b: b["freq"])
        self.build_bands()
        self.changed()

    def on_remove_band(self, band):
        self.eq["bands"] = [b for b in self.eq["bands"] if b is not band]
        self.build_bands()
        self.changed()

    def on_reset(self):
        """Puts the bands back to the defaults and keeps the EQ on or off."""
        eq = default_eq()
        eq["enabled"] = self.eq["enabled"]
        self.replace_eq(eq)

    def on_import(self):
        path = ask_open(self, tr("Import EQ preset"),
                        tr("EQ presets (*.json *.txt);;All files (*)"))
        if not path:
            return
        try:
            eq = import_eq(path)
        except (OSError, PresetError) as e:
            QtWidgets.QMessageBox.warning(self, tr("Import EQ preset"), tr("Could not import: {error}", error=e))
            return
        self.replace_eq(eq)

    def on_export(self):
        path = ask_save(self, tr("Export EQ preset"),
                        tr("TuxMeeter EQ (*.json);;Equalizer APO / AutoEQ (*.txt)"),
                        safe_name(channel_name(self.strip.cfg, self.strip.key)) + "-eq")
        if not path:
            return
        try:
            export_eq(self.eq, path)
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, tr("Export EQ preset"), tr("Could not export: {error}", error=e))
