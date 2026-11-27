import re
from pathlib import Path

from PySide6 import QtWidgets

from ..config import PRESETS_DIR


def start_dir():
    try:
        PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return str(Path.home())
    return str(PRESETS_DIR)


def ask_open(parent, title, filters):
    path, _ = QtWidgets.QFileDialog.getOpenFileName(parent, title, start_dir(), filters)
    return path or None


def ask_save(parent, title, filters, name):
    path, chosen = QtWidgets.QFileDialog.getSaveFileName(parent, title, str(Path(start_dir()) / name), filters)
    if not path:
        return None
    path = Path(path)
    suffix = re.search(r"\*(\.\w+)", chosen or "")
    if not path.suffix and suffix:
        path = path.with_suffix(suffix.group(1))
    return path


def safe_name(text):
    return re.sub(r"[^\w\- ]+", "", text).strip().replace(" ", "_") or "preset"
