from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QThread, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.core.format_analyzer import default_format_options
from app.core.app_update import AppUpdateResult, GITHUB_RELEASES_URL, safe_check_app_update
from app.core.ytdlp_update import YtdlpUpdateResult, imported_ytdlp_version, prepare_ytdlp_runtime
from app.i18n import LANGUAGE_OPTIONS, current_language, option_label, tr
from app.utils.path_utils import app_icon_file, resolve_download_dir

MODE_OPTIONS = [
    ("视频", "video"),
    ("音频", "audio"),
    ("仅字幕", "subtitle"),
    ("仅简介", "description"),
]


class SettingsDialog(QDialog):
    def __init__(self, settings: dict[str, Any], parent: Any = None) -> None:
        super().__init__(parent)
        self._settings = dict(settings)
        self._update_thread: QThread | None = None
        self._update_worker: YtdlpUpdateWorker | None = None
        self._app_update_thread: QThread | None = None
        self._app_update_worker: AppUpdateWorker | None = None
        self._app_release_url = GITHUB_RELEASES_URL
        self.setWindowTitle(tr("设置"))
        self.resize(560, 360)

        icon_path = app_icon_file()
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.download_dir_edit = QLineEdit(str(resolve_download_dir(str(self._settings.get("download_dir", "downloads")))))
        self.select_dir_button = QPushButton(tr("选择文件夹"))
        self.select_dir_button.clicked.connect(self.select_download_dir)

        path_row = QHBoxLayout()
        path_row.addWidget(self.download_dir_edit, stretch=1)
        path_row.addWidget(self.select_dir_button)

        self.mode_combo = QComboBox()
        for label, value in MODE_OPTIONS:
            self.mode_combo.addItem(tr(label), value)

        self.language_combo = QComboBox()
        for label, value in LANGUAGE_OPTIONS:
            self.language_combo.addItem(label, value)

        options = default_format_options()
        self.quality_combo = _combo_from_options(options["qualities"], "quality")
        self.video_format_combo = _combo_from_options(options["video_formats"], "video_format")
        self.video_codec_combo = _combo_from_options(options["video_codecs"], "video_codec")
        self.audio_format_combo = _combo_from_options(options["audio_formats"], "audio_format")
        self.audio_codec_combo = _combo_from_options(options["audio_codecs"], "audio_codec")

        self.subtitle_check = QCheckBox(tr("默认保存字幕"))
        self.description_check = QCheckBox(tr("默认保存简介"))
        self.detailed_logs_check = QCheckBox(tr("显示详细日志"))
        self.auto_update_ytdlp_check = QCheckBox(tr("自动更新 yt-dlp"))
        self.check_app_updates_check = QCheckBox(tr("检查 DownEase 新版本"))
        self.ytdlp_update_button = QPushButton(tr("立即检查更新"))
        self.ytdlp_update_button.clicked.connect(self.start_ytdlp_update)
        self.ytdlp_status_label = QLabel(f"{tr('当前 yt-dlp')}: {imported_ytdlp_version() or 'unknown'}")
        self.app_update_button = QPushButton(tr("检查 DownEase 更新"))
        self.app_update_button.clicked.connect(self.start_app_update_check)
        self.open_release_button = QPushButton(tr("打开发布页"))
        self.open_release_button.clicked.connect(self.open_release_page)
        self.open_release_button.setEnabled(False)
        self.app_update_status_label = QLabel("")

        ytdlp_update_row = QHBoxLayout()
        ytdlp_update_row.addWidget(self.auto_update_ytdlp_check)
        ytdlp_update_row.addWidget(self.ytdlp_update_button)
        ytdlp_update_row.addStretch(1)

        app_update_row = QHBoxLayout()
        app_update_row.addWidget(self.check_app_updates_check)
        app_update_row.addWidget(self.app_update_button)
        app_update_row.addWidget(self.open_release_button)
        app_update_row.addStretch(1)

        self._load_current_values()

        form = QFormLayout()
        form.addRow(tr("默认保存目录"), path_row)
        form.addRow(tr("默认下载类型"), self.mode_combo)
        form.addRow(tr("默认清晰度"), self.quality_combo)
        form.addRow(tr("默认视频格式"), self.video_format_combo)
        form.addRow(tr("默认视频编码"), self.video_codec_combo)
        form.addRow(tr("默认音频格式"), self.audio_format_combo)
        form.addRow(tr("默认音频编码"), self.audio_codec_combo)
        form.addRow(tr("界面语言"), self.language_combo)
        form.addRow("", self.subtitle_check)
        form.addRow("", self.description_check)
        form.addRow("", self.detailed_logs_check)
        form.addRow("", ytdlp_update_row)
        form.addRow("", self.ytdlp_status_label)
        form.addRow("", app_update_row)
        form.addRow("", self.app_update_status_label)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("保存"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("取消"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addLayout(form)
        root.addWidget(buttons)

    def select_download_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, tr("选择默认下载文件夹"), self.download_dir_edit.text())
        if path:
            self.download_dir_edit.setText(path)

    def start_ytdlp_update(self) -> None:
        if self._update_thread and self._update_thread.isRunning():
            return
        parent = self.parent()
        if hasattr(parent, "_is_busy") and parent._is_busy():
            QMessageBox.information(self, "DownEase", tr("当前还有任务在运行。"))
            return

        self.ytdlp_update_button.setEnabled(False)
        self.ytdlp_status_label.setText(tr("正在检查 yt-dlp 更新..."))
        self._update_thread = QThread(self)
        self._update_worker = YtdlpUpdateWorker()
        self._update_worker.moveToThread(self._update_thread)
        self._update_thread.started.connect(self._update_worker.run)
        self._update_worker.finished.connect(self.on_ytdlp_update_finished)
        self._update_worker.finished.connect(self._update_thread.quit)
        self._update_worker.finished.connect(self._update_worker.deleteLater)
        self._update_thread.finished.connect(self._update_thread.deleteLater)
        self._update_thread.finished.connect(self._clear_update_thread)
        self._update_thread.start()

    def on_ytdlp_update_finished(self, result: YtdlpUpdateResult) -> None:
        self.ytdlp_update_button.setEnabled(True)
        self.ytdlp_status_label.setText(result.message)

    def _clear_update_thread(self) -> None:
        self._update_thread = None
        self._update_worker = None

    def start_app_update_check(self) -> None:
        if self._app_update_thread and self._app_update_thread.isRunning():
            return

        self.app_update_button.setEnabled(False)
        self.open_release_button.setEnabled(False)
        self.app_update_status_label.setText(tr("正在检查 DownEase 更新..."))
        self._app_update_thread = QThread(self)
        self._app_update_worker = AppUpdateWorker()
        self._app_update_worker.moveToThread(self._app_update_thread)
        self._app_update_thread.started.connect(self._app_update_worker.run)
        self._app_update_worker.finished.connect(self.on_app_update_check_finished)
        self._app_update_worker.finished.connect(self._app_update_thread.quit)
        self._app_update_worker.finished.connect(self._app_update_worker.deleteLater)
        self._app_update_thread.finished.connect(self._app_update_thread.deleteLater)
        self._app_update_thread.finished.connect(self._clear_app_update_thread)
        self._app_update_thread.start()

    def on_app_update_check_finished(self, result: AppUpdateResult) -> None:
        self.app_update_button.setEnabled(True)
        self.app_update_status_label.setText(result.message)
        self._app_release_url = result.release_url or GITHUB_RELEASES_URL
        self.open_release_button.setEnabled(bool(result.update_available))

    def _clear_app_update_thread(self) -> None:
        self._app_update_thread = None
        self._app_update_worker = None

    def open_release_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self._app_release_url or GITHUB_RELEASES_URL))

    def result_settings(self) -> dict[str, Any]:
        settings = dict(self._settings)
        settings.update(
            {
                "download_dir": str(Path(self.download_dir_edit.text()).expanduser()),
                "default_mode": str(self.mode_combo.currentData()),
                "default_quality": str(self.quality_combo.currentData()),
                "default_video_format": str(self.video_format_combo.currentData()),
                "default_video_codec": str(self.video_codec_combo.currentData()),
                "default_audio_format": str(self.audio_format_combo.currentData()),
                "default_audio_codec": str(self.audio_codec_combo.currentData()),
                "language": str(self.language_combo.currentData()),
                "save_subtitle": self.subtitle_check.isChecked(),
                "save_description": self.description_check.isChecked(),
                "show_detailed_logs": self.detailed_logs_check.isChecked(),
                "auto_update_ytdlp": self.auto_update_ytdlp_check.isChecked(),
                "check_app_updates": self.check_app_updates_check.isChecked(),
            }
        )
        return settings

    def _load_current_values(self) -> None:
        _set_combo_value(self.mode_combo, str(self._settings.get("default_mode", "video")))
        _set_combo_value(self.quality_combo, str(self._settings.get("default_quality", "best")))
        _set_combo_value(self.video_format_combo, str(self._settings.get("default_video_format", "mp4")))
        _set_combo_value(self.video_codec_combo, str(self._settings.get("default_video_codec", "h264")))
        _set_combo_value(self.audio_format_combo, str(self._settings.get("default_audio_format", "m4a")))
        _set_combo_value(self.audio_codec_combo, str(self._settings.get("default_audio_codec", "aac")))
        _set_combo_value(self.language_combo, str(self._settings.get("language", current_language())))
        self.subtitle_check.setChecked(bool(self._settings.get("save_subtitle", True)))
        self.description_check.setChecked(bool(self._settings.get("save_description", True)))
        self.detailed_logs_check.setChecked(bool(self._settings.get("show_detailed_logs", True)))
        self.auto_update_ytdlp_check.setChecked(bool(self._settings.get("auto_update_ytdlp", True)))
        self.check_app_updates_check.setChecked(bool(self._settings.get("check_app_updates", True)))

    def closeEvent(self, event: QCloseEvent) -> None:
        ytdlp_running = self._update_thread and self._update_thread.isRunning()
        app_update_running = self._app_update_thread and self._app_update_thread.isRunning()
        if ytdlp_running or app_update_running:
            QMessageBox.information(self, "DownEase", tr("检查更新进行中，请稍候。"))
            event.ignore()
            return
        super().closeEvent(event)


class YtdlpUpdateWorker(QObject):
    finished = Signal(object)

    def run(self) -> None:
        self.finished.emit(prepare_ytdlp_runtime(auto_update=True, timeout=20))


class AppUpdateWorker(QObject):
    finished = Signal(object)

    def run(self) -> None:
        self.finished.emit(safe_check_app_update(enabled=True, timeout=12))


def _combo_from_options(options: list[dict[str, str]], group: str) -> QComboBox:
    combo = QComboBox()
    for option in options:
        value = str(option.get("value"))
        combo.addItem(option_label(group, value, str(option.get("label") or value)), value)
    return combo


def _set_combo_value(combo: QComboBox, value: str) -> None:
    index = combo.findData(value)
    if index >= 0:
        combo.setCurrentIndex(index)
