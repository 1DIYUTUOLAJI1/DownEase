from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.utils.app_logger import get_logger
from app.utils.path_utils import history_file


def load_history() -> list[dict[str, Any]]:
    path = history_file()
    if not path.exists():
        return []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        get_logger().warning("Failed to read history: %s", error)
        return []

    return data if isinstance(data, list) else []


def save_history(records: list[dict[str, Any]]) -> None:
    path = history_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    get_logger().info("History saved: %s records", len(records))


def append_history(record: dict[str, Any]) -> None:
    records = load_history()
    records.append(record)
    save_history(records)


def clear_history() -> None:
    save_history([])


def ensure_history_file() -> Path:
    path = history_file()
    if not path.exists():
        save_history([])
    return path
