from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.utils.path_utils import history_file


def load_history() -> list[dict[str, Any]]:
    """读取历史记录，损坏时返回空列表。"""
    path = history_file()
    if not path.exists():
        return []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    return data if isinstance(data, list) else []


def save_history(records: list[dict[str, Any]]) -> None:
    """保存完整历史记录。"""
    path = history_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")


def append_history(record: dict[str, Any]) -> None:
    """追加一条历史记录。"""
    records = load_history()
    records.append(record)
    save_history(records)


def ensure_history_file() -> Path:
    """首次启动时创建空历史文件。"""
    path = history_file()
    if not path.exists():
        save_history([])
    return path
