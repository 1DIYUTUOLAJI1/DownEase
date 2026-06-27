from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

from app.core.task_queue import DownloadTask
from app.i18n import tr

STATUS_LABELS = {
    "waiting": "等待",
    "parsing": "解析中",
    "ready": "可下载",
    "downloading": "下载中",
    "finished": "完成",
    "failed": "失败",
    "skipped": "跳过",
}

MODE_LABELS = {
    "video": "视频",
    "audio": "音频",
    "subtitle": "字幕",
    "description": "简介",
}

COLUMNS = ["平台", "标题", "类型", "清晰度", "进度", "状态", "保存路径"]


class TaskTable(QTableWidget):
    """任务列表表格。"""

    def __init__(self) -> None:
        super().__init__(0, len(COLUMNS))
        self.retranslate_ui()
        self.setSelectionBehavior(QTableWidget.SelectRows)
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        self.setAlternatingRowColors(True)

    def retranslate_ui(self) -> None:
        self.setHorizontalHeaderLabels([tr(column) for column in COLUMNS])

    def set_tasks(self, tasks: list[DownloadTask]) -> None:
        self.setRowCount(0)
        for task in tasks:
            self.add_task(task)

    def add_task(self, task: DownloadTask) -> None:
        row = self.rowCount()
        self.insertRow(row)
        values = [
            task.platform,
            task.title or task.url,
            _mode_label(task.mode),
            task.quality,
            task.progress,
            _status_label(task.status),
            task.save_path,
        ]
        for column, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            if column in {0, 2, 3, 4, 5}:
                item.setTextAlignment(Qt.AlignCenter)
            self.setItem(row, column, item)

    def update_task(self, task: DownloadTask) -> None:
        row = task.index
        if row < 0 or row >= self.rowCount():
            return

        values = [
            task.platform,
            task.title or task.url,
            _mode_label(task.mode),
            task.quality,
            task.progress,
            _status_label(task.status),
            task.save_path,
        ]
        for column, value in enumerate(values):
            item = self.item(row, column)
            if item is None:
                item = QTableWidgetItem()
                self.setItem(row, column, item)
            item.setText(str(value))
            item.setToolTip(str(value))


def _mode_label(mode: str) -> str:
    return tr(MODE_LABELS.get(mode, mode))


def _status_label(status: str) -> str:
    return tr(STATUS_LABELS.get(status, status))
