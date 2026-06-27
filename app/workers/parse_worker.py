from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal, Slot

from app.core.parser import ParseError, parse_video_info
from app.core.task_queue import STATUS_FAILED, STATUS_PARSING, STATUS_READY, DownloadTask
from app.utils.app_logger import get_logger


class ParseWorker(QObject):
    task_updated = Signal(int, dict)
    log = Signal(str)
    finished = Signal()

    def __init__(self, tasks: list[DownloadTask], cookie_options: dict[str, Any]) -> None:
        super().__init__()
        self.tasks = tasks
        self.cookie_options = cookie_options

    @Slot()
    def run(self) -> None:
        logger = get_logger()
        for task in self.tasks:
            self.task_updated.emit(task.index, {"status": STATUS_PARSING, "progress": "0%"})
            self.log.emit(f"开始解析：{task.url}")
            logger.info("Parse started: index=%s platform=%s url=%s", task.index, task.platform, task.url)
            try:
                info = parse_video_info(task.url, self.cookie_options)
            except ParseError as error:
                self.task_updated.emit(task.index, {"status": STATUS_FAILED, "error": str(error)})
                self.log.emit(f"解析失败：{error}")
                logger.warning("Parse failed: index=%s error=%s", task.index, error)
                continue

            self.task_updated.emit(
                task.index,
                {
                    "status": STATUS_READY,
                    "title": info.get("title") or "未命名",
                    "platform": info.get("platform") or task.platform,
                    "progress": "0%",
                    "info": info,
                },
            )
            self.log.emit(f"解析成功：{info.get('title') or '未命名'}")
            logger.info("Parse succeeded: index=%s title=%s", task.index, info.get("title") or "")

        self.finished.emit()
