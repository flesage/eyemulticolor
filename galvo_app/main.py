from __future__ import annotations

import sys

from PyQt6 import QtWidgets

from galvo_app.ui import MainWindow


def main() -> None:
    app = QtWidgets.QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())

