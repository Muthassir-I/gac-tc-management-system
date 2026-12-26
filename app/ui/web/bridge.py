"""QWebChannel bridge for the local, Python-authorized application."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from PySide6.QtCore import QObject, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QWidget
from PySide6.QtCore import QUrl

from app.services.authentication import AuthenticationError, AuthenticationService
from app.services.certificates import CertificateError
from app.services.desk import DeskError, TCDeskService


logger = logging.getLogger(__name__)


class DeskBridge(QObject):
    def __init__(
        self,
        parent: QWidget,
        desk: TCDeskService,
        authentication: AuthenticationService,
    ) -> None:
        super().__init__(parent)
        self.parent_window = parent
        self.desk = desk
        self.authentication = authentication
        self.user_id: int | None = None
        self.last_activity = 0.0

    @Slot(str, str, result=str)
    def dispatch(self, method: str, payload_json: str) -> str:
        try:
            payload = json.loads(payload_json or "{}")
            if not isinstance(payload, dict):
                raise DeskError("Invalid application request.")
            if method == "initialize":
                return self._result(self.desk.initialize())
            if method == "setup":
                user = self.desk.setup_admin(
                    str(payload.get("username", "")),
                    str(payload.get("display_name", "")),
                    str(payload.get("password", "")),
                )
                self.user_id = user["id"]
                self.touch()
                return self._result(user)
            if method == "login":
                user = self.authentication.authenticate(
                    str(payload.get("username", "")),
                    str(payload.get("password", "")),
                )
                if user is None:
                    raise DeskError(
                        "Sign-in failed. Check your credentials or wait for the temporary lockout to expire."
                    )
                self.user_id = user.id
                self.touch()
                return self._result(self.desk.user(user.id))
            if method == "logout":
                self._logout()
                return self._result({})

            user_id = self._require_session()
            self.touch()
            result = self._dispatch_authenticated(method, user_id, payload)
            return self._result(result)
        except (
            AuthenticationError,
            CertificateError,
            DeskError,
            ValueError,
            TypeError,
            OSError,
        ) as error:
            return self._result(error=str(error))
        except Exception:
            logger.exception("Unexpected failure in QWebChannel method %s", method)
            return self._result(error="An internal application error occurred.")

    @Slot(result=str)
    def choose_import_file(self) -> str:
        filename, _selected_filter = QFileDialog.getOpenFileName(
            self.parent_window,
            "Select student import workbook",
            "",
            "Excel workbooks (*.xlsx)",
        )
        return filename

    @Slot(result=str)
    def choose_template_file(self) -> str:
        filename, _selected_filter = QFileDialog.getOpenFileName(
            self.parent_window,
            "Select Unicode TC template",
            str(self.desk.settings.template_path.parent),
            "Word documents (*.docx)",
        )
        return filename

    @Slot(result=str)
    def choose_template_export(self) -> str:
        filename, _selected_filter = QFileDialog.getSaveFileName(
            self.parent_window,
            "Save student import template",
            "TC_Student_Import_Template.xlsx",
            "Excel workbooks (*.xlsx)",
        )
        if not filename:
            return ""
        target = Path(filename)
        if target.suffix.casefold() != ".xlsx":
            target = target.with_suffix(".xlsx")
        self.desk.save_import_template(target)
        return str(target)

    @Slot(str, result=bool)
    def open_local_file(self, path: str) -> bool:
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve())))

    def touch(self) -> None:
        self.last_activity = time.monotonic()

    @Slot()
    def activity(self) -> None:
        self.touch()

    def lock_session(self) -> None:
        if self.user_id is not None:
            self._logout()
            page = self.parent_window.web_view.page()
            page.runJavaScript("onSessionLocked()")

    def _logout(self) -> None:
        if self.user_id is not None:
            self.authentication.logout(self.user_id)
        self.user_id = None
        self.last_activity = 0.0

    def _require_session(self) -> int:
        if self.user_id is None:
            raise DeskError("Sign in to continue.")
        return self.user_id

    def _dispatch_authenticated(self, method: str, user_id: int, payload: dict):
        if method == "dashboard":
            return self.desk.dashboard(user_id, str(payload.get("period", "month")))
        if method == "students":
            return self.desk.students(user_id, str(payload.get("query", "")))
        if method == "student":
            return self.desk.student(
                user_id,
                str(payload.get("admission_number", "")),
            )
        if method == "courses":
            return self.desk.courses(user_id)
        if method == "save_student":
            return self.desk.save_student(user_id, payload)
        if method == "delete_student":
            self.desk.delete_student(user_id, int(payload["student_id"]))
            return {}
        if method == "upload_photo":
            return self.desk.upload_photo(
                user_id,
                str(payload.get("admission_number", "")),
                str(payload.get("data_url", "")),
            )
        if method == "prepare_tc":
            return self.desk.prepare_tc(
                user_id,
                str(payload.get("admission_number", "")),
                payload.get("details", {}),
            )
        if method == "history":
            return self.desk.history(user_id, str(payload.get("status", "All")))
        if method == "update_tc":
            self.desk.update_tc(
                user_id,
                str(payload.get("serial", "")),
                str(payload.get("status", "")),
                str(payload.get("reason", "")),
            )
            return {}
        if method == "export_tc":
            result = self.desk.export_tc(user_id, str(payload.get("serial", "")))
            self.open_local_file(str(result["pdf_path"]))
            return {key: str(value) for key, value in result.items()}
        if method == "logs":
            return self.desk.logs(user_id)
        if method == "settings":
            return self.desk.get_settings(user_id)
        if method == "save_settings":
            self.desk.save_settings(user_id, payload)
            return {}
        if method == "choose_template":
            selected = self.choose_template_file()
            if selected:
                payload["template_path"] = selected
                current = self.desk.get_settings(user_id)
                current.update(payload)
                self.desk.save_settings(user_id, current)
                return self.desk.get_settings(user_id)
            return self.desk.get_settings(user_id)
        if method == "backup":
            return self.desk.backup(user_id)
        if method == "users":
            return self.desk.users(user_id)
        if method == "create_user":
            return self.desk.create_user(user_id, payload)
        if method == "set_user_active":
            self.desk.set_user_active(
                user_id,
                int(payload["target_id"]),
                bool(payload["active"]),
            )
            return {}
        if method == "validate_import":
            return self.desk.validate_import(user_id, Path(str(payload["path"])))
        if method == "commit_import":
            return self.desk.commit_import(user_id, int(payload["batch_id"]))
        raise DeskError("Unknown application action.")

    @staticmethod
    def _result(data: object | None = None, error: str | None = None) -> str:
        return json.dumps(
            {"ok": error is None, "data": data, "error": error},
            ensure_ascii=False,
            default=str,
        )
