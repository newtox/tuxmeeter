import html
import re

from PySide6 import QtCore, QtWidgets

from ..constants import BUSES, HW_BUSES, VIRT_BUSES, virt_desc, virt_node
from ..i18n import tr
from ..labels import channel_name, default_name, labeled
from ..pipewire import try_run
from ..presets import effect_name
from .effects_dialog import EffectsDialog
from .eq_dialog import EqDialog
from .icons import icon
from .style import COLORS
from .widgets import Fader, Meter

ROUTE_SIZE = 24
ROUTE_SPACING = 3
BUTTON_HEIGHT = 28
STRIP_WIDTH = 5 * ROUTE_SIZE + 4 * ROUTE_SPACING + 16
BUS_WIDTH = 112
APP_ROWS = 2
DEVICE_SUFFIXES = re.compile(
    r"\s+(Analog|Digital|Pro|Multichannel)?\s*(Stereo|Mono|Surround [0-9.]+)(\s*\(.*\))?$|\s+Mono$", re.IGNORECASE)


def short_device(desc):
    """Shortens a device description by removing suffixes like "Analog Stereo"."""
    return DEVICE_SUFFIXES.sub("", desc).strip() or desc


class Strip(QtWidgets.QFrame):
    def __init__(self, win, key, kind):
        super().__init__()
        self.win, self.key, self.kind = win, key, kind
        self.is_input = kind in ("hw_in", "virt_in")
        self.cfg = win.cfg["inputs" if self.is_input else "buses"][key]
        self.dsp = (win.engine.inputs if self.is_input else win.engine.buses)[key]
        self.eq_dialog = None
        self.fx_dialog = None
        self.setObjectName("strip")
        self.setProperty("bus", not self.is_input)
        self.setProperty("section", kind)
        self.setFixedWidth(STRIP_WIDTH if self.is_input else BUS_WIDTH)
        v = QtWidgets.QVBoxLayout(self)
        v.setSpacing(6)
        v.setContentsMargins(7, 10, 7, 10)

        self.title = QtWidgets.QLineEdit(channel_name(self.cfg, key))
        self.title.setObjectName("title")
        self.title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.title.editingFinished.connect(self.on_rename)
        self.title.setCursorPosition(0)
        self.title.setToolTip(channel_name(self.cfg, key))
        self.title.setProperty("bus", not self.is_input)
        v.addWidget(self.title)

        virtual = kind in ("virt_in", "virt_bus")
        self.sub = QtWidgets.QLabel(virt_desc(key) if virtual else self.sub_text())
        self.sub.setObjectName("sub")
        self.sub.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.sub)

        self.combo = None
        if not virtual:
            self.combo = QtWidgets.QComboBox()
            self.combo.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.combo.setMinimumContentsLength(6)
            self.combo.setFixedHeight(BUTTON_HEIGHT)
            self.combo.currentIndexChanged.connect(self.on_device)
            v.addWidget(self.combo)
        else:
            self.default_btn = QtWidgets.QPushButton(tr("Set as default"))
            self.default_btn.setObjectName("default")
            self.default_btn.setFixedHeight(BUTTON_HEIGHT)
            self.default_btn.clicked.connect(self.on_make_default)
            v.addWidget(self.default_btn)
            self.show_default(False)
            if kind == "virt_in":
                self.apps_btn = QtWidgets.QPushButton(tr("Apps …"))
                self.apps_btn.setToolTip(tr("Choose the programs that play into this input"))
                self.apps_btn.setFixedHeight(BUTTON_HEIGHT)
                self.apps_btn.clicked.connect(self.open_apps_menu)
                v.addWidget(self.apps_btn)
                self.apps_label = QtWidgets.QLabel()
                self.apps_label.setObjectName("sub")
                self.apps_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                self.apps_label.setWordWrap(False)
                v.addWidget(self.apps_label)
                self.sync_apps_label()

        if self.is_input:
            grid = QtWidgets.QGridLayout()
            grid.setSpacing(ROUTE_SPACING)
            grid.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
            positions = {}
            for bus in BUSES:
                if not win.is_enabled(bus):
                    continue
                row = 0 if bus in HW_BUSES else 1
                positions[bus] = (row, sum(1 for r, _ in positions.values() if r == row))
            for bus, (row, col) in positions.items():
                btn = QtWidgets.QPushButton(bus)
                btn.setObjectName("route")
                btn.setFixedSize(ROUTE_SIZE, ROUTE_SIZE)
                btn.setProperty("virt", bus in VIRT_BUSES)
                btn.setCheckable(True)
                btn.setChecked(bus in self.cfg["routes"])
                btn.setToolTip(f"→ {channel_name(win.cfg['buses'][bus], bus)}")
                btn.toggled.connect(lambda on, b=bus: self.on_route(b, on))
                grid.addWidget(btn, row, col)
            v.addLayout(grid)

        tools = QtWidgets.QHBoxLayout()
        tools.setSpacing(4)
        self.eq_btn = QtWidgets.QPushButton("EQ")
        self.eq_btn.setObjectName("eq")
        self.eq_btn.setFixedHeight(BUTTON_HEIGHT)
        self.eq_btn.setToolTip(tr("Equalizer"))
        self.eq_btn.clicked.connect(self.open_eq)
        self.fx_btn = QtWidgets.QPushButton("FX")
        self.fx_btn.setObjectName("fx")
        self.fx_btn.setFixedHeight(BUTTON_HEIGHT)
        self.fx_btn.clicked.connect(self.open_fx)
        tools.addWidget(self.eq_btn, 1)
        tools.addWidget(self.fx_btn, 1)
        v.addLayout(tools)
        self.sync_eq_button()
        self.sync_fx_button()

        mid = QtWidgets.QHBoxLayout()
        mid.addStretch(1)
        self.meter = Meter()
        self.fader = Fader(-600, 120, round(self.cfg["gain_db"] * 10))
        self.fader.setMinimumHeight(230)
        self.fader.valueChanged.connect(self.on_fader)
        mid.addWidget(self.meter)
        mid.addSpacing(8)
        mid.addWidget(self.fader)
        mid.addStretch(1)
        v.addLayout(mid, 1)

        self.gain_label = QtWidgets.QLabel()
        self.gain_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.gain_label.setObjectName("gain")
        v.addWidget(self.gain_label)
        self.update_gain_label()

        self.mute = QtWidgets.QPushButton("MUTE")
        self.mute.setObjectName("mute")
        self.mute.setFixedHeight(BUTTON_HEIGHT + 2)
        self.mute.setCheckable(True)
        self.mute.setChecked(self.cfg["mute"])
        self.mute.toggled.connect(self.on_mute)
        bottom = QtWidgets.QHBoxLayout()
        bottom.setSpacing(4)
        bottom.addWidget(self.mute, 1)
        self.solo_btn = None
        if self.is_input:
            self.solo_btn = QtWidgets.QPushButton("S")
            self.solo_btn.setObjectName("solo")
            self.solo_btn.setCheckable(True)
            self.solo_btn.setFixedSize(BUTTON_HEIGHT + 2, BUTTON_HEIGHT + 2)
            self.solo_btn.setChecked(bool(self.cfg.get("solo")))
            self.solo_btn.setToolTip(tr("Solo: mute all other inputs while this is on"))
            self.solo_btn.toggled.connect(self.on_solo)
            bottom.addWidget(self.solo_btn)
        self.monitor_btn = None
        if self.is_input or kind == "virt_bus":
            self.monitor_btn = QtWidgets.QPushButton()
            self.monitor_btn.setIcon(icon("headphones", COLORS["text"], "#ffffff", 16))
            self.monitor_btn.setIconSize(QtCore.QSize(16, 16))
            self.monitor_btn.setObjectName("monitor")
            self.monitor_btn.setCheckable(True)
            self.monitor_btn.setFixedSize(BUTTON_HEIGHT + 6, BUTTON_HEIGHT + 2)
            self.monitor_btn.setChecked(bool(self.cfg.get("monitor")))
            self.monitor_btn.toggled.connect(self.on_monitor)
            bottom.addWidget(self.monitor_btn)
            self.sync_monitor_tooltip()
        v.addLayout(bottom)

    def split_apps(self):
        """Splits the assigned apps into those playing right now, sorted by name, and the idle ones.

        Returns:
            The running apps as key to name, and the lists of live and idle app keys.
        """
        running = dict(self.win.linker.running_apps)
        apps = self.cfg["apps"]
        live = sorted((a for a in apps if a in running), key=lambda a: running[a].casefold())
        idle = [a for a in apps if a not in running]
        return running, live, idle

    def live_app_count(self):
        """How many of the assigned apps are playing right now."""
        return len(self.split_apps()[1])

    def app_line(self, color, text, width):
        """One line of the app list: a colored dot and the name, shortened to fit the width."""
        metrics = self.apps_label.fontMetrics()
        text = metrics.elidedText(text, QtCore.Qt.TextElideMode.ElideRight, width - metrics.horizontalAdvance("● "))
        return f'<span style="color:{color}">●</span> {html.escape(text)}'

    def sync_apps_label(self):
        """Updates the list of assigned apps under the strip. Playing apps come first in green.
        If not all fit, the rest is summarized as "+n more". The tooltip lists all of them.
        """
        self.apps_label.ensurePolished()
        rows = max(APP_ROWS, self.win.app_rows())
        self.apps_label.setFixedHeight(rows * self.apps_label.fontMetrics().lineSpacing() + 2)
        running, live, idle = self.split_apps()
        apps = self.cfg["apps"]
        if not apps:
            self.apps_label.setText(tr("no apps assigned"))
            self.apps_label.setToolTip("")
            self.apps_btn.setText(tr("Apps …"))
            return
        width = STRIP_WIDTH - 16
        lines = [self.app_line(COLORS["green"], running[a], width) for a in live]
        free = rows - len(live)
        if len(idle) <= free:
            shown, hidden = idle, 0
        else:
            shown = idle[:max(free - 1, 0)]
            hidden = len(idle) - len(shown) if free > 0 else 0
        lines += [self.app_line(COLORS["idle"], a, width) for a in shown]
        if hidden:
            lines.append(f'<span style="color:{COLORS["idle"]}">{html.escape(tr("+{n} more", n=hidden))}</span>')
        self.apps_label.setText("<br>".join(lines))
        details = [f'<span style="color:{COLORS["green"]}">●</span> {html.escape(running[a])}' for a in live]
        details += [f'<span style="color:{COLORS["idle"]}">●</span> {html.escape(a)}' for a in idle]
        legend = html.escape(tr("● green: playing right now · ● grey: assigned, not playing"))
        self.apps_label.setToolTip("<br>".join(details) + f"<br><br>{legend}")
        self.apps_btn.setText(tr("Apps ({n}) …", n=len(apps)))

    def show_default(self, active):
        """Shows whether this virtual device is the system default, and restyles the button."""
        if self.kind == "virt_in":
            tip = tr("This is the system-wide default output") if active else tr(
                "Make this the system-wide default output")
        else:
            tip = tr("This is the system-wide default microphone") if active else tr(
                "Make this the system-wide default microphone")
        self.default_btn.setText("✓ " + tr("Default") if active else tr("Set as default"))
        self.default_btn.setToolTip(tip)
        if self.default_btn.property("active") != active:
            self.default_btn.setProperty("active", active)
            self.default_btn.style().unpolish(self.default_btn)
            self.default_btn.style().polish(self.default_btn)

    def update_live(self, defaults):
        """Updates what changes while running: whether the device is the system default
        and, for virtual inputs, the app list.

        Args:
            defaults: The current default sink and source.
        """
        if self.kind in ("virt_in", "virt_bus"):
            kind = "sink" if self.kind == "virt_in" else "source"
            self.show_default(defaults.get(kind) == virt_node(self.key))
            if self.kind == "virt_in":
                self.sync_apps_label()
            return
        kind = "source" if self.kind == "hw_in" else "sink"
        device = self.cfg["device"]
        is_default = bool(device) and defaults.get(kind) == device
        base = self.sub_text()
        if is_default:
            star = f"★ {tr('Default')}"
            text = f"{base} · {star}" if base and self.is_input else star
        else:
            text = base
        self.sub.setText(text)
        self.sub.setToolTip(tr("The selected device is the system-wide default") if is_default else "")

    def sub_text(self):
        """The line under the title: the key, if the channel has a custom name."""
        return self.key if self.cfg["name"] else ""

    def contextMenuEvent(self, event):
        """Right-click menu to hide the channel or open the channel list."""
        menu = QtWidgets.QMenu(self)
        hide = menu.addAction(tr("Hide channel"))
        hide.setToolTip(tr("Show it again under Audio → Channels …"))
        manage = menu.addAction(tr("Channels …"))
        chosen = menu.exec(event.globalPos())
        if chosen == hide:
            self.win.set_channel_enabled(self.key, False)
        elif chosen == manage:
            self.win.open_channels()

    def open_apps_menu(self):
        """Shows the running and assigned apps to tick which ones play through this input.
        Apps assigned to another input show its key.
        """
        menu = QtWidgets.QMenu(self)
        running = dict(self.win.linker.running_apps)
        keys = sorted(set(running) | set(self.cfg["apps"]), key=lambda k: running.get(k, k).casefold())
        if not keys:
            empty = menu.addAction(tr("No app is playing audio right now"))
            empty.setEnabled(False)
        for key in keys:
            owner = self.win.app_owner(key)
            label = running.get(key, key)
            if key not in running:
                label = tr("{name}  (not running)", name=label)
            if owner and owner != self.key:
                label += f"  → {owner}"
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(owner == self.key)
            action.toggled.connect(lambda on, k=key: self.win.assign_app(k, self.key if on else None))
        menu.exec(self.apps_btn.mapToGlobal(QtCore.QPoint(0, self.apps_btn.height())))

    def set_devices(self, devices):
        """Fills the device list. A chosen device that isn't connected stays in the list, marked as such."""
        if self.combo is None:
            return
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem(tr("no device"), "")
        for name, desc in devices:
            self.combo.addItem(short_device(desc), name)
            self.combo.setItemData(self.combo.count() - 1, f"{desc}\n{name}", QtCore.Qt.ItemDataRole.ToolTipRole)
        current = self.cfg["device"]
        if current and self.combo.findData(current) < 0:
            self.combo.addItem(tr("{device} (not connected)", device=current), current)
        self.combo.setCurrentIndex(max(self.combo.findData(current), 0))
        self.combo.view().setMinimumWidth(340)
        self.combo.blockSignals(False)
        self.sync_combo_tooltip()

    def sync_combo_tooltip(self):
        tip = self.combo.itemData(self.combo.currentIndex(), QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo.setToolTip(tip or self.combo.currentText())

    def on_device(self, _):
        self.cfg["device"] = self.combo.currentData() or ""
        self.sync_combo_tooltip()
        self.win.changed(relink=True)

    def on_make_default(self):
        """Makes this virtual device the system default for output or microphone."""
        kind = "sink" if self.kind == "virt_in" else "source"
        if try_run(["pactl", f"set-default-{kind}", virt_node(self.key)]):
            self.win.linker.defaults[kind] = virt_node(self.key)
            self.win.status_note = tr("{device} is now the default", device=virt_desc(self.key))
            self.win.update_live()

    def on_rename(self):
        """Saves the new name. An empty name or the key itself resets it."""
        text = self.title.text().strip()
        self.cfg["name"] = "" if text in ("", default_name(self.key)) else text
        self.title.setText(channel_name(self.cfg, self.key))
        self.title.setToolTip(channel_name(self.cfg, self.key))
        self.title.setCursorPosition(0)
        if self.kind in ("hw_in", "hw_bus"):
            self.sub.setText(self.sub_text())
        self.win.refresh_tooltips()
        for dialog in (self.eq_dialog, self.fx_dialog):
            if dialog is not None:
                dialog.retitle()
        self.win.changed()

    def on_route(self, bus, on):
        """Switches the route to the bus on or off. Routes are kept in bus order."""
        routes = [b for b in self.cfg["routes"] if b != bus] + ([bus] if on else [])
        self.cfg["routes"] = [b for b in BUSES if b in routes]
        self.win.engine.refresh_routes(self.key)
        self.win.changed()

    def on_fader(self, value):
        self.cfg["gain_db"] = value / 10
        self.dsp.refresh_gain()
        self.update_gain_label()
        self.win.changed()

    def on_monitor(self, on):
        self.cfg["monitor"] = on
        self.win.changed()

    def sync_monitor_tooltip(self):
        if self.monitor_btn is None:
            return
        bus = self.win.cfg["monitor"]["bus"]
        target = labeled(self.win.cfg["buses"][bus], bus)
        self.monitor_btn.setToolTip(tr("Listen to this channel on {output}", output=target))

    def on_solo(self, on):
        self.cfg["solo"] = on
        self.win.sync_solo()
        self.win.changed()

    def show_silenced(self, on):
        """Marks the mute button when the channel is silenced by another channel's solo."""
        if self.mute.property("silenced") == on:
            return
        self.mute.setProperty("silenced", on)
        self.mute.setToolTip(tr("Muted because another input is on solo") if on else "")
        self.mute.style().unpolish(self.mute)
        self.mute.style().polish(self.mute)

    def on_mute(self, on):
        self.cfg["mute"] = on
        self.dsp.refresh_gain()
        self.win.changed()

    def update_gain_label(self):
        """Shows the fader value in dB, or −∞ at the bottom."""
        db = self.cfg["gain_db"]
        self.gain_label.setText("−∞" if db <= -60 else f"{db:+.1f} dB")

    def sync_eq_button(self):
        """Highlights the EQ button when the EQ is on."""
        self.eq_btn.setProperty("active", bool(self.cfg["eq"]["enabled"]))
        self.eq_btn.style().unpolish(self.eq_btn)
        self.eq_btn.style().polish(self.eq_btn)

    def open_eq(self):
        if self.eq_dialog is None:
            self.eq_dialog = EqDialog(self)
        self.eq_dialog.show()
        self.eq_dialog.raise_()
        self.eq_dialog.activateWindow()

    def sync_fx_button(self):
        """Shows the number of active effects on the FX button and lists them in its tooltip."""
        active = [fx for fx in self.cfg.get("effects", []) if fx.get("type") != "eq" and fx.get("enabled", True)]
        self.fx_btn.setProperty("active", bool(active))
        self.fx_btn.setText(f"FX {len(active)}" if active else "FX")
        self.fx_btn.setToolTip(tr("Effects") if not active else
                               tr("Effects: {names}", names=", ".join(effect_name(fx["type"]) for fx in active)))
        self.fx_btn.style().unpolish(self.fx_btn)
        self.fx_btn.style().polish(self.fx_btn)

    def open_fx(self):
        if self.fx_dialog is None:
            self.fx_dialog = EffectsDialog(self)
        self.fx_dialog.show()
        self.fx_dialog.raise_()
        self.fx_dialog.activateWindow()

    def tick(self):
        """Updates the level meter with the peaks since the last tick."""
        self.meter.push(self.dsp.take_peak())
