import fcntl
import os
import shutil
import signal
import sys

from PySide6 import QtCore, QtWidgets

from . import __version__
from .config import load_config, save_config
from .constants import APP_ID, APP_NAME, RUNTIME_DIR
from .engine import Engine
from .i18n import tr
from .pipewire import Linker, VirtualDevices
from .ui.style import STYLE
from .ui.window import MainWindow


def acquire_lock():
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    fd = os.open(RUNTIME_DIR / f"{APP_ID}.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def run(argv):
    app = QtWidgets.QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)

    def fail(text):
        QtWidgets.QMessageBox.critical(None, APP_NAME, text)
        return 1

    missing = [t for t in ("pactl", "pw-link", "pw-dump") if not shutil.which(t)]
    if missing:
        return fail(tr("Missing programs: {programs}", programs=", ".join(missing)))
    lock = acquire_lock()
    if lock is None:
        return fail(tr("{app} is already running.", app=APP_NAME))

    cfg = load_config()
    devices = VirtualDevices()
    try:
        devices.create(cfg)
    except RuntimeError as e:
        devices.teardown()
        return fail(tr("Could not create the virtual devices:\n{error}", error=e))
    try:
        engine = Engine(cfg)
    except Exception as e:
        devices.teardown()
        return fail(tr("The audio engine could not start:\n{error}\n\nIs pipewire-jack installed?", error=e))

    linker = Linker(cfg)
    linker.start()
    win = MainWindow(cfg, engine, linker, devices)
    win.refresh_devices()
    win.show()
    QtCore.QTimer.singleShot(0, win.offer_app_menu)

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: app.quit())
    wake = QtCore.QTimer()
    wake.timeout.connect(lambda: None)
    wake.start(300)

    try:
        code = app.exec()
    finally:
        save_config(cfg)
        linker.stop()
        engine.close()
        devices.teardown()
        os.close(lock)
    if win.restart_requested:
        os.execv(sys.executable, [sys.executable, "-m", "tuxmeeter", *argv[1:]])
    return code
