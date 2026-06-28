# DownEase

DownEase 是一个本地视频下载工具，基于 Python、PySide6、yt-dlp 和 FFmpeg 开发。当前版本为 **v1.5.2 可分享测试版**，重点从“开发机可运行”推进到“解压后可直接给朋友试用”。

## 功能

- 支持 YouTube、Bilibili、抖音、TikTok 链接识别。
- 支持视频下载、仅音频下载、仅字幕保存、仅简介保存。
- 支持清晰度、视频格式、视频编码、音频格式、音频编码选择。
- 解析成功后会根据平台返回的格式刷新可选项。
- 默认优先使用 Windows 兼容的 MP4 + H.264 + M4A + AAC。
- 支持抖音原生解析实验路径，并在可用时直接下载无水印视频源。
- 抖音清晰度会按远程视频实际分辨率探测结果显示，避免标称清晰度和实际文件不一致。
- 支持图形化界面内置浏览器半自动获取 Cookie，并合并到 `cookies/merged.txt`。
- 支持下载历史窗口、设置窗口、打开下载文件夹。
- 支持中英文界面切换和右下角齿轮设置入口。
- 支持运行日志 `logs/app.log`，便于排查朋友电脑上的问题。
- 支持检查 DownEase 应用新版本，并打开 GitHub Release 下载页面。
- 支持启动时自动检查并更新 yt-dlp，以适配视频网站规则变化。
- 支持程序目录不可写时自动改用 `%LOCALAPPDATA%\DownEase` 保存配置、历史、日志、Cookie 和下载目录。

## 当前边界

DownEase 当前用于本地、授权范围内的下载验证和个人 NAS 靶场测试。

当前不实现账号系统、云端下载、DownEase 应用本体自动更新、安装器、安卓端、网页版、DRM 绕过、付费内容绕过、私密内容破解或平台限制绕过。

## 开发环境运行

```powershell
cd D:\DownEase
& 'D:\Program Files\Python313\python.exe' -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

命令行模式仍可使用：

```powershell
.\.venv\Scripts\python.exe main.py --mode video "https://example.com/video"
.\.venv\Scripts\python.exe main.py --mode audio "https://example.com/video"
```

## FFmpeg

开发环境和发布包都建议提供：

```text
bin/ffmpeg.exe
bin/ffprobe.exe
```

FFmpeg 文件体积较大，不提交到 GitHub 仓库。缺少 FFmpeg 时，部分视频合并、音频提取或格式转换可能失败。

## yt-dlp 更新

DownEase 默认在启动时联网检查 yt-dlp 最新版本。如果本地版本落后，会自动下载最新 yt-dlp Python 包到本机数据目录，并优先使用更新后的版本。

如果程序目录可写，也会尝试同步更新 `bin/yt-dlp.exe`。该 exe 主要用于发布包维护；DownEase 的解析和下载核心使用的是 Python 模块版本。

如需关闭自动检查，可在设置中取消勾选“自动更新 yt-dlp”。

## DownEase 更新

DownEase 默认在启动后检查 GitHub Releases 是否有新版本。如果发现新版，会提示用户打开下载页面。

DownEase 当前不会自动替换正在运行的 `DownEase.exe`。应用本体更新仍需要用户下载新版压缩包并解压使用，这样更稳定，也更少触发杀毒软件误报。

## Cookie

图形化界面支持以下登录态方式：

- 不使用 Cookie。
- 使用内置 Cookie。
- 从 Edge / Chrome / Firefox 等浏览器读取 Cookie。
- 选择 Netscape 格式的 `cookies.txt`。

内置 Cookie 会保存在本地 `cookies/` 目录，该目录已被 `.gitignore` 忽略，不会上传到 GitHub。请不要把 Cookie 文件发给别人。

抖音会优先使用 DownEase 原生解析实验路径；如果该路径失败，会回退到 yt-dlp。若仍提示 fresh cookies，通常不是 Cookie 文件没有写入，而是当前可用解析路径暂时没有通过平台网页接口风控。后续计划见：

```text
docs/douyin-native-parser-todo.md
```

## 打包 V1.5.2

使用 PowerShell：

```powershell
cd D:\DownEase
.\tools\build_v1_5.ps1
```

构建脚本会：

- 安装或更新 PyInstaller。
- 下载 `bin/yt-dlp.exe`。
- 检查 `bin/ffmpeg.exe` 和 `bin/ffprobe.exe`。
- 使用 PyInstaller onedir 模式构建 `dist/DownEase/DownEase.exe`。
- 复制 `bin/`、`README.md`、`使用说明.txt`、`DownEase.png`。
- 生成 `release/DownEase_v1.5.2_windows.zip`。

## 发布包使用方式

1. 解压 `DownEase_v1.5.2_windows.zip`。
2. 双击 `DownEase.exe`。
3. 粘贴公开视频链接。
4. 点击解析。
5. 确认下载选项。
6. 点击开始下载。

不要直接在压缩包里运行程序，必须先解压。

## 常见问题

- 打不开程序：确认已完整解压，杀毒软件没有隔离 exe。
- 下载失败：先更新 yt-dlp，或降低清晰度，或尝试不使用 Cookie。
- Bilibili 412：通常需要登录态 Cookie，建议使用 Firefox 或导出的 `cookies.txt`。
- YouTube 403：可能是平台风控变化，尝试不使用 Cookie、降低清晰度或更新 yt-dlp。
- 抖音 fresh cookies：先尝试当前版本的抖音原生解析路径；如果仍失败，说明当前链接或平台风控暂时无法通过现有路径处理。
- 文件无法播放：优先选择 MP4、H.264、M4A、AAC；AV1/HEVC/Opus 可能在部分 Windows 环境无法直接播放。

## 免责声明

本工具仅用于下载用户有权访问的公开视频或个人 NAS 靶场验证内容。用户的一切操作与开发者无关，请自行遵守相关平台条款、版权规则和当地法律法规。
