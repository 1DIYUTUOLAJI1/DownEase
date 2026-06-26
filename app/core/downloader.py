from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from app.utils.path_utils import ffmpeg_executable, ffmpeg_location
from app.utils.text_utils import humanize_error
from app.utils.yt_dlp_utils import QuietYtdlpLogger

ProgressCallback = Callable[[dict[str, Any]], None]


def build_base_options(
    download_dir: Path,
    save_subtitle: bool,
    save_description: bool,
    progress_hook: ProgressCallback | None = None,
    cookie_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """构造 yt-dlp 通用参数。"""
    output_template = str(download_dir / "%(title).180B [%(id)s].%(ext)s")
    options: dict[str, Any] = {
        "outtmpl": {"default": output_template},
        "noplaylist": True,
        "windowsfilenames": True,
        "trim_file_name": 180,
        "quiet": True,
        "no_warnings": True,
        "logger": QuietYtdlpLogger(),
        "ignoreerrors": False,
        "progress_hooks": [progress_hook] if progress_hook else [],
        "writedescription": save_description,
        "writesubtitles": save_subtitle,
        "writeautomaticsub": False,
        "subtitleslangs": ["all"],
    }

    location = ffmpeg_location()
    if location:
        options["ffmpeg_location"] = str(location)
    if cookie_options:
        options.update(cookie_options)

    return options


def download_url(
    url: str,
    mode: str,
    download_dir: Path,
    settings: dict[str, Any],
    progress_hook: ProgressCallback | None = None,
    cookie_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """按指定模式下载或保存辅助文件。"""
    download_dir.mkdir(parents=True, exist_ok=True)
    saved_files: list[str] = []

    def collect_progress(data: dict[str, Any]) -> None:
        if data.get("filename"):
            saved_files.append(str(data["filename"]))
        if progress_hook:
            progress_hook(data)

    save_subtitle = bool(settings.get("save_subtitle", True))
    save_description = bool(settings.get("save_description", True))

    if mode == "video":
        return _download_video(
            url,
            download_dir,
            save_subtitle,
            save_description,
            collect_progress,
            saved_files,
            cookie_options,
        )
    if mode == "audio":
        return _download_audio(
            url,
            download_dir,
            save_subtitle,
            save_description,
            collect_progress,
            saved_files,
            cookie_options,
        )
    if mode == "subtitle":
        return _save_subtitles(url, download_dir, collect_progress, saved_files, cookie_options)
    if mode == "description":
        return _save_description(url, download_dir, collect_progress, saved_files, cookie_options)

    raise ValueError(f"Unsupported mode: {mode}")


def _run_ydl(url: str, options: dict[str, Any]) -> dict[str, Any]:
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        return info or {}


def _result(status: str, save_path: str, quality: str, error: str = "") -> dict[str, str]:
    return {
        "status": status,
        "save_path": save_path,
        "quality": quality,
        "error": error,
    }


def _last_save_path(saved_files: list[str], fallback_dir: Path) -> str:
    existing = [Path(item) for item in saved_files if item]
    for item in reversed(existing):
        if item.exists():
            return str(item)
    return str(fallback_dir)


def _download_video(
    url: str,
    download_dir: Path,
    save_subtitle: bool,
    save_description: bool,
    progress_hook: ProgressCallback,
    saved_files: list[str],
    cookie_options: dict[str, Any] | None,
) -> dict[str, str]:
    has_ffmpeg = ffmpeg_executable().exists()
    base_options = build_base_options(download_dir, save_subtitle, save_description, progress_hook, cookie_options)

    primary = dict(base_options)
    if has_ffmpeg:
        primary.update(
            {
                "format": "bv*+ba/b",
                "merge_output_format": "mp4",
            }
        )
    else:
        primary.update({"format": "best[ext=mp4]/best"})

    try:
        _run_ydl(url, primary)
        return _result("success", _last_save_path(saved_files, download_dir), "best")
    except DownloadError as first_error:
        fallback = dict(base_options)
        fallback.update({"format": "best"})
        try:
            _run_ydl(url, fallback)
            return _result("success", _last_save_path(saved_files, download_dir), "best-original")
        except Exception as fallback_error:
            message = humanize_error(str(fallback_error or first_error))
            return _result("failed", str(download_dir), "best", message)
    except Exception as error:
        return _result("failed", str(download_dir), "best", humanize_error(str(error)))


def _download_audio(
    url: str,
    download_dir: Path,
    save_subtitle: bool,
    save_description: bool,
    progress_hook: ProgressCallback,
    saved_files: list[str],
    cookie_options: dict[str, Any] | None,
) -> dict[str, str]:
    base_options = build_base_options(download_dir, save_subtitle, save_description, progress_hook, cookie_options)
    primary = dict(base_options)
    primary.update(
        {
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "m4a",
                    "preferredquality": "0",
                }
            ],
        }
    )

    try:
        _run_ydl(url, primary)
        return _result("success", _last_save_path(saved_files, download_dir), "bestaudio-m4a")
    except DownloadError as first_error:
        fallback = dict(base_options)
        fallback.update({"format": "bestaudio/best"})
        try:
            _run_ydl(url, fallback)
            return _result("success", _last_save_path(saved_files, download_dir), "bestaudio-original")
        except Exception as fallback_error:
            message = humanize_error(str(fallback_error or first_error))
            return _result("failed", str(download_dir), "bestaudio", message)
    except Exception as error:
        return _result("failed", str(download_dir), "bestaudio", humanize_error(str(error)))


def _save_subtitles(
    url: str,
    download_dir: Path,
    progress_hook: ProgressCallback,
    saved_files: list[str],
    cookie_options: dict[str, Any] | None,
) -> dict[str, str]:
    options = build_base_options(download_dir, True, False, progress_hook, cookie_options)
    options.update(
        {
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsub": False,
            "subtitleslangs": ["all"],
        }
    )
    try:
        _run_ydl(url, options)
        return _result("success", _last_save_path(saved_files, download_dir), "subtitle")
    except Exception as error:
        return _result("failed", str(download_dir), "subtitle", humanize_error(str(error)))


def _save_description(
    url: str,
    download_dir: Path,
    progress_hook: ProgressCallback,
    saved_files: list[str],
    cookie_options: dict[str, Any] | None,
) -> dict[str, str]:
    options = build_base_options(download_dir, False, True, progress_hook, cookie_options)
    options.update(
        {
            "skip_download": True,
            "writedescription": True,
        }
    )
    try:
        _run_ydl(url, options)
        return _result("success", _last_save_path(saved_files, download_dir), "description")
    except Exception as error:
        return _result("failed", str(download_dir), "description", humanize_error(str(error)))
