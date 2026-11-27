import os
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from .. import desktop_entry
from ..config import save_config
from ..constants import APP_NAME, HW_BUSES, HW_INPUTS, VIRT_BUSES, VIRT_INPUTS
from ..i18n import available_languages, tr
from ..labels import channel_name
from ..pipewire import list_nodes
from ..presets import PresetError, export_settings, import_settings
from ..voicemeeter import VoicemeeterError, import_voicemeeter
from .files import ask_open, ask_save
from .strip import Strip

ICON_PATH = Path(__file__).resolve().parent.parent / "resources" / "icon.png"


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, cfg, engine, linker):
        super().__init__()
        self.cfg, self.engine, self.linker = cfg, engine, linker
        self.status_note = ""
        self.restart_requested = False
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

        top = QtWidgets.QHBoxLayout()
        refresh = QtWidgets.QPushButton(tr("Reload devices"))
        refresh.clicked.connect(self.refresh_devices)
        self.status = QtWidgets.QLabel()
        self.status.setObjectName("sub")
        top.addWidget(refresh)
        top.addStretch(1)
        top.addWidget(self.status)
        root.addLayout(top)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(5)
        self.strips = []
        sections = [
            (tr("HARDWARE INPUTS"), HW_INPUTS, "hw_in"),
            (tr("VIRTUAL INPUTS"), VIRT_INPUTS, "virt_in"),
            (tr("HARDWARE OUTPUTS"), HW_BUSES, "hw_bus"),
            (tr("VIRTUAL OUTPUTS"), VIRT_BUSES, "virt_bus"),
        ]
        for n, (title, keys, kind) in enumerate(sections):
            if n:
                sep = QtWidgets.QFrame()
                sep.setObjectName("sep")
                sep.setFixedWidth(2)
                row.addWidget(sep)
            col = QtWidgets.QVBoxLayout()
            label = QtWidgets.QLabel(title)
            label.setObjectName("section")
            col.addWidget(label)
            strips_row = QtWidgets.QHBoxLayout()
            for key in keys:
                strip = Strip(self, key, kind)
                self.strips.append(strip)
                strips_row.addWidget(strip)
            col.addLayout(strips_row, 1)
            row.addLayout(col)
        row.addStretch(1)

        holder = QtWidgets.QWidget()
        holder.setLayout(row)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)
        root.addWidget(scroll, 1)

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
        quit_action = file_menu.addAction(tr("Quit"), QtWidgets.QApplication.quit)
        quit_action.setShortcut(QtGui.QKeySequence("Ctrl+Q"))

        view = self.menuBar().addMenu(tr("&View"))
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

    def refresh_devices(self):
        try:
            sources, sinks = list_nodes()
        except (RuntimeError, ValueError) as e:
            self.status_note = tr("Error: {error}", error=e)
            return
        for strip in self.strips:
            strip.set_devices(sources if strip.kind == "hw_in" else sinks)
        self.linker.poke()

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
