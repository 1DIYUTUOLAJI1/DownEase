from __future__ import annotations

from pathlib import Path


def project_root() -> Path:
    """返回项目根目录。"""
    return Path(__file__).resolve().parents[2]


def config_dir() -> Path:
    return project_root() / "config"


def bin_dir() -> Path:
    return project_root() / "bin"


def downloads_dir() -> Path:
    return project_root() / "downloads"


def cookies_dir() -> Path:
    return project_root() / "cookies"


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


def app_icon_file() -> Path:
    return project_root() / "DownEase.png"


def ffmpeg_location() -> Path | None:
    """yt-dlp 接收目录作为 FFmpeg 位置。"""
    return bin_dir() if ffmpeg_executable().exists() else None


def resolve_download_dir(value: str | None) -> Path:
    """解析下载目录，支持相对项目根目录。"""
    if not value:
        return downloads_dir()

    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return project_root() / path
