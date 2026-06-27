# DownEase

DownEase 是一个本地视频下载工具，基于 Python、PySide6、yt-dlp 和 FFmpeg 开发。

当前版本已经从 V0 命令行验证版推进到 V1 桌面基础版：保留命令行能力，同时新增 Windows 图形化界面。

## 功能

- 支持解析和下载公开视频链接。
- 支持 YouTube、Bilibili、抖音、TikTok 的基础平台识别。
- 支持下载视频、仅下载音频、仅保存字幕、仅保存简介。
- 支持自定义清晰度、视频格式、视频编码、音频格式和音频编码，默认优先使用 Windows 兼容的 MP4 + H.264 + M4A + AAC。
- 图形化界面解析成功后，会自动检测当前视频可用的清晰度、视频格式、视频编码、音频格式和音频编码，并刷新对应下拉框。
- 支持把配置保存到 `config/settings.json`。
- 支持把本地下载历史保存到 `config/history.json`。
- 支持通过 `--cookies` 或 `--cookies-from-browser` 使用授权登录态。
- 支持图形化界面内置浏览器半自动获取 Cookie，并自动合并到本地 `cookies/merged.txt`。
- 支持 PySide6 图形化界面，包含链接输入、任务表格、进度、状态和日志。

## 环境准备

创建虚拟环境并安装依赖：

```powershell
cd D:\DownEase
& 'D:\Program Files\Python313\python.exe' -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

下载 Windows 版 FFmpeg，并把以下文件放到 `bin/` 目录：

```text
bin/ffmpeg.exe
bin/ffprobe.exe
```

FFmpeg 二进制文件体积较大，不会提交到 GitHub 仓库。

## 使用方法

启动图形化界面：

```powershell
.\.venv\Scripts\python.exe main.py
```

显式启动图形化界面：

```powershell
.\.venv\Scripts\python.exe main.py --gui
```

命令行模式仍然可用。只要传入命令行参数，程序会自动进入 CLI 模式。

下载视频：

```powershell
.\.venv\Scripts\python.exe main.py --mode video "https://example.com/video"
```

仅下载音频：

```powershell
.\.venv\Scripts\python.exe main.py --mode audio "https://example.com/video"
```

使用 Firefox 登录态：

```powershell
.\.venv\Scripts\python.exe main.py --cookies-from-browser firefox --mode video "https://www.bilibili.com/video/BVxxxx/"
```

Edge、Chrome、Brave、Vivaldi、Opera 等浏览器也可以在图形界面的“登录态”下拉框中选择。百度浏览器等国产 Chrome 内核浏览器可以尝试选择 `Chromium / 国产Chrome内核`，并在 Profile 栏填写对应的用户数据目录；如果读取失败，建议导出 `cookies.txt`。

使用导出的 Netscape 格式 `cookies.txt`：

```powershell
.\.venv\Scripts\python.exe main.py --cookies ".\cookies.txt" --mode video "https://www.bilibili.com/video/BVxxxx/"
```

抖音 `https://www.douyin.com/jingxuan?modal_id=...` 这类链接会自动转换为视频页。抖音如提示需要 fresh cookies，请先在浏览器打开抖音并确认可正常观看，再选择对应浏览器登录态或重新导出最新 `cookies.txt`。

图形化界面也可以使用“获取 Cookie”按钮打开内置浏览器。用户手动登录后点击“保存 Cookie”，程序会把当前平台 Cookie 保存到 `cookies/<platform>.txt`，并自动更新 `cookies/merged.txt`。这些文件属于敏感本地数据，已被 `.gitignore` 忽略。

## 待办清单

- 增加 Cookie 测试和刷新状态提示，进一步减少手动排查。

## 当前边界

DownEase 当前用于本地、授权范围内的下载验证和个人 NAS 靶场测试。

当前不实现账号系统、云端下载、DRM 绕过、付费内容绕过、私密内容破解或平台限制破解。
