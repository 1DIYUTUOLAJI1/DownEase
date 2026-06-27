from __future__ import annotations

from typing import Any

from app.core.format_analyzer import analyze_format_options
from app.core.platform_detect import detect_platform
from app.utils.text_utils import canonicalize_url, humanize_error
from app.utils.yt_dlp_utils import QuietYtdlpLogger


class ParseError(RuntimeError):
    """解析失败时抛出给入口层记录。"""


def parse_video_info(url: str, cookie_options: dict[str, Any] | None = None) -> dict[str, Any]:
    """调用 yt-dlp 获取视频基础信息。"""
    from yt_dlp import YoutubeDL

    normalized_url = canonicalize_url(url)
    options = {
        "quiet": True,
        "no_warnings": True,
        "logger": QuietYtdlpLogger(),
        "skip_download": True,
        "noplaylist": True,
        "ignoreerrors": False,
    }
    if cookie_options:
        options.update(cookie_options)

    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(normalized_url, download=False)
    except Exception as error:
        raise ParseError(humanize_error(str(error))) from error

    if not info:
        raise ParseError("解析失败：没有获取到视频信息。")

    subtitles = info.get("subtitles") or {}
    description = info.get("description") or ""
    formats = info.get("formats") or []

    return {
        "url": normalized_url,
        "title": info.get("title") or "",
        "author": info.get("uploader") or info.get("channel") or "",
        "duration": info.get("duration"),
        "platform": detect_platform(normalized_url),
        "extractor": info.get("extractor_key") or info.get("extractor") or "",
        "has_subtitle": bool(subtitles),
        "has_description": bool(description.strip()),
        "format_count": len(formats),
        "format_options": analyze_format_options(formats),
        "id": info.get("id") or "",
    }
