from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

from app.utils.path_utils import ffmpeg_executable, ffmpeg_location
from app.utils.text_utils import canonicalize_url, humanize_error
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
    normalized_url = canonicalize_url(url)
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
    video_format = str(settings.get("default_video_format", "mp4"))
    video_codec = str(settings.get("default_video_codec", "auto"))
    audio_format = str(settings.get("default_audio_format", "m4a"))
    audio_codec = str(settings.get("default_audio_codec", "auto"))

    if mode == "video":
        return _download_video(
            normalized_url,
            download_dir,
            save_subtitle,
            save_description,
            collect_progress,
            saved_files,
            cookie_options,
            quality,
            video_format,
            video_codec,
            audio_format,
            audio_codec,
            started_at,
        )
    if mode == "audio":
        return _download_audio(
            normalized_url,
            download_dir,
            save_subtitle,
            save_description,
            collect_progress,
            saved_files,
            cookie_options,
            audio_format,
            audio_codec,
            started_at,
        )
    if mode == "subtitle":
        return _save_subtitles(normalized_url, download_dir, collect_progress, saved_files, cookie_options, started_at)
    if mode == "description":
        return _save_description(normalized_url, download_dir, collect_progress, saved_files, cookie_options, started_at)

    raise ValueError(f"Unsupported mode: {mode}")


def _run_ydl(url: str, options: dict[str, Any]) -> dict[str, Any]:
    from yt_dlp import YoutubeDL

    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        return info or {}


def _download_error_type() -> type[Exception]:
    from yt_dlp.utils import DownloadError

    return DownloadError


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
    video_format: str,
    video_codec: str,
    audio_format: str,
    audio_codec: str,
    started_at: float,
) -> dict[str, str]:
    download_error = _download_error_type()
    has_ffmpeg = ffmpeg_executable().exists()
    base_options = build_base_options(download_dir, save_subtitle, save_description, progress_hook, cookie_options)

    primary = dict(base_options)
    format_selector = _video_format_for_quality(quality, has_ffmpeg, video_format, video_codec, audio_format, audio_codec)
    if has_ffmpeg:
        primary.update({"format": format_selector})
        merge_format = _merge_output_format(video_format, video_codec, audio_format, audio_codec)
        if merge_format:
            primary["merge_output_format"] = merge_format
    else:
        primary.update({"format": format_selector})

    try:
        info = _run_ydl(url, primary)
        result = _result(
            "success",
            _best_save_path(saved_files, info, download_dir, {"mp4", "mkv", "webm", "flv"}, started_at),
            _quality_label(quality, video_format, video_codec, audio_format, audio_codec),
        )
        return _ensure_output_or_failed(result, saved_files, info, download_dir, started_at, {"mp4", "mkv", "webm", "flv"})
    except download_error as first_error:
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
        return _result(
            "failed",
            str(download_dir),
            _quality_label(quality, video_format, video_codec, audio_format, audio_codec),
            humanize_error(str(error)),
        )


def _video_format_for_quality(
    quality: str,
    has_ffmpeg: bool,
    video_format: str = "auto",
    video_codec: str = "auto",
    audio_format: str = "auto",
    audio_codec: str = "auto",
) -> str:
    video_filters = _video_codec_filters(video_codec)
    video_ext_filter = _video_ext_filter(video_format)
    audio_ext_filter = _audio_ext_filter(audio_format)
    audio_codec_filter = _audio_codec_filter(audio_codec)
    height_filter = _height_filter(quality)

    if has_ffmpeg:
        video_candidates = [f"bv*{height_filter}{video_ext_filter}{item}" for item in video_filters]
        single_candidates = [f"b{height_filter}{video_ext_filter}{item}{audio_codec_filter}" for item in video_filters]
        audio = f"ba{audio_ext_filter}{audio_codec_filter}"
        joined_video = "/".join(video_candidates)
        joined_single = "/".join(single_candidates)
        return f"({joined_video})+{audio}/{joined_single}/{_legacy_video_format_for_quality(quality, True)}"

    single_candidates = [f"best{height_filter}{video_ext_filter}{item}{audio_codec_filter}" for item in video_filters]
    return f"{'/'.join(single_candidates)}/{_legacy_video_format_for_quality(quality, False)}"


def _legacy_video_format_for_quality(quality: str, has_ffmpeg: bool) -> str:
    height_filter = _height_filter(quality)
    if height_filter:
        return f"bv*{height_filter}+ba/b{height_filter}/best{height_filter}/best" if has_ffmpeg else f"best{height_filter}/best"
    return "bv*+ba/b" if has_ffmpeg else "best[ext=mp4]/best"


def _height_filter(quality: str) -> str:
    if quality.endswith("p"):
        try:
            height = int(quality[:-1])
        except ValueError:
            return ""
        if height > 0:
            return f"[height<={height}]"
    return ""


def _video_ext_filter(video_format: str) -> str:
    if video_format in {"mp4", "webm", "flv", "mov", "m4v", "avi"}:
        return f"[ext={video_format}]"
    return ""


def _video_codec_filters(codec: str) -> list[str]:
    if codec == "h264":
        return ["[vcodec^=avc1]"]
    if codec == "av1":
        return ["[vcodec^=av01]"]
    if codec == "vp9":
        return ["[vcodec^=vp9]"]
    if codec == "h265":
        return ["[vcodec^=hev1]", "[vcodec^=hvc1]"]
    if codec == "vp8":
        return ["[vcodec^=vp8]"]
    return [""]


def _audio_ext_filter(audio_format: str) -> str:
    if audio_format in {"m4a", "webm", "opus"}:
        return f"[ext={audio_format}]"
    return ""


def _audio_codec_filter(codec: str) -> str:
    if codec == "aac":
        return "[acodec^=mp4a]"
    if codec == "opus":
        return "[acodec^=opus]"
    if codec == "mp3":
        return "[acodec^=mp3]"
    if codec == "vorbis":
        return "[acodec^=vorbis]"
    if codec == "flac":
        return "[acodec^=flac]"
    if codec == "ac3":
        return "[acodec*=ac3]"
    return ""


def _merge_output_format(video_format: str, video_codec: str, audio_format: str, audio_codec: str) -> str:
    if video_format in {"mp4", "webm", "mkv"}:
        return video_format
    if video_format == "auto":
        if video_codec in {"auto", "h264", "h265"} and audio_codec in {"auto", "aac"} and audio_format in {"auto", "m4a"}:
            return "mp4"
        return "mkv"
    return ""


def _quality_label(quality: str, video_format: str, video_codec: str, audio_format: str, audio_codec: str) -> str:
    return f"{quality}/{video_format}/{video_codec}/{audio_format}/{audio_codec}"


def _download_audio(
    url: str,
    download_dir: Path,
    save_subtitle: bool,
    save_description: bool,
    progress_hook: ProgressCallback,
    saved_files: list[str],
    cookie_options: dict[str, Any] | None,
    audio_format: str,
    audio_codec: str,
    started_at: float,
) -> dict[str, str]:
    download_error = _download_error_type()
    base_options = build_base_options(download_dir, save_subtitle, save_description, progress_hook, cookie_options)
    primary = dict(base_options)
    primary.update(
        {
            "format": _audio_format_for_codec(audio_format, audio_codec),
            "postprocessors": _audio_postprocessors(audio_format, audio_codec),
        }
    )

    try:
        info = _run_ydl(url, primary)
        result = _result(
            "success",
            _best_save_path(saved_files, info, download_dir, {"m4a", "mp3", "opus", "webm", "wav", "flac"}, started_at),
            f"bestaudio-{audio_format}-{audio_codec}",
        )
        return _ensure_output_or_failed(result, saved_files, info, download_dir, started_at, {"m4a", "mp3", "opus", "webm", "wav", "flac"})
    except download_error as first_error:
        fallback = dict(base_options)
        fallback.update({"format": "bestaudio/best"})
        try:
            info = _run_ydl(url, fallback)
            result = _result(
                "success",
                _best_save_path(saved_files, info, download_dir, {"m4a", "mp3", "opus", "webm", "wav", "flac"}, started_at),
                "bestaudio-original",
            )
            return _ensure_output_or_failed(result, saved_files, info, download_dir, started_at, {"m4a", "mp3", "opus", "webm", "wav", "flac"})
        except Exception as fallback_error:
            message = humanize_error(str(fallback_error or first_error))
            return _result("failed", str(download_dir), "bestaudio", message)
    except Exception as error:
        return _result("failed", str(download_dir), "bestaudio", humanize_error(str(error)))


def _audio_format_for_codec(audio_format: str, codec: str) -> str:
    audio_ext_filter = _audio_ext_filter(audio_format)
    audio_codec_filter = _audio_codec_filter(codec)
    if audio_ext_filter or audio_codec_filter:
        return f"bestaudio{audio_ext_filter}{audio_codec_filter}/bestaudio/best"
    if codec == "aac":
        return "bestaudio[acodec^=mp4a]/bestaudio/best"
    if codec == "opus":
        return "bestaudio[acodec^=opus]/bestaudio/best"
    return "bestaudio/best"


def _audio_postprocessors(audio_format: str, codec: str) -> list[dict[str, str]]:
    if audio_format in {"m4a", "mp3", "opus", "wav", "flac"}:
        return [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": audio_format,
                "preferredquality": "0",
            }
        ]
    if audio_format == "auto" and codec == "aac":
        return [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "m4a",
                "preferredquality": "0",
            }
        ]
    return []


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
