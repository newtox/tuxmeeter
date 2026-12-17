from PySide6 import QtWidgets

from ..config import channel_cfg
from ..constants import HW_BUSES, HW_INPUTS, VIRT_BUSES, VIRT_INPUTS, virt_desc
from ..i18n import tr
from ..labels import labeled


class ChannelsDialog(QtWidgets.QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(tr("Channels"))
        root = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(tr("Hidden channels disappear from the mixer. Hidden virtual channels are also "
                                    "removed from the system sound settings, so apps can no longer pick them."))
        intro.setWordWrap(True)
        intro.setObjectName("sub")
        root.addWidget(intro)
        grid = QtWidgets.QGridLayout()
        groups = (
            (tr("Hardware inputs"), HW_INPUTS, False),
            (tr("Virtual inputs"), VIRT_INPUTS, True),
            (tr("Hardware outputs"), HW_BUSES, False),
            (tr("Virtual outputs"), VIRT_BUSES, True),
        )
        self.boxes = {}
        for i, (title, keys, virtual) in enumerate(groups):
            box = QtWidgets.QGroupBox(title)
            v = QtWidgets.QVBoxLayout(box)
            for key in keys:
                label = labeled(channel_cfg(win.cfg, key), key)
                if virtual:
                    label += f"  ({virt_desc(key)})"
                check = QtWidgets.QCheckBox(label)
                check.setChecked(win.is_enabled(key))
                check.toggled.connect(lambda on, k=key: self.toggle(k, on))
                self.boxes[key] = check
                v.addWidget(check)
            v.addStretch(1)
            grid.addWidget(box, i // 2, i % 2)
        root.addLayout(grid)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        close = QtWidgets.QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        root.addLayout(row)

    def toggle(self, key, on):
        """Shows or hides the channel. Resets the checkbox if the change didn't work."""
        self.win.set_channel_enabled(key, on)
        check = self.boxes[key]
        if check.isChecked() != self.win.is_enabled(key):
            check.blockSignals(True)
            check.setChecked(self.win.is_enabled(key))
            check.blockSignals(False)
