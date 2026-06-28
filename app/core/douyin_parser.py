from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from app.core.format_analyzer import analyze_format_options
from app.core.platform_detect import detect_platform
from app.utils.path_utils import ffprobe_executable


class DouyinParseError(RuntimeError):
    """Raised when DownEase native Douyin parsing cannot produce video info."""


DESKTOP_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/140.0.0.0 Safari/537.36"
)
MOBILE_USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "CriOS/125.0.6422.51 Mobile/15E148 Safari/604.1"
)
DOUYIN_COOKIE_DOMAINS = (
    "douyin.com",
    "iesdouyin.com",
    "bytedance.com",
    "amemv.com",
    "snssdk.com",
)
URL_RE = re.compile(r"https?://[^\s\"'<>]+")
ID_RE = re.compile(
    r"(?:video|note|slides)/(\d{10,25})|"
    r"(?:modal_id|item_ids|aweme_id)=(\d{10,25})|"
    r"\b(\d{19})\b"
)
ROUTER_DATA_RE = re.compile(r"<script>window\._ROUTER_DATA\s*=\s*(.*?)</script>", re.S)


def is_douyin_url(value: str) -> bool:
    url = _first_url(value) or value
    if "://" not in url:
        url = f"https://{url}"
    return detect_platform(url) == "Douyin"


def parse_douyin_info(text_or_url: str, cookie_options: dict[str, Any] | None = None) -> dict[str, Any]:
    source_url = _first_url(text_or_url) or text_or_url.strip()
    if not source_url:
        raise DouyinParseError("未找到抖音链接。")
    if "://" not in source_url:
        source_url = f"https://{source_url}"
    if not is_douyin_url(source_url):
        raise DouyinParseError("当前链接不是抖音链接。")

    cookie_header = _cookie_header_from_options(cookie_options or {})
    expanded_url = _expand_url(source_url, cookie_header)
    aweme_id = _extract_aweme_id(expanded_url) or _extract_aweme_id(source_url)
    if not aweme_id:
        raise DouyinParseError("无法从抖音链接中提取作品 ID。")

    item = _fetch_share_item(aweme_id, cookie_header)
    return _build_info(source_url, expanded_url, aweme_id, item)


def _first_url(value: str) -> str:
    match = URL_RE.search(value or "")
    if not match:
        return ""
    return match.group(0).rstrip("，。；;,.!?)]}】")


def _expand_url(url: str, cookie_header: str) -> str:
    headers = _headers(DESKTOP_USER_AGENT, "https://www.douyin.com/", cookie_header)
    request = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(urllib.request.HTTPRedirectHandler())
    try:
        with opener.open(request, timeout=12) as response:
            return response.geturl() or url
    except (ValueError, urllib.error.URLError, TimeoutError, OSError):
        return url


def _extract_aweme_id(value: str) -> str:
    for match in ID_RE.finditer(value or ""):
        for group in match.groups():
            if group:
                return group
    return ""


def _fetch_share_item(aweme_id: str, cookie_header: str) -> dict[str, Any]:
    last_error = ""
    for kind in ("video", "note", "slides"):
        url = f"https://www.iesdouyin.com/share/{kind}/{aweme_id}/?region=CN&mid=&u_code=0&titleType=title"
        try:
            page = _fetch_text(url, MOBILE_USER_AGENT, "https://www.douyin.com/", cookie_header)
            item = _item_from_router_data(page, aweme_id)
            if item:
                return item
        except DouyinParseError as error:
            last_error = str(error)
            continue
    raise DouyinParseError(last_error or "抖音分享页没有返回作品数据。")


def _fetch_text(url: str, user_agent: str, referer: str, cookie_header: str) -> str:
    request = urllib.request.Request(url, headers=_headers(user_agent, referer, cookie_header))
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read()
    except urllib.error.HTTPError as error:
        raise DouyinParseError(f"抖音页面请求失败：HTTP {error.code}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise DouyinParseError(f"抖音页面请求失败：{error}") from error
    return body.decode("utf-8", "replace")


def _headers(user_agent: str, referer: str, cookie_header: str) -> dict[str, str]:
    headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": referer,
        "User-Agent": user_agent,
    }
    if cookie_header:
        headers["Cookie"] = cookie_header
    return headers


def _item_from_router_data(page: str, aweme_id: str) -> dict[str, Any]:
    match = ROUTER_DATA_RE.search(page)
    if not match:
        raise DouyinParseError("抖音分享页没有找到页面数据。")

    try:
        data = json.loads(html.unescape(match.group(1)))
    except json.JSONDecodeError as error:
        raise DouyinParseError("抖音页面数据解析失败。") from error

    item = _find_aweme_item(data, aweme_id)
    if not item:
        raise DouyinParseError("抖音分享页没有返回目标作品。")
    return item


def _find_aweme_item(value: Any, aweme_id: str) -> dict[str, Any] | None:
    if isinstance(value, dict):
        if str(value.get("aweme_id") or value.get("awemeId") or value.get("id") or "") == aweme_id:
            return value
        item_list = value.get("item_list")
        if isinstance(item_list, list):
            for item in item_list:
                if isinstance(item, dict) and str(item.get("aweme_id") or item.get("awemeId") or "") == aweme_id:
                    return item
        for child in value.values():
            if item := _find_aweme_item(child, aweme_id):
                return item
    elif isinstance(value, list):
        for child in value:
            if item := _find_aweme_item(child, aweme_id):
                return item
    return None


def _build_info(source_url: str, expanded_url: str, aweme_id: str, item: dict[str, Any]) -> dict[str, Any]:
    video = item.get("video") if isinstance(item.get("video"), dict) else {}
    author = item.get("author") if isinstance(item.get("author"), dict) else {}
    description = str(item.get("desc") or "").strip()
    formats = _formats_from_video(video, aweme_id)
    _probe_format_dimensions(formats)
    canonical_url = f"https://www.douyin.com/video/{aweme_id}"

    return {
        "url": canonical_url,
        "source_url": source_url,
        "expanded_url": expanded_url,
        "title": description or aweme_id,
        "description": description,
        "author": author.get("nickname") or "",
        "duration": _duration_seconds(video.get("duration")),
        "platform": "Douyin",
        "extractor": "DownEaseDouyin",
        "has_subtitle": False,
        "has_description": bool(description),
        "format_count": len(formats),
        "format_options": analyze_format_options(formats),
        "id": aweme_id,
        "formats": formats,
    }


def _formats_from_video(video: dict[str, Any], aweme_id: str) -> list[dict[str, Any]]:
    formats: list[dict[str, Any]] = []
    bit_rates = video.get("bit_rate")
    if isinstance(bit_rates, list):
        for index, item in enumerate(bit_rates):
            if isinstance(item, dict):
                formats.extend(_formats_from_bitrate(item, index, aweme_id))

    if formats:
        return formats

    play_addr = video.get("play_addr")
    if isinstance(play_addr, dict):
        max_quality = _video_quality(video)
        for index, candidate in enumerate(_url_candidates(play_addr, max_quality)):
            url = candidate["url"]
            formats.append(
                _format_entry(
                    url=url,
                    format_id=f"play-{'wm' if candidate['watermark'] else 'clean'}-{index}",
                    height=candidate.get("height") or _quality_from_url(url) or max_quality,
                    width=_int_value(video.get("width")),
                    filesize=None,
                    vcodec="h264",
                    acodec="mp4a.40.2",
                    watermark=candidate["watermark"],
                )
            )
    return formats


def _formats_from_bitrate(item: dict[str, Any], index: int, aweme_id: str) -> list[dict[str, Any]]:
    play_addr = item.get("play_addr")
    if not isinstance(play_addr, dict):
        return []
    height = _int_value(play_addr.get("height")) or _int_value(item.get("height"))
    width = _int_value(play_addr.get("width")) or _int_value(item.get("width"))
    filesize = _int_value(play_addr.get("data_size")) or _int_value(item.get("data_size"))
    gear = str(item.get("gear_name") or item.get("quality_type") or index)
    vcodec = _codec_from_text(" ".join(str(item.get(key) or "") for key in ("gear_name", "format", "video_extra")))
    result = []
    for url_index, candidate in enumerate(_url_candidates(play_addr, height)):
        url = candidate["url"]
        result.append(
            _format_entry(
                url=url,
                format_id=f"{gear}-{'wm' if candidate['watermark'] else 'clean'}-{url_index}",
                height=candidate.get("height") or _quality_from_url(url) or height,
                width=width,
                filesize=filesize,
                vcodec=vcodec,
                acodec="mp4a.40.2",
                watermark=candidate["watermark"],
            )
        )
    return result


def _format_entry(
    url: str,
    format_id: str,
    height: int | None,
    width: int | None,
    filesize: int | None,
    vcodec: str,
    acodec: str,
    watermark: bool,
) -> dict[str, Any]:
    return {
        "format_id": format_id,
        "url": url,
        "watermark": watermark,
        "ext": _ext_from_url(url),
        "height": height,
        "width": width,
        "filesize": filesize,
        "vcodec": vcodec,
        "acodec": acodec,
    }


def _probe_format_dimensions(formats: list[dict[str, Any]]) -> None:
    ffprobe = ffprobe_executable()
    if not ffprobe.exists():
        return

    probed: dict[str, dict[str, Any]] = {}
    for item in formats:
        url = str(item.get("url") or "")
        if not url:
            continue
        if url not in probed:
            probed[url] = _probe_remote_video(url)
        data = probed[url]
        width = data.get("width")
        height = data.get("height")
        if width:
            item["width"] = width
        if height:
            item["actual_height"] = height
        if width and height:
            item["height"] = min(width, height)
        elif height:
            item["height"] = height
        if data.get("vcodec"):
            item["vcodec"] = data["vcodec"]


def _probe_remote_video(url: str) -> dict[str, Any]:
    headers = (
        f"User-Agent: {MOBILE_USER_AGENT}\r\n"
        "Referer: https://www.douyin.com/\r\n"
    )
    command = [
        str(ffprobe_executable()),
        "-v",
        "error",
        "-headers",
        headers,
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,codec_name",
        "-of",
        "json",
        url,
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return {}
    if completed.returncode != 0:
        return {}
    try:
        data = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError:
        return {}
    streams = data.get("streams")
    if not isinstance(streams, list) or not streams:
        return {}
    stream = streams[0]
    if not isinstance(stream, dict):
        return {}
    return {
        "width": _int_value(stream.get("width")),
        "height": _int_value(stream.get("height")),
        "vcodec": _normalize_probe_codec(str(stream.get("codec_name") or "")),
    }


def _normalize_probe_codec(codec: str) -> str:
    value = codec.lower()
    if value in {"h264", "avc"}:
        return "h264"
    if value in {"hevc", "h265"}:
        return "h265"
    if value == "av1":
        return "av1"
    if value in {"vp9", "vp8"}:
        return value
    return ""


def _url_candidates(value: dict[str, Any], max_quality: int | None = None) -> list[dict[str, Any]]:
    urls = value.get("url_list")
    if not isinstance(urls, list):
        return []
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in urls:
        if not isinstance(item, str) or not item.startswith("http"):
            continue
        clean_url = _without_watermark_url(item)
        for candidate in _quality_url_candidates(clean_url, max_quality):
            if candidate["url"] not in seen:
                seen.add(candidate["url"])
                result.append({"url": candidate["url"], "watermark": False, "height": candidate["height"]})
        if item not in seen:
            seen.add(item)
            result.append({"url": item, "watermark": _is_watermark_url(item), "height": _quality_from_url(item)})
    return result


def _quality_url_candidates(url: str, max_quality: int | None) -> list[dict[str, Any]]:
    qualities = _candidate_qualities(max_quality, _quality_from_url(url))
    result = [{"url": _replace_ratio(url, f"{quality}p"), "height": quality} for quality in qualities]
    if not result:
        result.append({"url": url, "height": _quality_from_url(url)})
    return result


def _candidate_qualities(max_quality: int | None, fallback_quality: int | None) -> list[int]:
    qualities = [1080, 720, 540]
    if max_quality:
        result = [quality for quality in qualities if quality <= max_quality]
        if result:
            return result
    return [fallback_quality] if fallback_quality else []


def _replace_ratio(url: str, ratio: str) -> str:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    replaced = False
    result = []
    for key, value in query:
        if key == "ratio":
            result.append((key, ratio))
            replaced = True
        else:
            result.append((key, value))
    if not replaced:
        result.append(("ratio", ratio))
    return urllib.parse.urlunparse(parsed._replace(query=urllib.parse.urlencode(result)))


def _without_watermark_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.replace("/playwm/", "/play/")
    if path != parsed.path:
        return urllib.parse.urlunparse(parsed._replace(path=path))
    return url


def _is_watermark_url(url: str) -> bool:
    return "/playwm/" in urllib.parse.urlparse(url).path


def _quality_from_url(url: str) -> int | None:
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    ratio = (query.get("ratio") or [""])[0]
    match = re.search(r"(\d{3,4})p", ratio)
    if not match:
        return None
    return _int_value(match.group(1))


def _video_quality(video: dict[str, Any]) -> int | None:
    width = _int_value(video.get("width"))
    height = _int_value(video.get("height"))
    if width and height:
        return min(width, height)
    return height or width


def _duration_seconds(value: Any) -> int | None:
    duration = _int_value(value)
    if duration is None:
        return None
    if duration > 1000:
        return round(duration / 1000)
    return duration


def _int_value(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _ext_from_url(url: str) -> str:
    path = urllib.parse.urlparse(url).path.lower()
    suffix = Path(path).suffix.lower().lstrip(".")
    if suffix in {"mp4", "webm", "flv", "mov", "m4v"}:
        return suffix
    return "mp4"


def _codec_from_text(value: str) -> str:
    text = value.lower()
    if "265" in text or "h265" in text or "hevc" in text:
        return "h265"
    if "av1" in text:
        return "av1"
    return "h264"


def _cookie_header_from_options(options: dict[str, Any]) -> str:
    cookie_file = options.get("cookiefile")
    if not cookie_file:
        return ""
    path = Path(str(cookie_file)).expanduser()
    if not path.is_file():
        return ""

    pairs: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in lines:
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 7:
            continue
        domain, _, _, _, _, name, value = parts
        host = domain.lower().lstrip(".")
        if any(host == item or host.endswith(f".{item}") for item in DOUYIN_COOKIE_DOMAINS):
            pairs.append(f"{name}={value}")
    return "; ".join(pairs)
