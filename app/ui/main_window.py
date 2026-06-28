from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core.format_analyzer import default_format_options
from app.core.app_update import AppUpdateResult, GITHUB_RELEASES_URL, safe_check_app_update
from app.core.cookie_manager import INTERNAL_BROWSER_USER_AGENT, cookie_platforms, merged_cookie_file, platform_label
from app.core.dependencies import check_runtime_dependencies, missing_dependency_messages
from app.core.task_queue import DownloadTask
from app.core.ytdlp_update import YtdlpUpdateResult
from app.data.settings_manager import load_settings, save_settings
from app.i18n import option_label as translated_option_label
from app.i18n import set_language
from app.i18n import tr
from app.ui.history_dialog import HistoryDialog
from app.ui.log_panel import LogPanel
from app.ui.settings_dialog import SettingsDialog
from app.ui.task_table import TaskTable
from app.utils.app_logger import get_logger
from app.utils.path_utils import app_icon_file, ffmpeg_executable, logs_dir, resolve_download_dir
from app.utils.text_utils import normalize_urls
from app.utils.yt_dlp_utils import build_cookie_options
from app.version import APP_DISPLAY_NAME, APP_VERSION
from app.workers.download_worker import DownloadWorker
from app.workers.parse_worker import ParseWorker


class MainWindow(QMainWindow):
    """DownEase V1 主窗口。"""

    def __init__(self, ytdlp_update_result: YtdlpUpdateResult | None = None) -> None:
        super().__init__()
        self.settings = load_settings()
        self.ytdlp_update_result = ytdlp_update_result
        self.tasks: list[DownloadTask] = []
        self.parse_thread: QThread | None = None
        self.download_thread: QThread | None = None
        self.parse_worker: ParseWorker | None = None
        self.download_worker: DownloadWorker | None = None
        self.app_update_thread: QThread | None = None
        self.app_update_worker: AppUpdateWorker | None = None
        self.cookie_login_dialog: QWidget | None = None
        self._format_options_applied = False
        self._option_labels: list[tuple[QLabel, str]] = []
        self.setWindowTitle(APP_DISPLAY_NAME)
        icon_path = app_icon_file()
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1120, 780)
        self.format_options = default_format_options()

        self.link_input = QTextEdit()
        self.link_input.setPlaceholderText(tr("每行一个视频链接，也可以粘贴包含链接的整行文本"))
        self.link_input.setMinimumHeight(110)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem(tr("视频"), "video")
        self.mode_combo.addItem(tr("音频"), "audio")
        self.mode_combo.addItem(tr("仅字幕"), "subtitle")
        self.mode_combo.addItem(tr("仅简介"), "description")

        self.quality_combo = QComboBox()
        self._set_combo_options(self.quality_combo, self.format_options["qualities"], "best", "quality")

        self.video_format_combo = QComboBox()
        self._set_combo_options(self.video_format_combo, self.format_options["video_formats"], "mp4", "video_format")

        self.video_codec_combo = QComboBox()
        self._set_combo_options(self.video_codec_combo, self.format_options["video_codecs"], "h264", "video_codec")

        self.audio_format_combo = QComboBox()
        self._set_combo_options(self.audio_format_combo, self.format_options["audio_formats"], "m4a", "audio_format")

        self.audio_codec_combo = QComboBox()
        self._set_combo_options(self.audio_codec_combo, self.format_options["audio_codecs"], "aac", "audio_codec")

        self.subtitle_check = QCheckBox(tr("保存字幕"))
        self.description_check = QCheckBox(tr("保存简介"))
        self.subtitle_check.setChecked(bool(self.settings.get("save_subtitle", True)))
        self.description_check.setChecked(bool(self.settings.get("save_description", True)))

        self.download_dir_edit = QLineEdit(str(resolve_download_dir(str(self.settings.get("download_dir", "downloads")))))
        self.select_dir_button = QPushButton(tr("选择文件夹"))
        self.select_dir_button.clicked.connect(self.select_download_dir)

        self.cookie_mode_combo = QComboBox()
        self.cookie_mode_combo.addItem(tr("不使用"), "none")
        self.cookie_mode_combo.addItem(tr("使用内置 Cookie"), "managed")
        self.cookie_mode_combo.addItem("Microsoft Edge", "edge")
        self.cookie_mode_combo.addItem("Chrome", "chrome")
        self.cookie_mode_combo.addItem("Firefox", "firefox")
        self.cookie_mode_combo.addItem("Brave", "brave")
        self.cookie_mode_combo.addItem("Vivaldi", "vivaldi")
        self.cookie_mode_combo.addItem("Opera", "opera")
        self.cookie_mode_combo.addItem(tr("Chromium / 国产Chrome内核"), "chromium")
        self.cookie_mode_combo.addItem("Whale", "whale")
        self.cookie_mode_combo.addItem("Safari", "safari")
        self.cookie_mode_combo.addItem("cookies.txt", "file")
        self.cookie_mode_combo.currentIndexChanged.connect(self.update_cookie_hint)
        self.cookie_file_edit = QLineEdit()
        self.cookie_file_edit.setPlaceholderText(tr("cookies.txt 路径，仅选择 cookies.txt 时使用"))
        self.cookie_profile_edit = QLineEdit()
        self.cookie_profile_edit.setPlaceholderText(tr("Profile，可留空；国产浏览器可填用户数据目录"))
        self.cookie_platform_combo = QComboBox()
        for platform, label in cookie_platforms():
            self.cookie_platform_combo.addItem(translated_option_label("platform", platform, label), platform)
        self.get_cookie_button = QPushButton(tr("获取 Cookie"))
        self.get_cookie_button.clicked.connect(self.open_cookie_login_dialog)
        self.select_cookie_button = QPushButton(tr("选择 Cookie 文件"))
        self.select_cookie_button.clicked.connect(self.select_cookie_file)

        self.parse_button = QPushButton(tr("解析链接"))
        self.download_button = QPushButton(tr("开始下载"))
        self.clear_button = QPushButton(tr("清空列表"))
        self.open_dir_button = QPushButton(tr("打开下载文件夹"))
        self.history_button = QPushButton(tr("历史记录"))
        self.settings_button = QToolButton()
        self.settings_button.setObjectName("settingsGearButton")
        self.settings_button.setText("⚙")
        self.settings_button.setToolTip(tr("打开设置和语言"))
        self.settings_button.setAccessibleName(tr("设置"))
        self.about_button = QPushButton(tr("关于"))
        self.parse_button.clicked.connect(self.start_parse)
        self.download_button.clicked.connect(self.start_download)
        self.clear_button.clicked.connect(self.clear_tasks)
        self.open_dir_button.clicked.connect(self.open_download_dir)
        self.history_button.clicked.connect(self.open_history_dialog)
        self.settings_button.clicked.connect(self.open_settings_dialog)
        self.about_button.clicked.connect(self.show_about)

        self.task_table = TaskTable()
        self.log_panel = LogPanel()

        self._build_layout()
        self._apply_style()
        self._load_default_mode()
        self.update_cookie_hint()
        self._log_startup()
        if bool(self.settings.get("check_app_updates", True)):
            QTimer.singleShot(1200, self.start_app_update_check)

    def _build_layout(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        self.input_group = QGroupBox(tr("链接输入"))
        input_layout = QVBoxLayout(self.input_group)
        input_layout.addWidget(self.link_input)
        input_layout.addWidget(self.parse_button)

        self.options_group = QGroupBox(tr("下载选项"))
        options_layout = QVBoxLayout(self.options_group)
        options_layout.setSpacing(8)

        def option_label(text_key: str, width: int = 58) -> QLabel:
            label = QLabel(tr(text_key))
            label.setFixedWidth(width)
            self._option_labels.append((label, text_key))
            return label

        format_row = QHBoxLayout()
        format_row.setSpacing(6)
        format_row.addWidget(option_label("下载类型"))
        format_row.addWidget(self.mode_combo)
        format_row.addWidget(option_label("清晰度"))
        format_row.addWidget(self.quality_combo)
        format_row.addWidget(option_label("视频格式"))
        format_row.addWidget(self.video_format_combo)
        format_row.addWidget(option_label("视频编码"))
        format_row.addWidget(self.video_codec_combo)
        format_row.addWidget(option_label("音频格式"))
        format_row.addWidget(self.audio_format_combo)
        format_row.addWidget(option_label("音频编码"))
        format_row.addWidget(self.audio_codec_combo)
        format_row.addStretch(1)

        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        path_row.addWidget(option_label("保存路径"))
        path_row.addWidget(self.download_dir_edit)
        path_row.addWidget(self.select_dir_button)
        path_row.addWidget(self.subtitle_check)
        path_row.addWidget(self.description_check)
        path_row.addStretch(1)

        cookie_row = QHBoxLayout()
        cookie_row.setSpacing(8)
        cookie_row.addWidget(option_label("登录态"))
        cookie_row.addWidget(self.cookie_mode_combo)
        cookie_row.addWidget(self.cookie_profile_edit)
        cookie_row.addWidget(self.cookie_file_edit)
        cookie_row.addWidget(self.select_cookie_button)
        cookie_row.addStretch(1)

        cookie_tool_row = QHBoxLayout()
        cookie_tool_row.setSpacing(8)
        cookie_tool_row.addWidget(option_label("Cookie 平台", 86))
        cookie_tool_row.addWidget(self.cookie_platform_combo)
        cookie_tool_row.addWidget(self.get_cookie_button)
        cookie_tool_row.addStretch(1)

        options_layout.addLayout(format_row)
        options_layout.addLayout(path_row)
        options_layout.addLayout(cookie_row)
        options_layout.addLayout(cookie_tool_row)

        actions = QHBoxLayout()
        actions.addWidget(self.download_button)
        actions.addWidget(self.clear_button)
        actions.addWidget(self.open_dir_button)
        actions.addWidget(self.history_button)
        actions.addWidget(self.about_button)
        actions.addStretch(1)
        actions.addWidget(self.settings_button)

        root.addWidget(self.input_group)
        root.addWidget(self.options_group)
        root.addWidget(self.task_table, stretch=1)
        root.addLayout(actions)
        root.addWidget(self.log_panel)
        self.setCentralWidget(central)

    def _apply_style(self) -> None:
        self.mode_combo.setFixedWidth(86)
        self.quality_combo.setFixedWidth(86)
        self.video_format_combo.setFixedWidth(86)
        self.video_codec_combo.setFixedWidth(150)
        self.audio_format_combo.setFixedWidth(86)
        self.audio_codec_combo.setFixedWidth(112)
        self.download_dir_edit.setFixedWidth(360)
        self.cookie_mode_combo.setFixedWidth(180)
        self.cookie_profile_edit.setFixedWidth(250)
        self.cookie_file_edit.setFixedWidth(340)
        self.cookie_platform_combo.setFixedWidth(180)
        self.get_cookie_button.setFixedWidth(130)
        self.select_dir_button.setFixedWidth(130)
        self.select_cookie_button.setFixedWidth(145)
        self.settings_button.setFixedSize(48, 48)

        self.setStyleSheet(
            """
            QMainWindow, QWidget { font-size: 13px; }
            QGroupBox { font-weight: 600; padding-top: 12px; }
            QPushButton { min-height: 30px; padding: 4px 12px; }
            QToolButton#settingsGearButton { font-size: 24px; font-weight: 600; padding: 0; }
            QLineEdit, QTextEdit, QComboBox { min-height: 28px; }
            QTableWidget { gridline-color: #d5d9df; }
            """
        )

    def retranslate_ui(self) -> None:
        self.link_input.setPlaceholderText(tr("每行一个视频链接，也可以粘贴包含链接的整行文本"))
        self.subtitle_check.setText(tr("保存字幕"))
        self.description_check.setText(tr("保存简介"))
        self.select_dir_button.setText(tr("选择文件夹"))
        self.get_cookie_button.setText(tr("获取 Cookie"))
        self.select_cookie_button.setText(tr("选择 Cookie 文件"))
        self.parse_button.setText(tr("解析链接"))
        self.download_button.setText(tr("开始下载"))
        self.clear_button.setText(tr("清空列表"))
        self.open_dir_button.setText(tr("打开下载文件夹"))
        self.history_button.setText(tr("历史记录"))
        self.settings_button.setText("⚙")
        self.settings_button.setToolTip(tr("打开设置和语言"))
        self.settings_button.setAccessibleName(tr("设置"))
        self.about_button.setText(tr("关于"))
        self.input_group.setTitle(tr("链接输入"))
        self.options_group.setTitle(tr("下载选项"))

        for label, text_key in self._option_labels:
            label.setText(tr(text_key))

        self._set_combo_item_text(self.mode_combo, "video", tr("视频"))
        self._set_combo_item_text(self.mode_combo, "audio", tr("音频"))
        self._set_combo_item_text(self.mode_combo, "subtitle", tr("仅字幕"))
        self._set_combo_item_text(self.mode_combo, "description", tr("仅简介"))
        self._set_combo_item_text(self.cookie_mode_combo, "none", tr("不使用"))
        self._set_combo_item_text(self.cookie_mode_combo, "managed", tr("使用内置 Cookie"))
        self._set_combo_item_text(self.cookie_mode_combo, "chromium", tr("Chromium / 国产Chrome内核"))
        self._set_combo_item_text(self.cookie_mode_combo, "file", "cookies.txt")
        for platform, label in cookie_platforms():
            self._set_combo_item_text(
                self.cookie_platform_combo,
                platform,
                translated_option_label("platform", platform, label),
            )

        self._refresh_format_combo_labels()
        self.update_cookie_hint()
        self.task_table.retranslate_ui()
        self.task_table.set_tasks(self.tasks)

    def _set_combo_item_text(self, combo: QComboBox, value: str, text: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setItemText(index, text)

    def _refresh_format_combo_labels(self) -> None:
        for combo, group in (
            (self.quality_combo, "quality"),
            (self.video_format_combo, "video_format"),
            (self.video_codec_combo, "video_codec"),
            (self.audio_format_combo, "audio_format"),
            (self.audio_codec_combo, "audio_codec"),
        ):
            for index in range(combo.count()):
                value = str(combo.itemData(index) or "")
                combo.setItemText(index, translated_option_label(group, value, combo.itemText(index)))

    def _load_default_mode(self) -> None:
        default_mode = str(self.settings.get("default_mode", "video"))
        index = self.mode_combo.findData(default_mode)
        if index >= 0:
            self.mode_combo.setCurrentIndex(index)

        default_quality = str(self.settings.get("default_quality", "best"))
        quality_index = self.quality_combo.findData(default_quality)
        if quality_index >= 0:
            self.quality_combo.setCurrentIndex(quality_index)

        default_video_format = str(self.settings.get("default_video_format", "mp4"))
        video_format_index = self.video_format_combo.findData(default_video_format)
        if video_format_index >= 0:
            self.video_format_combo.setCurrentIndex(video_format_index)

        default_video_codec = str(self.settings.get("default_video_codec", "auto"))
        video_codec_index = self.video_codec_combo.findData(default_video_codec)
        if video_codec_index >= 0:
            self.video_codec_combo.setCurrentIndex(video_codec_index)

        default_audio_format = str(self.settings.get("default_audio_format", "m4a"))
        audio_format_index = self.audio_format_combo.findData(default_audio_format)
        if audio_format_index >= 0:
            self.audio_format_combo.setCurrentIndex(audio_format_index)

        default_audio_codec = str(self.settings.get("default_audio_codec", "auto"))
        audio_codec_index = self.audio_codec_combo.findData(default_audio_codec)
        if audio_codec_index >= 0:
            self.audio_codec_combo.setCurrentIndex(audio_codec_index)

        default_cookie_mode = str(self.settings.get("default_cookie_mode", "none"))
        cookie_mode_index = self.cookie_mode_combo.findData(default_cookie_mode)
        if cookie_mode_index >= 0:
            self.cookie_mode_combo.setCurrentIndex(cookie_mode_index)

        default_cookie_platform = str(self.settings.get("default_cookie_platform", "douyin"))
        cookie_platform_index = self.cookie_platform_combo.findData(default_cookie_platform)
        if cookie_platform_index >= 0:
            self.cookie_platform_combo.setCurrentIndex(cookie_platform_index)

        self.cookie_file_edit.setText(str(self.settings.get("default_cookie_file", "")))
        self.cookie_profile_edit.setText(str(self.settings.get("default_cookie_profile", "")))

    def _set_combo_options(self, combo: QComboBox, options: list[dict[str, str]], selected: str, group: str) -> None:
        combo.blockSignals(True)
        combo.clear()
        seen: set[str] = set()
        for option in options:
            value = str(option.get("value") or "").strip()
            if not value or value in seen:
                continue
            combo.addItem(translated_option_label(group, value, str(option.get("label") or value)), value)
            seen.add(value)
        if combo.count() == 0:
            combo.addItem(translated_option_label(group, "auto", "自动"), "auto")
        index = combo.findData(selected)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)

    def _apply_detected_format_options(self, info: dict[str, Any]) -> None:
        format_options = info.get("format_options")
        if not isinstance(format_options, dict):
            return

        recommended = format_options.get("recommended") if isinstance(format_options.get("recommended"), dict) else {}
        self._set_combo_options(
            self.quality_combo,
            list(format_options.get("qualities") or self.format_options["qualities"]),
            str(recommended.get("quality") or self.quality_combo.currentData() or "best"),
            "quality",
        )
        self._set_combo_options(
            self.video_format_combo,
            list(format_options.get("video_formats") or self.format_options["video_formats"]),
            str(recommended.get("video_format") or self.video_format_combo.currentData() or "mp4"),
            "video_format",
        )
        self._set_combo_options(
            self.video_codec_combo,
            list(format_options.get("video_codecs") or self.format_options["video_codecs"]),
            str(recommended.get("video_codec") or self.video_codec_combo.currentData() or "h264"),
            "video_codec",
        )
        self._set_combo_options(
            self.audio_format_combo,
            list(format_options.get("audio_formats") or self.format_options["audio_formats"]),
            str(recommended.get("audio_format") or self.audio_format_combo.currentData() or "m4a"),
            "audio_format",
        )
        self._set_combo_options(
            self.audio_codec_combo,
            list(format_options.get("audio_codecs") or self.format_options["audio_codecs"]),
            str(recommended.get("audio_codec") or self.audio_codec_combo.currentData() or "aac"),
            "audio_codec",
        )
        self._format_options_applied = True
        self._sync_tasks_to_current_format_options()
        self.log_panel.append_log(tr("已根据解析结果更新清晰度、视频格式、视频编码、音频格式和音频编码。"))

    def _sync_tasks_to_current_format_options(self) -> None:
        for task in self.tasks:
            task.quality = str(self.quality_combo.currentData())
            task.video_format = str(self.video_format_combo.currentData())
            task.video_codec = str(self.video_codec_combo.currentData())
            task.audio_format = str(self.audio_format_combo.currentData())
            task.audio_codec = str(self.audio_codec_combo.currentData())
            self.task_table.update_task(task)

    def _log_startup(self) -> None:
        self.log_panel.append_log(f"{APP_DISPLAY_NAME} {tr('已启动')}")
        self.log_panel.append_log(f"{tr('运行日志')}：{logs_dir() / 'app.log'}")
        if self.ytdlp_update_result:
            self.log_panel.append_log(self.ytdlp_update_result.message)
        logger = get_logger()
        logger.info("Main window opened, version=%s", APP_VERSION)

        statuses = check_runtime_dependencies()
        for item in statuses:
            if item.ok:
                logger.info("Dependency ok: %s", item.name)
            else:
                logger.warning("Dependency missing: %s - %s", item.name, item.message)
                self.log_panel.append_log(item.message)

        blocking = [item.message for item in statuses if item.required and not item.ok]
        if blocking:
            QMessageBox.warning(self, "DownEase", "\n".join(blocking))
            return

        if missing_dependency_messages(statuses) and not ffmpeg_executable().exists():
            self.log_panel.append_log(tr("提示：发布包 bin 目录建议保留 ffmpeg.exe、ffprobe.exe 和 yt-dlp.exe。"))

    def start_app_update_check(self) -> None:
        if self.app_update_thread and self.app_update_thread.isRunning():
            return
        self.app_update_thread = QThread(self)
        self.app_update_worker = AppUpdateWorker()
        self.app_update_worker.moveToThread(self.app_update_thread)
        self.app_update_thread.started.connect(self.app_update_worker.run)
        self.app_update_worker.finished.connect(self.on_app_update_check_finished)
        self.app_update_worker.finished.connect(self.app_update_thread.quit)
        self.app_update_worker.finished.connect(self.app_update_worker.deleteLater)
        self.app_update_thread.finished.connect(self.app_update_thread.deleteLater)
        self.app_update_thread.finished.connect(self._clear_app_update_thread)
        self.app_update_thread.start()

    def on_app_update_check_finished(self, result: AppUpdateResult) -> None:
        self.log_panel.append_log(result.message)
        if result.update_available:
            self._show_app_update_available(result)

    def _clear_app_update_thread(self) -> None:
        self.app_update_thread = None
        self.app_update_worker = None

    def _show_app_update_available(self, result: AppUpdateResult) -> None:
        dialog = QMessageBox(self)
        dialog.setWindowTitle("DownEase")
        dialog.setIcon(QMessageBox.Information)
        dialog.setText(result.message)
        dialog.setInformativeText(tr("发现新版本，是否打开下载页面？"))
        open_button = dialog.addButton(tr("打开发布页"), QMessageBox.AcceptRole)
        dialog.addButton(tr("取消"), QMessageBox.RejectRole)
        dialog.exec()
        if dialog.clickedButton() == open_button:
            QDesktopServices.openUrl(QUrl(result.release_url or GITHUB_RELEASES_URL))

    def select_download_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, tr("选择下载文件夹"), self.download_dir_edit.text())
        if path:
            self.download_dir_edit.setText(path)

    def select_cookie_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("选择 cookies.txt"), os.getcwd(), "Cookies (*.txt);;All Files (*)")
        if path:
            self.cookie_mode_combo.setCurrentIndex(self.cookie_mode_combo.findData("file"))
            self.cookie_file_edit.setText(path)

    def update_cookie_hint(self) -> None:
        mode = str(self.cookie_mode_combo.currentData())
        if mode == "managed":
            self.cookie_profile_edit.setPlaceholderText(tr("使用内置 Cookie 时此处不用填"))
            self.cookie_file_edit.setPlaceholderText("cookies/merged.txt")
        elif mode == "file":
            self.cookie_profile_edit.setPlaceholderText(tr("选择 cookies.txt 时此处不用填"))
            self.cookie_file_edit.setPlaceholderText(tr("cookies.txt 路径"))
        elif mode == "chromium":
            self.cookie_profile_edit.setPlaceholderText(tr("可填国产浏览器 User Data 或 Profile 路径"))
            self.cookie_file_edit.setPlaceholderText(tr("cookies.txt 路径，仅选择 cookies.txt 时使用"))
        elif mode == "none":
            self.cookie_profile_edit.setPlaceholderText(tr("未使用登录态"))
            self.cookie_file_edit.setPlaceholderText(tr("cookies.txt 路径，仅选择 cookies.txt 时使用"))
        else:
            self.cookie_profile_edit.setPlaceholderText(tr("浏览器 Profile，可留空"))
            self.cookie_file_edit.setPlaceholderText(tr("cookies.txt 路径，仅选择 cookies.txt 时使用"))

    def open_cookie_login_dialog(self) -> None:
        platform = str(self.cookie_platform_combo.currentData() or "douyin")
        try:
            from app.ui.cookie_login_dialog import CookieLoginDialog
        except Exception as error:
            QMessageBox.warning(self, "DownEase", f"{tr('内置浏览器不可用')}：{error}")
            return

        if self.cookie_login_dialog is not None:
            self.cookie_login_dialog.close()

        target_url = self._first_input_url()
        dialog = CookieLoginDialog(platform, target_url, self)
        dialog.cookies_saved.connect(self.on_internal_cookies_saved)
        dialog.finished.connect(lambda _: setattr(self, "cookie_login_dialog", None))
        self.cookie_login_dialog = dialog
        dialog.show()
        if target_url:
            self.log_panel.append_log(f"{tr('已打开目标链接用于刷新 Cookie')}：{target_url}")
        else:
            platform_name = translated_option_label("platform", platform, platform_label(platform))
            self.log_panel.append_log(f"{platform_name} {tr('已打开登录页用于获取 Cookie')}")

    def on_internal_cookies_saved(self, platform: str, path: str, count: int) -> None:
        merged = merged_cookie_file()
        index = self.cookie_mode_combo.findData("managed")
        if index >= 0:
            self.cookie_mode_combo.setCurrentIndex(index)
        self.cookie_file_edit.setText(str(merged))
        platform_name = translated_option_label("platform", platform, platform_label(platform))
        self.log_panel.append_log(f"{tr('已保存')} {platform_name} Cookie：{count} {tr('条，已更新')} {merged}")
        self._save_cookie_settings()

    def clear_tasks(self) -> None:
        if self._is_busy():
            QMessageBox.information(self, "DownEase", tr("任务运行中，暂时不能清空列表。"))
            return
        self.tasks.clear()
        self.task_table.set_tasks(self.tasks)
        self.log_panel.append_log(tr("任务列表已清空"))

    def open_download_dir(self) -> None:
        path = self._download_dir()
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        get_logger().info("Open download folder: %s", path)

    def open_history_dialog(self) -> None:
        dialog = HistoryDialog(self)
        dialog.exec()

    def open_settings_dialog(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() != QDialog.Accepted:
            return

        settings = dialog.result_settings()
        settings.update(self._current_cookie_settings())
        language_changed = str(settings.get("language", "zh_CN")) != str(self.settings.get("language", "zh_CN"))
        save_settings(settings)
        if language_changed:
            set_language(str(settings.get("language", "zh_CN")))
        self.settings = settings
        self._apply_settings_to_controls(settings)
        if language_changed:
            self.retranslate_ui()
        get_logger().info("Settings updated from UI")
        self.log_panel.append_log(tr("设置已保存。"))
        if language_changed:
            self.log_panel.append_log(tr("语言已切换。"))

    def show_about(self) -> None:
        QMessageBox.information(
            self,
            tr("关于 DownEase"),
            f"{APP_DISPLAY_NAME}\n\n"
            f"{tr('本工具用于下载用户有权访问的公开视频或个人 NAS 靶场验证内容。')}\n"
            f"{tr('请遵守对应平台规则和当地法律法规。')}\n\n"
            f"{tr('日志位置')}：{logs_dir() / 'app.log'}",
        )

    def start_parse(self) -> None:
        if self._is_busy():
            QMessageBox.information(self, "DownEase", tr("当前还有任务在运行。"))
            return

        urls = normalize_urls(self.link_input.toPlainText().splitlines())
        if not urls:
            QMessageBox.information(self, "DownEase", tr("请先粘贴视频链接。"))
            return

        mode = str(self.mode_combo.currentData())
        quality = str(self.quality_combo.currentData())
        video_format = str(self.video_format_combo.currentData())
        video_codec = str(self.video_codec_combo.currentData())
        audio_format = str(self.audio_format_combo.currentData())
        audio_codec = str(self.audio_codec_combo.currentData())
        self._format_options_applied = False
        self.tasks = [
            DownloadTask(
                url=url,
                mode=mode,
                quality=quality,
                video_format=video_format,
                video_codec=video_codec,
                audio_format=audio_format,
                audio_codec=audio_codec,
                index=index,
            )
            for index, url in enumerate(urls)
        ]
        self.task_table.set_tasks(self.tasks)

        try:
            cookie_options = self._cookie_options()
        except ValueError as error:
            QMessageBox.warning(self, "DownEase", str(error))
            return

        self.parse_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.log_panel.append_log(f"{tr('开始解析')} {len(self.tasks)} {tr('个链接')}")
        self._start_parse_thread(cookie_options)

    def _start_parse_thread(self, cookie_options: dict[str, Any]) -> None:
        self.parse_thread = QThread(self)
        self.parse_worker = ParseWorker(self.tasks, cookie_options)
        self.parse_worker.moveToThread(self.parse_thread)
        self.parse_thread.started.connect(self.parse_worker.run)
        self.parse_worker.task_updated.connect(self.update_task)
        self.parse_worker.log.connect(self.log_panel.append_log)
        self.parse_worker.finished.connect(self.parse_thread.quit)
        self.parse_worker.finished.connect(self.parse_worker.deleteLater)
        self.parse_thread.finished.connect(self.parse_thread.deleteLater)
        self.parse_thread.finished.connect(self._parse_finished)
        self.parse_thread.start()

    def _parse_finished(self) -> None:
        self.parse_thread = None
        self.parse_worker = None
        self.parse_button.setEnabled(True)
        self.download_button.setEnabled(True)
        self.log_panel.append_log(tr("解析流程结束"))

    def start_download(self) -> None:
        if self._is_busy():
            QMessageBox.information(self, "DownEase", tr("当前还有任务在运行。"))
            return
        if not self.tasks:
            QMessageBox.information(self, "DownEase", tr("没有可下载任务。"))
            return

        ready = [task for task in self.tasks if task.info]
        if not ready:
            QMessageBox.information(self, "DownEase", tr("请先解析链接。"))
            return

        try:
            cookie_options = self._cookie_options()
        except ValueError as error:
            QMessageBox.warning(self, "DownEase", str(error))
            return

        settings = dict(self.settings)
        settings["download_dir"] = str(self._download_dir())
        settings["default_mode"] = str(self.mode_combo.currentData())
        settings["default_quality"] = str(self.quality_combo.currentData())
        settings["default_video_format"] = str(self.video_format_combo.currentData())
        settings["default_video_codec"] = str(self.video_codec_combo.currentData())
        settings["default_audio_format"] = str(self.audio_format_combo.currentData())
        settings["default_audio_codec"] = str(self.audio_codec_combo.currentData())
        settings.update(self._current_cookie_settings())
        settings["save_subtitle"] = self.subtitle_check.isChecked()
        settings["save_description"] = self.description_check.isChecked()
        save_settings(settings)
        self.settings = settings
        for task in ready:
            task.mode = str(self.mode_combo.currentData())
            task.quality = str(self.quality_combo.currentData())
            task.video_format = str(self.video_format_combo.currentData())
            task.video_codec = str(self.video_codec_combo.currentData())
            task.audio_format = str(self.audio_format_combo.currentData())
            task.audio_codec = str(self.audio_codec_combo.currentData())
            self.task_table.update_task(task)

        self.parse_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.log_panel.append_log(f"{tr('开始下载任务')} {len(ready)} {tr('个任务')}")
        self._start_download_thread(ready, settings, cookie_options)

    def _start_download_thread(self, tasks: list[DownloadTask], settings: dict[str, Any], cookie_options: dict[str, Any]) -> None:
        self.download_thread = QThread(self)
        self.download_worker = DownloadWorker(tasks, self._download_dir(), settings, cookie_options)
        self.download_worker.moveToThread(self.download_thread)
        self.download_thread.started.connect(self.download_worker.run)
        self.download_worker.task_updated.connect(self.update_task)
        self.download_worker.log.connect(self.log_panel.append_log)
        self.download_worker.finished.connect(self.download_thread.quit)
        self.download_worker.finished.connect(self.download_worker.deleteLater)
        self.download_thread.finished.connect(self.download_thread.deleteLater)
        self.download_thread.finished.connect(self._download_finished)
        self.download_thread.start()

    def _download_finished(self) -> None:
        self.download_thread = None
        self.download_worker = None
        self.parse_button.setEnabled(True)
        self.download_button.setEnabled(True)
        self.log_panel.append_log(tr("下载流程结束"))

    def update_task(self, index: int, values: dict[str, Any]) -> None:
        if index < 0 or index >= len(self.tasks):
            return
        task = self.tasks[index]
        for key, value in values.items():
            if hasattr(task, key):
                setattr(task, key, value)
        if "error" in values and values["error"]:
            task.error = str(values["error"])
        if values.get("info") and not self._format_options_applied:
            self._apply_detected_format_options(task.info or {})
        self.task_table.update_task(task)

    def _download_dir(self) -> Path:
        return resolve_download_dir(self.download_dir_edit.text())

    def _apply_settings_to_controls(self, settings: dict[str, Any]) -> None:
        self.download_dir_edit.setText(str(resolve_download_dir(str(settings.get("download_dir", "downloads")))))
        self.subtitle_check.setChecked(bool(settings.get("save_subtitle", True)))
        self.description_check.setChecked(bool(settings.get("save_description", True)))
        self.settings = settings
        self._load_default_mode()

    def _first_input_url(self) -> str | None:
        urls = normalize_urls(self.link_input.toPlainText().splitlines())
        return urls[0] if urls else None

    def _cookie_options(self) -> dict[str, Any]:
        mode = str(self.cookie_mode_combo.currentData())
        if mode == "none":
            return {}
        if mode == "managed":
            path = merged_cookie_file()
            if not path.is_file():
                raise ValueError(tr("未找到内置 Cookie 文件，请先点击“获取 Cookie”并保存。"))
            options = build_cookie_options(cookie_file=path)
            options["http_headers"] = {"User-Agent": INTERNAL_BROWSER_USER_AGENT}
            return options
        if mode == "file":
            path = Path(self.cookie_file_edit.text().strip()).expanduser()
            if not path.is_absolute():
                path = Path.cwd() / path
            if not path.is_file():
                raise ValueError(tr("未找到 cookies.txt 文件。"))
            return build_cookie_options(cookie_file=path)

        profile = self.cookie_profile_edit.text().strip() or None
        return build_cookie_options(browser=mode, browser_profile=profile)

    def _current_cookie_settings(self) -> dict[str, str]:
        return {
            "default_cookie_mode": str(self.cookie_mode_combo.currentData() or "none"),
            "default_cookie_platform": str(self.cookie_platform_combo.currentData() or "douyin"),
            "default_cookie_file": self.cookie_file_edit.text().strip(),
            "default_cookie_profile": self.cookie_profile_edit.text().strip(),
        }

    def _save_cookie_settings(self) -> None:
        settings = dict(self.settings)
        settings.update(self._current_cookie_settings())
        save_settings(settings)
        self.settings = settings

    def _is_busy(self) -> bool:
        return bool(self.parse_thread and self.parse_thread.isRunning()) or bool(
            self.download_thread and self.download_thread.isRunning()
        )


class AppUpdateWorker(QObject):
    finished = Signal(object)

    def run(self) -> None:
        self.finished.emit(safe_check_app_update(enabled=True, timeout=12))
