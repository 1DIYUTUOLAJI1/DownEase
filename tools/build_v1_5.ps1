param(
    [string]$Version = "1.5.2",
    [switch]$SkipBuild,
    [switch]$SkipZip
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$BinDir = Join-Path $Root "bin"
$DistDir = Join-Path $Root "dist\DownEase"
$ReleaseDir = Join-Path $Root "release"
$ZipPath = Join-Path $ReleaseDir "DownEase_v$Version`_windows.zip"
$GuideName = [string]::Join("", @([char]20351, [char]29992, [char]35828, [char]26126, [char]46, [char]116, [char]120, [char]116))
$GuidePath = Join-Path $Root $GuideName

function Compress-WithRetry {
    param(
        [string]$Source,
        [string]$Destination
    )

    $lastError = $null
    for ($attempt = 1; $attempt -le 5; $attempt++) {
        try {
            if (Test-Path -LiteralPath $Destination) {
                Remove-Item -LiteralPath $Destination -Force
            }
            Compress-Archive -Path $Source -DestinationPath $Destination -Force
            return
        }
        catch {
            $lastError = $_
            Write-Host "Zip attempt $attempt failed; retrying..."
            Start-Sleep -Seconds 3
        }
    }

    throw $lastError
}

if (-not (Test-Path -LiteralPath $Python)) {
    $Python = "python"
}

New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

$Ffmpeg = Join-Path $BinDir "ffmpeg.exe"
$Ffprobe = Join-Path $BinDir "ffprobe.exe"
$YtDlp = Join-Path $BinDir "yt-dlp.exe"

if (-not (Test-Path -LiteralPath $Ffmpeg)) {
    throw "Missing bin/ffmpeg.exe. Put the FFmpeg Windows static binary in bin first."
}

if (-not (Test-Path -LiteralPath $Ffprobe)) {
    throw "Missing bin/ffprobe.exe. Put the FFmpeg Windows static binary in bin first."
}

if (-not (Test-Path -LiteralPath $YtDlp)) {
    Write-Host "Downloading yt-dlp.exe..."
    Invoke-WebRequest `
        -Uri "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe" `
        -OutFile $YtDlp
}

Write-Host "Installing/updating PyInstaller..."
& $Python -m pip install --upgrade pyinstaller

if (-not $SkipBuild) {
    Push-Location $Root
    try {
        Write-Host "Building DownEase with PyInstaller..."
        & $Python -m PyInstaller `
            --noconfirm `
            --clean `
            --noconsole `
            --onedir `
            --name DownEase `
            --add-data "DownEase.png;." `
            --hidden-import PySide6.QtWebEngineCore `
            --hidden-import PySide6.QtWebEngineWidgets `
            --collect-all yt_dlp `
            main.py
    }
    finally {
        Pop-Location
    }
}

if (-not (Test-Path -LiteralPath $DistDir)) {
    throw "Build output directory was not found: $DistDir"
}

Write-Host "Preparing release directory..."
New-Item -ItemType Directory -Force -Path (Join-Path $DistDir "bin") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DistDir "config") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DistDir "downloads") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DistDir "logs") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DistDir "cookies") | Out-Null

Copy-Item -LiteralPath $Ffmpeg -Destination (Join-Path $DistDir "bin\ffmpeg.exe") -Force
Copy-Item -LiteralPath $Ffprobe -Destination (Join-Path $DistDir "bin\ffprobe.exe") -Force
Copy-Item -LiteralPath $YtDlp -Destination (Join-Path $DistDir "bin\yt-dlp.exe") -Force
Copy-Item -LiteralPath (Join-Path $Root "README.md") -Destination (Join-Path $DistDir "README.md") -Force
Copy-Item -LiteralPath $GuidePath -Destination (Join-Path $DistDir $GuideName) -Force
Copy-Item -LiteralPath (Join-Path $Root "DownEase.png") -Destination (Join-Path $DistDir "DownEase.png") -Force

$DefaultSettings = @{
    download_dir = "downloads"
    default_mode = "video"
    default_quality = "best"
    default_video_codec = "h264"
    default_audio_codec = "aac"
    default_video_format = "mp4"
    default_audio_format = "m4a"
    default_cookie_mode = "none"
    default_cookie_platform = "douyin"
    default_cookie_file = ""
    default_cookie_profile = ""
    language = "zh_CN"
    auto_update_ytdlp = $true
    check_app_updates = $true
    save_subtitle = $true
    save_description = $true
    show_detailed_logs = $true
}

($DefaultSettings | ConvertTo-Json -Depth 4) | Set-Content -LiteralPath (Join-Path $DistDir "config\settings.json") -Encoding UTF8
"[]" | Set-Content -LiteralPath (Join-Path $DistDir "config\history.json") -Encoding UTF8

if (-not $SkipZip) {
    Write-Host "Creating zip: $ZipPath"
    Compress-WithRetry -Source $DistDir -Destination $ZipPath
}

Write-Host "Release directory: $DistDir"
if (-not $SkipZip) {
    Write-Host "Release zip: $ZipPath"
}
