from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.data.settings_manager import initialize_environment
from app.ui.main_window import MainWindow


def main() -> int:
    initialize_environment()
    app = QApplication(sys.argv)
    app.setApplicationName("DownEase")
    app.setApplicationVersion("0.2.0")
    window = MainWindow()
    window.show()
    return app.exec()
