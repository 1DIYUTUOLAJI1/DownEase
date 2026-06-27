from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.data.history_manager import clear_history, load_history
from app.i18n import tr
from app.utils.app_logger import get_logger
from app.utils.path_utils import app_icon_file

MODE_LABELS = {
    "video": "视频",
    "audio": "音频",
    "subtitle": "字幕",
    "description": "简介",
}

STATUS_LABELS = {
    "success": "完成",
    "failed": "失败",
    "skipped": "跳过",
}

COLUMNS = ["标题", "平台", "类型", "下载时间", "状态", "保存路径"]


class HistoryDialog(QDialog):
    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self.records: list[dict[str, Any]] = []
        self.setWindowTitle(tr("历史记录"))
        self.resize(920, 520)

        icon_path = app_icon_file()
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels([tr(column) for column in COLUMNS])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)

        self.refresh_button = QPushButton(tr("刷新"))
        self.open_folder_button = QPushButton(tr("打开文件夹"))
        self.clear_button = QPushButton(tr("清空历史"))
        self.close_button = QPushButton(tr("关闭"))

        self.refresh_button.clicked.connect(self.reload)
        self.open_folder_button.clicked.connect(self.open_selected_folder)
        self.clear_button.clicked.connect(self.clear_records)
        self.close_button.clicked.connect(self.close)

        buttons = QHBoxLayout()
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.open_folder_button)
        buttons.addWidget(self.clear_button)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)

        root = QVBoxLayout(self)
        root.addWidget(self.table)
        root.addLayout(buttons)

        self.reload()

    def reload(self) -> None:
        self.records = load_history()
        self.table.setRowCount(0)
        for record in reversed(self.records):
            self._append_record(record)

    def open_selected_folder(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "DownEase", tr("请先选择一条历史记录。"))
            return

        record = self.table.item(row, 5)
        if record is None:
            return
        folder = _folder_from_path(record.text())
        if not folder.exists():
            QMessageBox.warning(self, "DownEase", tr("保存路径不存在，可能文件已经被移动或删除。"))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def clear_records(self) -> None:
        result = QMessageBox.question(self, "DownEase", tr("确定要清空下载历史吗？文件本身不会被删除。"))
        if result != QMessageBox.Yes:
            return
        clear_history()
        get_logger().info("History cleared from UI")
        self.reload()

    def _append_record(self, record: dict[str, Any]) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        values = [
            record.get("title") or record.get("url") or "",
            record.get("platform") or "",
            tr(MODE_LABELS.get(str(record.get("mode") or ""), str(record.get("mode") or ""))),
            record.get("download_time") or "",
            tr(STATUS_LABELS.get(str(record.get("status") or ""), str(record.get("status") or ""))),
            record.get("save_path") or "",
        ]
        for column, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            if column in {1, 2, 4}:
                item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, column, item)


def _folder_from_path(value: str) -> Path:
    path = Path(value)
    if path.is_file():
        return path.parent
    return path
