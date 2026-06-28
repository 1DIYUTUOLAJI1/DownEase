from __future__ import annotations

import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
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
    parsed_info: dict[str, Any] | None = None,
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

    if _is_douyin_direct_info(parsed_info):
        return _download_douyin_direct(
            parsed_info or {},
            mode,
            download_dir,
            collect_progress,
            quality,
            video_format,
            video_codec,
            audio_format,
            audio_codec,
            save_description,
        )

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


def _is_douyin_direct_info(info: dict[str, Any] | None) -> bool:
    return bool(info and info.get("extractor") == "DownEaseDouyin" and info.get("formats"))


def _download_douyin_direct(
    info: dict[str, Any],
    mode: str,
    download_dir: Path,
    progress_hook: ProgressCallback,
    quality: str,
    video_format: str,
    video_codec: str,
    audio_format: str,
    audio_codec: str,
    save_description: bool,
) -> dict[str, str]:
    if mode == "description":
        return _save_direct_description(info, download_dir)
    if mode == "subtitle":
        return _result("skipped", str(download_dir), "subtitle", "平台未提供字幕。")

    selected = _select_direct_format(info.get("formats") or [], quality, video_format, video_codec, audio_format, audio_codec)
    if not selected:
        return _result(
            "failed",
            str(download_dir),
            _quality_label(quality, video_format, video_codec, audio_format, audio_codec),
            "当前抖音解析结果没有匹配所选清晰度或格式，请改为自动或重新解析链接。",
        )

    if mode == "video":
        return _download_douyin_direct_video(
            info,
            selected,
            download_dir,
            progress_hook,
            quality,
            video_format,
            video_codec,
            audio_format,
            audio_codec,
            save_description,
        )
    if mode == "audio":
        return _download_douyin_direct_audio(
            info,
            selected,
            download_dir,
            progress_hook,
            quality,
            video_format,
            video_codec,
            audio_format,
            audio_codec,
            save_description,
        )
    raise ValueError(f"Unsupported mode: {mode}")


def _download_douyin_direct_video(
    info: dict[str, Any],
    selected: dict[str, Any],
    download_dir: Path,
    progress_hook: ProgressCallback,
    quality: str,
    video_format: str,
    video_codec: str,
    audio_format: str,
    audio_codec: str,
    save_description: bool,
) -> dict[str, str]:
    output = _unique_path(download_dir / f"{_direct_base_name(info)}.{_direct_format_ext(selected)}")
    error = _download_direct_file(str(selected.get("url") or ""), output, progress_hook)
    if error:
        return _result("failed", str(download_dir), _quality_label(quality, video_format, video_codec, audio_format, audio_codec), error)
    if save_description:
        _write_direct_description(info, output.with_suffix(".description"))
    return _result("success", str(output), _direct_quality_label(selected, quality, video_format, video_codec, audio_format, audio_codec))


def _download_douyin_direct_audio(
    info: dict[str, Any],
    selected: dict[str, Any],
    download_dir: Path,
    progress_hook: ProgressCallback,
    quality: str,
    video_format: str,
    video_codec: str,
    audio_format: str,
    audio_codec: str,
    save_description: bool,
) -> dict[str, str]:
    if not ffmpeg_executable().exists():
        return _result("failed", str(download_dir), "audio-direct", "FFmpeg 处理失败：请确认 bin/ffmpeg.exe 是否存在。")

    temp_video = _unique_path(download_dir / f"{_direct_base_name(info)}.source.{_direct_format_ext(selected)}")
    error = _download_direct_file(str(selected.get("url") or ""), temp_video, progress_hook)
    if error:
        return _result("failed", str(download_dir), "audio-direct", error)

    output = _unique_path(download_dir / f"{_direct_base_name(info)}.{_direct_audio_ext(audio_format)}")
    error = _extract_audio_with_ffmpeg(temp_video, output, audio_format, audio_codec)
    try:
        temp_video.unlink(missing_ok=True)
    except OSError:
        pass
    if error:
        return _result("failed", str(download_dir), f"audio-direct-{audio_format}-{audio_codec}", error)
    if save_description:
        _write_direct_description(info, output.with_suffix(".description"))
    return _result("success", str(output), f"audio-direct-{audio_format}-{audio_codec}")


def _save_direct_description(info: dict[str, Any], download_dir: Path) -> dict[str, str]:
    output = _unique_path(download_dir / f"{_direct_base_name(info)}.description")
    if not _write_direct_description(info, output):
        return _result("skipped", str(download_dir), "description", "平台未提供简介。")
    return _result("success", str(output), "description")


def _select_direct_format(
    formats: list[dict[str, Any]],
    quality: str,
    video_format: str,
    video_codec: str,
    audio_format: str,
    audio_codec: str,
) -> dict[str, Any] | None:
    candidates = [item for item in formats if isinstance(item, dict) and item.get("url")]
    filtered = [
        item
        for item in candidates
        if _direct_quality_matches(item, quality)
        and _direct_video_format_matches(item, video_format)
        and _direct_video_codec_matches(item, video_codec)
        and _direct_audio_format_matches(item, audio_format)
        and _direct_audio_codec_matches(item, audio_codec)
    ]
    if not filtered:
        return None
    return max(filtered, key=lambda item: (_direct_no_watermark_score(item), _direct_height(item), _direct_filesize(item)))


def _direct_quality_matches(item: dict[str, Any], quality: str) -> bool:
    if not quality.endswith("p"):
        return True
    try:
        limit = int(quality[:-1])
    except ValueError:
        return True
    height = _direct_height(item)
    return bool(height and height <= limit)


def _direct_video_format_matches(item: dict[str, Any], video_format: str) -> bool:
    return video_format == "auto" or _direct_format_ext(item) == video_format


def _direct_video_codec_matches(item: dict[str, Any], video_codec: str) -> bool:
    return video_codec == "auto" or _direct_video_codec(item) == video_codec


def _direct_audio_format_matches(item: dict[str, Any], audio_format: str) -> bool:
    return audio_format == "auto" or _direct_audio_format(item) == audio_format


def _direct_audio_codec_matches(item: dict[str, Any], audio_codec: str) -> bool:
    return audio_codec == "auto" or _direct_audio_codec(item) == audio_codec


def _download_direct_file(url: str, output: Path, progress_hook: ProgressCallback) -> str:
    if not url:
        return "抖音直链为空，无法下载。"
    part = output.with_name(f"{output.name}.part")
    headers = {
        "Accept": "*/*",
        "Referer": "https://www.douyin.com/",
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/125.0.6422.51 Mobile/15E148 Safari/604.1"
        ),
    }
    request = urllib.request.Request(url, headers=headers)
    started = time.monotonic()
    downloaded = 0
    try:
        with urllib.request.urlopen(request, timeout=30) as response, part.open("wb") as file:
            total = _response_total(response)
            while True:
                chunk = response.read(1024 * 512)
                if not chunk:
                    break
                file.write(chunk)
                downloaded += len(chunk)
                progress_hook(_direct_progress(output, downloaded, total, started))
        os.replace(part, output)
        progress_hook({"status": "finished", "filename": str(output)})
        return ""
    except urllib.error.HTTPError as error:
        part.unlink(missing_ok=True)
        if error.code == 403:
            return "抖音直链请求被拒绝：请重新解析链接后再试，或重新获取 Cookie。"
        return humanize_error(f"HTTP Error {error.code}: {error.reason}")
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        part.unlink(missing_ok=True)
        return humanize_error(str(error))


def _direct_progress(output: Path, downloaded: int, total: int, started: float) -> dict[str, Any]:
    elapsed = max(time.monotonic() - started, 0.001)
    speed = downloaded / elapsed
    percent = f"{downloaded / total * 100:.1f}%" if total else "下载中"
    eta = int((total - downloaded) / speed) if total and speed > 0 else None
    return {
        "status": "downloading",
        "filename": str(output),
        "_percent_str": percent,
        "_speed_str": _format_bytes(speed) + "/s",
        "_eta_str": str(eta) if eta is not None else "",
    }


def _response_total(response: Any) -> int:
    try:
        value = int(response.headers.get("Content-Length") or 0)
    except (TypeError, ValueError):
        return 0
    return max(value, 0)


def _extract_audio_with_ffmpeg(source: Path, output: Path, audio_format: str, audio_codec: str) -> str:
    command = [
        str(ffmpeg_executable()),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source),
        "-vn",
        *_ffmpeg_audio_codec_args(audio_format, audio_codec),
        str(output),
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as error:
        return humanize_error(str(error))
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or "FFmpeg 音频提取失败。").strip()
        return humanize_error(message)
    return ""


def _ffmpeg_audio_codec_args(audio_format: str, audio_codec: str) -> list[str]:
    if audio_format in {"auto", "m4a", "aac"} and audio_codec in {"auto", "aac"}:
        return ["-c:a", "copy"]
    if audio_format == "mp3" or audio_codec == "mp3":
        return ["-c:a", "libmp3lame", "-q:a", "0"]
    if audio_format == "opus" or audio_codec == "opus":
        return ["-c:a", "libopus", "-b:a", "160k"]
    if audio_format == "wav":
        return ["-c:a", "pcm_s16le"]
    if audio_format == "flac" or audio_codec == "flac":
        return ["-c:a", "flac"]
    return ["-c:a", "aac", "-b:a", "192k"]


def _direct_base_name(info: dict[str, Any]) -> str:
    title = str(info.get("title") or info.get("id") or "douyin").strip()
    video_id = str(info.get("id") or "").strip()
    base = _sanitize_filename(title)[:120].strip(" .") or "douyin"
    if video_id and video_id not in base:
        base = f"{base} [{video_id}]"
    return base


def _sanitize_filename(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or "douyin"


def _unique_path(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() and not path.with_name(f"{path.name}.part").exists():
        return path
    stem = path.stem
    suffix = path.suffix
    for index in range(1, 1000):
        candidate = path.with_name(f"{stem} ({index}){suffix}")
        if not candidate.exists() and not candidate.with_name(f"{candidate.name}.part").exists():
            return candidate
    return path.with_name(f"{stem} ({int(time.time())}){suffix}")


def _write_direct_description(info: dict[str, Any], output: Path) -> bool:
    description = str(info.get("description") or info.get("title") or "").strip()
    if not description:
        return False
    output.write_text(description + "\n", encoding="utf-8")
    return True


def _direct_height(item: dict[str, Any]) -> int:
    try:
        return int(item.get("height") or 0)
    except (TypeError, ValueError):
        return 0


def _direct_filesize(item: dict[str, Any]) -> int:
    try:
        return int(item.get("filesize") or 0)
    except (TypeError, ValueError):
        return 0


def _direct_format_ext(item: dict[str, Any]) -> str:
    ext = str(item.get("ext") or "").strip().lower().lstrip(".")
    if ext:
        return ext
    path = urllib.parse.urlparse(str(item.get("url") or "")).path
    suffix = Path(path).suffix.lower().lstrip(".")
    return suffix or "mp4"


def _direct_video_codec(item: dict[str, Any]) -> str:
    codec = str(item.get("vcodec") or "").lower()
    if codec.startswith(("h264", "avc1")):
        return "h264"
    if codec.startswith(("h265", "hev1", "hvc1")):
        return "h265"
    if codec.startswith(("av1", "av01")):
        return "av1"
    if codec.startswith("vp9"):
        return "vp9"
    if codec.startswith("vp8"):
        return "vp8"
    return "auto"


def _direct_audio_codec(item: dict[str, Any]) -> str:
    codec = str(item.get("acodec") or "").lower()
    if codec.startswith("mp4a") or "aac" in codec:
        return "aac"
    if "opus" in codec:
        return "opus"
    if "mp3" in codec:
        return "mp3"
    if "flac" in codec:
        return "flac"
    return "auto"


def _direct_audio_format(item: dict[str, Any]) -> str:
    ext = _direct_format_ext(item)
    codec = _direct_audio_codec(item)
    if ext == "mp4" and codec == "aac":
        return "m4a"
    return ext


def _direct_audio_ext(audio_format: str) -> str:
    if audio_format in {"mp3", "opus", "wav", "flac"}:
        return audio_format
    return "m4a"


def _direct_quality_label(
    item: dict[str, Any],
    quality: str,
    video_format: str,
    video_codec: str,
    audio_format: str,
    audio_codec: str,
) -> str:
    height = _direct_height(item)
    selected_quality = f"{height}p" if height else quality
    watermark = "watermark" if item.get("watermark") else "no-watermark"
    return f"direct/{watermark}/{selected_quality}/{video_format}/{video_codec}/{audio_format}/{audio_codec}"


def _direct_no_watermark_score(item: dict[str, Any]) -> int:
    return 0 if item.get("watermark") else 1


def _format_bytes(value: float) -> str:
    units = ["B", "KiB", "MiB", "GiB"]
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}GiB"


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
