from __future__ import annotations

from dataclasses import dataclass

from app.utils.path_utils import ffmpeg_executable, ffprobe_executable, ytdlp_executable


@dataclass(frozen=True)
class DependencyStatus:
    name: str
    ok: bool
    message: str
    required: bool = False


def check_runtime_dependencies() -> list[DependencyStatus]:
    statuses = [
        DependencyStatus(
            "FFmpeg",
            ffmpeg_executable().is_file(),
            "缺少 bin/ffmpeg.exe，部分视频无法合并，音频提取也可能失败。",
            required=False,
        ),
        DependencyStatus(
            "FFprobe",
            ffprobe_executable().is_file(),
            "缺少 bin/ffprobe.exe，部分媒体信息检测可能失败。",
            required=False,
        ),
        DependencyStatus(
            "yt-dlp.exe",
            ytdlp_executable().is_file(),
            "缺少 bin/yt-dlp.exe。当前程序仍会使用内置 Python 模块下载，但发布包建议携带该文件，方便后续替换更新。",
            required=False,
        ),
    ]

    try:
        import yt_dlp  # noqa: F401
    except Exception:
        statuses.append(
            DependencyStatus(
                "yt-dlp",
                False,
                "缺少 yt-dlp Python 模块，程序无法解析或下载视频。",
                required=True,
            )
        )
    else:
        statuses.append(
            DependencyStatus(
                "yt-dlp",
                True,
                "yt-dlp Python 模块可用。",
                required=True,
            )
        )

    return statuses


def missing_dependency_messages(statuses: list[DependencyStatus]) -> list[str]:
    return [item.message for item in statuses if not item.ok]
