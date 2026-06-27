from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse


def normalize_urls(raw_items: list[str]) -> list[str]:
    """清理空行、提取行内链接并按原顺序去重。"""
    result: list[str] = []
    seen: set[str] = set()

    for item in raw_items:
        text = item.strip()
        urls = re.findall(r"https?://[^\s\"'<>]+", text)
        candidates = urls or [text]
        for candidate in candidates:
            url = canonicalize_url(candidate.rstrip("，。,.、；;）)]}!！?？"))
            if not url or url in seen:
                continue
            seen.add(url)
            result.append(url)

    return result


def canonicalize_url(url: str) -> str:
    """把部分平台的分享页/活动页链接转换成 yt-dlp 更容易识别的视频页。"""
    value = url.strip()
    if not value:
        return ""

    parsed = urlparse(value)
    host = parsed.netloc.lower()
    if "douyin.com" in host:
        query = parse_qs(parsed.query)
        modal_id = _first_query_value(query, "modal_id")
        if modal_id and modal_id.isdigit():
            return f"https://www.douyin.com/video/{modal_id}"

    return value


def _first_query_value(query: dict[str, list[str]], key: str) -> str:
    values = query.get(key) or []
    return values[0].strip() if values else ""


def humanize_error(message: str) -> str:
    """把常见英文错误转换成普通用户能看懂的中文提示。"""
    clean_message = strip_ansi(message or "")
    text = re.sub(r"\s+", " ", clean_message).strip()
    lower = text.lower()

    if not text:
        return "操作失败：未知错误。"
    if "http error 412" in lower or "precondition failed" in lower:
        return "平台拒绝了本次请求：B 站这类错误通常需要登录 Cookie，或当前 Cookie/IP 被风控限制。"
    if "http error 403" in lower or "403: forbidden" in lower:
        return "平台拒绝了视频数据请求：YouTube 公开视频请先尝试不使用 Cookie；若仍失败，可能需要更新 yt-dlp、降低清晰度，或等待 yt-dlp 适配 YouTube 的风控/PO Token 变化。"
    if "fresh cookies" in lower:
        return "抖音要求新鲜 Cookie：请点击“获取 Cookie”，在弹出的内置浏览器里打开当前目标视频并播放几秒，然后重新保存 Cookie；如果仍失败，说明 yt-dlp 暂时无法通过当前抖音风控校验。"
    if "unsupported url" in lower or "not a valid url" in lower:
        return "链接无法识别：请检查链接是否来自支持的平台。"
    if "private video" in lower or "login" in lower or "sign in" in lower:
        return "当前内容可能需要登录或属于私密内容，不在当前版本支持范围内。"
    if "could not find" in lower and "cookies database" in lower:
        return "浏览器 Cookie 读取失败：没有找到该浏览器的 Cookie 数据库，请换用已登录的浏览器或导出 cookies.txt。"
    if "could not copy" in lower and "cookie database" in lower:
        return "浏览器 Cookie 读取失败：Cookie 数据库可能被浏览器占用，请关闭浏览器后重试，或导出 cookies.txt。"
    if "failed to decrypt with dpapi" in lower:
        return "Chrome Cookie 解密失败：当前 Chrome 的 Cookie 无法被 yt-dlp 直接读取，请导出 cookies.txt 后使用 --cookies。"
    if "drm" in lower:
        return "当前内容可能受 DRM 保护，不在当前版本支持范围内。"
    if "copyright" in lower or "not available" in lower:
        return "当前内容不可用，可能已下架、地区受限或平台限制访问。"
    if "http error 404" in lower or "not found" in lower:
        return "链接无法访问：请检查链接是否正确或内容是否已删除。"
    if "timed out" in lower or "timeout" in lower:
        return "网络超时：请稍后重试。"
    if "network" in lower or "connection" in lower or "unable to download webpage" in lower:
        return "网络连接失败：请检查网络后重试。"
    if "ffmpeg" in lower:
        return "FFmpeg 处理失败：请确认 bin/ffmpeg.exe 是否存在。"
    if "permission" in lower or "access is denied" in lower:
        return "保存失败：当前目录没有写入权限，请更换保存路径。"
    if "no space" in lower or "disk" in lower:
        return "保存失败：磁盘空间可能不足。"

    return f"操作失败：{text}"


def strip_ansi(value: str) -> str:
    """移除控制台颜色控制符。"""
    return re.sub(r"\x1b\[[0-9;]*m", "", value)
