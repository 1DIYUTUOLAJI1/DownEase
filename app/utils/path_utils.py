from __future__ import annotations

import os
import sys
from functools import cache
from pathlib import Path

from app.version import APP_NAME


def project_root() -> Path:
    """Return the application resource directory."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def resource_root() -> Path:
    return project_root()


def app_data_root() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / APP_NAME
    return Path.home() / "AppData" / "Local" / APP_NAME


@cache
def data_root() -> Path:
    root = resource_root()
    if _is_writable_directory(root):
        return root
    return app_data_root()


def config_dir() -> Path:
    return data_root() / "config"


def bin_dir() -> Path:
    return resource_root() / "bin"


def downloads_dir() -> Path:
    return data_root() / "downloads"


def logs_dir() -> Path:
    return data_root() / "logs"


def cookies_dir() -> Path:
    return data_root() / "cookies"


def cookie_browser_profiles_dir() -> Path:
    return cookies_dir() / "browser_profiles"


def settings_file() -> Path:
    return config_dir() / "settings.json"


def history_file() -> Path:
    return config_dir() / "history.json"


def ffmpeg_executable() -> Path:
    return bin_dir() / "ffmpeg.exe"


def ffprobe_executable() -> Path:
    return bin_dir() / "ffprobe.exe"


def ytdlp_executable() -> Path:
    return bin_dir() / "yt-dlp.exe"


def app_icon_file() -> Path:
    return resource_root() / "DownEase.png"


def readme_file() -> Path:
    return resource_root() / "README.md"


def user_guide_file() -> Path:
    return resource_root() / "使用说明.txt"


def ffmpeg_location() -> Path | None:
    """yt-dlp accepts the containing directory as FFmpeg location."""
    return bin_dir() if ffmpeg_executable().exists() else None


def resolve_download_dir(value: str | None) -> Path:
    """Resolve a download directory; relative paths are under the writable data root."""
    if not value:
        return downloads_dir()

    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return data_root() / path


def _is_writable_directory(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".downease_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False
