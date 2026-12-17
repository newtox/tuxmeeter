import re
from pathlib import Path

from PySide6 import QtWidgets

from ..config import PRESETS_DIR


def start_dir():
    """The folder file dialogs open in: the presets folder, or the home folder if it can't be created."""
    try:
        PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return str(Path.home())
    return str(PRESETS_DIR)


def ask_open(parent, title, filters):
    """Asks for a file to open. Returns its path, or None if cancelled."""
    path, _ = QtWidgets.QFileDialog.getOpenFileName(parent, title, start_dir(), filters)
    return path or None


def ask_save(parent, title, filters, name):
    """Asks where to save. Adds the extension of the chosen filter if the name has none.
    Returns the path, or None if cancelled.
    """
    path, chosen = QtWidgets.QFileDialog.getSaveFileName(parent, title, str(Path(start_dir()) / name), filters)
    if not path:
        return None
    path = Path(path)
    suffix = re.search(r"\*(\.\w+)", chosen or "")
    if not path.suffix and suffix:
        path = path.with_suffix(suffix.group(1))
    return path


def safe_name(text):
    """Turns a text into a file name without special characters."""
    return re.sub(r"[^\w\- ]+", "", text).strip().replace(" ", "_") or "preset"
