"""Application user interface."""

from app.ui.auth_dialog import LoginDialog, SetupAdminDialog
from app.ui.certificate_dialog import CertificateDialog
from app.ui.records import CoursesPage, StudentsPage

__all__ = [
    "CertificateDialog",
    "CoursesPage",
    "LoginDialog",
    "SetupAdminDialog",
    "StudentsPage",
]