from __future__ import annotations

from typing import Any

DEFAULT_LANGUAGE = "zh_CN"

LANGUAGE_OPTIONS = [
    ("简体中文", "zh_CN"),
    ("English", "en_US"),
]

_language = DEFAULT_LANGUAGE

_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en_US": {
        "每行一个视频链接，也可以粘贴包含链接的整行文本": "One video link per line, or paste full text containing links",
        "视频": "Video",
        "音频": "Audio",
        "仅字幕": "Subtitles only",
        "仅简介": "Description only",
        "字幕": "Subtitles",
        "简介": "Description",
        "保存字幕": "Save subtitles",
        "保存简介": "Save description",
        "选择文件夹": "Choose Folder",
        "不使用": "None",
        "使用内置 Cookie": "Use Managed Cookie",
        "Chromium / 国产Chrome内核": "Chromium / Chrome-compatible",
        "cookies.txt 路径，仅选择 cookies.txt 时使用": "cookies.txt path, only used in cookies.txt mode",
        "Profile，可留空；国产浏览器可填用户数据目录": "Profile, optional; Chrome-compatible browsers can use a user data directory",
        "获取 Cookie": "Get Cookie",
        "选择 Cookie 文件": "Choose Cookie File",
        "解析链接": "Parse Links",
        "开始下载": "Start Download",
        "清空列表": "Clear List",
        "打开下载文件夹": "Open Download Folder",
        "历史记录": "History",
        "设置": "Settings",
        "打开设置和语言": "Open Settings and Language",
        "关于": "About",
        "链接输入": "Links",
        "下载选项": "Download Options",
        "下载类型": "Type",
        "清晰度": "Quality",
        "视频格式": "V. Format",
        "视频编码": "V. Codec",
        "音频格式": "A. Format",
        "音频编码": "A. Codec",
        "保存路径": "Folder",
        "登录态": "Login",
        "Cookie 平台": "Platform",
        "平台": "Platform",
        "标题": "Title",
        "类型": "Type",
        "进度": "Progress",
        "状态": "Status",
        "下载时间": "Download Time",
        "等待": "Waiting",
        "解析中": "Parsing",
        "可下载": "Ready",
        "下载中": "Downloading",
        "完成": "Done",
        "失败": "Failed",
        "跳过": "Skipped",
        "刷新": "Refresh",
        "打开文件夹": "Open Folder",
        "清空历史": "Clear History",
        "关闭": "Close",
        "请先选择一条历史记录。": "Select a history record first.",
        "保存路径不存在，可能文件已经被移动或删除。": "The saved path does not exist. The file may have been moved or deleted.",
        "确定要清空下载历史吗？文件本身不会被删除。": "Clear download history? Files will not be deleted.",
        "默认保存目录": "Default Download Folder",
        "默认下载类型": "Default Download Type",
        "默认清晰度": "Default Quality",
        "默认视频格式": "Default Video Format",
        "默认视频编码": "Default Video Codec",
        "默认音频格式": "Default Audio Format",
        "默认音频编码": "Default Audio Codec",
        "界面语言": "Interface Language",
        "默认保存字幕": "Save subtitles by default",
        "默认保存简介": "Save description by default",
        "显示详细日志": "Show detailed logs",
        "自动更新 yt-dlp": "Auto-update yt-dlp",
        "立即检查更新": "Check Now",
        "正在检查 yt-dlp 更新...": "Checking yt-dlp update...",
        "当前 yt-dlp": "Current yt-dlp",
        "手动更新进行中，请稍候。": "Manual update is running. Please wait.",
        "检查 DownEase 新版本": "Check for DownEase updates",
        "检查 DownEase 更新": "Check DownEase Update",
        "正在检查 DownEase 更新...": "Checking DownEase update...",
        "打开发布页": "Open Release Page",
        "发现 DownEase 新版本": "New DownEase version available",
        "DownEase 已是最新版本": "DownEase is up to date",
        "DownEase 更新检查失败": "DownEase update check failed",
        "DownEase 更新状态未知。": "DownEase update status is unknown.",
        "已跳过 DownEase 更新检查。": "Skipped DownEase update check.",
        "发现新版本，是否打开下载页面？": "A new version is available. Open the download page?",
        "检查更新进行中，请稍候。": "Update check is running. Please wait.",
        "选择默认下载文件夹": "Choose Default Download Folder",
        "保存": "Save",
        "取消": "Cancel",
        "使用内置 Cookie 时此处不用填": "Leave empty when using managed Cookie",
        "选择 cookies.txt 时此处不用填": "Leave empty when using cookies.txt",
        "cookies.txt 路径": "cookies.txt path",
        "可填国产浏览器 User Data 或 Profile 路径": "User Data or Profile path for Chrome-compatible browsers",
        "未使用登录态": "No login state",
        "浏览器 Profile，可留空": "Browser profile, optional",
        "选择下载文件夹": "Choose Download Folder",
        "选择 cookies.txt": "Choose cookies.txt",
        "任务运行中，暂时不能清空列表。": "A task is running. The list cannot be cleared yet.",
        "任务列表已清空": "Task list cleared",
        "设置已保存。": "Settings saved.",
        "语言设置已保存，重启 DownEase 后完全生效。": "Language setting saved. Restart DownEase for it to fully take effect.",
        "语言已切换。": "Language switched.",
        "当前还有任务在运行。": "A task is still running.",
        "请先粘贴视频链接。": "Paste video links first.",
        "没有可下载任务。": "No downloadable tasks.",
        "请先解析链接。": "Parse links first.",
        "解析流程结束": "Parse flow finished",
        "下载流程结束": "Download flow finished",
        "已根据解析结果更新清晰度、视频格式、视频编码、音频格式和音频编码。": "Updated quality, video format, video codec, audio format, and audio codec from parsed formats.",
        "提示：发布包 bin 目录建议保留 ffmpeg.exe、ffprobe.exe 和 yt-dlp.exe。": "Tip: keep ffmpeg.exe, ffprobe.exe, and yt-dlp.exe in the release bin folder.",
        "关于 DownEase": "About DownEase",
        "本工具用于下载用户有权访问的公开视频或个人 NAS 靶场验证内容。": "This tool is for downloading public videos you are allowed to access, or content in your personal NAS test lab.",
        "请遵守对应平台规则和当地法律法规。": "Follow platform rules and local laws.",
        "日志位置": "Log Location",
        "未找到内置 Cookie 文件，请先点击“获取 Cookie”并保存。": "Managed Cookie file not found. Click \"Get Cookie\" and save it first.",
        "未找到 cookies.txt 文件。": "cookies.txt file not found.",
        "内置浏览器不可用": "Built-in browser unavailable",
        "已启动": "started",
        "运行日志": "Log file",
        "开始解析": "Parsing",
        "个链接": "links",
        "开始下载任务": "Downloading",
        "个任务": "tasks",
        "已打开目标链接用于刷新 Cookie": "Opened target link to refresh Cookie",
        "已打开登录页用于获取 Cookie": "login page opened for Cookie collection",
        "已保存": "Saved",
        "条，已更新": "items, updated",
        "获取 Cookie - {platform}": "Get Cookie - {platform}",
        "正在加载页面...": "Loading page...",
        "检测到内置浏览器不支持当前视频编码，页面里的“设备无网络”提示通常不是网络故障。登录状态正常后可以直接保存 Cookie。": "The built-in browser does not support this video codec. A \"device offline\" message on the page is usually not a network issue. If login is valid, you can save Cookie directly.",
        "后退": "Back",
        "打开登录首页": "Open Login Home",
        "打开目标链接": "Open Target Link",
        "保存 Cookie": "Save Cookie",
        "准备加载页面": "Ready to load page",
        "地址": "Address",
        "请在此窗口手动登录。抖音短链建议先打开目标视频并播放几秒，再点击“保存 Cookie”。DownEase 会保存本平台 Cookie 并更新 merged.txt。": "Log in manually in this window. For Douyin short links, open the target video and play it for a few seconds before clicking \"Save Cookie\". DownEase will save this platform Cookie and update merged.txt.",
        "正在打开": "Opening",
        "页面加载完成": "Page loaded",
        "页面加载失败": "Page load failed",
        "可以尝试刷新、打开登录首页，或再次打开目标链接。": "Try refreshing, opening the login home page, or opening the target link again.",
        "正在读取并保存 Cookie...": "Reading and saving Cookie...",
        "保存 Cookie 失败": "Failed to save Cookie",
        "条 Cookie": "Cookie items",
        "已跳过 yt-dlp 自动更新检查。": "Skipped yt-dlp auto-update check.",
        "yt-dlp 自动更新检查失败": "yt-dlp auto-update check failed",
        "并已更新 bin/yt-dlp.exe": "also updated bin/yt-dlp.exe",
        "yt-dlp 已更新": "yt-dlp updated",
        "yt-dlp 已是最新版本": "yt-dlp is up to date",
        "yt-dlp 更新状态未知。": "yt-dlp update status is unknown.",
    }
}

_OPTION_TRANSLATIONS: dict[str, dict[str, dict[str, str]]] = {
    "zh_CN": {
        "quality": {
            "best": "最高",
        },
        "video_format": {
            "auto": "自动",
        },
        "audio_format": {
            "auto": "自动",
        },
        "video_codec": {
            "auto": "自动",
            "h264": "Windows兼容 H.264",
        },
        "audio_codec": {
            "auto": "自动",
        },
        "platform": {
            "douyin": "抖音",
            "bilibili": "Bilibili",
            "youtube": "YouTube",
            "tiktok": "TikTok",
        },
    },
    "en_US": {
        "quality": {
            "best": "Best",
        },
        "video_format": {
            "auto": "Auto",
        },
        "audio_format": {
            "auto": "Auto",
        },
        "video_codec": {
            "auto": "Auto",
            "h264": "Windows Compatible H.264",
        },
        "audio_codec": {
            "auto": "Auto",
        },
        "platform": {
            "douyin": "Douyin",
            "bilibili": "Bilibili",
            "youtube": "YouTube",
            "tiktok": "TikTok",
        },
    }
}


def set_language(language: str | None) -> None:
    global _language
    value = str(language or DEFAULT_LANGUAGE)
    if value not in {code for _, code in LANGUAGE_OPTIONS}:
        value = DEFAULT_LANGUAGE
    _language = value


def current_language() -> str:
    return _language


def language_name(language: str | None = None) -> str:
    value = language or _language
    for label, code in LANGUAGE_OPTIONS:
        if code == value:
            return label
    return "简体中文"


def tr(text: str, **kwargs: Any) -> str:
    translated = _TRANSLATIONS.get(_language, {}).get(text, text)
    if kwargs:
        return translated.format(**kwargs)
    return translated


def option_label(group: str, value: str, fallback: str | None = None) -> str:
    translated = _OPTION_TRANSLATIONS.get(_language, {}).get(group, {}).get(value)
    if translated:
        return translated
    if _language == DEFAULT_LANGUAGE:
        return fallback or value
    if fallback == "自动":
        return "Auto"
    if fallback == "最高":
        return "Best"
    return fallback or value
