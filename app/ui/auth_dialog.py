"""First-run administrator setup and login dialogs."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from app.models import User
from app.services.authentication import AuthenticationError, AuthenticationService


class SetupAdminDialog(QDialog):
    """Collect the first administrator's credentials."""

    def __init__(self, authentication: AuthenticationService, parent=None) -> None:
        super().__init__(parent)
        self.authentication = authentication
        self.created_user: User | None = None
        self.setWindowTitle("Set up administrator")
        self.setModal(True)
        self.resize(760, 460)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(_brand_panel())
        form_panel = QWidget()
        form_layout = QVBoxLayout(form_panel)
        form_layout.setContentsMargins(32, 30, 32, 28)
        form_layout.setSpacing(14)
        heading = QLabel("First-run setup")
        heading.setObjectName("authTitle")
        description = QLabel(
            "Create the administrator account for this computer."
        )
        description.setObjectName("authSubtitle")
        description.setWordWrap(True)
        form_layout.addWidget(heading)
        form_layout.addWidget(description)
        form_layout.addWidget(
            QLabel(
                "This account is stored locally. The password is protected with "
                "Argon2 hashing."
            ),
            0,
        )

        form = QFormLayout()
        self.username_input = QLineEdit()
        self.username_input.setMaxLength(80)
        self.username_input.setPlaceholderText("Choose a username")
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setPlaceholderText("At least 12 characters")
        self.confirm_password_input = QLineEdit()
        self.confirm_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Username", self.username_input)
        form.addRow("Password", self.password_input)
        form.addRow("Confirm password", self.confirm_password_input)
        form_layout.addLayout(form)

        self.error_label = QLabel()
        self.error_label.setObjectName("auth_error")
        self.error_label.setWordWrap(True)
        form_layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Create account")
        buttons.accepted.connect(self._create_account)
        buttons.rejected.connect(self.reject)
        form_layout.addWidget(buttons)
        form_layout.addStretch(1)
        layout.addWidget(form_panel, 1)
        self.setStyleSheet(_auth_stylesheet())

    def _create_account(self) -> None:
        password = self.password_input.text()
        if password != self.confirm_password_input.text():
            self.error_label.setText("The passwords do not match.")
            return
        try:
            self.created_user = self.authentication.create_initial_admin(
                self.username_input.text(),
                password,
            )
        except AuthenticationError as error:
            self.error_label.setText(str(error))
            return
        self.accept()


class LoginDialog(QDialog):
    """Authenticate an existing local user."""

    def __init__(self, authentication: AuthenticationService, parent=None) -> None:
        super().__init__(parent)
        self.authentication = authentication
        self.authenticated_user: User | None = None
        self.setWindowTitle("Sign in")
        self.setModal(True)
        self.resize(760, 420)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(_brand_panel())
        form_panel = QWidget()
        form_layout = QVBoxLayout(form_panel)
        form_layout.setContentsMargins(32, 38, 32, 30)
        form_layout.setSpacing(14)
        heading = QLabel("Sign in to TC Desk")
        heading.setObjectName("authTitle")
        description = QLabel("Use your administrator account to continue.")
        description.setObjectName("authSubtitle")
        form_layout.addWidget(heading)
        form_layout.addWidget(description)

        form = QFormLayout()
        self.username_input = QLineEdit()
        self.username_input.setMaxLength(80)
        self.username_input.setPlaceholderText("Enter username")
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setPlaceholderText("Enter password")
        self.password_input.returnPressed.connect(self._sign_in)
        form.addRow("Username", self.username_input)
        form.addRow("Password", self.password_input)
        form_layout.addLayout(form)

        self.error_label = QLabel()
        self.error_label.setObjectName("auth_error")
        self.error_label.setWordWrap(True)
        form_layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Sign in")
        buttons.accepted.connect(self._sign_in)
        buttons.rejected.connect(self.reject)
        form_layout.addWidget(buttons)
        form_layout.addStretch(1)
        layout.addWidget(form_panel, 1)
        self.setStyleSheet(_auth_stylesheet())

    def _sign_in(self) -> None:
        user = self.authentication.authenticate(
            self.username_input.text(),
            self.password_input.text(),
        )
        if user is None:
            self.error_label.setText("Incorrect username or password.")
            self.password_input.clear()
            self.password_input.setFocus()
            return
        self.authenticated_user = user
        self.accept()


def _brand_panel() -> QFrame:
    panel = QFrame()
    panel.setObjectName("authBrandPanel")
    panel.setFixedWidth(270)
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(26, 28, 24, 24)
    logo = QLabel("TC")
    logo.setObjectName("authBrandMark")
    logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
    name = QLabel("TC Desk")
    name.setObjectName("authBrandName")
    product = QLabel("OFFLINE DESKTOP SUITE")
    product.setObjectName("authBrandSubtitle")
    heading = QLabel("Transfer Certificate\n& Student Records")
    heading.setObjectName("authBrandHeading")
    heading.setWordWrap(True)
    details = QLabel(
        "Local student records and transfer certificate generation, "
        "secured with Argon2 and SQLite."
    )
    details.setObjectName("authBrandDetails")
    details.setWordWrap(True)
    footer = QLabel("Government Arts College\nUdhagamandalam")
    footer.setObjectName("authBrandFooter")
    layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignLeft)
    layout.addWidget(name)
    layout.addWidget(product)
    layout.addSpacing(28)
    layout.addWidget(heading)
    layout.addWidget(details)
    layout.addStretch(1)
    layout.addWidget(footer)
    return panel


def _auth_stylesheet() -> str:
    return """
        QDialog { background: #ffffff; }
        QFrame#authBrandPanel {
            color: #ffffff;
            background: qlineargradient(
                x1:0, y1:0, x2:1, y2:1,
                stop:0 #1c1d1f, stop:1 #303135
            );
        }
        QLabel#authBrandMark {
            color: #ffffff;
            background: #ffffff20;
            border-radius: 11px;
            min-width: 40px;
            max-width: 40px;
            min-height: 40px;
            max-height: 40px;
            font-weight: 700;
        }
        QLabel#authBrandName { color: #ffffff; font-size: 20px; font-weight: 700; }
        QLabel#authBrandSubtitle { color: #bfc0c4; font-size: 9px; font-weight: 600; }
        QLabel#authBrandHeading { color: #ffffff; font-size: 22px; font-weight: 600; }
        QLabel#authBrandDetails { color: #c7c8cb; font-size: 11px; }
        QLabel#authBrandFooter { color: #b3b4b8; font-size: 10px; }
        QLabel#authTitle { color: #191a1d; font-size: 21px; font-weight: 600; }
        QLabel#authSubtitle { color: #777980; font-size: 11px; }
        QLabel { color: #34353a; font-size: 11px; }
        QLabel#auth_error { color: #b42318; }
        QLineEdit {
            background: #f7f7f9;
            border: 1px solid #e1e3e8;
            border-radius: 9px;
            padding: 9px 11px;
        }
        QLineEdit:focus { background: #ffffff; border-color: #777980; }
        QDialogButtonBox QPushButton {
            background: #202124;
            color: #ffffff;
            border: none;
            border-radius: 15px;
            padding: 8px 16px;
            font-weight: 600;
        }
        QDialogButtonBox QPushButton:hover { background: #38393d; }
    """
