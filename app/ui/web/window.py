"""PySide6 window for the offline TC Desk web interface."""

from pathlib import Path
import time

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QMainWindow

from app.services.authentication import AuthenticationService
from app.services.desk import TCDeskService
from app.ui.web.bridge import DeskBridge


class _OfflineRequestInterceptor(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info) -> None:
        if info.requestUrl().scheme() in {"http", "https"}:
            info.block(True)


class DeskWindow(QMainWindow):
    def __init__(
        self,
        desk: TCDeskService,
        authentication: AuthenticationService,
    ) -> None:
        super().__init__()
        self.setWindowTitle("TC Desk — Government Arts College, Udhagamandalam")
        self.resize(1440, 920)
        self.setMinimumSize(1024, 700)
        icon_path = desk.settings.window_icon_path
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        profile = QWebEngineProfile(self)
        profile.setUrlRequestInterceptor(_OfflineRequestInterceptor(profile))
        page = QWebEnginePage(profile, self)
        self.web_view = QWebEngineView(self)
        self.web_view.setPage(page)
        self.setCentralWidget(self.web_view)

        self.bridge = DeskBridge(self, desk, authentication)
        self.channel = QWebChannel(page)
        self.channel.registerObject("tcDesk", self.bridge)
        page.setWebChannel(self.channel)
        page.settings().setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,
            False,
        )

        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(15_000)
        self._idle_timer.timeout.connect(self._check_session_timeout)
        self._idle_timer.start()

        html_path = desk.settings.web_assets_dir / "tc_dashboard_ui.html"
        self.web_view.load(QUrl.fromLocalFile(str(Path(html_path).resolve())))

    def _check_session_timeout(self) -> None:
        if (
            self.bridge.user_id is not None
            and self.bridge.last_activity
            and time.monotonic() - self.bridge.last_activity >= 15 * 60
        ):
            self.bridge.lock_session()
