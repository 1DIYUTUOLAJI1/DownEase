from __future__ import annotations

from urllib.parse import urlparse


def detect_platform(url: str) -> str:
    """根据域名简单识别目标平台。"""
    value = url.strip()
    if "://" not in value:
        value = f"https://{value}"

    host = urlparse(value).netloc.lower()
    if not host:
        return "unknown"

    if "youtube.com" in host or "youtu.be" in host:
        return "YouTube"
    if "bilibili.com" in host or "b23.tv" in host:
        return "Bilibili"
    if "douyin.com" in host or "iesdouyin.com" in host:
        return "Douyin"
    if "tiktok.com" in host:
        return "TikTok"
    return "unknown"
