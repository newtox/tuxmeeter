import os
from pathlib import Path

APP_NAME = "TuxMeeter"
APP_ID = "tuxmeeter"
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP_ID
CONFIG_FILE = CONFIG_DIR / "config.json"
LOG_DIR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / APP_ID
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
LATENCY = "512/48000"
PORT_TAG = "tm_"
NODE_PREFIX = "tuxmeeter_"

HW_INPUTS = ["HW1", "HW2", "HW3"]
VIRT_INPUTS = ["V1", "V2", "V3", "V4", "V5"]
HW_BUSES = ["A1", "A2", "A3", "A4", "A5"]
VIRT_BUSES = ["B1", "B2", "B3"]
INPUTS = HW_INPUTS + VIRT_INPUTS
BUSES = HW_BUSES + VIRT_BUSES

DEFAULT_ROUTES = {"HW1": ["B1", "B2"], "HW2": [], "HW3": [], "V1": ["A1", "B2"], "V2": ["A1", "B2"], "V3": ["A1", "B2"],
                  "V4": ["A1", "B2"], "V5": ["A1"]}
BAND_DEFAULTS = [
    ("highpass", 30, 0.0, 0.707, False),
    ("lowshelf", 120, 0.0, 0.707, True),
    ("peak", 500, 0.0, 1.0, True),
    ("peak", 2500, 0.0, 1.0, True),
    ("highshelf", 9000, 0.0, 0.707, True),
]


def virt_node(key):
    """The PipeWire node name of a virtual input or bus."""
    return NODE_PREFIX + key.lower()

def virt_desc(key):
    """The name a virtual input or bus is shown with in other apps."""
    return f"TuxMeeter-{key}"
