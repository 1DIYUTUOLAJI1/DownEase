from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.core.ytdlp_update import prepare_ytdlp_runtime
from app.data.settings_manager import initialize_environment
from app.i18n import set_language
from app.utils.app_logger import setup_logging
from app.utils.path_utils import app_icon_file
from app.version import APP_NAME, APP_VERSION


def main() -> int:
    setup_logging()
    settings = initialize_environment()
    update_result = prepare_ytdlp_runtime(bool(settings.get("auto_update_ytdlp", True)))
    set_language(str(settings.get("language", "zh_CN")))

    from app.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    icon_path = app_icon_file()
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow(update_result)
    window.show()
    return app.exec()
