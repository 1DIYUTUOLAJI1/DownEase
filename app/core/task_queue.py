from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.core.platform_detect import detect_platform

STATUS_WAITING = "waiting"
STATUS_PARSING = "parsing"
STATUS_READY = "ready"
STATUS_DOWNLOADING = "downloading"
STATUS_FINISHED = "finished"
STATUS_FAILED = "failed"
STATUS_SKIPPED = "skipped"


@dataclass
class DownloadTask:
    """界面任务表格中的一条下载任务。"""

    url: str
    mode: str
    quality: str
    video_format: str
    video_codec: str
    audio_format: str
    audio_codec: str
    index: int
    platform: str = field(init=False)
    title: str = ""
    progress: str = "0%"
    status: str = STATUS_WAITING
    save_path: str = ""
    error: str = ""
    info: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        self.platform = detect_platform(self.url)


def task_to_history(task: DownloadTask, result: dict[str, str]) -> dict[str, Any]:
    """把任务执行结果转换为 history.json 记录。"""
    info = task.info or {}
    return {
        "url": task.url,
        "title": info.get("title") or task.title,
        "platform": info.get("platform") or task.platform,
        "mode": task.mode,
        "quality": result.get("quality") or task.quality,
        "save_path": result.get("save_path", ""),
        "download_time": datetime.now().isoformat(timespec="seconds"),
        "status": result.get("status", ""),
        "error": result.get("error", ""),
    }
