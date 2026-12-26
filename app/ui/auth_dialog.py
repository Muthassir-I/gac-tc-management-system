"""First-run administrator setup and login dialogs."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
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

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Create the administrator account for this computer."))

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
        layout.addLayout(form)

        self.error_label = QLabel()
        self.error_label.setObjectName("auth_error")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Create account")
        buttons.accepted.connect(self._create_account)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setStyleSheet(
            "QDialog { background: #FFFFFF; }"
            "QLabel { color: #1F2937; }"
            "QLabel#auth_error { color: #B91C1C; }"
        )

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

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Sign in to Elevate TC Management System."))

        form = QFormLayout()
        self.username_input = QLineEdit()
        self.username_input.setMaxLength(80)
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.returnPressed.connect(self._sign_in)
        form.addRow("Username", self.username_input)
        form.addRow("Password", self.password_input)
        layout.addLayout(form)

        self.error_label = QLabel()
        self.error_label.setObjectName("auth_error")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Sign in")
        buttons.accepted.connect(self._sign_in)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setStyleSheet(
            "QDialog { background: #FFFFFF; }"
            "QLabel { color: #1F2937; }"
            "QLabel#auth_error { color: #B91C1C; }"
        )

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
