from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from app.core.format_analyzer import default_format_options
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
        self.setWindowTitle("设置")
        self.resize(560, 360)

        icon_path = app_icon_file()
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.download_dir_edit = QLineEdit(str(resolve_download_dir(str(self._settings.get("download_dir", "downloads")))))
        self.select_dir_button = QPushButton("选择文件夹")
        self.select_dir_button.clicked.connect(self.select_download_dir)

        path_row = QHBoxLayout()
        path_row.addWidget(self.download_dir_edit, stretch=1)
        path_row.addWidget(self.select_dir_button)

        self.mode_combo = QComboBox()
        for label, value in MODE_OPTIONS:
            self.mode_combo.addItem(label, value)

        options = default_format_options()
        self.quality_combo = _combo_from_options(options["qualities"])
        self.video_format_combo = _combo_from_options(options["video_formats"])
        self.video_codec_combo = _combo_from_options(options["video_codecs"])
        self.audio_format_combo = _combo_from_options(options["audio_formats"])
        self.audio_codec_combo = _combo_from_options(options["audio_codecs"])

        self.subtitle_check = QCheckBox("默认保存字幕")
        self.description_check = QCheckBox("默认保存简介")
        self.detailed_logs_check = QCheckBox("显示详细日志")

        self._load_current_values()

        form = QFormLayout()
        form.addRow("默认保存目录", path_row)
        form.addRow("默认下载类型", self.mode_combo)
        form.addRow("默认清晰度", self.quality_combo)
        form.addRow("默认视频格式", self.video_format_combo)
        form.addRow("默认视频编码", self.video_codec_combo)
        form.addRow("默认音频格式", self.audio_format_combo)
        form.addRow("默认音频编码", self.audio_codec_combo)
        form.addRow("", self.subtitle_check)
        form.addRow("", self.description_check)
        form.addRow("", self.detailed_logs_check)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addLayout(form)
        root.addWidget(buttons)

    def select_download_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择默认下载文件夹", self.download_dir_edit.text())
        if path:
            self.download_dir_edit.setText(path)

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
                "save_subtitle": self.subtitle_check.isChecked(),
                "save_description": self.description_check.isChecked(),
                "show_detailed_logs": self.detailed_logs_check.isChecked(),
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
        self.subtitle_check.setChecked(bool(self._settings.get("save_subtitle", True)))
        self.description_check.setChecked(bool(self._settings.get("save_description", True)))
        self.detailed_logs_check.setChecked(bool(self._settings.get("show_detailed_logs", True)))


def _combo_from_options(options: list[dict[str, str]]) -> QComboBox:
    combo = QComboBox()
    for option in options:
        combo.addItem(str(option.get("label") or option.get("value")), str(option.get("value")))
    return combo


def _set_combo_value(combo: QComboBox, value: str) -> None:
    index = combo.findData(value)
    if index >= 0:
        combo.setCurrentIndex(index)
