from __future__ import annotations

from pathlib import Path
from typing import Any


class QuietYtdlpLogger:
    """阻止 yt-dlp 把英文错误直接输出到控制台。"""

    def debug(self, message: str) -> None:
        pass

    def info(self, message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        pass

    def error(self, message: str) -> None:
        pass


def build_cookie_options(
    cookie_file: Path | None = None,
    browser: str | None = None,
    browser_profile: str | None = None,
) -> dict[str, Any]:
    """生成 yt-dlp cookie 参数。"""
    options: dict[str, Any] = {}
    if cookie_file:
        options["cookiefile"] = str(cookie_file)
    if browser:
        # yt-dlp 的 Python API 使用四元组：浏览器、profile、keyring、container。
        options["cookiesfrombrowser"] = (browser, browser_profile, None, None)
    return options
