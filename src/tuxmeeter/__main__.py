import argparse
import os
import shutil
import sys

from . import __version__
from .config import load_buffer, load_language
from .constants import APP_ID, APP_NAME, LATENCY
from .i18n import set_language, tr


def build_parser():
    parser = argparse.ArgumentParser(
        prog=APP_ID,
        description=tr("Voicemeeter-style mixer for PipeWire with virtual inputs, outputs and EQ."),
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument("--minimized", action="store_true",
                        help=tr("start hidden in the system tray, e.g. when starting at login"))
    return parser


def bootstrap():
    """Restarts the program under pw-jack, so the JACK client talks to PipeWire,
    with the buffer size from the settings. Does nothing if that already happened or pw-jack is missing.
    """
    if os.environ.get("TUXMEETER_PWJACK") or not shutil.which("pw-jack"):
        return
    env = dict(os.environ, TUXMEETER_PWJACK="1")
    env.setdefault("PIPEWIRE_LATENCY", LATENCY)
    buffer = load_buffer()
    if buffer and "PIPEWIRE_QUANTUM" not in env:
        env["PIPEWIRE_QUANTUM"] = f"{buffer}/48000"
        env["TUXMEETER_QUANTUM"] = "1"
    flags = ["-s"] if sys.flags.no_user_site else []
    os.execvpe("pw-jack", ["pw-jack", sys.executable, *flags, "-m", "tuxmeeter", *sys.argv[1:]], env)


def report(text):
    """Shows a startup error on stderr and, if Qt can be loaded, in a dialog."""
    print(text, file=sys.stderr)
    try:
        from PySide6 import QtWidgets
    except ImportError:
        return
    report.app = QtWidgets.QApplication(sys.argv)
    QtWidgets.QMessageBox.critical(None, APP_NAME, text)


def main():
    if not sys.platform.startswith("linux"):
        print(tr("{app} only runs on Linux.", app=APP_NAME), file=sys.stderr)
        return 1
    set_language(load_language())
    build_parser().parse_known_args()
    bootstrap()
    try:
        from .app import run
    except (ImportError, OSError) as e:
        report(tr("Missing dependency: {error}\n\nSee the README for installation.", error=e))
        return 1
    return run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
