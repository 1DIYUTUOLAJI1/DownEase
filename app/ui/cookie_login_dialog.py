from __future__ import annotations

from typing import Any

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtNetwork import QNetworkCookie
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.core.cookie_manager import (
    CookieRecord,
    INTERNAL_BROWSER_USER_AGENT,
    SESSION_COOKIE_EXPIRES,
    platform_browser_profile_dir,
    platform_label,
    platform_login_url,
    save_platform_cookies,
)
from app.i18n import option_label as translated_option_label
from app.i18n import tr
from app.utils.path_utils import app_icon_file


CODEC_COMPAT_SCRIPT = r"""
(() => {
  const unsupportedCodecPattern = /(hev1|hvc1|hevc)/i;

  const hasUnsupportedCodec = (value) => {
    if (!value) {
      return false;
    }
    if (typeof value === "string") {
      return unsupportedCodecPattern.test(value);
    }
    if (typeof value === "object") {
      return Object.values(value).some((item) => hasUnsupportedCodec(item));
    }
    return false;
  };

  const originalCanPlayType = HTMLMediaElement.prototype.canPlayType;
  HTMLMediaElement.prototype.canPlayType = function canPlayType(type) {
    if (hasUnsupportedCodec(type)) {
      return "";
    }
    return originalCanPlayType.call(this, type);
  };

  if (window.MediaSource && window.MediaSource.isTypeSupported) {
    const originalIsTypeSupported = window.MediaSource.isTypeSupported.bind(window.MediaSource);
    window.MediaSource.isTypeSupported = function isTypeSupported(type) {
      if (hasUnsupportedCodec(type)) {
        return false;
      }
      return originalIsTypeSupported(type);
    };
  }

  if (navigator.mediaCapabilities && navigator.mediaCapabilities.decodingInfo) {
    const originalDecodingInfo = navigator.mediaCapabilities.decodingInfo.bind(navigator.mediaCapabilities);
    navigator.mediaCapabilities.decodingInfo = async function decodingInfo(config) {
      if (hasUnsupportedCodec(config)) {
        return {
          supported: false,
          smooth: false,
          powerEfficient: false,
          keySystemAccess: null,
        };
      }
      return originalDecodingInfo(config);
    };
  }
})();
"""


class CookieWebEnginePage(QWebEnginePage):
    media_warning = Signal(str)

    def javaScriptConsoleMessage(
        self,
        level: QWebEnginePage.JavaScriptConsoleMessageLevel,
        message: str,
        line_number: int,
        source_id: str,
    ) -> None:
        lowered = message.lower()
        if "hev1" in lowered or "hvc1" in lowered or "hevc" in lowered or "playpromise.catch aborterror" in lowered:
            self.media_warning.emit(
                tr("检测到内置浏览器不支持当前视频编码，页面里的“设备无网络”提示通常不是网络故障。登录状态正常后可以直接保存 Cookie。")
            )
        super().javaScriptConsoleMessage(level, message, line_number, source_id)


class CookieLoginDialog(QDialog):
    """用于手动登录平台并保存内置浏览器 Cookie。"""

    cookies_saved = Signal(str, str, int)

    def __init__(self, platform: str, initial_url: str | None = None, parent: Any = None) -> None:
        super().__init__(parent)
        self.platform = platform
        self.initial_url = initial_url
        self.records: dict[tuple[str, str, str], CookieRecord] = {}
        self.setWindowTitle(tr("获取 Cookie - {platform}", platform=translated_option_label("platform", platform, platform_label(platform))))
        self.resize(980, 720)

        icon_path = app_icon_file()
        if icon_path.is_file():
            from PySide6.QtGui import QIcon

            self.setWindowIcon(QIcon(str(icon_path)))

        profile_dir = platform_browser_profile_dir(platform)
        profile_dir.mkdir(parents=True, exist_ok=True)
        self.profile = QWebEngineProfile(f"downease-{platform}", self)
        self.profile.setPersistentStoragePath(str(profile_dir / "storage"))
        self.profile.setCachePath(str(profile_dir / "cache"))
        self.profile.setHttpUserAgent(INTERNAL_BROWSER_USER_AGENT)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        self.profile.cookieStore().cookieAdded.connect(self._on_cookie_added)

        self.web_view = QWebEngineView(self)
        self.page = CookieWebEnginePage(self.profile, self.web_view)
        self.page.media_warning.connect(self._show_media_warning)
        self.web_view.setPage(self.page)
        self.web_view.urlChanged.connect(self._update_address)
        self.web_view.loadStarted.connect(lambda: self.status_label.setText(tr("正在加载页面...")))
        self.web_view.loadProgress.connect(lambda value: self.status_label.setText(f"{tr('正在加载页面...')} {value}%"))
        self.web_view.loadFinished.connect(self._on_load_finished)
        self._configure_web_settings()

        self.address_edit = QLineEdit()
        self.address_edit.returnPressed.connect(self._open_address)
        self.back_button = QPushButton(tr("后退"))
        self.refresh_button = QPushButton(tr("刷新"))
        self.open_home_button = QPushButton(tr("打开登录首页"))
        self.open_target_button = QPushButton(tr("打开目标链接"))
        self.save_button = QPushButton(tr("保存 Cookie"))
        self.close_button = QPushButton(tr("关闭"))
        self.back_button.clicked.connect(self.web_view.back)
        self.refresh_button.clicked.connect(self.web_view.reload)
        self.open_home_button.clicked.connect(self._open_home)
        self.open_target_button.clicked.connect(self._open_target)
        self.save_button.clicked.connect(self.save_cookies)
        self.close_button.clicked.connect(self.close)
        self.open_target_button.setEnabled(bool(self.initial_url))
        self.status_label = QLabel(tr("准备加载页面"))
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self._build_layout()
        self._load_url(initial_url or platform_login_url(platform))
        self.profile.cookieStore().loadAllCookies()

    def _build_layout(self) -> None:
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel(tr("地址")))
        top.addWidget(self.address_edit, stretch=1)
        top.addWidget(self.back_button)
        top.addWidget(self.refresh_button)
        top.addWidget(self.open_home_button)
        top.addWidget(self.open_target_button)
        top.addWidget(self.save_button)
        top.addWidget(self.close_button)

        root.addLayout(top)
        root.addWidget(
            QLabel(
                tr(
                    "请在此窗口手动登录。抖音短链建议先打开目标视频并播放几秒，再点击“保存 Cookie”。"
                    "DownEase 会保存本平台 Cookie 并更新 merged.txt。"
                )
            )
        )
        root.addWidget(self.status_label)
        root.addWidget(self.web_view, stretch=1)

    def _configure_web_settings(self) -> None:
        settings = self.web_view.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AutoLoadImages, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ErrorPageEnabled, True)
        script = QWebEngineScript()
        script.setName("downease-codec-compat")
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(True)
        script.setSourceCode(CODEC_COMPAT_SCRIPT)
        self.page.scripts().insert(script)

    def _open_address(self) -> None:
        value = self.address_edit.text().strip()
        if not value:
            return
        if "://" not in value:
            value = f"https://{value}"
        self._load_url(value)

    def _open_home(self) -> None:
        self._load_url(platform_login_url(self.platform))

    def _open_target(self) -> None:
        if self.initial_url:
            self._load_url(self.initial_url)

    def _load_url(self, url: str) -> None:
        self.address_edit.setText(url)
        self.status_label.setText(f"{tr('正在打开')}：{url}")
        self.web_view.load(QUrl.fromUserInput(url))

    def _update_address(self, url: QUrl) -> None:
        self.address_edit.setText(url.toString())

    def _on_load_finished(self, ok: bool) -> None:
        current_url = self.web_view.url().toString()
        if ok:
            self.status_label.setText(f"{tr('页面加载完成')}：{current_url}")
        else:
            self.status_label.setText(f"{tr('页面加载失败')}：{current_url}。{tr('可以尝试刷新、打开登录首页，或再次打开目标链接。')}")

    def _show_media_warning(self, message: str) -> None:
        self.status_label.setText(message)

    def _on_cookie_added(self, cookie: QNetworkCookie) -> None:
        record = _cookie_to_record(cookie, self.web_view.url().host())
        if record:
            self.records[record.key] = record

    def save_cookies(self) -> None:
        self.save_button.setEnabled(False)
        self.status_label.setText(tr("正在读取并保存 Cookie..."))
        self.profile.cookieStore().loadAllCookies()
        QTimer.singleShot(800, self._save_collected_cookies)

    def _save_collected_cookies(self) -> None:
        try:
            path, count = save_platform_cookies(self.platform, self.records.values())
        except Exception as error:
            self.save_button.setEnabled(True)
            QMessageBox.warning(self, "DownEase", f"{tr('保存 Cookie 失败')}：{error}")
            return

        self.save_button.setEnabled(True)
        self.cookies_saved.emit(self.platform, str(path), count)
        self.status_label.setText(f"{tr('已保存')} {count} {tr('条 Cookie')}：{path}")
        platform_name = translated_option_label("platform", self.platform, platform_label(self.platform))
        QMessageBox.information(self, "DownEase", f"{tr('已保存')} {count} {platform_name} {tr('条 Cookie')}。")

    def closeEvent(self, event: QCloseEvent) -> None:
        try:
            self.profile.cookieStore().cookieAdded.disconnect(self._on_cookie_added)
        except (RuntimeError, TypeError):
            pass
        self.web_view.stop()
        old_page = self.web_view.page()
        self.web_view.setPage(QWebEnginePage(self.web_view))
        old_page.deleteLater()
        self.profile.deleteLater()
        super().closeEvent(event)


def _cookie_to_record(cookie: QNetworkCookie, fallback_host: str) -> CookieRecord | None:
    name = _bytes_to_text(cookie.name())
    if not name:
        return None

    domain = str(cookie.domain() or fallback_host or "").strip()
    if not domain:
        return None

    expires = SESSION_COOKIE_EXPIRES
    if not cookie.isSessionCookie() and cookie.expirationDate().isValid():
        expires = int(cookie.expirationDate().toSecsSinceEpoch())

    return CookieRecord(
        domain=domain,
        include_subdomains=domain.startswith("."),
        path=str(cookie.path() or "/"),
        secure=bool(cookie.isSecure()),
        expires=expires,
        name=_safe_cookie_field(name),
        value=_safe_cookie_field(_bytes_to_text(cookie.value())),
    )


def _bytes_to_text(value: Any) -> str:
    try:
        return bytes(value).decode("utf-8", "ignore")
    except TypeError:
        return str(value)


def _safe_cookie_field(value: str) -> str:
    return value.replace("\t", "%09").replace("\r", "").replace("\n", "")
