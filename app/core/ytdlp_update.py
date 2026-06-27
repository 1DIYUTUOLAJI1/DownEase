from __future__ import annotations

import json
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.utils.app_logger import get_logger
from app.utils.path_utils import data_root, ytdlp_executable

GITHUB_LATEST_API = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
GITHUB_SOURCE_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.tar.gz"
GITHUB_EXE_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"


@dataclass(frozen=True)
class YtdlpUpdateResult:
    current_version: str = ""
    latest_version: str = ""
    updated: bool = False
    checked: bool = False
    skipped: bool = False
    error: str = ""
    package_path: str = ""
    exe_updated: bool = False

    @property
    def message(self) -> str:
        from app.i18n import tr

        if self.skipped:
            return tr("已跳过 yt-dlp 自动更新检查。")
        if self.error:
            return f"{tr('yt-dlp 自动更新检查失败')}: {self.error}"
        if self.updated:
            suffix = f", {tr('并已更新 bin/yt-dlp.exe')}" if self.exe_updated else ""
            return f"{tr('yt-dlp 已更新')}: {self.current_version or 'unknown'} -> {self.latest_version}{suffix}"
        if self.checked and self.latest_version:
            return f"{tr('yt-dlp 已是最新版本')}: {self.current_version or self.latest_version}"
        return tr("yt-dlp 更新状态未知。")


def updated_ytdlp_parent() -> Path:
    return data_root() / "updates" / "yt-dlp" / "current"


def activate_updated_ytdlp() -> Path | None:
    parent = updated_ytdlp_parent()
    package = parent / "yt_dlp"
    if not (package / "__init__.py").is_file():
        return None
    value = str(parent)
    if value not in sys.path:
        sys.path.insert(0, value)
    return parent


def prepare_ytdlp_runtime(auto_update: bool = True, timeout: float = 8.0) -> YtdlpUpdateResult:
    """Activate local yt-dlp updates and optionally fetch the latest release before yt_dlp is imported by workers."""
    logger = get_logger()
    package_path = activate_updated_ytdlp()
    current_version = imported_ytdlp_version()

    if not auto_update:
        return YtdlpUpdateResult(current_version=current_version, skipped=True, package_path=str(package_path or ""))

    try:
        latest_version = fetch_latest_ytdlp_version(timeout=timeout)
    except Exception as error:
        logger.warning("yt-dlp update check failed: %s", error)
        return YtdlpUpdateResult(
            current_version=current_version,
            checked=True,
            error=str(error),
            package_path=str(package_path or ""),
        )

    if current_version and compare_versions(current_version, latest_version) >= 0:
        return YtdlpUpdateResult(
            current_version=current_version,
            latest_version=latest_version,
            checked=True,
            package_path=str(package_path or ""),
        )

    try:
        target = download_latest_ytdlp_source(timeout=timeout)
        try:
            exe_updated = download_latest_ytdlp_exe(timeout=timeout)
        except Exception as exe_error:
            exe_updated = False
            logger.warning("yt-dlp.exe update failed, Python package update will still be used: %s", exe_error)
        _purge_imported_ytdlp()
        activate_updated_ytdlp()
        new_version = imported_ytdlp_version()
    except Exception as error:
        logger.warning("yt-dlp auto update failed: %s", error)
        return YtdlpUpdateResult(
            current_version=current_version,
            latest_version=latest_version,
            checked=True,
            error=str(error),
            package_path=str(package_path or ""),
        )

    return YtdlpUpdateResult(
        current_version=current_version,
        latest_version=new_version or latest_version,
        updated=True,
        checked=True,
        package_path=str(target),
        exe_updated=exe_updated,
    )


def imported_ytdlp_version() -> str:
    try:
        from yt_dlp.version import __version__
    except Exception:
        return ""
    return str(__version__)


def fetch_latest_ytdlp_version(timeout: float = 8.0) -> str:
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
    version = tag_name.lstrip("v")
    if not version:
        raise RuntimeError("GitHub 没有返回最新版本号。")
    return version


def download_latest_ytdlp_source(timeout: float = 20.0) -> Path:
    updates_root = data_root() / "updates" / "yt-dlp"
    staging = updates_root / "staging"
    current = updated_ytdlp_parent()
    _safe_remove(staging, updates_root)
    staging.mkdir(parents=True, exist_ok=True)

    archive_path = staging / "yt-dlp.tar.gz"
    _download_file(GITHUB_SOURCE_URL, archive_path, timeout=timeout)
    extracted = staging / "extracted"
    extracted.mkdir(parents=True, exist_ok=True)
    _extract_ytdlp_package(archive_path, extracted)

    new_current = updates_root / "current.new"
    _safe_remove(new_current, updates_root)
    shutil.move(str(extracted), str(new_current))
    _safe_remove(current, updates_root)
    shutil.move(str(new_current), str(current))
    _safe_remove(staging, updates_root)
    return current


def download_latest_ytdlp_exe(timeout: float = 20.0) -> bool:
    target = ytdlp_executable()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        probe = target.parent / ".downease_ytdlp_update_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError:
        return False

    with tempfile.NamedTemporaryFile(delete=False, suffix=".exe", dir=target.parent) as temp:
        temp_path = Path(temp.name)
    try:
        _download_file(GITHUB_EXE_URL, temp_path, timeout=timeout)
        temp_path.replace(target)
    finally:
        temp_path.unlink(missing_ok=True)
    return True


def compare_versions(left: str, right: str) -> int:
    left_parts = _version_parts(left)
    right_parts = _version_parts(right)
    length = max(len(left_parts), len(right_parts))
    left_parts.extend([0] * (length - len(left_parts)))
    right_parts.extend([0] * (length - len(right_parts)))
    if left_parts == right_parts:
        return 0
    return 1 if left_parts > right_parts else -1


def _version_parts(value: str) -> list[int]:
    parts = [int(item) for item in re.findall(r"\d+", value)]
    return parts or [0]


def _download_file(url: str, target: Path, timeout: float) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "DownEase"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        with target.open("wb") as output:
            shutil.copyfileobj(response, output)


def _extract_ytdlp_package(archive_path: Path, target_parent: Path) -> None:
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        archive_root = _find_archive_root(members)
        package_prefix = f"{archive_root}/yt_dlp/"
        for member in members:
            name = member.name.replace("\\", "/")
            if not name.startswith(package_prefix):
                continue
            relative = name[len(archive_root) :].lstrip("/")
            if not relative:
                continue
            output_path = (target_parent / relative).resolve()
            if not _is_within(output_path, target_parent.resolve()):
                raise RuntimeError(f"非法压缩包路径：{member.name}")
            if member.isdir():
                output_path.mkdir(parents=True, exist_ok=True)
                continue
            if member.isfile():
                output_path.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    continue
                with source, output_path.open("wb") as output:
                    shutil.copyfileobj(source, output)
    if not (target_parent / "yt_dlp" / "__init__.py").is_file():
        raise RuntimeError("未能从发布包中提取 yt_dlp 模块。")


def _find_archive_root(members: list[tarfile.TarInfo]) -> str:
    for member in members:
        name = member.name.replace("\\", "/")
        marker = "/yt_dlp/__init__.py"
        if name.endswith(marker):
            return name[: -len(marker)]
    raise RuntimeError("yt-dlp 发布包结构不符合预期。")


def _safe_remove(path: Path, allowed_root: Path) -> None:
    if not path.exists():
        return
    resolved = path.resolve()
    allowed = allowed_root.resolve()
    if not _is_within(resolved, allowed):
        raise RuntimeError(f"拒绝删除更新目录之外的路径：{resolved}")
    if resolved.is_dir():
        shutil.rmtree(resolved)
    else:
        resolved.unlink()


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _purge_imported_ytdlp() -> None:
    for name in list(sys.modules):
        if name == "yt_dlp" or name.startswith("yt_dlp."):
            del sys.modules[name]
