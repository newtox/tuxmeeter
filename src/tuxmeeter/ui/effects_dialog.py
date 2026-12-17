import math

from PySide6 import QtCore, QtGui, QtWidgets

from ..effects import EQ_SLOT, REGISTRY, default_params, effect_types, eq_slot, new_effect_cfg
from ..i18n import tr
from ..labels import channel_name
from ..presets import PresetError, effect_name, export_effects, import_effects
from .files import ask_open, ask_save, safe_name
from .icons import icon
from .style import COLORS

STEPS = 1000


class EffectPicker(QtWidgets.QDialog):
    picked = QtCore.Signal(str)

    def __init__(self, parent):
        super().__init__(parent, QtCore.Qt.WindowType.Popup)
        self.setObjectName("picker")
        self.resize(420, 480)
        v = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QHBoxLayout()
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText(tr("Search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        close = QtWidgets.QToolButton()
        close.setText("×")
        close.clicked.connect(self.close)
        head.addWidget(self.search, 1)
        head.addWidget(close)
        v.addLayout(head)

        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("pickerList")
        self.list.itemActivated.connect(lambda item: self.choose(item.data(QtCore.Qt.ItemDataRole.UserRole)))
        v.addWidget(self.list, 1)
        for cls in effect_types():
            item = QtWidgets.QListWidgetItem()
            item.setData(QtCore.Qt.ItemDataRole.UserRole, cls.kind)
            item.setData(QtCore.Qt.ItemDataRole.UserRole + 1, f"{cls.name} {cls.category}".casefold())
            row = QtWidgets.QWidget()
            h = QtWidgets.QHBoxLayout(row)
            h.setContentsMargins(8, 4, 8, 4)
            name = QtWidgets.QLabel(cls.name)
            category = QtWidgets.QLabel(cls.category)
            category.setObjectName("sub")
            add = QtWidgets.QToolButton()
            add.setText("+")
            add.setObjectName("add")
            add.setFixedSize(30, 28)
            add.setToolTip(tr("Add {effect}", effect=cls.name))
            add.clicked.connect(lambda _c=False, k=cls.kind: self.choose(k))
            h.addWidget(name)
            h.addSpacing(6)
            h.addWidget(category)
            h.addStretch(1)
            h.addWidget(add)
            item.setSizeHint(row.sizeHint() + QtCore.QSize(0, 12))
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
        self.search.setFocus()

    def apply_filter(self, text):
        """Hides the effects whose name and category don't contain the search text."""
        needle = text.casefold().strip()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(bool(needle) and needle not in item.data(QtCore.Qt.ItemDataRole.UserRole + 1))

    def choose(self, kind):
        """Reports the chosen effect type and closes the picker."""
        self.picked.emit(kind)
        self.close()


class FloatControl(QtWidgets.QWidget):
    changed = QtCore.Signal(float)

    def __init__(self, param, value):
        super().__init__()
        self.param = param
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setRange(0, STEPS)
        self.spin = QtWidgets.QDoubleSpinBox()
        self.spin.setRange(param.minimum, param.maximum)
        self.spin.setDecimals(param.decimals)
        self.spin.setSingleStep(10 ** -param.decimals if param.decimals else 1)
        if param.unit:
            self.spin.setSuffix(f" {param.unit}")
        self.spin.setFixedWidth(110)
        h.addWidget(self.slider, 1)
        h.addWidget(self.spin)
        self.set_value(value)
        self.slider.valueChanged.connect(self.on_slider)
        self.spin.valueChanged.connect(self.on_spin)

    def to_slider(self, value):
        """Converts a value to a slider position, on a log scale for parameters like frequencies."""
        p = self.param
        if p.log and p.minimum > 0:
            pos = math.log(value / p.minimum) / math.log(p.maximum / p.minimum)
        else:
            pos = (value - p.minimum) / (p.maximum - p.minimum)
        return round(min(max(pos, 0.0), 1.0) * STEPS)

    def from_slider(self, pos):
        """Converts a slider position back to a value, see to_slider()."""
        p = self.param
        t = pos / STEPS
        if p.log and p.minimum > 0:
            return p.minimum * (p.maximum / p.minimum) ** t
        return p.minimum + t * (p.maximum - p.minimum)

    def set_value(self, value):
        """Sets slider and spin box without triggering a change."""
        for w in (self.slider, self.spin):
            w.blockSignals(True)
        self.spin.setValue(value)
        self.slider.setValue(self.to_slider(value))
        for w in (self.slider, self.spin):
            w.blockSignals(False)

    def on_slider(self, pos):
        value = round(self.from_slider(pos), self.param.decimals)
        self.spin.blockSignals(True)
        self.spin.setValue(value)
        self.spin.blockSignals(False)
        self.changed.emit(value)

    def on_spin(self, value):
        self.slider.blockSignals(True)
        self.slider.setValue(self.to_slider(value))
        self.slider.blockSignals(False)
        self.changed.emit(value)


class ParamPanel(QtWidgets.QWidget):
    def __init__(self, dialog, fx_cfg):
        super().__init__()
        self.dialog = dialog
        self.fx_cfg = fx_cfg
        self.cls = REGISTRY[fx_cfg["type"]]
        v = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(self.cls.name)
        title.setObjectName("panelTitle")
        reset = QtWidgets.QPushButton(tr("Reset"))
        reset.clicked.connect(self.on_reset)
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(reset)
        v.addLayout(head)
        self.status = QtWidgets.QLabel()
        self.status.setObjectName("warn")
        self.status.setWordWrap(True)
        self.status.hide()
        v.addWidget(self.status)
        form = QtWidgets.QFormLayout()
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.controls = {}
        for param in self.cls.params:
            widget = self.make_control(param)
            self.controls[param.key] = widget
            form.addRow(param.label, widget)
        v.addLayout(form)
        v.addStretch(1)
        self.show_status()

    def make_control(self, param):
        """Builds the right control for a parameter: slider, spin box, checkbox, list or file picker.
        Changes go straight to the effect.
        """
        value = self.fx_cfg["params"][param.key]
        if param.kind == "float":
            w = FloatControl(param, float(value))
            w.changed.connect(lambda val, k=param.key: self.set_param(k, val))
            return w
        if param.kind == "int":
            w = QtWidgets.QSpinBox()
            w.setRange(int(param.minimum), int(param.maximum))
            if param.unit:
                w.setSuffix(f" {param.unit}")
            w.setValue(int(value))
            w.valueChanged.connect(lambda val, k=param.key: self.set_param(k, int(val)))
            return w
        if param.kind == "bool":
            w = QtWidgets.QCheckBox()
            w.setChecked(bool(value))
            w.toggled.connect(lambda val, k=param.key: self.set_param(k, bool(val)))
            return w
        if param.kind == "choice":
            w = QtWidgets.QComboBox()
            for key, label in param.choices:
                w.addItem(label, key)
            w.setCurrentIndex(max(w.findData(value), 0))
            w.currentIndexChanged.connect(lambda _i, k=param.key, box=w: self.set_param(k, box.currentData()))
            return w
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        line = QtWidgets.QLineEdit(str(value))
        line.setReadOnly(True)
        browse = QtWidgets.QPushButton(tr("Choose …"))

        def pick(_c=False, k=param.key, edit=line):
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, param.label, edit.text() or "",
                                                            tr("WAV files (*.wav);;All files (*)"))
            if path:
                edit.setText(path)
                self.set_param(k, path)

        browse.clicked.connect(pick)
        h.addWidget(line, 1)
        h.addWidget(browse)
        return w

    def set_param(self, key, value):
        """Saves a parameter, applies it to the running effect and shows any error it reports."""
        self.fx_cfg["params"][key] = value
        fx = self.dialog.dsp.effect_for(self.fx_cfg)
        if fx is not None:
            fx.update()
        self.show_status()
        self.dialog.strip.win.schedule_save()

    def show_status(self):
        """Shows the effect's error, e.g. a missing library or an impulse response that can't be loaded."""
        fx = self.dialog.dsp.effect_for(self.fx_cfg)
        error = getattr(fx, "error", "") if fx is not None else ""
        if error and fx.kind == "convolver":
            error = tr("Could not load the file: {error}", error=error)
        self.status.setText(error)
        self.status.setVisible(bool(error))

    def on_reset(self):
        """Puts all parameters back to their defaults."""
        defaults = default_params(self.fx_cfg["type"])
        for param in self.cls.params:
            self.fx_cfg["params"][param.key] = defaults[param.key]
        fx = self.dialog.dsp.effect_for(self.fx_cfg)
        if fx is not None:
            fx.update()
        self.dialog.show_panel(self.fx_cfg)
        self.dialog.strip.win.schedule_save()


class EffectsDialog(QtWidgets.QDialog):
    def __init__(self, strip):
        super().__init__(strip.window())
        self.strip = strip
        self.dsp = strip.dsp
        self.resize(860, 520)
        root = QtWidgets.QHBoxLayout(self)

        left = QtWidgets.QVBoxLayout()
        self.add_btn = QtWidgets.QPushButton(tr("+ Add effect"))
        self.add_btn.setObjectName("primary")
        self.add_btn.clicked.connect(self.open_picker)
        left.addWidget(self.add_btn)
        self.list = QtWidgets.QListWidget()
        self.list.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(QtCore.Qt.DropAction.MoveAction)
        self.list.currentItemChanged.connect(self.on_current)
        self.list.itemChanged.connect(self.on_item_changed)
        self.list.model().rowsMoved.connect(self.on_moved)
        self.list.setMinimumWidth(230)
        left.addWidget(self.list, 1)
        hint = QtWidgets.QLabel(tr("Drag to reorder · checkbox bypasses an effect"))
        hint.setObjectName("sub")
        hint.setWordWrap(True)
        left.addWidget(hint)
        row = QtWidgets.QHBoxLayout()
        self.remove_btn = QtWidgets.QPushButton(tr("Remove"))
        self.remove_btn.clicked.connect(self.on_remove)
        row.addWidget(self.remove_btn)
        for label, slot in ((tr("Import …"), self.on_import), (tr("Export …"), self.on_export)):
            btn = QtWidgets.QPushButton(label)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        left.addLayout(row)
        root.addLayout(left)

        self.panel_area = QtWidgets.QScrollArea()
        self.panel_area.setWidgetResizable(True)
        root.addWidget(self.panel_area, 1)
        QtGui.QShortcut(QtGui.QKeySequence.StandardKey.Delete, self.list, activated=self.on_remove)
        self.rebuild()
        self.retitle()

    @property
    def chain(self):
        """The channel's effect list in the config, created if it doesn't exist yet."""
        return self.strip.cfg.setdefault("effects", [])

    def retitle(self):
        self.setWindowTitle(tr("Effects – {name} ({key})", name=channel_name(self.strip.cfg, self.strip.key),
                               key=self.strip.key))

    def rebuild(self, select=None):
        """Rebuilds the effect list and selects the given effect, or the first one.
        Adds the EQ entry if the chain has none, so it can be moved like the other effects.
        """
        if not any(c.get("type") == EQ_SLOT for c in self.chain):
            self.chain.append(eq_slot())
            self.dsp.refresh_effects()
        self.list.blockSignals(True)
        self.list.clear()
        for fx_cfg in self.chain:
            is_eq = fx_cfg["type"] == EQ_SLOT
            item = QtWidgets.QListWidgetItem(effect_name(fx_cfg["type"]))
            if is_eq:
                item.setIcon(icon("equalizer", COLORS["amber"], size=16))
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable | QtCore.Qt.ItemFlag.ItemIsDragEnabled)
            item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsDropEnabled)
            enabled = self.strip.cfg["eq"]["enabled"] if is_eq else fx_cfg.get("enabled", True)
            item.setCheckState(QtCore.Qt.CheckState.Checked if enabled else QtCore.Qt.CheckState.Unchecked)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, id(fx_cfg))
            self.list.addItem(item)
        self.list.blockSignals(False)
        target = select if select is not None else (self.chain[0] if self.chain else None)
        if target is not None:
            for i, fx_cfg in enumerate(self.chain):
                if fx_cfg is target:
                    self.list.setCurrentRow(i)
        self.show_panel(target)
        self.sync_remove_button(target)

    def sync_remove_button(self, fx_cfg):
        """The EQ can't be removed, only switched off."""
        self.remove_btn.setEnabled(fx_cfg is not None and fx_cfg.get("type") != EQ_SLOT)

    def cfg_for(self, item):
        """The effect config behind a list item. Items store the config's id(), not a copy."""
        if item is None:
            return None
        key = item.data(QtCore.Qt.ItemDataRole.UserRole)
        return next((c for c in self.chain if id(c) == key), None)

    def show_panel(self, fx_cfg):
        """Shows the parameters of the selected effect, a hint for the EQ, or a hint if there are no effects."""
        if fx_cfg is None:
            empty = QtWidgets.QLabel(tr("No effects yet. Click “+ Add effect” to start."))
            empty.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            empty.setObjectName("sub")
            self.panel_area.setWidget(empty)
            return
        if fx_cfg.get("type") == EQ_SLOT:
            self.panel_area.setWidget(self.eq_panel())
            return
        self.panel_area.setWidget(ParamPanel(self, fx_cfg))

    def eq_panel(self):
        """The panel for the EQ entry: explains its position in the chain and opens the EQ."""
        panel = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(panel)
        title = QtWidgets.QLabel(effect_name(EQ_SLOT))
        title.setObjectName("panelTitle")
        text = QtWidgets.QLabel(tr("The equalizer runs at this position in the chain. Drag it up or down to "
                                   "change the order, e.g. EQ before a limiter."))
        text.setWordWrap(True)
        text.setObjectName("sub")
        button = QtWidgets.QPushButton(tr("Open EQ …"))
        button.setObjectName("primary")
        button.clicked.connect(self.strip.open_eq)
        v.addWidget(title)
        v.addWidget(text)
        v.addWidget(button, 0, QtCore.Qt.AlignmentFlag.AlignLeft)
        v.addStretch(1)
        return panel

    def sync_eq_item(self):
        """Updates the EQ's checkbox after it was switched on or off in the EQ dialog."""
        for i in range(self.list.count()):
            item = self.list.item(i)
            fx_cfg = self.cfg_for(item)
            if fx_cfg is not None and fx_cfg["type"] == EQ_SLOT:
                self.list.blockSignals(True)
                item.setCheckState(QtCore.Qt.CheckState.Checked if self.strip.cfg["eq"]["enabled"]
                                   else QtCore.Qt.CheckState.Unchecked)
                self.list.blockSignals(False)

    def commit(self, select=None, rebuild=True):
        """Applies a change of the chain to the audio, updates the FX button and saves soon.

        Args:
            select: The effect to select after rebuilding the list.
            rebuild: Rebuild the list, not needed if it already shows the change.
        """
        self.dsp.refresh_effects()
        self.strip.sync_fx_button()
        self.strip.win.schedule_save()
        if rebuild:
            self.rebuild(select)

    def open_picker(self):
        picker = EffectPicker(self)
        picker.picked.connect(self.add_effect)
        pos = self.add_btn.mapToGlobal(QtCore.QPoint(0, self.add_btn.height()))
        picker.move(pos)
        picker.show()

    def add_effect(self, kind):
        """Adds a new effect with default parameters, before the EQ if the EQ is last."""
        fx_cfg = new_effect_cfg(kind)
        if self.chain and self.chain[-1]["type"] == EQ_SLOT:
            self.chain.insert(len(self.chain) - 1, fx_cfg)
        else:
            self.chain.append(fx_cfg)
        self.commit(fx_cfg)

    def on_current(self, current, _previous):
        fx_cfg = self.cfg_for(current)
        self.show_panel(fx_cfg)
        self.sync_remove_button(fx_cfg)

    def on_item_changed(self, item):
        """The checkbox bypasses the effect. For the EQ entry it switches the EQ on or off."""
        fx_cfg = self.cfg_for(item)
        if fx_cfg is None:
            return
        on = item.checkState() == QtCore.Qt.CheckState.Checked
        if fx_cfg["type"] == EQ_SLOT:
            self.strip.cfg["eq"]["enabled"] = on
            self.dsp.refresh_eq()
            self.strip.sync_eq_button()
            if self.strip.eq_dialog is not None:
                self.strip.eq_dialog.sync_enabled()
            self.strip.win.schedule_save()
            return
        fx_cfg["enabled"] = on
        self.commit(rebuild=False)

    def on_moved(self, *_args):
        """Applies the new order after an effect was dragged."""
        order = [self.list.item(i).data(QtCore.Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        by_id = {id(c): c for c in self.chain}
        self.chain[:] = [by_id[k] for k in order if k in by_id]
        self.commit(rebuild=False)

    def on_remove(self):
        """Removes the selected effect and selects the one that took its place."""
        fx_cfg = self.cfg_for(self.list.currentItem())
        if fx_cfg is None or fx_cfg["type"] == EQ_SLOT:
            return
        row = self.list.currentRow()
        self.chain[:] = [c for c in self.chain if c is not fx_cfg]
        select = self.chain[min(row, len(self.chain) - 1)] if self.chain else None
        self.commit(select)

    def on_import(self):
        """Imports an effect chain and asks whether it replaces the current one or is added to it.
        Only one EQ entry is kept.
        """
        path = ask_open(self, tr("Import effects"), tr("Effect presets (*.json);;All files (*)"))
        if not path:
            return
        try:
            chain = import_effects(path)
        except (OSError, PresetError) as e:
            QtWidgets.QMessageBox.warning(self, tr("Import effects"), tr("Could not import: {error}", error=e))
            return
        if not chain:
            QtWidgets.QMessageBox.information(self, tr("Import effects"), tr("The file contains no supported effects."))
            return
        if self.chain:
            box = QtWidgets.QMessageBox(self)
            box.setWindowTitle(tr("Import effects"))
            box.setText(tr("Replace the current effects or add the imported ones at the end?"))
            replace = box.addButton(tr("Replace"), QtWidgets.QMessageBox.ButtonRole.AcceptRole)
            box.addButton(tr("Add"), QtWidgets.QMessageBox.ButtonRole.ActionRole)
            box.addButton(QtWidgets.QMessageBox.StandardButton.Cancel)
            box.exec()
            clicked = box.clickedButton()
            if clicked is box.button(QtWidgets.QMessageBox.StandardButton.Cancel):
                return
            if clicked is replace:
                self.chain.clear()
        self.chain.extend(chain)
        seen_eq = False
        for fx_cfg in list(self.chain):
            if fx_cfg["type"] == EQ_SLOT:
                if seen_eq:
                    self.chain.remove(fx_cfg)
                seen_eq = True
        self.commit(chain[0])

    def on_export(self):
        """Exports the chain as a TuxMeeter effects preset."""
        if not any(c["type"] != EQ_SLOT for c in self.chain):
            QtWidgets.QMessageBox.information(self, tr("Export effects"), tr("There are no effects to export."))
            return
        path = ask_save(self, tr("Export effects"), tr("TuxMeeter effects (*.json)"),
                        safe_name(channel_name(self.strip.cfg, self.strip.key)) + "-effects")
        if not path:
            return
        try:
            export_effects(self.chain, path)
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, tr("Export effects"), tr("Could not export: {error}", error=e))
