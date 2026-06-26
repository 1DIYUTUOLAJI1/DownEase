from __future__ import annotations

import time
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
    started_at = time.time()

    def collect_progress(data: dict[str, Any]) -> None:
        if data.get("filename"):
            saved_files.append(str(data["filename"]))
        if progress_hook:
            progress_hook(data)

    save_subtitle = bool(settings.get("save_subtitle", True))
    save_description = bool(settings.get("save_description", True))
    quality = str(settings.get("default_quality", "best"))

    if mode == "video":
        return _download_video(
            url,
            download_dir,
            save_subtitle,
            save_description,
            collect_progress,
            saved_files,
            cookie_options,
            quality,
            started_at,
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
            started_at,
        )
    if mode == "subtitle":
        return _save_subtitles(url, download_dir, collect_progress, saved_files, cookie_options, started_at)
    if mode == "description":
        return _save_description(url, download_dir, collect_progress, saved_files, cookie_options, started_at)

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


def _last_save_path(saved_files: list[str], info: dict[str, Any] | None, fallback_dir: Path, started_at: float) -> str:
    existing = _existing_candidates(saved_files, info, fallback_dir, started_at)
    for item in reversed(existing):
        return str(item)
    return str(fallback_dir)


def _best_save_path(
    saved_files: list[str],
    info: dict[str, Any] | None,
    fallback_dir: Path,
    preferred_exts: set[str],
    started_at: float,
) -> str:
    """优先返回实际媒体文件，避免历史记录指向字幕或简介。"""
    existing = _existing_candidates(saved_files, info, fallback_dir, started_at)
    for item in reversed(existing):
        if item.suffix.lower().lstrip(".") in preferred_exts:
            return str(item)
    for item in reversed(existing):
        if item.suffix.lower() not in {".xml", ".json", ".description", ".vtt", ".srt", ".ass"}:
            return str(item)
    return _last_save_path(saved_files, info, fallback_dir, started_at)


def _existing_candidates(
    saved_files: list[str],
    info: dict[str, Any] | None,
    fallback_dir: Path,
    started_at: float,
) -> list[Path]:
    candidates: list[Path] = []
    for value in saved_files:
        if value:
            candidates.append(Path(value))
    candidates.extend(_paths_from_info(info))
    candidates.extend(_recent_files(fallback_dir, started_at))

    result: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        if path.suffix.lower() == ".part":
            continue
        if not path.exists() or not path.is_file():
            continue
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        result.append(path)
    result.sort(key=lambda item: item.stat().st_mtime)
    return result


def _paths_from_info(info: dict[str, Any] | None) -> list[Path]:
    if not info:
        return []
    paths: list[Path] = []

    for key in ("filepath", "_filename", "filename"):
        value = info.get(key)
        if value:
            paths.append(Path(str(value)))

    for item in info.get("requested_downloads") or []:
        if not isinstance(item, dict):
            continue
        for key in ("filepath", "_filename", "filename"):
            value = item.get(key)
            if value:
                paths.append(Path(str(value)))

    for value in (info.get("__files_to_move") or {}).values():
        if value:
            paths.append(Path(str(value)))

    return paths


def _recent_files(directory: Path, started_at: float) -> list[Path]:
    if not directory.exists():
        return []
    cutoff = started_at - 2
    ignored = {".part", ".ytdl"}
    files: list[Path] = []
    for path in directory.iterdir():
        if not path.is_file() or path.suffix.lower() in ignored:
            continue
        try:
            if path.stat().st_mtime >= cutoff:
                files.append(path)
        except OSError:
            continue
    return files


def _part_files_from_run(saved_files: list[str], info: dict[str, Any] | None, fallback_dir: Path, started_at: float) -> list[Path]:
    candidates: list[Path] = []
    for value in saved_files:
        if value:
            path = Path(value)
            if path.suffix.lower() == ".part":
                candidates.append(path)
            else:
                candidates.append(Path(f"{path}.part"))

    for path in _paths_from_info(info):
        candidates.append(path if path.suffix.lower() == ".part" else Path(f"{path}.part"))

    if fallback_dir.exists():
        for path in fallback_dir.glob("*.part"):
            try:
                if path.stat().st_mtime >= started_at - 2:
                    candidates.append(path)
            except OSError:
                continue

    result: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        if path.exists() and path.is_file():
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                result.append(path)
    return result


def _ensure_output_or_failed(
    result: dict[str, str],
    saved_files: list[str],
    info: dict[str, Any] | None,
    download_dir: Path,
    started_at: float,
    preferred_exts: set[str],
) -> dict[str, str]:
    if result.get("status") != "success":
        return result
    save_path = Path(result.get("save_path", ""))
    if save_path.is_file() and save_path.suffix.lower().lstrip(".") in preferred_exts:
        return result

    parts = _part_files_from_run(saved_files, info, download_dir, started_at)
    if parts:
        names = "；".join(str(path) for path in parts[:3])
        return _result("failed", str(download_dir), result.get("quality", ""), f"下载未完成：只找到临时 .part 文件。{names}")

    return _result("failed", str(download_dir), result.get("quality", ""), "下载结束但没有找到最终文件，请重试或降低清晰度。")


def _download_video(
    url: str,
    download_dir: Path,
    save_subtitle: bool,
    save_description: bool,
    progress_hook: ProgressCallback,
    saved_files: list[str],
    cookie_options: dict[str, Any] | None,
    quality: str,
    started_at: float,
) -> dict[str, str]:
    has_ffmpeg = ffmpeg_executable().exists()
    base_options = build_base_options(download_dir, save_subtitle, save_description, progress_hook, cookie_options)

    primary = dict(base_options)
    video_format = _video_format_for_quality(quality, has_ffmpeg)
    if has_ffmpeg:
        primary.update(
            {
                "format": video_format,
                "merge_output_format": "mp4",
            }
        )
    else:
        primary.update({"format": video_format})

    try:
        info = _run_ydl(url, primary)
        result = _result(
            "success",
            _best_save_path(saved_files, info, download_dir, {"mp4", "mkv", "webm", "flv"}, started_at),
            quality,
        )
        return _ensure_output_or_failed(result, saved_files, info, download_dir, started_at, {"mp4", "mkv", "webm", "flv"})
    except DownloadError as first_error:
        fallback = dict(base_options)
        fallback.update({"format": "best"})
        try:
            info = _run_ydl(url, fallback)
            result = _result(
                "success",
                _best_save_path(saved_files, info, download_dir, {"mp4", "mkv", "webm", "flv"}, started_at),
                "best-original",
            )
            return _ensure_output_or_failed(result, saved_files, info, download_dir, started_at, {"mp4", "mkv", "webm", "flv"})
        except Exception as fallback_error:
            message = humanize_error(str(fallback_error or first_error))
            return _result("failed", str(download_dir), "best", message)
    except Exception as error:
        return _result("failed", str(download_dir), quality, humanize_error(str(error)))


def _video_format_for_quality(quality: str, has_ffmpeg: bool) -> str:
    if quality == "1080p":
        return "bv*[height<=1080]+ba/b[height<=1080]/best[height<=1080]/best" if has_ffmpeg else "best[height<=1080]/best"
    if quality == "720p":
        return "bv*[height<=720]+ba/b[height<=720]/best[height<=720]/best" if has_ffmpeg else "best[height<=720]/best"
    if quality == "480p":
        return "bv*[height<=480]+ba/b[height<=480]/best[height<=480]/best" if has_ffmpeg else "best[height<=480]/best"
    return "bv*+ba/b" if has_ffmpeg else "best[ext=mp4]/best"


def _download_audio(
    url: str,
    download_dir: Path,
    save_subtitle: bool,
    save_description: bool,
    progress_hook: ProgressCallback,
    saved_files: list[str],
    cookie_options: dict[str, Any] | None,
    started_at: float,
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
        info = _run_ydl(url, primary)
        result = _result(
            "success",
            _best_save_path(saved_files, info, download_dir, {"m4a", "mp3", "opus", "webm"}, started_at),
            "bestaudio-m4a",
        )
        return _ensure_output_or_failed(result, saved_files, info, download_dir, started_at, {"m4a", "mp3", "opus", "webm"})
    except DownloadError as first_error:
        fallback = dict(base_options)
        fallback.update({"format": "bestaudio/best"})
        try:
            info = _run_ydl(url, fallback)
            result = _result(
                "success",
                _best_save_path(saved_files, info, download_dir, {"m4a", "mp3", "opus", "webm"}, started_at),
                "bestaudio-original",
            )
            return _ensure_output_or_failed(result, saved_files, info, download_dir, started_at, {"m4a", "mp3", "opus", "webm"})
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
    started_at: float,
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
        info = _run_ydl(url, options)
        return _result("success", _last_save_path(saved_files, info, download_dir, started_at), "subtitle")
    except Exception as error:
        return _result("failed", str(download_dir), "subtitle", humanize_error(str(error)))


def _save_description(
    url: str,
    download_dir: Path,
    progress_hook: ProgressCallback,
    saved_files: list[str],
    cookie_options: dict[str, Any] | None,
    started_at: float,
) -> dict[str, str]:
    options = build_base_options(download_dir, False, True, progress_hook, cookie_options)
    options.update(
        {
            "skip_download": True,
            "writedescription": True,
        }
    )
    try:
        info = _run_ydl(url, options)
        return _result("success", _last_save_path(saved_files, info, download_dir, started_at), "description")
    except Exception as error:
        return _result("failed", str(download_dir), "description", humanize_error(str(error)))
