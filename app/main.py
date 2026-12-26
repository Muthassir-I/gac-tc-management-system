import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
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
from app.ui.dashboard import CertificateHistoryPage, DashboardPage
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
        self._nav_buttons: dict[str, QPushButton] = {}
        self._page_indexes: dict[str, int] = {}

        self.setWindowTitle("TC Desk — Transfer Certificate Management")
        self.resize(1360, 860)
        self.setMinimumSize(980, 680)

        canvas = QWidget()
        canvas.setObjectName("appCanvas")
        self.setCentralWidget(canvas)
        shell = QHBoxLayout(canvas)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        sidebar = self._create_sidebar(user)
        shell.addWidget(sidebar)
        shell.addWidget(self._create_content(), 1)
        self.setStyleSheet(_application_stylesheet())
        self.navigate("dashboard")

    def _create_sidebar(self, user: User) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(238)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 20, 16, 18)
        layout.setSpacing(12)

        brand = QHBoxLayout()
        logo = QLabel("TC")
        logo.setObjectName("brandMark")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_text = QVBoxLayout()
        brand_name = QLabel("TC Desk")
        brand_name.setObjectName("brandName")
        brand_subtitle = QLabel("OFFLINE DESKTOP SUITE")
        brand_subtitle.setObjectName("brandSubtitle")
        brand_text.addWidget(brand_name)
        brand_text.addWidget(brand_subtitle)
        brand.addWidget(logo)
        brand.addLayout(brand_text)
        brand.addStretch(1)
        layout.addLayout(brand)

        college = QLabel("GOVERNMENT ARTS COLLEGE\nUDHAGAMANDALAM")
        college.setObjectName("collegeCaption")
        layout.addWidget(college)
        section_label = QLabel("WORKSPACE")
        section_label.setObjectName("navSectionLabel")
        layout.addWidget(section_label)

        for key, label in (
            ("dashboard", "Dashboard"),
            ("students", "Students"),
            ("courses", "Courses"),
            ("history", "Certificate History"),
        ):
            button = QPushButton(f"  {label}")
            button.setProperty("navItem", True)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, view=key: self.navigate(view)
            )
            layout.addWidget(button)
            self._nav_buttons[key] = button

        layout.addStretch(1)
        local_note = QFrame()
        local_note.setObjectName("sidebarNote")
        note_layout = QVBoxLayout(local_note)
        note_layout.setContentsMargins(13, 13, 13, 13)
        note_title = QLabel("LOCAL DATABASE")
        note_title.setObjectName("sidebarNoteTitle")
        note_body = QLabel(
            "Your student and certificate records stay on this computer."
        )
        note_body.setObjectName("sidebarNoteBody")
        note_body.setWordWrap(True)
        note_layout.addWidget(note_title)
        note_layout.addWidget(note_body)
        layout.addWidget(local_note)

        footer = QFrame()
        footer.setObjectName("sidebarFooter")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(2, 12, 2, 0)
        initials = QLabel(user.username[:2].upper())
        initials.setObjectName("userInitials")
        identity = QVBoxLayout()
        username = QLabel(user.username)
        username.setObjectName("footerUser")
        role = QLabel("Administrator")
        role.setObjectName("footerRole")
        identity.addWidget(username)
        identity.addWidget(role)
        logout = QPushButton("Log out")
        logout.setObjectName("logoutButton")
        logout.setToolTip("Sign out of TC Desk")
        logout.clicked.connect(self.logout_requested.emit)
        footer_layout.addWidget(initials)
        footer_layout.addLayout(identity, 1)
        footer_layout.addWidget(logout)
        layout.addWidget(footer)
        return sidebar

    def _create_content(self) -> QWidget:
        content = QWidget()
        content.setObjectName("contentArea")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(16)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        self.page_title = QLabel("Dashboard")
        self.page_title.setObjectName("pageTitle")
        self.page_subtitle = QLabel("An overview of your local records")
        self.page_subtitle.setObjectName("mutedText")
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        self.global_search = QLineEdit()
        self.global_search.setObjectName("globalSearch")
        self.global_search.setPlaceholderText(
            "Search students by name or admission no."
        )
        self.global_search.setClearButtonEnabled(True)
        self.global_search.setFixedWidth(300)
        self.global_search.textChanged.connect(self._global_search_changed)
        header.addWidget(self.global_search)
        layout.addLayout(header)

        self.pages = QStackedWidget()
        self.pages.setObjectName("pageStack")
        self.dashboard_page = DashboardPage(
            self.certificate_service,
            lambda: self.navigate("history"),
        )
        self.students_page = StudentsPage(self.records, self.certificate_service)
        self.courses_page = CoursesPage(self.records)
        self.history_page = CertificateHistoryPage(self.certificate_service)
        for page_name, page in (
            ("dashboard", self.dashboard_page),
            ("students", self.students_page),
            ("courses", self.courses_page),
            ("history", self.history_page),
        ):
            self._page_indexes[page_name] = self.pages.addWidget(page)

        self.dashboard_page.add_student_button.clicked.connect(
            self._open_student_form
        )
        self.dashboard_page.add_course_button.clicked.connect(self._open_course_form)
        self.dashboard_page.history_button.clicked.connect(
            lambda: self.navigate("history")
        )
        layout.addWidget(self.pages, 1)
        return content

    def navigate(self, page_name: str) -> None:
        self.pages.setCurrentIndex(self._page_indexes[page_name])
        page_details = {
            "dashboard": ("Dashboard", "An overview of your local records"),
            "students": ("Students", "Search and manage student records"),
            "courses": ("Courses", "Maintain courses used for student records"),
            "history": (
                "Certificate History",
                "Generated certificates saved on this computer",
            ),
        }
        title, subtitle = page_details[page_name]
        self.page_title.setText(title)
        self.page_subtitle.setText(subtitle)
        for name, button in self._nav_buttons.items():
            button.setChecked(name == page_name)

        page = {
            "dashboard": self.dashboard_page,
            "students": self.students_page,
            "courses": self.courses_page,
            "history": self.history_page,
        }[page_name]
        page.refresh()

    def _global_search_changed(self, text: str) -> None:
        self.students_page.search_input.setText(text)
        if text.strip():
            self.navigate("students")

    def _open_student_form(self) -> None:
        self.navigate("students")
        self.students_page.add_button.click()

    def _open_course_form(self) -> None:
        self.navigate("courses")
        self.courses_page.add_button.click()


def _application_stylesheet() -> str:
    return """
        QMainWindow, QWidget#appCanvas {
            background: #e8e9ec;
            color: #1a1b1e;
            font-family: 'Segoe UI';
        }
        QFrame#sidebar {
            background: #ffffff;
            border-right: 1px solid #e4e5e8;
        }
        QLabel#brandMark {
            background: #202124;
            color: #ffffff;
            font-size: 15px;
            font-weight: 700;
            border-radius: 11px;
            min-width: 38px;
            max-width: 38px;
            min-height: 38px;
            max-height: 38px;
        }
        QLabel#brandName { font-size: 18px; font-weight: 700; color: #161719; }
        QLabel#brandSubtitle, QLabel#navSectionLabel {
            font-size: 9px;
            font-weight: 700;
            color: #909197;
        }
        QLabel#collegeCaption {
            padding: 11px 3px 14px 3px;
            color: #85878d;
            font-size: 9px;
            font-weight: 600;
            border-bottom: 1px solid #f0f0f2;
        }
        QLabel#navSectionLabel { padding: 8px 5px 0 5px; }
        QPushButton[navItem="true"] {
            color: #5f6167;
            background: transparent;
            border: none;
            border-radius: 9px;
            text-align: left;
            padding: 10px 11px;
            font-size: 13px;
            font-weight: 500;
        }
        QPushButton[navItem="true"]:hover,
        QPushButton[navItem="true"]:checked {
            color: #17181a;
            background: #f0f1f3;
            font-weight: 600;
        }
        QFrame#sidebarNote { background: #202124; border-radius: 13px; }
        QLabel#sidebarNoteTitle { color: #ffffff; font-size: 10px; font-weight: 700; }
        QLabel#sidebarNoteBody { color: #c0c1c5; font-size: 10px; }
        QFrame#sidebarFooter { border-top: 1px solid #f0f0f2; }
        QLabel#userInitials {
            background: #292a2d;
            color: #ffffff;
            font-size: 10px;
            font-weight: 700;
            border-radius: 16px;
            min-width: 32px;
            max-width: 32px;
            min-height: 32px;
            max-height: 32px;
            qproperty-alignment: AlignCenter;
        }
        QLabel#footerUser { color: #26272a; font-size: 11px; font-weight: 600; }
        QLabel#footerRole { color: #8a8c92; font-size: 9px; }
        QPushButton {
            color: #303136;
            background: #ffffff;
            border: 1px solid #dedfe3;
            border-radius: 9px;
            padding: 8px 12px;
            font-size: 11px;
        }
        QPushButton:hover { background: #f4f4f6; }
        QPushButton#primaryButton {
            color: #ffffff;
            background: #202124;
            border: 1px solid #202124;
            font-weight: 600;
        }
        QPushButton#primaryButton:hover { background: #3a3b3f; }
        QPushButton#textButton { border: none; color: #62646a; }
        QLabel#pageTitle { color: #17181a; font-size: 25px; font-weight: 600; }
        QLabel#sectionTitle { color: #191a1d; font-size: 16px; font-weight: 600; }
        QLabel#cardTitle { color: #191a1d; font-size: 14px; font-weight: 600; }
        QLabel#mutedText { color: #777980; font-size: 11px; }
        QLineEdit, QSpinBox, QComboBox, QDateEdit {
            color: #1d1e21;
            background: #f7f7f9;
            border: 1px solid #e1e3e8;
            border-radius: 9px;
            padding: 8px 11px;
            selection-background-color: #777980;
        }
        QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus {
            background: #ffffff;
            border: 1px solid #85878d;
        }
        QLineEdit#globalSearch {
            background: #ffffff;
            border-color: #ffffff;
            border-radius: 17px;
        }
        QFrame#metricCard, QFrame#contentCard {
            background: #ffffff;
            border: 1px solid #eeeff1;
            border-radius: 15px;
        }
        QFrame#metricCardPrimary { background: #202124; border-radius: 15px; }
        QLabel#metricLabel { color: #66686e; font-size: 11px; font-weight: 500; }
        QFrame#metricCardPrimary QLabel#metricLabel,
        QFrame#metricCardPrimary QLabel#metricHint { color: #c4c5c8; }
        QLabel#metricValue { color: #17181a; font-size: 28px; font-weight: 600; }
        QFrame#metricCardPrimary QLabel#metricValue { color: #ffffff; }
        QLabel#metricHint { color: #85878d; font-size: 9px; }
        QTableWidget {
            background: #ffffff;
            alternate-background-color: #f8f8fa;
            color: #2c2d31;
            gridline-color: #f0f0f2;
            border: 1px solid #efeff1;
            border-radius: 8px;
            selection-background-color: #eeeeef;
            selection-color: #17181a;
        }
        QHeaderView::section {
            color: #707278;
            background: #ffffff;
            border: none;
            border-bottom: 1px solid #ececef;
            padding: 9px 6px;
            font-size: 10px;
            font-weight: 600;
        }
    """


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
        session_factory,
    )

    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10))

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#e8e9ec"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#1a1b1e"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1a1b1e"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#1a1b1e"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#777980"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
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
