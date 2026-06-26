from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core.task_queue import DownloadTask
from app.data.settings_manager import load_settings, save_settings
from app.ui.log_panel import LogPanel
from app.ui.task_table import TaskTable
from app.utils.path_utils import ffmpeg_executable, resolve_download_dir
from app.utils.text_utils import normalize_urls
from app.utils.yt_dlp_utils import build_cookie_options
from app.workers.download_worker import DownloadWorker
from app.workers.parse_worker import ParseWorker


class MainWindow(QMainWindow):
    """DownEase V1 主窗口。"""

    def __init__(self) -> None:
        super().__init__()
        self.settings = load_settings()
        self.tasks: list[DownloadTask] = []
        self.parse_thread: QThread | None = None
        self.download_thread: QThread | None = None
        self.parse_worker: ParseWorker | None = None
        self.download_worker: DownloadWorker | None = None
        self.setWindowTitle("DownEase V1")
        self.resize(1120, 780)

        self.link_input = QTextEdit()
        self.link_input.setPlaceholderText("每行一个视频链接，也可以粘贴包含链接的整行文本")
        self.link_input.setMinimumHeight(110)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("视频", "video")
        self.mode_combo.addItem("音频", "audio")
        self.mode_combo.addItem("仅字幕", "subtitle")
        self.mode_combo.addItem("仅简介", "description")

        self.quality_combo = QComboBox()
        self.quality_combo.addItem("最高", "best")
        self.quality_combo.addItem("1080p", "1080p")
        self.quality_combo.addItem("720p", "720p")
        self.quality_combo.addItem("480p", "480p")

        self.subtitle_check = QCheckBox("保存字幕")
        self.description_check = QCheckBox("保存简介")
        self.subtitle_check.setChecked(bool(self.settings.get("save_subtitle", True)))
        self.description_check.setChecked(bool(self.settings.get("save_description", True)))

        self.download_dir_edit = QLineEdit(str(resolve_download_dir(str(self.settings.get("download_dir", "downloads")))))
        self.select_dir_button = QPushButton("选择文件夹")
        self.select_dir_button.clicked.connect(self.select_download_dir)

        self.cookie_mode_combo = QComboBox()
        self.cookie_mode_combo.addItem("不使用", "none")
        self.cookie_mode_combo.addItem("Firefox", "firefox")
        self.cookie_mode_combo.addItem("Chrome", "chrome")
        self.cookie_mode_combo.addItem("cookies.txt", "file")
        self.cookie_file_edit = QLineEdit()
        self.cookie_file_edit.setPlaceholderText("cookies.txt 路径，仅选择 cookies.txt 时使用")
        self.cookie_profile_edit = QLineEdit()
        self.cookie_profile_edit.setPlaceholderText("浏览器 Profile，可留空")
        self.select_cookie_button = QPushButton("选择 Cookie 文件")
        self.select_cookie_button.clicked.connect(self.select_cookie_file)

        self.parse_button = QPushButton("解析链接")
        self.download_button = QPushButton("开始下载")
        self.clear_button = QPushButton("清空列表")
        self.open_dir_button = QPushButton("打开下载文件夹")
        self.parse_button.clicked.connect(self.start_parse)
        self.download_button.clicked.connect(self.start_download)
        self.clear_button.clicked.connect(self.clear_tasks)
        self.open_dir_button.clicked.connect(self.open_download_dir)

        self.task_table = TaskTable()
        self.log_panel = LogPanel()

        self._build_layout()
        self._apply_style()
        self._load_default_mode()
        self._log_startup()

    def _build_layout(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        input_group = QGroupBox("链接输入")
        input_layout = QVBoxLayout(input_group)
        input_layout.addWidget(self.link_input)
        input_layout.addWidget(self.parse_button)

        options_group = QGroupBox("下载选项")
        options_layout = QGridLayout(options_group)
        options_layout.addWidget(QLabel("下载类型"), 0, 0)
        options_layout.addWidget(self.mode_combo, 0, 1)
        options_layout.addWidget(QLabel("清晰度"), 0, 2)
        options_layout.addWidget(self.quality_combo, 0, 3)
        options_layout.addWidget(self.subtitle_check, 0, 4)
        options_layout.addWidget(self.description_check, 0, 5)
        options_layout.addWidget(QLabel("保存路径"), 1, 0)
        options_layout.addWidget(self.download_dir_edit, 1, 1, 1, 4)
        options_layout.addWidget(self.select_dir_button, 1, 5)
        options_layout.addWidget(QLabel("登录态"), 2, 0)
        options_layout.addWidget(self.cookie_mode_combo, 2, 1)
        options_layout.addWidget(self.cookie_profile_edit, 2, 2, 1, 2)
        options_layout.addWidget(self.cookie_file_edit, 2, 4)
        options_layout.addWidget(self.select_cookie_button, 2, 5)

        actions = QHBoxLayout()
        actions.addWidget(self.download_button)
        actions.addWidget(self.clear_button)
        actions.addWidget(self.open_dir_button)
        actions.addStretch(1)

        root.addWidget(input_group)
        root.addWidget(options_group)
        root.addWidget(self.task_table, stretch=1)
        root.addLayout(actions)
        root.addWidget(self.log_panel)
        self.setCentralWidget(central)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget { font-size: 13px; }
            QGroupBox { font-weight: 600; padding-top: 12px; }
            QPushButton { min-height: 30px; padding: 4px 12px; }
            QLineEdit, QTextEdit, QComboBox { min-height: 28px; }
            QTableWidget { gridline-color: #d5d9df; }
            """
        )

    def _load_default_mode(self) -> None:
        default_mode = str(self.settings.get("default_mode", "video"))
        index = self.mode_combo.findData(default_mode)
        if index >= 0:
            self.mode_combo.setCurrentIndex(index)

        default_quality = str(self.settings.get("default_quality", "best"))
        quality_index = self.quality_combo.findData(default_quality)
        if quality_index >= 0:
            self.quality_combo.setCurrentIndex(quality_index)

    def _log_startup(self) -> None:
        self.log_panel.append_log("DownEase V1 已启动")
        if not ffmpeg_executable().exists():
            self.log_panel.append_log("未找到 bin/ffmpeg.exe，部分视频合并或音频转换可能失败")

    def select_download_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择下载文件夹", self.download_dir_edit.text())
        if path:
            self.download_dir_edit.setText(path)

    def select_cookie_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择 cookies.txt", os.getcwd(), "Cookies (*.txt);;All Files (*)")
        if path:
            self.cookie_mode_combo.setCurrentIndex(self.cookie_mode_combo.findData("file"))
            self.cookie_file_edit.setText(path)

    def clear_tasks(self) -> None:
        if self._is_busy():
            QMessageBox.information(self, "DownEase", "任务运行中，暂时不能清空列表。")
            return
        self.tasks.clear()
        self.task_table.set_tasks(self.tasks)
        self.log_panel.append_log("任务列表已清空")

    def open_download_dir(self) -> None:
        path = self._download_dir()
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def start_parse(self) -> None:
        if self._is_busy():
            QMessageBox.information(self, "DownEase", "当前还有任务在运行。")
            return

        urls = normalize_urls(self.link_input.toPlainText().splitlines())
        if not urls:
            QMessageBox.information(self, "DownEase", "请先粘贴视频链接。")
            return

        mode = str(self.mode_combo.currentData())
        quality = str(self.quality_combo.currentData())
        self.tasks = [DownloadTask(url=url, mode=mode, quality=quality, index=index) for index, url in enumerate(urls)]
        self.task_table.set_tasks(self.tasks)

        try:
            cookie_options = self._cookie_options()
        except ValueError as error:
            QMessageBox.warning(self, "DownEase", str(error))
            return

        self.parse_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.log_panel.append_log(f"开始解析 {len(self.tasks)} 个链接")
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
        self.log_panel.append_log("解析流程结束")

    def start_download(self) -> None:
        if self._is_busy():
            QMessageBox.information(self, "DownEase", "当前还有任务在运行。")
            return
        if not self.tasks:
            QMessageBox.information(self, "DownEase", "没有可下载任务。")
            return

        ready = [task for task in self.tasks if task.info]
        if not ready:
            QMessageBox.information(self, "DownEase", "请先解析链接。")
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
        settings["save_subtitle"] = self.subtitle_check.isChecked()
        settings["save_description"] = self.description_check.isChecked()
        save_settings(settings)
        self.settings = settings
        for task in ready:
            task.mode = str(self.mode_combo.currentData())
            task.quality = str(self.quality_combo.currentData())
            self.task_table.update_task(task)

        self.parse_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.log_panel.append_log(f"开始下载 {len(ready)} 个任务")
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
        self.log_panel.append_log("下载流程结束")

    def update_task(self, index: int, values: dict[str, Any]) -> None:
        if index < 0 or index >= len(self.tasks):
            return
        task = self.tasks[index]
        for key, value in values.items():
            if hasattr(task, key):
                setattr(task, key, value)
        if "error" in values and values["error"]:
            task.error = str(values["error"])
        self.task_table.update_task(task)

    def _download_dir(self) -> Path:
        return resolve_download_dir(self.download_dir_edit.text())

    def _cookie_options(self) -> dict[str, Any]:
        mode = str(self.cookie_mode_combo.currentData())
        if mode == "none":
            return {}
        if mode == "file":
            path = Path(self.cookie_file_edit.text().strip()).expanduser()
            if not path.is_absolute():
                path = Path.cwd() / path
            if not path.is_file():
                raise ValueError("未找到 cookies.txt 文件。")
            return build_cookie_options(cookie_file=path)

        profile = self.cookie_profile_edit.text().strip() or None
        return build_cookie_options(browser=mode, browser_profile=profile)

    def _is_busy(self) -> bool:
        return bool(self.parse_thread and self.parse_thread.isRunning()) or bool(
            self.download_thread and self.download_thread.isRunning()
        )
