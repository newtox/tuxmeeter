import faulthandler
import fcntl
import gc
import os
import shutil
import signal
import subprocess
import sys
import time

from PySide6 import QtCore, QtNetwork, QtWidgets

from . import __version__, desktop_entry, updater
from .config import load_config, load_theme, save_config
from .constants import APP_ID, APP_NAME, LOG_DIR, RUNTIME_DIR
from .engine import Engine
from .i18n import tr
from .pipewire import Linker, VirtualDevices
from .ui.style import apply_theme
from .ui.tray import Tray
from .ui.window import MainWindow


def acquire_lock():
    """Takes the lock that allows only one TuxMeeter per user.
    Returns the lock's file descriptor, or None if another instance holds it.
    """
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
SHUTDOWN_TIMEOUT = 6


def contact_running_instance():
    """Asks the running instance to show its window, and tells it our version.

    Returns:
        "quit" if it's older and quits so this one can take over, "shown" if it showed its window,
        or None if it can't be reached.
    """
    socket = QtNetwork.QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if not socket.waitForConnected(500):
        return None
    socket.write(f"show {__version__}\n".encode())
    socket.waitForBytesWritten(500)
    reply = bytes(socket.readAll()) if socket.waitForReadyRead(1500) else b""
    socket.disconnectFromServer()
    return "quit" if reply.startswith(b"quit") else "shown"


def handle_instance_message(win, data):
    """Answers a second instance: quits if it's a newer version, otherwise shows the window."""
    if updater.hand_over(data):
        return "quit"
    win.show_window()
    return "shown"


def listen_for_instances(win):
    """Listens on a local socket for instances started later, see contact_running_instance()."""
    QtNetwork.QLocalServer.removeServer(SERVER_NAME)
    server = QtNetwork.QLocalServer(win)

    def on_message(conn):
        answer = handle_instance_message(win, bytes(conn.readAll()))
        conn.write(f"{answer}\n".encode())
        conn.flush()
        if answer == "quit":
            QtCore.QTimer.singleShot(300, QtWidgets.QApplication.quit)

    def on_connection():
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            conn.readyRead.connect(lambda c=conn: on_message(c))
            conn.disconnected.connect(conn.deleteLater)

    server.newConnection.connect(on_connection)
    server.listen(SERVER_NAME)
    return server


def wait_for_lock(seconds=20.0):
    """Waits until the old instance has quit and released the lock. None if it takes too long."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        lock = acquire_lock()
        if lock is not None:
            return lock
        time.sleep(0.2)
    return None


def retry(action, attempts):
    """Runs the action and tries again after 1.5 s if it fails, up to attempts times.
    At login PipeWire may not be ready yet, so autostart tries more than once.
    """
    for attempt in range(attempts):
        try:
            return action()
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(1.5)
    return None


def restart_command(win, argv):
    """The command and environment to start TuxMeeter again, e.g. after an update.
    The AppImage's and our own audio variables are removed, so the new process sets them up fresh.
    """
    args = [a for a in argv[1:] if a != "--minimized"]
    env = updater.clean_environment(os.environ)
    env.pop("TUXMEETER_PWJACK", None)
    if env.pop("TUXMEETER_QUANTUM", None):
        env.pop("PIPEWIRE_QUANTUM", None)
    if win.update_path:
        return [win.update_path, *args], env
    if os.environ.get("APPIMAGE"):
        return [os.environ["APPIMAGE"], *args], env
    return [sys.executable, "-m", "tuxmeeter", *args], env


def start_after_exit(command, env):
    """Starts the command once this process has exited, through a small shell loop."""
    script = 'while kill -0 "$0" 2>/dev/null; do sleep 0.2; done; exec "$@"'
    subprocess.Popen(["sh", "-c", script, str(os.getpid()), *command], env=env, start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def guard_shutdown():
    """Kills the process if quitting hangs, and writes where it hung to shutdown.log."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        guard_shutdown.log = open(LOG_DIR / "shutdown.log", "w")
        faulthandler.dump_traceback_later(SHUTDOWN_TIMEOUT, exit=True, file=guard_shutdown.log)
    except OSError:
        faulthandler.dump_traceback_later(SHUTDOWN_TIMEOUT, exit=True)


def run(argv):
    """Starts the app: checks the needed programs, makes sure only one instance runs, creates the
    virtual devices, starts the audio engine and the linker, and shows the window.
    Cleans everything up again when the app quits. Returns the exit code.
    """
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
        answer = contact_running_instance()
        if answer == "shown":
            return 0
        if answer == "quit":
            lock = wait_for_lock()
        if lock is None:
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
        restart = restart_command(win, argv) if win.restart_requested else None
        if restart is not None:
            start_after_exit(*restart)
        guard_shutdown()
        linker.stop()
        devices.teardown()
        engine.close()
        server.close()
        os.close(lock)
    return code
