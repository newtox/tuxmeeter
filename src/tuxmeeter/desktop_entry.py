import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__
from .constants import APP_ID, APP_NAME


def data_home():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def entry_path():
    return data_home() / "applications" / f"{APP_ID}.desktop"


def icon_path():
    return data_home() / "icons" / "hicolor" / "256x256" / "apps" / f"{APP_ID}.png"


def quote_exec(path):
    """Quotes a path for the Exec line of a .desktop file, escaping what the spec requires."""
    escaped = str(path).replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    return f'"{escaped}"'


def render(exec_path):
    """The content of the app menu entry that starts the given program."""
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name={APP_NAME}",
        "GenericName=Audio Mixer",
        "Comment=Audio mixer with virtual inputs and outputs",
        "Comment[de]=Audio-Mixer mit virtuellen Ein- und Ausgängen",
        f"Exec={quote_exec(exec_path)}",
        f"Icon={APP_ID}",
        "Terminal=false",
        "Categories=AudioVideo;Audio;Mixer;",
        "Keywords=voicemeeter;mixer;pipewire;equalizer;",
        f"StartupWMClass={APP_ID}",
        f"X-AppImage-Version={__version__}",
        "",
    ])


def is_installed(exec_path):
    """Whether the app menu entry exists and points to this program."""
    try:
        return quote_exec(exec_path) in entry_path().read_text("utf-8")
    except OSError:
        return False


def _refresh():
    """Updates the desktop database, so the menu picks up the change. Optional, if the tool is installed."""
    tool = shutil.which("update-desktop-database")
    if tool:
        subprocess.run([tool, str(entry_path().parent)], capture_output=True, timeout=10)


def install(exec_path, icon_source):
    """Adds TuxMeeter to the app menu with its icon. Returns the path of the menu entry."""
    icon_path().parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(icon_source, icon_path())
    entry_path().parent.mkdir(parents=True, exist_ok=True)
    entry_path().write_text(render(exec_path), "utf-8")
    _refresh()
    return entry_path()


def remove():
    for path in (entry_path(), icon_path()):
        path.unlink(missing_ok=True)
    _refresh()


def retarget(old, new):
    """Points the menu and autostart entries to the new path, e.g. after an update renamed the AppImage."""
    if is_installed(old):
        entry_path().write_text(render(new), "utf-8")
        _refresh()
    try:
        autostart = autostart_path().read_text("utf-8")
    except OSError:
        return
    if quote_exec(old) in autostart:
        enable_autostart([str(new)])


def config_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def autostart_path():
    return config_home() / "autostart" / f"{APP_ID}.desktop"


def launch_command():
    """The command that starts this TuxMeeter: the AppImage, the installed program,
    or Python with this source folder.
    """
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        return [appimage]
    installed = shutil.which(APP_ID)
    if installed:
        return [installed]
    source = Path(__file__).resolve().parent.parent
    return ["env", f"PYTHONPATH={source}", sys.executable, "-m", APP_ID]


def render_autostart(command):
    """The content of the autostart entry. It starts minimized to the tray, after the panel is up."""
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name={APP_NAME}",
        "Comment=Audio mixer with virtual inputs and outputs",
        "Comment[de]=Audio-Mixer mit virtuellen Ein- und Ausgängen",
        "Exec=" + " ".join(quote_exec(part) for part in command) + " --minimized",
        f"Icon={APP_ID}",
        "Terminal=false",
        "StartupNotify=false",
        "X-GNOME-Autostart-enabled=true",
        "X-GNOME-Autostart-Delay=3",
        "X-KDE-autostart-after=panel",
        "",
    ])


def autostart_enabled():
    return autostart_path().is_file()


def enable_autostart(command=None):
    """Starts TuxMeeter at login, with the given command or the current one."""
    path = autostart_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_autostart(command or launch_command()), "utf-8")
    return path


def disable_autostart():
    autostart_path().unlink(missing_ok=True)


def refresh_autostart():
    """Updates the autostart entry if the program has moved. Returns whether it changed."""
    if not autostart_enabled():
        return False
    wanted = render_autostart(launch_command())
    try:
        if autostart_path().read_text("utf-8") == wanted:
            return False
    except OSError:
        pass
    enable_autostart()
    return True
