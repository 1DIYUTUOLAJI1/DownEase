from __future__ import annotations

import json
import urllib.parse
import urllib.request
import urllib.error
from dataclasses import dataclass

from app.core.ytdlp_update import compare_versions
from app.i18n import tr
from app.version import APP_VERSION

GITHUB_REPO = "1DIYUTUOLAJI1/DownEase"
GITHUB_LATEST_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases"


@dataclass(frozen=True)
class AppUpdateResult:
    current_version: str = APP_VERSION
    latest_version: str = ""
    release_url: str = GITHUB_RELEASES_URL
    update_available: bool = False
    checked: bool = False
    skipped: bool = False
    error: str = ""

    @property
    def message(self) -> str:
        if self.skipped:
            return tr("已跳过 DownEase 更新检查。")
        if self.error:
            return f"{tr('DownEase 更新检查失败')}: {self.error}"
        if self.update_available:
            return f"{tr('发现 DownEase 新版本')}: {self.current_version} -> {self.latest_version}"
        if self.checked and self.latest_version:
            return f"{tr('DownEase 已是最新版本')}: {self.current_version}"
        return tr("DownEase 更新状态未知。")


def check_app_update(timeout: float = 8.0) -> AppUpdateResult:
    latest_version, release_url = fetch_latest_release(timeout=timeout)
    update_available = compare_versions(APP_VERSION, latest_version) < 0
    return AppUpdateResult(
        current_version=APP_VERSION,
        latest_version=latest_version,
        release_url=release_url,
        update_available=update_available,
        checked=True,
    )


def safe_check_app_update(enabled: bool = True, timeout: float = 8.0) -> AppUpdateResult:
    if not enabled:
        return AppUpdateResult(skipped=True)
    try:
        return check_app_update(timeout=timeout)
    except Exception as error:
        return AppUpdateResult(checked=True, error=str(error))


def fetch_latest_release(timeout: float = 8.0) -> tuple[str, str]:
    try:
        return _fetch_latest_release_from_api(timeout)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        try:
            return _fetch_latest_release_from_latest_url(timeout)
        except Exception as fallback_error:
            raise RuntimeError("GitHub Release 不可访问，请确认仓库和 Release 是公开的。") from fallback_error


def _fetch_latest_release_from_api(timeout: float = 8.0) -> tuple[str, str]:
    request = urllib.request.Request(
        GITHUB_LATEST_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "DownEase",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))

    tag_name = str(payload.get("tag_name") or payload.get("name") or "").strip()
    latest_version = tag_name.lstrip("v")
    release_url = str(payload.get("html_url") or _release_url_for_tag(tag_name) or GITHUB_RELEASES_URL)
    if not latest_version:
        raise RuntimeError("GitHub 没有返回 DownEase 最新版本号。")
    return latest_version, release_url


def _fetch_latest_release_from_latest_url(timeout: float = 8.0) -> tuple[str, str]:
    latest_url = f"{GITHUB_RELEASES_URL}/latest"
    request = urllib.request.Request(latest_url, headers={"User-Agent": "DownEase"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        final_url = response.geturl()
    marker = "/releases/tag/"
    if marker not in final_url:
        raise RuntimeError("GitHub 没有跳转到最新 Release。")
    tag_name = urllib.parse.unquote(final_url.rsplit(marker, 1)[1].strip("/"))
    latest_version = tag_name.lstrip("v")
    if not latest_version:
        raise RuntimeError("GitHub 没有返回 DownEase 最新版本号。")
    return latest_version, final_url


def _release_url_for_tag(tag_name: str) -> str:
    if not tag_name:
        return GITHUB_RELEASES_URL
    return f"{GITHUB_RELEASES_URL}/tag/{urllib.parse.quote(tag_name)}"
