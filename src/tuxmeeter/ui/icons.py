from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

from .style import COLORS

PATHS = {
    "reload": '<path d="M20 12a8 8 0 1 1-2.35-5.65"/><path d="M20 4v5h-5"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "error": '<path d="M7 7l10 10M17 7L7 17"/>',
    "channels": '<path d="M6 4v16M12 4v16M18 4v16"/><rect x="3.5" y="13" width="5" height="3" rx="1.5"/>'
                '<rect x="9.5" y="7" width="5" height="3" rx="1.5"/>'
                '<rect x="15.5" y="11" width="5" height="3" rx="1.5"/>',
    "import": '<path d="M12 4v11M7.5 10.5 12 15l4.5-4.5M5 19.5h14"/>',
    "headphones": '<path d="M4 16v-4a8 8 0 0 1 16 0v4"/><rect x="3" y="14" width="4.5" height="6.5" rx="1.5"/>'
                  '<rect x="16.5" y="14" width="4.5" height="6.5" rx="1.5"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/>'
           '<path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/>',
    "apps": '<rect x="3" y="4" width="18" height="15" rx="2.5"/><path d="M3 8.5h18"/>'
            '<path d="M10.5 11.5v5l4.2-2.5z"/>',
    "speaker": '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/>'
               '<path d="M15.5 9a4 4 0 0 1 0 6M18.5 6.5a7.5 7.5 0 0 1 0 11"/>',
    "broadcast": '<circle cx="12" cy="12" r="2"/><path d="M8.5 15.5a5 5 0 0 1 0-7M15.5 8.5a5 5 0 0 1 0 7'
                 'M5.6 18.4a9 9 0 0 1 0-12.8M18.4 5.6a9 9 0 0 1 0 12.8"/>',
    "equalizer": '<path d="M5 20v-5M5 11V4M12 20v-7M12 9V4M19 20v-3M19 13V4M3 15h4M10 9h4M17 17h4"/>',
    "github": '<path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2'
              ' 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12.3 12.3 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2'
              ' 4.6 4.6 0 0 0-1.3 3.2c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.5v.01"/>',
}

SECTION_ICONS = {"hw_in": "mic", "virt_in": "apps", "hw_bus": "speaker", "virt_bus": "broadcast"}

SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"'
       ' stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


def ratio():
    app = QtWidgets.QApplication.instance()
    screen = app.primaryScreen() if app is not None else None
    return max(2.0, screen.devicePixelRatio() if screen is not None else 1.0)


def pixmap(name, color=None, size=18, angle=0.0):
    scale = ratio()
    px = QtGui.QPixmap(round(size * scale), round(size * scale))
    px.fill(QtCore.Qt.GlobalColor.transparent)
    data = SVG.format(color=color or COLORS["text"], body=PATHS[name]).encode()
    renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(data))
    p = QtGui.QPainter(px)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    if angle:
        half = size * scale / 2
        p.translate(half, half)
        p.rotate(angle)
        p.translate(-half, -half)
    renderer.render(p, QtCore.QRectF(0, 0, size * scale, size * scale))
    p.end()
    px.setDevicePixelRatio(scale)
    return px


def icon(name, color=None, checked=None, size=18):
    result = QtGui.QIcon()
    result.addPixmap(pixmap(name, color, size), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.Off)
    result.addPixmap(pixmap(name, COLORS["muted"], size), QtGui.QIcon.Mode.Disabled, QtGui.QIcon.State.Off)
    result.addPixmap(pixmap(name, checked or color, size), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.On)
    return result
