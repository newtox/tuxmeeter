from PySide6 import QtGui, QtWidgets

from .. import desktop_entry
from ..constants import APP_NAME
from ..i18n import tr
from .icons import icon


class Tray(QtWidgets.QSystemTrayIcon):
    def __init__(self, win):
        super().__init__(win.windowIcon(), win)
        self.win = win
        self.setToolTip(APP_NAME)
        menu = QtWidgets.QMenu()
        self.toggle_action = menu.addAction(tr("Show TuxMeeter"), self.toggle_window)
        menu.addSeparator()
        self.autostart_action = menu.addAction(tr("Start at login"))
        self.autostart_action.setCheckable(True)
        self.autostart_action.toggled.connect(win.set_autostart)
        menu.addSeparator()
        self.quit_action = menu.addAction(tr("Quit"), win.quit_app)
        menu.aboutToShow.connect(self.sync)
        self.menu = menu
        self.setContextMenu(menu)
        self.activated.connect(self.on_activated)
        self.apply_icons()

    def apply_icons(self):
        self.toggle_action.setIcon(icon("window"))
        self.quit_action.setIcon(icon("quit"))

    def sync(self):
        """Updates the menu before it opens: show or hide, and whether autostart is on."""
        self.toggle_action.setText(tr("Hide TuxMeeter") if self.win.isVisible() else tr("Show TuxMeeter"))
        self.autostart_action.blockSignals(True)
        self.autostart_action.setChecked(desktop_entry.autostart_enabled())
        self.autostart_action.blockSignals(False)

    def on_activated(self, reason):
        """Clicking the tray icon shows or hides the window."""
        if reason in (QtWidgets.QSystemTrayIcon.ActivationReason.Trigger,
                      QtWidgets.QSystemTrayIcon.ActivationReason.DoubleClick):
            self.toggle_window()

    def toggle_window(self):
        """Hides the window if it's visible, otherwise shows it."""
        if self.win.isVisible() and not self.win.isMinimized():
            self.win.hide()
        else:
            self.win.show_window()

    def notify(self, text):
        """Shows a short message at the tray icon."""
        self.showMessage(APP_NAME, text, QtGui.QIcon(self.win.windowIcon()), 4000)
