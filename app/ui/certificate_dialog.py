"""Certificate details form and generation action."""

from datetime import date, datetime

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.models import Student
from app.services.certificates import (
    COMMUNITY_CATEGORIES,
    CertificateDetails,
    CertificateError,
    CertificateService,
    GeneratedCertificate,
)


class CertificateDialog(QDialog):
    def __init__(
        self,
        student: Student,
        certificate_service: CertificateService,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.student = student
        self.certificate_service = certificate_service
        self.generated_certificate: GeneratedCertificate | None = None
        self.setWindowTitle("Generate transfer certificate")
        self.resize(640, 760)

        layout = QVBoxLayout(self)
        instructions = QLabel(
            "Review the student details and complete the remaining certificate fields. "
            "Dates must use DD-MM-YYYY."
        )
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        form_widget = QWidget()
        form = QFormLayout(form_widget)

        self.serial_number_input = self._line("Certificate serial number")
        self.parent_name_input = self._line(
            student.father_name or student.mother_name or ""
        )
        self.nationality_input = self._line("INDIAN")
        self.religion_input = self._line()
        self.caste_input = self._line()
        self.community_category_input = QComboBox()
        self.community_category_input.addItem("Select if applicable", "")
        for category in COMMUNITY_CATEGORIES:
            self.community_category_input.addItem(category, category)
        self.community_input = self._line(student.community or "")
        self.sex_input = self._line(student.sex or "")
        self.date_of_birth_input = self._line(
            student.date_of_birth.strftime("%d-%m-%Y")
            if student.date_of_birth
            else ""
        )
        self.date_of_birth_words_input = self._line()
        self.personal_mark_1_input = self._line()
        self.personal_mark_2_input = self._line()
        self.admission_date_input = self._line()
        self.class_at_admission_input = self._line()
        self.class_at_leaving_input = self._line()
        self.main_course_input = self._line(student.course.name)
        self.ancillary_course_input = self._line()
        self.first_language_input = self._line()
        self.medium_input = self._line("ENGLISH")
        self.fees_paid_input = QComboBox()
        self.fees_paid_input.addItem("Select yes or no", None)
        self.fees_paid_input.addItem("YES", True)
        self.fees_paid_input.addItem("NO", False)
        self.scholarship_input = self._line()
        self.medical_inspection_input = self._line()
        self.date_left_input = self._line()
        self.conduct_input = self._line()
        self.application_date_input = self._line()
        self.issue_date_input = self._line()

        fields = (
            ("Certificate serial number", self.serial_number_input),
            ("Parent / guardian name", self.parent_name_input),
            ("Nationality", self.nationality_input),
            ("Religion", self.religion_input),
            ("Caste", self.caste_input),
            ("Community category", self.community_category_input),
            ("Community name", self.community_input),
            ("Sex", self.sex_input),
            ("Date of birth", self.date_of_birth_input),
            ("Date of birth in words", self.date_of_birth_words_input),
            ("Personal mark of identification 1", self.personal_mark_1_input),
            ("Personal mark of identification 2", self.personal_mark_2_input),
            ("Date of admission", self.admission_date_input),
            ("Class at admission", self.class_at_admission_input),
            ("Class at leaving", self.class_at_leaving_input),
            ("Main course", self.main_course_input),
            ("Ancillary course", self.ancillary_course_input),
            ("First language", self.first_language_input),
            ("Medium of instruction", self.medium_input),
            ("All fees paid", self.fees_paid_input),
            ("Scholarship / concession", self.scholarship_input),
            ("Medical inspection", self.medical_inspection_input),
            ("Date left college", self.date_left_input),
            ("Conduct and character", self.conduct_input),
            ("Application date", self.application_date_input),
            ("Certificate issue date", self.issue_date_input),
        )
        for label, widget in fields:
            form.addRow(label, widget)
        scroll.setWidget(form_widget)
        layout.addWidget(scroll, 1)

        self.error_label = QLabel()
        self.error_label.setObjectName("form_error")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Generate TC")
        buttons.accepted.connect(self._generate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setStyleSheet(
            "QDialog { background: #FFFFFF; }"
            "QLabel { color: #1F2937; }"
            "QLabel#form_error { color: #B91C1C; }"
            "QLineEdit, QComboBox { padding: 6px; }"
        )

    @staticmethod
    def _line(value: str = "") -> QLineEdit:
        return QLineEdit(value)

    def _make_details(self) -> CertificateDetails:
        fees_paid = self.fees_paid_input.currentData()
        if fees_paid is None:
            raise ValueError("Choose whether all fees have been paid.")
        return CertificateDetails(
            serial_number=self.serial_number_input.text(),
            parent_name=self.parent_name_input.text(),
            nationality=self.nationality_input.text(),
            religion=self.religion_input.text(),
            caste=self.caste_input.text(),
            community_category=self.community_category_input.currentData() or "",
            community=self.community_input.text(),
            sex=self.sex_input.text(),
            date_of_birth=_parse_date(
                self.date_of_birth_input.text(),
                "Date of birth",
            ),
            date_of_birth_words=self.date_of_birth_words_input.text(),
            personal_mark_1=self.personal_mark_1_input.text(),
            personal_mark_2=self.personal_mark_2_input.text(),
            admission_date=_parse_date(
                self.admission_date_input.text(),
                "Date of admission",
            ),
            class_at_admission=self.class_at_admission_input.text(),
            class_at_leaving=self.class_at_leaving_input.text(),
            main_course=self.main_course_input.text(),
            ancillary_course=self.ancillary_course_input.text(),
            first_language=self.first_language_input.text(),
            medium=self.medium_input.text(),
            fees_paid=fees_paid,
            scholarship=self.scholarship_input.text(),
            medical_inspection=self.medical_inspection_input.text(),
            date_left=_parse_date(self.date_left_input.text(), "Date left college"),
            conduct=self.conduct_input.text(),
            application_date=_parse_date(
                self.application_date_input.text(),
                "Application date",
            ),
            issue_date=_parse_date(
                self.issue_date_input.text(),
                "Certificate issue date",
            ),
        )

    def _generate(self) -> None:
        try:
            details = self._make_details()
            self.generated_certificate = self.certificate_service.generate(
                self.student,
                details,
            )
        except (CertificateError, ValueError) as error:
            self.error_label.setText(str(error))
            return
        self.accept()


def _parse_date(value: str, label: str) -> date:
    try:
        return datetime.strptime(value.strip(), "%d-%m-%Y").date()
    except ValueError as error:
        raise ValueError(f"Enter {label.lower()} in DD-MM-YYYY format.") from error
