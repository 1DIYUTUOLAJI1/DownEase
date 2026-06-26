from __future__ import annotations

from collections.abc import Iterable
from typing import Any

Option = dict[str, str]

QUALITY_OPTION_BEST: Option = {"label": "最高", "value": "best"}

VIDEO_FORMAT_LABELS: dict[str, str] = {
    "auto": "自动",
    "mp4": "MP4",
    "webm": "WebM",
    "mkv": "MKV",
    "flv": "FLV",
    "mov": "MOV",
    "m4v": "M4V",
    "avi": "AVI",
}

AUDIO_FORMAT_LABELS: dict[str, str] = {
    "auto": "自动",
    "m4a": "M4A",
    "mp3": "MP3",
    "opus": "Opus",
    "webm": "WebM",
    "wav": "WAV",
    "flac": "FLAC",
    "aac": "AAC",
}

VIDEO_CODEC_LABELS: dict[str, str] = {
    "auto": "自动",
    "h264": "Windows兼容 H.264",
    "h265": "H.265 / HEVC",
    "av1": "AV1",
    "vp9": "VP9",
    "vp8": "VP8",
}

AUDIO_CODEC_LABELS: dict[str, str] = {
    "auto": "自动",
    "aac": "AAC",
    "opus": "Opus",
    "mp3": "MP3",
    "vorbis": "Vorbis",
    "flac": "FLAC",
    "ac3": "AC-3",
}

VIDEO_FORMAT_ORDER = ["mp4", "webm", "mkv", "flv", "mov", "m4v", "avi"]
AUDIO_FORMAT_ORDER = ["m4a", "mp3", "opus", "webm", "wav", "flac", "aac"]
VIDEO_CODEC_ORDER = ["h264", "h265", "vp9", "av1", "vp8"]
AUDIO_CODEC_ORDER = ["aac", "opus", "mp3", "vorbis", "flac", "ac3"]


def analyze_format_options(formats: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """把 yt-dlp formats 列表整理成界面下拉框可用的选项。"""
    heights: set[int] = set()
    video_formats: set[str] = set()
    audio_formats: set[str] = set()
    video_codecs: set[str] = set()
    audio_codecs: set[str] = set()

    for item in formats:
        if not isinstance(item, dict):
            continue

        vcodec = _clean_codec(item.get("vcodec"))
        acodec = _clean_codec(item.get("acodec"))
        ext = _clean_ext(item.get("ext"))
        has_video = _has_codec(vcodec)
        has_audio = _has_codec(acodec)

        if has_video:
            height = _format_height(item)
            if height:
                heights.add(height)
            video_format = _video_format(ext)
            if video_format:
                video_formats.add(video_format)
            video_codec = _video_codec(vcodec)
            if video_codec:
                video_codecs.add(video_codec)

        if has_audio:
            audio_format = _audio_format(ext, acodec)
            if audio_format:
                audio_formats.add(audio_format)
            audio_codec = _audio_codec(acodec)
            if audio_codec:
                audio_codecs.add(audio_codec)

    quality_options = _quality_options(heights)
    video_format_options = _ordered_options(video_formats, VIDEO_FORMAT_ORDER, VIDEO_FORMAT_LABELS)
    audio_format_options = _ordered_options(audio_formats, AUDIO_FORMAT_ORDER, AUDIO_FORMAT_LABELS)
    video_codec_options = _ordered_options(video_codecs, VIDEO_CODEC_ORDER, VIDEO_CODEC_LABELS)
    audio_codec_options = _ordered_options(audio_codecs, AUDIO_CODEC_ORDER, AUDIO_CODEC_LABELS)

    return {
        "qualities": quality_options,
        "video_formats": video_format_options,
        "audio_formats": audio_format_options,
        "video_codecs": video_codec_options,
        "audio_codecs": audio_codec_options,
        "recommended": {
            "quality": _recommended_quality(heights),
            "video_format": _choose(video_formats, ["mp4", "webm", "mkv", "flv"]),
            "audio_format": _choose(audio_formats, ["m4a", "mp3", "opus", "webm"]),
            "video_codec": _choose(video_codecs, ["h264", "h265", "vp9", "av1", "vp8"]),
            "audio_codec": _choose(audio_codecs, ["aac", "opus", "mp3", "vorbis", "flac", "ac3"]),
        },
    }


def default_format_options() -> dict[str, Any]:
    """没有解析结果时使用的主流格式选项。"""
    return {
        "qualities": [
            QUALITY_OPTION_BEST,
            {"label": "1080p", "value": "1080p"},
            {"label": "720p", "value": "720p"},
            {"label": "480p", "value": "480p"},
        ],
        "video_formats": _ordered_options(set(VIDEO_FORMAT_ORDER[:4]), VIDEO_FORMAT_ORDER, VIDEO_FORMAT_LABELS),
        "audio_formats": _ordered_options(set(AUDIO_FORMAT_ORDER[:6]), AUDIO_FORMAT_ORDER, AUDIO_FORMAT_LABELS),
        "video_codecs": _ordered_options({"h264", "h265", "av1", "vp9"}, VIDEO_CODEC_ORDER, VIDEO_CODEC_LABELS),
        "audio_codecs": _ordered_options({"aac", "opus", "mp3"}, AUDIO_CODEC_ORDER, AUDIO_CODEC_LABELS),
        "recommended": {
            "quality": "best",
            "video_format": "mp4",
            "audio_format": "m4a",
            "video_codec": "h264",
            "audio_codec": "aac",
        },
    }


def _quality_options(heights: set[int]) -> list[Option]:
    options = [QUALITY_OPTION_BEST]
    for height in sorted(heights, reverse=True):
        options.append({"label": f"{height}p", "value": f"{height}p"})
    return options


def _ordered_options(values: set[str], preferred_order: list[str], labels: dict[str, str]) -> list[Option]:
    ordered = ["auto"]
    ordered.extend(value for value in preferred_order if value in values)
    ordered.extend(sorted(value for value in values if value not in preferred_order and value != "auto"))

    return [{"label": labels.get(value, value.upper()), "value": value} for value in ordered]


def _recommended_quality(heights: set[int]) -> str:
    if not heights:
        return "best"
    return f"{max(heights)}p"


def _choose(values: set[str], preferred_order: list[str]) -> str:
    for value in preferred_order:
        if value in values:
            return value
    return "auto"


def _clean_codec(value: Any) -> str:
    return str(value or "").strip().lower()


def _clean_ext(value: Any) -> str:
    return str(value or "").strip().lower().lstrip(".")


def _has_codec(value: str) -> bool:
    return value not in {"", "none", "unknown"}


def _format_height(item: dict[str, Any]) -> int | None:
    height = item.get("height")
    try:
        parsed = int(height)
    except (TypeError, ValueError):
        return None
    if 0 < parsed < 10000:
        return parsed
    return None


def _video_format(ext: str) -> str:
    if ext in VIDEO_FORMAT_LABELS and ext != "auto":
        return ext
    return ""


def _audio_format(ext: str, acodec: str) -> str:
    if ext == "mp4" and acodec.startswith("mp4a"):
        return "m4a"
    if ext in AUDIO_FORMAT_LABELS and ext != "auto":
        return ext
    return ""


def _video_codec(codec: str) -> str:
    if codec.startswith("avc1") or "h264" in codec:
        return "h264"
    if codec.startswith(("hev1", "hvc1")) or "hevc" in codec or "h265" in codec:
        return "h265"
    if codec.startswith("av01") or "av1" in codec:
        return "av1"
    if codec.startswith("vp09") or codec.startswith("vp9"):
        return "vp9"
    if codec.startswith("vp8"):
        return "vp8"
    return ""


def _audio_codec(codec: str) -> str:
    if codec.startswith("mp4a") or "aac" in codec:
        return "aac"
    if "opus" in codec:
        return "opus"
    if "mp3" in codec:
        return "mp3"
    if "vorbis" in codec:
        return "vorbis"
    if "flac" in codec:
        return "flac"
    if codec.startswith(("ac-3", "eac3", "ec-3")) or "ac3" in codec:
        return "ac3"
    return ""
