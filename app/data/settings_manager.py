from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.data.history_manager import ensure_history_file
from app.utils.path_utils import bin_dir, cookie_browser_profiles_dir, cookies_dir, downloads_dir, logs_dir, settings_file

DEFAULT_SETTINGS: dict[str, Any] = {
    "download_dir": "downloads",
    "default_mode": "video",
    "default_quality": "best",
    "default_video_codec": "h264",
    "default_audio_codec": "aac",
    "default_video_format": "mp4",
    "default_audio_format": "m4a",
    "default_cookie_mode": "none",
    "default_cookie_platform": "douyin",
    "default_cookie_file": "",
    "default_cookie_profile": "",
    "language": "zh_CN",
    "auto_update_ytdlp": True,
    "check_app_updates": True,
    "save_subtitle": True,
    "save_description": True,
    "show_detailed_logs": True,
}


def load_settings() -> dict[str, Any]:
    """读取配置，缺失字段用默认值补齐。"""
    path = settings_file()
    if not path.exists():
        save_settings(DEFAULT_SETTINGS)
        return dict(DEFAULT_SETTINGS)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}

    settings = dict(DEFAULT_SETTINGS)
    if isinstance(data, dict):
        settings.update(data)
    save_settings(settings)
    return settings


def save_settings(settings: dict[str, Any]) -> None:
    """写入配置文件。"""
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")


def initialize_environment() -> dict[str, Any]:
    """确保 V0 运行需要的目录和 JSON 文件存在。"""
    downloads_dir().mkdir(parents=True, exist_ok=True)
    bin_dir().mkdir(parents=True, exist_ok=True)
    logs_dir().mkdir(parents=True, exist_ok=True)
    cookies_dir().mkdir(parents=True, exist_ok=True)
    cookie_browser_profiles_dir().mkdir(parents=True, exist_ok=True)
    settings = load_settings()
    ensure_history_file()
    return settings


def settings_path() -> Path:
    return settings_file()
