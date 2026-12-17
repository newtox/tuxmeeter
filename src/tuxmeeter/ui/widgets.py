import math

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..dsp import response_db
from .style import COLORS

GAINLESS = ("highpass", "lowpass", "bandpass", "notch")


class Fader(QtWidgets.QSlider):
    def __init__(self, low, high, value, reset=0):
        super().__init__(QtCore.Qt.Orientation.Vertical)
        self.reset = reset
        self.setRange(low, high)
        self.setValue(int(value))
        self.setPageStep(30)

    def mouseDoubleClickEvent(self, event):
        """Double-clicking puts the fader back to its reset value, usually 0 dB."""
        self.setValue(self.reset)


class Meter(QtWidgets.QWidget):
    FLOOR, TOP = -60.0, 6.0

    def __init__(self):
        super().__init__()
        self.setFixedWidth(16)
        self.levels = [-90.0, -90.0]

    def push(self, peaks):
        """Shows new peak levels. The meter jumps up at once and falls back slowly."""
        for i, p in enumerate(peaks):
            db = 20 * math.log10(p) if p > 1e-6 else -90.0
            self.levels[i] = db if db > self.levels[i] else max(db, self.levels[i] - 1.5)
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        r = QtCore.QRectF(self.rect())
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(COLORS["meter"]))
        p.drawRoundedRect(r, 4, 4)
        span = self.TOP - self.FLOOR
        w = (r.width() - 3) / 2
        grad = QtGui.QLinearGradient(0, r.height(), 0, 0)
        grad.setColorAt(0.0, QtGui.QColor(COLORS["green"]))
        grad.setColorAt(0.72, QtGui.QColor("#9ed34a"))
        grad.setColorAt(0.84, QtGui.QColor(COLORS["amber"]))
        grad.setColorAt(0.92, QtGui.QColor(COLORS["danger"]))
        p.setBrush(QtGui.QBrush(grad))
        for i, lv in enumerate(self.levels):
            frac = (min(max(lv, self.FLOOR), self.TOP) - self.FLOOR) / span
            h = frac * (r.height() - 2)
            if h > 0.5:
                p.drawRoundedRect(QtCore.QRectF(1 + i * (w + 1), r.height() - 1 - h, w, h), 2, 2)
        y0 = r.height() * (self.TOP / span)
        p.setPen(QtGui.QColor(COLORS["tick"]))
        p.drawLine(QtCore.QPointF(0, y0), QtCore.QPointF(r.width(), y0))
        p.end()


class EqCurve(QtWidgets.QWidget):
    RANGE = 24.0

    def __init__(self, eq, fs):
        super().__init__()
        self.eq, self.fs = eq, fs
        self.freqs = np.geomspace(20, 20000, 400)
        self.setMinimumSize(560, 200)

    def paintEvent(self, _):
        """Draws the grid, the EQ's frequency response and a dot per active band."""
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(COLORS["base"]))
        r = QtCore.QRectF(self.rect()).adjusted(34, 10, -10, -20)
        def fx(f):
            return r.left() + math.log10(f / 20) / 3 * r.width()

        def gy(db):
            return r.center().y() - db / self.RANGE * r.height() / 2

        grid = QtGui.QPen(QtGui.QColor(COLORS["grid"]))
        p.setPen(grid)
        for f in (50, 100, 200, 500, 1000, 2000, 5000, 10000):
            p.drawLine(QtCore.QPointF(fx(f), r.top()), QtCore.QPointF(fx(f), r.bottom()))
        for db in (-18, -12, -6, 0, 6, 12, 18):
            p.setPen(QtGui.QPen(QtGui.QColor(COLORS["zero" if db == 0 else "grid"])))
            p.drawLine(QtCore.QPointF(r.left(), gy(db)), QtCore.QPointF(r.right(), gy(db)))
            p.setPen(QtGui.QColor(COLORS["axis"]))
            label = f"{db:+d}" if db else "0"
            p.drawText(QtCore.QRectF(0, gy(db) - 8, 30, 16), QtCore.Qt.AlignmentFlag.AlignRight, label)
        for f, label in ((100, "100"), (1000, "1k"), (10000, "10k")):
            p.drawText(QtCore.QRectF(fx(f) - 20, r.bottom() + 2, 40, 16), QtCore.Qt.AlignmentFlag.AlignCenter, label)
        resp = np.clip(response_db(self.eq, self.fs, self.freqs), -self.RANGE, self.RANGE)
        path = QtGui.QPainterPath()
        for i, (f, db) in enumerate(zip(self.freqs, resp, strict=True)):
            pt = QtCore.QPointF(fx(f), gy(db))
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        color = QtGui.QColor(COLORS["accent" if self.eq["enabled"] else "off"])
        p.setPen(QtGui.QPen(color, 2))
        p.drawPath(path)
        p.setBrush(color)
        for band in self.eq["bands"]:
            if band.get("on", True):
                g = self.eq.get("preamp", 0.0) + (0.0 if band["type"] in GAINLESS else band["gain"])
                p.drawEllipse(QtCore.QPointF(fx(min(max(band["freq"], 20), 20000)), gy(g)), 4, 4)
        p.end()
