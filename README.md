# DownEase

DownEase is a local command-line video download validator built with Python, yt-dlp, and FFmpeg.

V0 focuses on verifying the core download flow before adding a desktop UI.

## Features

- Parse and download public video links.
- Supports basic platform detection for YouTube, Bilibili, Douyin, and TikTok.
- Download video, audio-only, subtitles-only, or description-only.
- Save settings to `config/settings.json`.
- Save local history to `config/history.json`.
- Supports cookies through `--cookies` or `--cookies-from-browser` for authorized logged-in content.

## Setup

Create a virtual environment and install dependencies:

```powershell
cd D:\DownEase
& 'D:\Program Files\Python313\python.exe' -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Download a Windows FFmpeg build and place these files under `bin/`:

```text
bin/ffmpeg.exe
bin/ffprobe.exe
```

The FFmpeg binaries are intentionally not committed because they are large release artifacts.

## Usage

Download video:

```powershell
.\.venv\Scripts\python.exe main.py --mode video "https://example.com/video"
```

Download audio:

```powershell
.\.venv\Scripts\python.exe main.py --mode audio "https://example.com/video"
```

Use Firefox cookies:

```powershell
.\.venv\Scripts\python.exe main.py --cookies-from-browser firefox --mode video "https://www.bilibili.com/video/BVxxxx/"
```

Use an exported Netscape cookies file:

```powershell
.\.venv\Scripts\python.exe main.py --cookies ".\cookies.txt" --mode video "https://www.bilibili.com/video/BVxxxx/"
```

## Scope

DownEase V0 is for local, authorized testing. It does not implement account systems, cloud downloading, DRM bypassing, paid-content circumvention, or platform restriction cracking.
