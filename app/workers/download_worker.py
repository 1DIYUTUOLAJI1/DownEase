from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot

from app.core.downloader import download_url
from app.core.task_queue import (
    STATUS_DOWNLOADING,
    STATUS_FAILED,
    STATUS_FINISHED,
    STATUS_READY,
    STATUS_SKIPPED,
    DownloadTask,
    task_to_history,
)
from app.data.history_manager import append_history
from app.utils.app_logger import get_logger
from app.utils.text_utils import strip_ansi


class DownloadWorker(QObject):
    task_updated = Signal(int, dict)
    log = Signal(str)
    finished = Signal()

    def __init__(
        self,
        tasks: list[DownloadTask],
        download_dir: Path,
        settings: dict[str, Any],
        cookie_options: dict[str, Any],
    ) -> None:
        super().__init__()
        self.tasks = tasks
        self.download_dir = download_dir
        self.settings = settings
        self.cookie_options = cookie_options

    @Slot()
    def run(self) -> None:
        logger = get_logger()
        for task in self.tasks:
            if task.status not in {STATUS_READY, STATUS_FAILED} and not task.info:
                continue
            if task.status == STATUS_FAILED and not task.info:
                continue

            if task.mode == "subtitle" and task.info and not task.info.get("has_subtitle"):
                result = {
                    "status": STATUS_SKIPPED,
                    "quality": "subtitle",
                    "save_path": str(self.download_dir),
                    "error": "平台未提供字幕。",
                }
                self._finish_task(task, result)
                continue

            if task.mode == "description" and task.info and not task.info.get("has_description"):
                result = {
                    "status": STATUS_SKIPPED,
                    "quality": "description",
                    "save_path": str(self.download_dir),
                    "error": "平台未提供简介。",
                }
                self._finish_task(task, result)
                continue

            self.task_updated.emit(task.index, {"status": STATUS_DOWNLOADING, "progress": "0%"})
            self.log.emit(f"开始下载：{task.title or task.url}")
            logger.info("Download started: index=%s mode=%s title=%s", task.index, task.mode, task.title or task.url)

            task_settings = dict(self.settings)
            task_settings["default_quality"] = task.quality
            task_settings["default_video_format"] = task.video_format
            task_settings["default_video_codec"] = task.video_codec
            task_settings["default_audio_format"] = task.audio_format
            task_settings["default_audio_codec"] = task.audio_codec
            result = download_url(
                task.url,
                task.mode,
                self.download_dir,
                task_settings,
                self._progress_hook(task),
                self.cookie_options,
                task.info,
            )
            self._finish_task(task, result)

        self.finished.emit()

    def _progress_hook(self, task: DownloadTask):
        def hook(data: dict[str, Any]) -> None:
            if data.get("status") == "downloading":
                percent = strip_ansi(str(data.get("_percent_str", ""))).strip() or "下载中"
                speed = strip_ansi(str(data.get("_speed_str", ""))).strip()
                eta = strip_ansi(str(data.get("_eta_str", ""))).strip()
                self.task_updated.emit(task.index, {"progress": percent})
                if not bool(self.settings.get("show_detailed_logs", True)):
                    return
                parts = [f"{task.title or task.url}：{percent}"]
                if speed:
                    parts.append(speed)
                if eta:
                    parts.append(f"剩余 {eta}")
                self.log.emit(" | ".join(parts))
            elif data.get("status") == "finished":
                self.task_updated.emit(task.index, {"progress": "处理中"})
                self.log.emit(f"正在处理文件：{task.title or task.url}")

        return hook

    def _finish_task(self, task: DownloadTask, result: dict[str, str]) -> None:
        status = STATUS_FINISHED if result.get("status") == "success" else result.get("status", STATUS_FAILED)
        progress = "100%" if status == STATUS_FINISHED else task.progress
        self.task_updated.emit(
            task.index,
            {
                "status": status,
                "progress": progress,
                "save_path": result.get("save_path", ""),
                "error": result.get("error", ""),
            },
        )
        append_history(task_to_history(task, result))
        get_logger().info(
            "Download finished: index=%s status=%s save_path=%s error=%s",
            task.index,
            status,
            result.get("save_path", ""),
            result.get("error", ""),
        )

        if status == STATUS_FINISHED:
            self.log.emit(f"下载完成：{result.get('save_path', '')}")
        elif status == STATUS_SKIPPED:
            self.log.emit(f"跳过：{result.get('error', '')}")
        else:
            self.log.emit(f"下载失败：{result.get('error', '')}")
