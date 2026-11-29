import fcntl
import gc
import os
import shutil
import signal
import sys
import time

from PySide6 import QtCore, QtNetwork, QtWidgets

from . import __version__, desktop_entry, updater
from .config import load_config, load_theme, save_config
from .constants import APP_ID, APP_NAME, RUNTIME_DIR
from .engine import Engine
from .i18n import tr
from .pipewire import Linker, VirtualDevices
from .ui.style import apply_theme
from .ui.tray import Tray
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


SERVER_NAME = f"{APP_ID}-{os.getuid()}"
STARTUP_ATTEMPTS = 20


def show_running_instance():
    socket = QtNetwork.QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if not socket.waitForConnected(500):
        return False
    socket.write(b"show\n")
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


def listen_for_instances(win):
    QtNetwork.QLocalServer.removeServer(SERVER_NAME)
    server = QtNetwork.QLocalServer(win)

    def on_connection():
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            conn.readyRead.connect(lambda c=conn: (c.readAll(), win.show_window()))
            conn.disconnected.connect(conn.deleteLater)

    server.newConnection.connect(on_connection)
    server.listen(SERVER_NAME)
    return server


def retry(action, attempts):
    for attempt in range(attempts):
        try:
            return action()
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(1.5)
    return None


def run(argv):
    minimized = "--minimized" in argv
    app = QtWidgets.QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setApplicationVersion(__version__)
    apply_theme(app, load_theme())

    def fail(text):
        QtWidgets.QMessageBox.critical(None, APP_NAME, text)
        return 1

    missing = [t for t in ("pactl", "pw-link", "pw-dump") if not shutil.which(t)]
    if missing:
        return fail(tr("Missing programs: {programs}", programs=", ".join(missing)))
    lock = acquire_lock()
    if lock is None:
        if show_running_instance():
            return 0
        return fail(tr("{app} is already running.", app=APP_NAME))
    attempts = STARTUP_ATTEMPTS if minimized else 1

    cfg = load_config()
    devices = VirtualDevices()
    try:
        retry(lambda: devices.create(cfg), attempts)
    except RuntimeError as e:
        devices.teardown()
        return fail(tr("Could not create the virtual devices:\n{error}", error=e))
    try:
        engine = retry(lambda: Engine(cfg), attempts)
    except Exception as e:
        devices.teardown()
        return fail(tr("The audio engine could not start:\n{error}\n\nIs pipewire-jack installed?", error=e))

    linker = Linker(cfg)
    linker.start()
    win = MainWindow(cfg, engine, linker, devices)
    if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
        win.tray = Tray(win)
        win.tray.show()
    app.setQuitOnLastWindowClosed(win.tray is None)
    server = listen_for_instances(win)
    desktop_entry.refresh_autostart()
    win.refresh_devices()
    gc.collect()
    gc.freeze()
    if not (minimized and win.tray is not None):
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
        server.close()
        if win.update_path:
            args = [a for a in argv[1:] if a != "--minimized"]
            env = updater.clean_environment(os.environ)
            env.pop("TUXMEETER_PWJACK", None)
            if env.pop("TUXMEETER_QUANTUM", None):
                env.pop("PIPEWIRE_QUANTUM", None)
            os.execve(win.update_path, [win.update_path, *args], env)
        args = [a for a in argv[1:] if a != "--minimized"]
        os.environ.pop("TUXMEETER_PWJACK", None)
        if os.environ.pop("TUXMEETER_QUANTUM", None):
            os.environ.pop("PIPEWIRE_QUANTUM", None)
        os.execv(sys.executable, [sys.executable, "-m", "tuxmeeter", *args])
    return code
