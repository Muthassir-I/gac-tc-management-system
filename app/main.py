import sys

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QLabel,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTabWidget,
)

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QColor, QPalette
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database import (
    create_database_engine,
    create_session_factory,
    initialize_database,
)
from app.models import User
from app.services.authentication import AuthenticationService
from app.services.certificates import CertificateService
from app.services.records import RecordsService
from app.ui.auth_dialog import LoginDialog, SetupAdminDialog
from app.ui.records import CoursesPage, StudentsPage
from app.utils.logging_config import configure_logging


class MainWindow(QMainWindow):
    logout_requested = Signal()

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        user: User,
        certificate_service: CertificateService,
    ):
        super().__init__()
        self.session_factory = session_factory
        self.user = user
        self.records = RecordsService(session_factory)
        self.certificate_service = certificate_service

        self.setWindowTitle("Elevate TC Management System")
        self.resize(1100, 700)

        # Main Application Widget
        central_widget = QWidget()
        central_widget.setObjectName("central_widget")
        self.setCentralWidget(central_widget)

        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        header = QHBoxLayout()
        heading_layout = QVBoxLayout()
        title = QLabel("Elevate TC Management System")
        title.setObjectName("title")
        subtitle = QLabel(f"Signed in as {user.username}")
        subtitle.setObjectName("subtitle")
        heading_layout.addWidget(title)
        heading_layout.addWidget(subtitle)
        header.addLayout(heading_layout)
        header.addStretch(1)

        logout_button = QPushButton("Log out")
        logout_button.setObjectName("logout_button")
        logout_button.clicked.connect(self.logout_requested.emit)
        header.addWidget(logout_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(header)

        self.tabs = QTabWidget()
        self.students_page = StudentsPage(self.records, certificate_service)
        self.courses_page = CoursesPage(self.records)
        self.tabs.addTab(self.students_page, "Students")
        self.tabs.addTab(self.courses_page, "Courses")
        self.tabs.currentChanged.connect(self._refresh_tab)
        layout.addWidget(self.tabs, 1)

        self.setStyleSheet("""
            QMainWindow {
                background-color: #F5F6F8;
            }

            QWidget#central_widget {
                background-color: #FFFFFF;
            }

            QLabel#title {
                color: #1F2937;
                font-family: 'Segoe UI';
                font-size: 26px;
                font-weight: 600;
            }

            QLabel#subtitle {
                color: #64748B;
                font-family: 'Segoe UI';
                font-size: 14px;
            }

            QTabWidget::pane {
                border: 1px solid #E5E7EB;
                border-radius: 8px;
                background: #FFFFFF;
                top: -1px;
            }

            QTabBar::tab {
                background: #F3F4F6;
                color: #475569;
                padding: 10px 18px;
                margin-right: 4px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }

            QTabBar::tab:selected {
                background: #FFFFFF;
                color: #1D4ED8;
                font-weight: 600;
            }

            QPushButton {
                color: #1F2937;
                background-color: #F3F4F6;
                border: 1px solid #D1D5DB;
                border-radius: 6px;
                padding: 8px 12px;
            }

            QPushButton:hover {
                background-color: #E5E7EB;
            }

            QPushButton:disabled {
                color: #9CA3AF;
                background-color: #F9FAFB;
            }

            QLineEdit, QSpinBox, QComboBox, QDateEdit {
                border: 1px solid #CBD5E1;
                border-radius: 5px;
                padding: 6px;
                background: #FFFFFF;
            }

            QTableWidget {
                alternate-background-color: #F8FAFC;
                background: #FFFFFF;
                gridline-color: #E5E7EB;
                border: 1px solid #E5E7EB;
            }

            QHeaderView::section {
                background: #F1F5F9;
                color: #334155;
                font-weight: 600;
                border: none;
                border-bottom: 1px solid #CBD5E1;
                padding: 8px;
            }

            QPushButton#logout_button {
                color: #991B1B;
                max-width: 110px;
            }
        """)

    def _refresh_tab(self, index: int) -> None:
        if index == 0:
            self.students_page.refresh()
        elif index == 1:
            self.courses_page.refresh()

def main():
    settings = Settings.from_environment()
    settings.ensure_directories()
    configure_logging(settings.log_dir)

    engine = create_database_engine(settings.database_url)
    initialize_database(engine)
    session_factory = create_session_factory(engine)
    certificate_service = CertificateService(
        settings.template_path,
        settings.certificate_dir,
    )

    app = QApplication(sys.argv)

    #Set Application Font
    app.setFont(QFont("Segoe UI", 10))

    # Force Light Palette
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#1F2937"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1F2937"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#F3F4F6"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#1F2937"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2563EB"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))

    app.setPalette(palette)

    authentication = AuthenticationService(session_factory)
    while True:
        if authentication.has_users():
            login_dialog = LoginDialog(authentication)
            if login_dialog.exec() != LoginDialog.DialogCode.Accepted:
                break
            current_user = login_dialog.authenticated_user
        else:
            setup_dialog = SetupAdminDialog(authentication)
            if setup_dialog.exec() != SetupAdminDialog.DialogCode.Accepted:
                break
            current_user = setup_dialog.created_user

        if current_user is None:
            break

        window = MainWindow(session_factory, current_user, certificate_service)
        logged_out = False

        def log_out() -> None:
            nonlocal logged_out
            logged_out = True
            window.close()
            app.quit()

        window.logout_requested.connect(log_out)
        window.show()
        app.exec()
        if not logged_out:
            break

    engine.dispose()

if __name__ == "__main__":
    main()