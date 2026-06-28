from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.platform_detect import detect_platform
from app.core.ytdlp_update import prepare_ytdlp_runtime
from app.data.history_manager import append_history
from app.data.settings_manager import initialize_environment, settings_path
from app.utils.app_logger import setup_logging
from app.utils.path_utils import ffmpeg_executable, project_root, resolve_download_dir
from app.utils.text_utils import normalize_urls, strip_ansi
from app.utils.yt_dlp_utils import build_cookie_options
from app.version import APP_NAME, APP_VERSION

SUPPORTED_MODES = ("video", "audio", "subtitle", "description")
SUPPORTED_COOKIE_BROWSERS = ("edge", "chrome", "firefox", "brave", "vivaldi", "opera", "chromium", "whale", "safari")


def configure_console() -> None:
    """尽量避免 Windows 控制台中文乱码。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="DownEase",
        description="DownEase V1.5 命令行下载工具。",
    )
    parser.add_argument("urls", nargs="*", help="视频链接，支持一次传入多个。")
    parser.add_argument(
        "--mode",
        choices=SUPPORTED_MODES,
        default=None,
        help="处理模式：video 视频，audio 音频，subtitle 仅字幕，description 仅简介。",
    )
    parser.add_argument(
        "--download-dir",
        default=None,
        help="下载目录。相对路径按 DownEase 可写数据目录解析。",
    )
    cookie_group = parser.add_mutually_exclusive_group()
    cookie_group.add_argument(
        "--cookies",
        default=None,
        help="Netscape cookies.txt 文件路径，用于需要登录态的平台内容。",
    )
    cookie_group.add_argument(
        "--cookies-from-browser",
        choices=SUPPORTED_COOKIE_BROWSERS,
        default=None,
        metavar="BROWSER",
        help="从浏览器读取 Cookie，支持：edge、chrome、firefox、brave、vivaldi、opera、chromium、whale、safari。",
    )
    parser.add_argument(
        "--browser-profile",
        default=None,
        help="配合 --cookies-from-browser 使用，指定浏览器 Profile 名称或路径。",
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {APP_VERSION}")
    return parser


def read_urls_from_stdin() -> list[str]:
    print("请输入视频链接，每行一个。输入空行后开始处理：")
    lines: list[str] = []
    while True:
        try:
            line = input("> ")
        except EOFError:
            break
        if not line.strip():
            break
        lines.append(line)
    return lines


def print_environment_notice() -> None:
    if not ffmpeg_executable().exists():
        print("提示：未找到 bin/ffmpeg.exe，部分视频合并或音频转换可能失败。")


def resolve_cookie_file(value: str) -> Path:
    """解析 cookies.txt 路径，支持相对项目根目录。"""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = project_root() / path
    return path


def make_cookie_options(args: argparse.Namespace) -> tuple[dict[str, Any], str]:
    """根据命令行参数生成 cookie 设置和显示文本。"""
    if args.browser_profile and not args.cookies_from_browser:
        raise ValueError("--browser-profile 需要和 --cookies-from-browser 一起使用。")

    if args.cookies:
        cookie_file = resolve_cookie_file(args.cookies)
        if not cookie_file.is_file():
            raise FileNotFoundError(f"未找到 cookies 文件：{cookie_file}")
        return build_cookie_options(cookie_file=cookie_file), f"cookies 文件：{cookie_file}"

    if args.cookies_from_browser:
        browser = str(args.cookies_from_browser).lower()
        profile = str(args.browser_profile).strip() if args.browser_profile else None
        label = f"浏览器 Cookie：{browser}"
        if profile:
            label += f" / Profile：{profile}"
        return build_cookie_options(browser=browser, browser_profile=profile), label

    return {}, ""


def progress_printer(data: dict[str, Any]) -> None:
    status = data.get("status")
    if status == "downloading":
        percent = strip_ansi(str(data.get("_percent_str", ""))).strip()
        speed = strip_ansi(str(data.get("_speed_str", ""))).strip()
        eta = strip_ansi(str(data.get("_eta_str", ""))).strip()
        message = "下载中"
        if percent:
            message += f" {percent}"
        if speed:
            message += f" | {speed}"
        if eta:
            message += f" | 剩余 {eta}"
        print(f"\r{message}", end="", flush=True)
    elif status == "finished":
        print("\n正在处理文件...")


def make_history_record(
    url: str,
    info: dict[str, Any] | None,
    mode: str,
    result: dict[str, str],
) -> dict[str, Any]:
    return {
        "url": url,
        "title": (info or {}).get("title", ""),
        "platform": (info or {}).get("platform") or detect_platform(url),
        "mode": mode,
        "quality": result.get("quality", ""),
        "save_path": result.get("save_path", ""),
        "download_time": datetime.now().isoformat(timespec="seconds"),
        "status": result.get("status", ""),
        "error": result.get("error", ""),
    }


def handle_one_url(
    url: str,
    index: int,
    total: int,
    mode: str,
    download_dir: Path,
    settings: dict[str, Any],
    cookie_options: dict[str, Any],
) -> None:
    from app.core.downloader import download_url
    from app.core.parser import ParseError, parse_video_info

    platform = detect_platform(url)
    print(f"\n[{index}/{total}] 平台：{platform} | 链接：{url}")

    info: dict[str, Any] | None = None
    try:
        info = parse_video_info(url, cookie_options)
        print(f"解析成功：{info.get('title') or '未命名'}")
        if info.get("author"):
            print(f"作者：{info['author']}")
        if info.get("duration"):
            print(f"时长：{info['duration']} 秒")
    except ParseError as error:
        result = {"status": "failed", "quality": "", "save_path": str(download_dir), "error": str(error)}
        append_history(make_history_record(url, info, mode, result))
        print(f"解析失败：{error}")
        return

    if mode == "subtitle" and not info.get("has_subtitle"):
        result = {"status": "skipped", "quality": "subtitle", "save_path": str(download_dir), "error": "平台未提供字幕。"}
        append_history(make_history_record(url, info, mode, result))
        print("跳过：平台未提供字幕。")
        return

    if mode == "description" and not info.get("has_description"):
        result = {"status": "skipped", "quality": "description", "save_path": str(download_dir), "error": "平台未提供简介。"}
        append_history(make_history_record(url, info, mode, result))
        print("跳过：平台未提供简介。")
        return

    print(f"开始处理：{mode}")
    result = download_url(url, mode, download_dir, settings, progress_printer, cookie_options, info)
    append_history(make_history_record(url, info, mode, result))

    if result["status"] == "success":
        print(f"完成：{result['save_path']}")
    else:
        print(f"失败：{result['error']}")


def main() -> int:
    configure_console()
    setup_logging()
    args = build_parser().parse_args()

    settings = initialize_environment()
    update_result = prepare_ytdlp_runtime(bool(settings.get("auto_update_ytdlp", True)))
    if update_result.message:
        print(update_result.message)
    print_environment_notice()
    try:
        cookie_options, cookie_label = make_cookie_options(args)
    except (FileNotFoundError, ValueError) as error:
        print(str(error))
        return 2

    mode = args.mode or str(settings.get("default_mode", "video"))
    if mode not in SUPPORTED_MODES:
        print(f"配置中的默认模式无效：{mode}，已改用 video。")
        mode = "video"

    raw_urls = args.urls if args.urls else read_urls_from_stdin()
    urls = normalize_urls(raw_urls)
    if not urls:
        print("没有可处理的链接。")
        print(f"配置文件位置：{settings_path()}")
        return 0

    download_dir = resolve_download_dir(args.download_dir or str(settings.get("download_dir", "downloads")))
    download_dir.mkdir(parents=True, exist_ok=True)

    print(f"{APP_NAME} {APP_VERSION} CLI | 模式：{mode} | 保存目录：{download_dir}")
    if cookie_label:
        print(f"已启用登录态：{cookie_label}")
    print(f"待处理链接：{len(urls)} 个")

    for index, url in enumerate(urls, start=1):
        handle_one_url(url, index, len(urls), mode, download_dir, settings, cookie_options)

    print("\n全部处理完成。")
    return 0
