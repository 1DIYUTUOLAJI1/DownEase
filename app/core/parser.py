from __future__ import annotations

from typing import Any

from app.core.douyin_parser import DouyinParseError, is_douyin_url, parse_douyin_info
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
    native_error: DouyinParseError | None = None
    if is_douyin_url(normalized_url):
        try:
            return parse_douyin_info(normalized_url, cookie_options)
        except DouyinParseError as error:
            native_error = error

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
        if native_error:
            message = f"抖音原生解析失败：{native_error}；yt-dlp 回退失败：{humanize_error(str(error))}"
            raise ParseError(message) from error
        raise ParseError(humanize_error(str(error))) from error

    if not info:
        if native_error:
            raise ParseError(f"抖音原生解析失败：{native_error}；yt-dlp 回退失败：没有获取到视频信息。")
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
