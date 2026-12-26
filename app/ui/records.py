"""Course and student management screens."""

from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from app.models import Course, Student
from app.services.certificates import CertificateService
from app.services.records import RecordsError, RecordsService
from app.ui.certificate_dialog import CertificateDialog


class CourseDialog(QDialog):
    def __init__(self, records: RecordsService, course: Course | None = None, parent=None):
        super().__init__(parent)
        self.records = records
        self.course = course
        self.setWindowTitle("Edit course" if course else "Add course")

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_input = QLineEdit(course.name if course else "")
        self.name_input.setMaxLength(120)
        self.duration_input = QSpinBox()
        self.duration_input.setRange(1, 20)
        self.duration_input.setSuffix(" years")
        self.duration_input.setValue(course.duration_years if course else 3)
        form.addRow("Course name", self.name_input)
        form.addRow("Duration", self.duration_input)
        layout.addLayout(form)
        self.error_label = QLabel()
        self.error_label.setObjectName("form_error")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setStyleSheet(_dialog_style())

    def _save(self) -> None:
        try:
            self.records.save_course(
                self.name_input.text(),
                self.duration_input.value(),
                self.course.id if self.course else None,
            )
        except RecordsError as error:
            self.error_label.setText(str(error))
            return
        self.accept()


class StudentDialog(QDialog):
    def __init__(
        self,
        records: RecordsService,
        student: Student | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.records = records
        self.student = student
        self.setWindowTitle("Edit student" if student else "Add student")

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.admission_input = QLineEdit(
            student.admission_number if student else ""
        )
        self.admission_input.setMaxLength(40)
        self.name_input = QLineEdit(student.full_name if student else "")
        self.name_input.setMaxLength(160)
        self.father_input = QLineEdit(student.father_name or "" if student else "")
        self.father_input.setMaxLength(160)
        self.mother_input = QLineEdit(student.mother_name or "" if student else "")
        self.mother_input.setMaxLength(160)
        self.community_input = QLineEdit(student.community or "" if student else "")
        self.community_input.setMaxLength(100)
        self.sex_input = QLineEdit(student.sex or "" if student else "")
        self.sex_input.setMaxLength(30)

        self.course_input = QComboBox()
        for course, _student_count in self.records.list_courses():
            self.course_input.addItem(course.name, course.id)
        if student:
            course_index = self.course_input.findData(student.course_id)
            if course_index >= 0:
                self.course_input.setCurrentIndex(course_index)

        self.batch_input = QSpinBox()
        self.batch_input.setRange(1900, date.today().year + 1)
        self.batch_input.setValue(student.batch_year if student else date.today().year)

        self.has_date_of_birth = QCheckBox("Date of birth provided")
        self.date_input = QDateEdit()
        self.date_input.setCalendarPopup(True)
        self.date_input.setDisplayFormat("dd/MM/yyyy")
        self.date_input.setMaximumDate(QDate.currentDate())
        self.date_input.setEnabled(bool(student and student.date_of_birth))
        if student and student.date_of_birth:
            self.has_date_of_birth.setChecked(True)
            self.date_input.setDate(
                QDate(
                    student.date_of_birth.year,
                    student.date_of_birth.month,
                    student.date_of_birth.day,
                )
            )
        else:
            self.date_input.setDate(QDate.currentDate())
        self.has_date_of_birth.toggled.connect(self.date_input.setEnabled)

        form.addRow("Admission number", self.admission_input)
        form.addRow("Student name", self.name_input)
        form.addRow("Father's name", self.father_input)
        form.addRow("Mother's name", self.mother_input)
        form.addRow("Community", self.community_input)
        form.addRow("Sex", self.sex_input)
        form.addRow("Course", self.course_input)
        form.addRow("Admission batch", self.batch_input)
        form.addRow(self.has_date_of_birth, self.date_input)
        layout.addLayout(form)

        self.error_label = QLabel()
        self.error_label.setObjectName("form_error")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(
            self.course_input.count() > 0
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setStyleSheet(_dialog_style())

    def _save(self) -> None:
        course_id = self.course_input.currentData()
        if course_id is None:
            self.error_label.setText("Add a course before creating student records.")
            return

        birth_date = None
        if self.has_date_of_birth.isChecked():
            qt_date = self.date_input.date()
            birth_date = date(qt_date.year(), qt_date.month(), qt_date.day())

        try:
            self.records.save_student(
                student_id=self.student.id if self.student else None,
                admission_number=self.admission_input.text(),
                full_name=self.name_input.text(),
                father_name=self.father_input.text(),
                mother_name=self.mother_input.text(),
                community=self.community_input.text(),
                sex=self.sex_input.text(),
                course_id=course_id,
                batch_year=self.batch_input.value(),
                date_of_birth=birth_date,
            )
        except RecordsError as error:
            self.error_label.setText(str(error))
            return
        self.accept()


class StudentsPage(QWidget):
    def __init__(
        self,
        records: RecordsService,
        certificate_service: CertificateService,
        parent=None,
    ):
        super().__init__(parent)
        self.records = records
        self.certificate_service = certificate_service
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Search by admission number, student name, or course"
        )
        self.search_input.textChanged.connect(self.refresh)
        toolbar.addWidget(self.search_input, 1)
        self.add_button = QPushButton("Add student")
        self.edit_button = QPushButton("Edit")
        self.certificate_button = QPushButton("Generate TC")
        self.delete_button = QPushButton("Delete")
        self.edit_button.setEnabled(False)
        self.certificate_button.setEnabled(False)
        self.delete_button.setEnabled(False)
        self.add_button.clicked.connect(self._add_student)
        self.edit_button.clicked.connect(self._edit_student)
        self.certificate_button.clicked.connect(self._generate_certificate)
        self.delete_button.clicked.connect(self._delete_student)
        toolbar.addWidget(self.add_button)
        toolbar.addWidget(self.edit_button)
        toolbar.addWidget(self.certificate_button)
        toolbar.addWidget(self.delete_button)
        layout.addLayout(toolbar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Admission no.", "Student name", "Course", "Batch", "Sex", "Date of birth"]
        )
        _configure_table(self.table)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.itemDoubleClicked.connect(lambda _item: self._edit_student())
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self, _search_text: str | None = None) -> None:
        search = self.search_input.text() if hasattr(self, "search_input") else ""
        students = self.records.list_students(search)
        self.table.setRowCount(len(students))
        for row, student in enumerate(students):
            birth_date = (
                student.date_of_birth.strftime("%d/%m/%Y")
                if student.date_of_birth
                else ""
            )
            values = [
                student.admission_number,
                student.full_name,
                student.course.name,
                str(student.batch_year),
                student.sex or "",
                birth_date,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, student.id)
                self.table.setItem(row, column, item)
        self.add_button.setEnabled(bool(self.records.list_courses()))
        self._selection_changed()

    def _selected_student_id(self) -> int | None:
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            return None
        item = self.table.item(selected_rows[0].row(), 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _selection_changed(self) -> None:
        has_selection = self._selected_student_id() is not None
        self.edit_button.setEnabled(has_selection)
        self.certificate_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)

    def _add_student(self) -> None:
        dialog = StudentDialog(self.records, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _edit_student(self) -> None:
        student_id = self._selected_student_id()
        if student_id is None:
            return
        try:
            student = self.records.get_student(student_id)
        except RecordsError as error:
            QMessageBox.warning(self, "Student unavailable", str(error))
            self.refresh()
            return
        dialog = StudentDialog(self.records, student, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _delete_student(self) -> None:
        student_id = self._selected_student_id()
        if student_id is None:
            return
        if QMessageBox.question(
            self,
            "Delete student",
            "Delete this student record? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.records.delete_student(student_id)
        except RecordsError as error:
            QMessageBox.warning(self, "Could not delete student", str(error))
        self.refresh()

    def _generate_certificate(self) -> None:
        student_id = self._selected_student_id()
        if student_id is None:
            return
        try:
            student = self.records.get_student(student_id)
        except RecordsError as error:
            QMessageBox.warning(self, "Student unavailable", str(error))
            self.refresh()
            return

        dialog = CertificateDialog(student, self.certificate_service, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        certificate = dialog.generated_certificate
        if certificate is None:
            return

        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(certificate.pdf_path)))
        message = (
            f"PDF: {certificate.pdf_path}\n"
            f"Editable Word copy: {certificate.docx_path}"
        )
        if not opened:
            message = f"The certificate was saved, but no PDF viewer opened it.\n{message}"
        QMessageBox.information(self, "Certificate generated", message)


class CoursesPage(QWidget):
    def __init__(self, records: RecordsService, parent=None):
        super().__init__(parent)
        self.records = records
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        toolbar.addStretch(1)
        self.add_button = QPushButton("Add course")
        self.edit_button = QPushButton("Edit")
        self.delete_button = QPushButton("Delete")
        self.edit_button.setEnabled(False)
        self.delete_button.setEnabled(False)
        self.add_button.clicked.connect(self._add_course)
        self.edit_button.clicked.connect(self._edit_course)
        self.delete_button.clicked.connect(self._delete_course)
        toolbar.addWidget(self.add_button)
        toolbar.addWidget(self.edit_button)
        toolbar.addWidget(self.delete_button)
        layout.addLayout(toolbar)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            ["Course name", "Duration", "Student records"]
        )
        _configure_table(self.table)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.itemDoubleClicked.connect(lambda _item: self._edit_course())
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self) -> None:
        courses = self.records.list_courses()
        self.table.setRowCount(len(courses))
        for row, (course, student_count) in enumerate(courses):
            values = [course.name, f"{course.duration_years} years", str(student_count)]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, course.id)
                self.table.setItem(row, column, item)
        self._selection_changed()

    def _selected_course(self) -> Course | None:
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            return None
        item = self.table.item(selected_rows[0].row(), 0)
        course_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        return next(
            (course for course, _count in self.records.list_courses() if course.id == course_id),
            None,
        )

    def _selection_changed(self) -> None:
        has_selection = bool(self.table.selectionModel().selectedRows())
        self.edit_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)

    def _add_course(self) -> None:
        dialog = CourseDialog(self.records, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _edit_course(self) -> None:
        course = self._selected_course()
        if course is None:
            return
        dialog = CourseDialog(self.records, course, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _delete_course(self) -> None:
        course = self._selected_course()
        if course is None:
            return
        if QMessageBox.question(
            self,
            "Delete course",
            f'Delete "{course.name}"? Courses with student records cannot be deleted.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.records.delete_course(course.id)
        except RecordsError as error:
            QMessageBox.warning(self, "Could not delete course", str(error))
        self.refresh()


def _configure_table(table: QTableWidget) -> None:
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)


def _dialog_style() -> str:
    return (
        "QDialog { background: #FFFFFF; }"
        "QLabel { color: #1F2937; }"
        "QLabel#form_error { color: #B91C1C; }"
    )
