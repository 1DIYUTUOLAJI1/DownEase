# DownEase 抖音原生解析实验版待办计划

## 背景

当前 DownEase 的抖音下载仍主要依赖 yt-dlp。即使已经通过内置浏览器保存 Cookie，部分抖音链接仍会返回 `Fresh cookies`，原因可能不是 Cookie 文件没有生效，而是 yt-dlp 当前没有通过抖音网页接口所需的风控参数或签名校验。

参考项目：

- https://github.com/JoeanAmier/TikTokDownloader

该项目的思路不是把 Cookie 交给 yt-dlp，而是基于 HTTPX 自己请求抖音网页接口，并在请求中维护 Cookie、`msToken`、`ttwid`、`a_bogus` 等参数。

## 目标

新增一个 DownEase 内部的抖音原生解析实验模块，用于解决公开视频链接在 yt-dlp 路径下频繁出现 `Fresh cookies` 的问题。

本阶段只做最小可验证版本：

- 支持单个抖音公开视频链接解析。
- 支持抖音分享文本中的短链提取。
- 支持 `www.douyin.com/video/<aweme_id>`。
- 支持包含 `modal_id=<aweme_id>` 的链接。
- 只下载视频媒体文件。
- 优先选择 MP4 / H.264，尽量避开 HEVC/H.265。
- 失败时回退到现有 yt-dlp 流程。

## 不做范围

- 不实现会员、付费、DRM、私密内容下载。
- 不实现绕过登录限制。
- 不实现账号主页、收藏、喜欢、合集批量下载。
- 不实现评论、热榜、搜索、直播、图集采集。
- 不直接复制第三方 GPL 项目源码；只参考公开流程并自行实现。

## 技术路线

1. 新增抖音链接提取模块。
   - 从任意文本中提取 URL。
   - 跟随 `v.douyin.com` 短链跳转。
   - 从标准链接中提取 19 位作品 ID。
   - 支持 `modal_id` 参数提取。

2. 新增 Cookie 读取模块。
   - 从 `cookies/merged.txt` 中读取抖音相关 Cookie。
   - 转换为 HTTP 请求头使用的 `Cookie: key=value; ...` 格式。
   - 检查关键 Cookie 名称：`odin_tt`、`sessionid_ss`、`ttwid`、`msToken`。
   - 只记录 Cookie 名称状态，不记录 Cookie 值。

3. 新增参数补全逻辑。
   - 缺少 `ttwid` 时尝试请求字节系接口生成。
   - 缺少 `msToken` 时尝试请求 mssdk 接口生成。
   - 将生成参数追加到 Cookie 请求头中。

4. 新增 `a_bogus` 签名生成。
   - 根据抖音网页接口参数和 User-Agent 生成签名。
   - 签名逻辑独立封装，便于后续维护。
   - 若签名失效，应返回清晰错误，不影响其他平台。

5. 请求抖音作品详情接口。
   - 请求 `https://www.douyin.com/aweme/v1/web/aweme/detail/`。
   - 参数包含 `aweme_id`、浏览器环境参数、`msToken` 和 `a_bogus`。
   - 解析返回 JSON 的 `aweme_detail`。

6. 提取下载地址。
   - 解析标题、作者、封面、描述、发布时间。
   - 从视频码率列表中选择合适视频流。
   - 优先选择 H.264 / MP4。
   - 避免默认选择 HEVC/H.265，减少 Windows 播放兼容问题。

7. 下载与历史记录。
   - 复用 DownEase 现有文件名清理、保存路径、历史 JSON 逻辑。
   - 失败时记录明确原因。
   - 不在日志中输出 Cookie 或签名敏感值。

8. GUI 集成。
   - 增加设置项：抖音解析方式。
   - 选项：`自动`、`yt-dlp`、`原生实验`。
   - 默认 `自动`：先尝试原生实验，失败后回退 yt-dlp。
   - 日志显示当前使用的解析方式。

## 验收标准

- 输入抖音分享文本，程序能提取正确作品 ID。
- 输入 `v.douyin.com` 短链，程序能跟随跳转并解析。
- 使用已保存的内置 Cookie 时，不再只依赖 yt-dlp 的抖音解析。
- 对公开视频能解析标题和下载地址。
- 下载的视频文件可播放。
- 日志不包含 Cookie 值、签名值、完整敏感请求头。
- 原有 YouTube、Bilibili、TikTok、通用 yt-dlp 流程不受影响。

## 风险

- 抖音网页接口参数和签名规则可能变化，需要持续维护。
- `a_bogus` 是高变化点，可能导致实验模块阶段性失效。
- 参考项目为 GPL-3.0，DownEase 不应直接复制其源码，避免许可风险。
- 该模块只用于用户有权访问的公开视频和个人 NAS 靶场验证场景。

## 优先级

1. 链接提取和短链跳转。
2. Cookie 读取和关键项检测。
3. `msToken` / `ttwid` 自动补全。
4. 抖音详情接口最小请求。
5. H.264 / MP4 视频地址选择。
6. 文件下载和历史记录接入。
7. GUI 解析方式选项。
8. 错误提示和回退策略完善。
