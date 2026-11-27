import os
import threading
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from .. import desktop_entry
from ..config import BUFFER_SIZES, channel_cfg, is_enabled, save_config
from ..constants import APP_NAME, HW_BUSES, HW_INPUTS, NODE_PREFIX, VIRT_BUSES, VIRT_INPUTS, virt_desc
from ..i18n import available_languages, tr
from ..labels import channel_name, labeled
from ..pipewire import get_default, list_nodes
from ..presets import PresetError, export_settings, import_settings
from ..voicemeeter import VoicemeeterError, import_voicemeeter
from .channels_dialog import ChannelsDialog
from .files import ask_open, ask_save
from .strip import Strip
from .style import SECTION_COLORS

ICON_PATH = Path(__file__).resolve().parent.parent / "resources" / "icon.png"
RELOAD_ICON = "🔄  "
SECTION_ICONS = {"hw_in": "🎤", "virt_in": "💻", "hw_bus": "🔊", "virt_bus": "🎙"}


class DeviceScan(QtCore.QObject):
    done = QtCore.Signal(object, object, str)

    def __init__(self):
        super().__init__()
        self.running = False

    def start(self):
        self.running = True
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        try:
            nodes = list_nodes()
            defaults = {kind: get_default(kind) for kind in ("sink", "source")}
            result = (nodes, defaults, "")
        except (RuntimeError, ValueError, OSError) as e:
            result = (None, None, str(e) or e.__class__.__name__)
        self.running = False
        self.done.emit(*result)


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, cfg, engine, linker, devices=None):
        super().__init__()
        self.cfg, self.engine, self.linker, self.devices = cfg, engine, linker, devices
        self.status_note = ""
        self.restart_requested = False
        self.tray = None
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QtGui.QIcon(str(ICON_PATH)))
        self.resize(1920, 720)

        self.save_timer = QtCore.QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(400)
        self.save_timer.timeout.connect(lambda: save_config(self.cfg))

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(12, 8, 12, 8)
        root.setSpacing(10)

        top = QtWidgets.QHBoxLayout()
        top.setSpacing(8)
        self.reload_btn = QtWidgets.QPushButton(RELOAD_ICON + tr("Reload devices"))
        self.reload_btn.setObjectName("reload")
        self.reload_btn.setFixedHeight(34)
        self.reload_btn.clicked.connect(self.refresh_devices)
        self.reload_btn.setMinimumWidth(240)
        self.scan = DeviceScan()
        self.scan.done.connect(self.on_scan_done)
        self.spin_frame = 0
        self.spin_timer = QtCore.QTimer(self)
        self.spin_timer.setInterval(80)
        self.spin_timer.timeout.connect(self.spin)
        self.reset_timer = QtCore.QTimer(self)
        self.reset_timer.setSingleShot(True)
        self.reset_timer.setInterval(3000)
        self.reset_timer.timeout.connect(self.reset_reload_button)
        self.status = QtWidgets.QLabel()
        self.status.setObjectName("sub")
        top.addWidget(self.reload_btn)
        for text, slot in (("🎚  " + tr("Channels …"), self.open_channels),
                           ("📥  " + tr("Import Voicemeeter settings …"), self.import_voicemeeter)):
            btn = QtWidgets.QPushButton(text)
            btn.setObjectName("tool")
            btn.setFixedHeight(34)
            btn.clicked.connect(slot)
            top.addWidget(btn)
        top.addSpacing(16)
        top.addWidget(self.build_monitor_controls())
        top.addStretch(1)
        top.addWidget(self.status)
        root.addLayout(top)

        self.strips = []
        self.sources, self.sinks = [], []
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        root.addWidget(self.scroll, 1)
        self.build_mixer()

        hint = QtWidgets.QLabel(
            tr("Assign programs to a virtual input with <b>Apps …</b> · pick <b>TuxMeeter-B1–B3</b> as the microphone "
               "in Discord/OBS · double-click a fader to reset it to 0 dB"))
        hint.setObjectName("sub")
        root.addWidget(hint)

        self.build_menu()

        self.meter_timer = QtCore.QTimer(self)
        self.meter_timer.timeout.connect(self.tick)
        self.meter_timer.start(33)
        self.status_timer = QtCore.QTimer(self)
        self.status_timer.timeout.connect(self.update_status)
        self.status_timer.start(1000)

    def build_menu(self):
        file_menu = self.menuBar().addMenu(tr("&File"))
        file_menu.addAction(tr("Import settings …"), self.import_settings)
        file_menu.addAction(tr("Export settings …"), self.export_settings)
        file_menu.addAction(tr("Import Voicemeeter settings …"), self.import_voicemeeter)
        file_menu.addSeparator()
        if os.environ.get("APPIMAGE"):
            file_menu.addAction(tr("Add to application menu"), self.add_to_app_menu)
            file_menu.addAction(tr("Remove from application menu"), self.remove_from_app_menu)
            file_menu.addSeparator()
        self.autostart_action = file_menu.addAction(tr("Start at login"))
        self.autostart_action.setCheckable(True)
        self.autostart_action.setChecked(desktop_entry.autostart_enabled())
        self.autostart_action.toggled.connect(self.set_autostart)
        file_menu.addSeparator()
        quit_action = file_menu.addAction(tr("Quit"), self.quit_app)
        quit_action.setShortcut(QtGui.QKeySequence("Ctrl+Q"))

        view = self.menuBar().addMenu(tr("&View"))
        view.addAction(tr("Channels …"), self.open_channels)
        tray_action = view.addAction(tr("Keep running in the tray when closed"))
        tray_action.setCheckable(True)
        tray_action.setChecked(self.cfg["close_to_tray"])
        tray_action.toggled.connect(self.set_close_to_tray)
        tray_action.setEnabled(QtWidgets.QSystemTrayIcon.isSystemTrayAvailable())
        buffer_menu = view.addMenu(tr("Buffer size"))
        buffer_group = QtGui.QActionGroup(self)
        for size in BUFFER_SIZES:
            label = tr("Automatic (set by other apps)") if not size else tr(
                "{n} samples (~{ms} ms)", n=size, ms=round(size / 48))
            action = buffer_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.cfg["buffer"] == size)
            action.triggered.connect(lambda _c=False, s=size: self.set_buffer(s))
            buffer_group.addAction(action)
        lang_menu = view.addMenu(tr("Language"))
        group = QtGui.QActionGroup(self)
        for code, label in available_languages().items():
            action = lang_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.cfg["language"] == code)
            action.triggered.connect(lambda _c=False, c=code: self.set_language(c))
            group.addAction(action)

    def import_settings(self):
        path = ask_open(self, tr("Import settings"), tr("TuxMeeter settings (*.json);;All files (*)"))
        if not path:
            return
        try:
            new = import_settings(path)
        except (OSError, PresetError) as e:
            QtWidgets.QMessageBox.warning(self, tr("Import settings"), tr("Could not import: {error}", error=e))
            return
        answer = QtWidgets.QMessageBox.question(
            self, tr("Import settings"),
            tr("This replaces all channels, routing, EQs and effects. TuxMeeter restarts afterwards. Continue?"))
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        self.apply_imported(new)

    def apply_imported(self, new):
        new["language"] = self.cfg["language"]
        new["menu_entry_asked"] = self.cfg["menu_entry_asked"]
        self.cfg.clear()
        self.cfg.update(new)
        save_config(self.cfg)
        self.restart_requested = True
        QtWidgets.QApplication.quit()

    def import_voicemeeter(self):
        title = tr("Import Voicemeeter settings")
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, title, str(Path.home()), tr("Voicemeeter settings (*.xml);;All files (*)"))
        if not path:
            return
        try:
            sources, sinks = list_nodes()
        except (RuntimeError, ValueError):
            sources, sinks = [], []
        try:
            result = import_voicemeeter(path, sources, sinks)
        except (OSError, VoicemeeterError) as e:
            QtWidgets.QMessageBox.warning(self, title, tr("Could not import: {error}", error=e))
            return
        lines = [f"• {note}" for note in result.notes]
        if result.unmatched:
            lines.append("")
            lines.append(tr("No matching Linux device found for:"))
            lines += [f"• {name}" for name in result.unmatched]
            lines.append(tr("Pick these devices in the mixer after the restart."))
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle(title)
        box.setIcon(QtWidgets.QMessageBox.Icon.Question)
        box.setText(
            tr("This replaces all channels, routing, EQs and effects. TuxMeeter restarts afterwards. Continue?"))
        box.setInformativeText("\n".join(lines))
        box.setStandardButtons(QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.Cancel)
        if box.exec() == QtWidgets.QMessageBox.StandardButton.Yes:
            self.apply_imported(result.cfg)

    def export_settings(self):
        path = ask_save(self, tr("Export settings"), tr("TuxMeeter settings (*.json)"), "tuxmeeter-settings")
        if not path:
            return
        try:
            export_settings(self.cfg, path)
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, tr("Export settings"), tr("Could not export: {error}", error=e))

    def add_to_app_menu(self):
        try:
            desktop_entry.install(os.environ["APPIMAGE"], ICON_PATH)
        except (OSError, KeyError) as e:
            QtWidgets.QMessageBox.warning(self, APP_NAME, tr("Could not create the menu entry: {error}", error=e))
            return
        QtWidgets.QMessageBox.information(
            self, APP_NAME,
            tr("{app} is now in your application menu. If you move the AppImage, add it again.", app=APP_NAME),
        )

    def remove_from_app_menu(self):
        desktop_entry.remove()
        self.status_note = tr("Menu entry removed.")

    def offer_app_menu(self):
        appimage = os.environ.get("APPIMAGE")
        if not appimage or self.cfg["menu_entry_asked"] or desktop_entry.is_installed(appimage):
            return
        self.cfg["menu_entry_asked"] = True
        save_config(self.cfg)
        answer = QtWidgets.QMessageBox.question(self, APP_NAME, tr("Add {app} to your application menu?", app=APP_NAME))
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            self.add_to_app_menu()

    def set_buffer(self, size):
        if size == self.cfg["buffer"]:
            return
        self.cfg["buffer"] = size
        save_config(self.cfg)
        answer = QtWidgets.QMessageBox.question(
            self, APP_NAME, tr("The buffer size changes after a restart. Restart now?"))
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            self.restart_requested = True
            QtWidgets.QApplication.quit()

    def set_language(self, code):
        if code == self.cfg["language"]:
            return
        self.cfg["language"] = code
        save_config(self.cfg)
        answer = QtWidgets.QMessageBox.question(
            self, APP_NAME, tr("The language will change after a restart. Restart now?"))
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            self.restart_requested = True
            QtWidgets.QApplication.quit()

    def build_monitor_controls(self):
        box = QtWidgets.QFrame()
        box.setObjectName("monitorBox")
        h = QtWidgets.QHBoxLayout(box)
        h.setContentsMargins(10, 2, 10, 2)
        h.setSpacing(8)
        label = QtWidgets.QLabel("🎧  " + tr("Listen on"))
        label.setToolTip(tr("Channels with 🎧 switched on are played on this output so you can hear yourself"))
        self.monitor_combo = QtWidgets.QComboBox()
        self.monitor_combo.setFixedHeight(28)
        self.monitor_combo.setMinimumContentsLength(12)
        self.monitor_combo.currentIndexChanged.connect(self.on_monitor_bus)
        self.monitor_slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.monitor_slider.setRange(-400, 60)
        self.monitor_slider.setFixedWidth(140)
        self.monitor_slider.setValue(round(self.cfg["monitor"]["gain_db"] * 10))
        self.monitor_slider.valueChanged.connect(self.on_monitor_gain)
        self.monitor_label = QtWidgets.QLabel()
        self.monitor_label.setObjectName("gain")
        self.monitor_label.setMinimumWidth(64)
        self.on_monitor_gain(self.monitor_slider.value())
        for w in (label, self.monitor_combo, self.monitor_slider, self.monitor_label):
            h.addWidget(w)
        return box

    def fill_monitor_combo(self):
        self.monitor_combo.blockSignals(True)
        self.monitor_combo.clear()
        for bus in HW_BUSES:
            if self.is_enabled(bus):
                self.monitor_combo.addItem(labeled(self.cfg["buses"][bus], bus), bus)
        index = self.monitor_combo.findData(self.cfg["monitor"]["bus"])
        if index < 0 and self.monitor_combo.count():
            index = 0
            self.cfg["monitor"]["bus"] = self.monitor_combo.itemData(0)
        self.monitor_combo.setCurrentIndex(index)
        self.monitor_combo.blockSignals(False)

    def on_monitor_bus(self, _):
        bus = self.monitor_combo.currentData()
        if bus:
            self.cfg["monitor"]["bus"] = bus
            for strip in self.strips:
                strip.sync_monitor_tooltip()
            self.changed()

    def on_monitor_gain(self, value):
        self.cfg["monitor"]["gain_db"] = value / 10
        self.monitor_label.setText(f"{value / 10:+.1f} dB")
        self.changed()

    def set_autostart(self, on):
        try:
            if on:
                desktop_entry.enable_autostart()
            else:
                desktop_entry.disable_autostart()
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, APP_NAME, tr("Could not change the autostart: {error}", error=e))
        enabled = desktop_entry.autostart_enabled()
        self.autostart_action.blockSignals(True)
        self.autostart_action.setChecked(enabled)
        self.autostart_action.blockSignals(False)
        self.status_note = tr("Starts at login, hidden in the tray") if enabled else tr("No longer starts at login")

    def set_close_to_tray(self, on):
        self.cfg["close_to_tray"] = on
        self.schedule_save()

    def show_window(self):
        self.show()
        self.setWindowState(self.windowState() & ~QtCore.Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        QtWidgets.QApplication.quit()

    def closeEvent(self, event):
        if self.tray is not None and self.cfg["close_to_tray"]:
            event.ignore()
            self.hide()
            if not self.cfg["tray_hint_shown"]:
                self.cfg["tray_hint_shown"] = True
                self.schedule_save()
                self.tray.notify(tr("TuxMeeter keeps running in the tray. Quit it from the tray menu."))
            return
        event.accept()
        QtWidgets.QApplication.quit()

    def is_enabled(self, key):
        return is_enabled(self.cfg, key)

    def build_mixer(self):
        for strip in self.strips:
            for dialog in (strip.eq_dialog, strip.fx_dialog):
                if dialog is not None:
                    dialog.close()
                    dialog.deleteLater()
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(10)
        self.strips = []
        sections = [
            (tr("HARDWARE INPUTS"), HW_INPUTS, "hw_in"),
            (tr("VIRTUAL INPUTS"), VIRT_INPUTS, "virt_in"),
            (tr("HARDWARE OUTPUTS"), HW_BUSES, "hw_bus"),
            (tr("VIRTUAL OUTPUTS"), VIRT_BUSES, "virt_bus"),
        ]
        first = True
        for title, keys, kind in sections:
            keys = [k for k in keys if self.is_enabled(k)]
            if not keys:
                continue
            if not first:
                sep = QtWidgets.QFrame()
                sep.setObjectName("sep")
                sep.setFixedWidth(2)
                row.addWidget(sep)
            first = False
            col = QtWidgets.QVBoxLayout()
            label = QtWidgets.QLabel(f"{SECTION_ICONS[kind]}  {title}")
            label.setObjectName("section")
            label.setStyleSheet(f"color: {SECTION_COLORS[kind]};")
            col.addWidget(label)
            strips_row = QtWidgets.QHBoxLayout()
            strips_row.setSpacing(8)
            for key in keys:
                strip = Strip(self, key, kind)
                strip.set_devices(self.sources if kind == "hw_in" else self.sinks)
                self.strips.append(strip)
                strips_row.addWidget(strip)
            col.addLayout(strips_row, 1)
            row.addLayout(col)
        if first:
            empty = QtWidgets.QLabel(tr("All channels are hidden. Show them again under View → Channels …"))
            empty.setObjectName("sub")
            row.addWidget(empty)
        row.addStretch(1)
        holder = QtWidgets.QWidget()
        holder.setLayout(row)
        self.scroll.setWidget(holder)
        if hasattr(self, "monitor_combo"):
            self.fill_monitor_combo()
        self.update_live()

    def open_channels(self):
        ChannelsDialog(self).exec()

    def set_channel_enabled(self, key, on):
        if self.is_enabled(key) == on:
            return
        if self.devices is not None and key in VIRT_INPUTS + VIRT_BUSES:
            try:
                self.devices.set_enabled(key, on)
            except RuntimeError as e:
                QtWidgets.QMessageBox.warning(self, APP_NAME, tr("Could not change {key}: {error}", key=key, error=e))
                return
        channel_cfg(self.cfg, key)["enabled"] = on
        self.build_mixer()
        self.changed(relink=True)

    def refresh_devices(self):
        if self.scan.running:
            return
        self.reset_timer.stop()
        self.reload_btn.setEnabled(False)
        self.set_reload_state("busy")
        self.spin_frame = 0
        self.spin()
        self.spin_timer.start()
        self.scan.start()

    def spin(self):
        frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        self.reload_btn.setText(f"{frames[self.spin_frame % len(frames)]}  {tr('Searching for devices …')}")
        self.spin_frame += 1

    def set_reload_state(self, state):
        self.reload_btn.setProperty("state", state)
        self.reload_btn.style().unpolish(self.reload_btn)
        self.reload_btn.style().polish(self.reload_btn)

    def on_scan_done(self, nodes, defaults, error):
        self.spin_timer.stop()
        self.reload_btn.setEnabled(True)
        if error:
            self.reload_btn.setText("✗  " + tr("Reload failed"))
            self.reload_btn.setToolTip(error)
            self.set_reload_state("error")
            self.status_note = tr("Error: {error}", error=error)
            self.reset_timer.start()
            return
        sources, sinks = nodes
        before = {n for n, _ in self.sources + self.sinks}
        after = {n: d for n, d in sources + sinks}
        added = [after[n] for n in after if n not in before] if before else []
        removed = [n for n in before if n not in after]
        self.sources, self.sinks = sources, sinks
        self.linker.defaults.update(defaults)
        for strip in self.strips:
            strip.set_devices(sources if strip.kind == "hw_in" else sinks)
        self.reload_btn.setText("✓  " + tr("{inputs} inputs, {outputs} outputs found",
                                           inputs=len(sources), outputs=len(sinks)))
        names = {n: d for n, d in sources + sinks}

        def label(kind):
            node = defaults.get(kind) or ""
            if node.startswith(NODE_PREFIX):
                return virt_desc(node[len(NODE_PREFIX):].upper())
            return names.get(node, node or "–")

        default_lines = [tr("Default output: {name}", name=label("sink")),
                         tr("Default input: {name}", name=label("source"))]
        self.reload_btn.setToolTip("\n".join(default_lines))
        self.set_reload_state("ok")
        notes = []
        if added:
            notes.append(tr("New: {names}", names=", ".join(added)))
        if removed:
            notes.append(tr("Gone: {names}", names=", ".join(removed)))
        self.status_note = " · ".join(notes)
        self.update_live()
        self.linker.poke()
        self.reset_timer.start()

    def reset_reload_button(self):
        self.reload_btn.setText(RELOAD_ICON + tr("Reload devices"))
        self.set_reload_state("")

    def update_live(self):
        defaults = dict(self.linker.defaults)
        for strip in self.strips:
            strip.update_live(defaults)

    def app_owner(self, key):
        for k in VIRT_INPUTS:
            if key in self.cfg["inputs"][k]["apps"]:
                return k
        return None

    def assign_app(self, key, target):
        for k in VIRT_INPUTS:
            apps = self.cfg["inputs"][k]["apps"]
            if key in apps and k != target:
                apps.remove(key)
        if target and key not in self.cfg["inputs"][target]["apps"]:
            self.cfg["inputs"][target]["apps"].append(key)
        if not target:
            self.linker.released.add(key)
        for strip in self.strips:
            if strip.kind == "virt_in":
                strip.sync_apps_label()
        self.changed(relink=True)

    def refresh_tooltips(self):
        for strip in self.strips:
            if strip.is_input:
                for btn in strip.findChildren(QtWidgets.QPushButton, "route"):
                    btn.setToolTip(f"→ {channel_name(self.cfg['buses'][btn.text()], btn.text())}")
            strip.sync_monitor_tooltip()
        self.fill_monitor_combo()

    def changed(self, relink=False):
        self.save_timer.start()
        if relink:
            self.linker.poke()

    def schedule_save(self):
        self.save_timer.start()

    def tick(self):
        for strip in self.strips:
            strip.tick()

    def update_status(self):
        self.update_live()
        c = self.engine.client
        try:
            load = c.cpu_load()
        except Exception:
            load = 0.0
        parts = [f"{self.engine.fs} Hz", tr("Buffer {n}", n=c.blocksize), f"DSP {load:.0f} %",
                 f"Xruns {self.engine.xruns}"]
        if self.linker.error:
            parts.append(tr("Connection error: {error}", error=self.linker.error))
        elif self.status_note:
            parts.append(self.status_note)
        self.status.setText("  ·  ".join(parts))
