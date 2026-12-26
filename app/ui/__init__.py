"""Application user interface."""

from app.ui.auth_dialog import LoginDialog, SetupAdminDialog
from app.ui.records import CoursesPage, StudentsPage

__all__ = ["CoursesPage", "LoginDialog", "SetupAdminDialog", "StudentsPage"]