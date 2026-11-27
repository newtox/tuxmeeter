import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from tuxmeeter.ui import icons  # noqa: E402
from tuxmeeter.ui.style import COLORS, THEMES, apply_theme  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.mark.parametrize("name", sorted(icons.PATHS))
def test_icon_renders(app, name):
    image = icons.pixmap(name, "#ff0000", 18).toImage()
    assert any(image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height()))


def test_themes_share_keys():
    assert THEMES["dark"].keys() == THEMES["light"].keys()


def test_apply_theme_switches_colors(app):
    apply_theme(app, "light")
    assert COLORS["window"] == THEMES["light"]["window"]
    apply_theme(app, "dark")
    assert COLORS["window"] == THEMES["dark"]["window"]
