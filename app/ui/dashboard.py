"""Data-backed dashboard and generated certificate history."""

from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QRectF, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from app.services.certificates import CertificateService


class MonthlyChart(QWidget):
    def __init__(self, values: list[tuple[str, int]], parent=None) -> None:
        super().__init__(parent)
        self.values = values
        self.setMinimumHeight(190)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        height = self.height()
        left = 34
        right = 12
        top = 12
        bottom = 28
        chart_width = max(1, width - left - right)
        chart_height = max(1, height - top - bottom)
        max_value = max((value for _, value in self.values), default=0)
        scale_max = max_value or 1

        painter.setPen(QColor("#e8e9ec"))
        for fraction in (0.0, 0.5, 1.0):
            y = top + chart_height * fraction
            painter.drawLine(left, round(y), width - right, round(y))
        painter.setFont(self.font())
        painter.setPen(QColor("#85878d"))
        for fraction in (0.0, 0.5, 1.0):
            label = str(round(scale_max * (1 - fraction)))
            y = top + chart_height * fraction + 4
            painter.drawText(0, round(y) - 8, left - 8, 18, Qt.AlignmentFlag.AlignRight, label)

        if not self.values:
            painter.setPen(QColor("#77797e"))
            painter.drawText(
                QRectF(left, top, chart_width, chart_height),
                Qt.AlignmentFlag.AlignCenter,
                "Certificates will appear here after generation.",
            )
            return

        slot_width = chart_width / len(self.values)
        bar_width = min(36.0, slot_width * 0.48)
        for index, (label, value) in enumerate(self.values):
            center_x = left + slot_width * (index + 0.5)
            bar_height = chart_height * value / scale_max if value else 2
            rect = QRectF(
                center_x - bar_width / 2,
                top + chart_height - bar_height,
                bar_width,
                bar_height,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#292a2d") if value else QColor("#d7d8dc"))
            painter.drawRoundedRect(rect, 5, 5)
            painter.setPen(QColor("#77797e"))
            painter.drawText(
                QRectF(center_x - slot_width / 2, height - bottom + 6, slot_width, 18),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                label,
            )


class DashboardPage(QWidget):
    def __init__(self, certificate_service: CertificateService, on_open_history, parent=None):
        super().__init__(parent)
        self.certificate_service = certificate_service
        self.on_open_history = on_open_history
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)

        intro = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Your TC Desk at a glance")
        title.setObjectName("sectionTitle")
        subtitle = QLabel("A live snapshot of the records and certificates on this computer.")
        subtitle.setObjectName("mutedText")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        intro.addLayout(titles)
        intro.addStretch(1)
        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.refresh)
        intro.addWidget(refresh_button)
        root.addLayout(intro)

        self.metric_values: list[QLabel] = []
        metrics = QGridLayout()
        metrics.setSpacing(12)
        metric_specs = (
            ("Student records", "Students saved in the local directory"),
            ("Courses", "Courses available for enrollment"),
            ("Certificates generated", "Saved PDF and Word certificates"),
            ("Generated today", "Based on certificate creation date"),
        )
        for index, (name, detail) in enumerate(metric_specs):
            card = QFrame()
            card.setObjectName("metricCardPrimary" if index == 0 else "metricCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(18, 15, 18, 15)
            label = QLabel(name)
            label.setObjectName("metricLabel")
            value = QLabel("0")
            value.setObjectName("metricValue")
            hint = QLabel(detail)
            hint.setObjectName("metricHint")
            card_layout.addWidget(label)
            card_layout.addWidget(value)
            card_layout.addWidget(hint)
            metrics.addWidget(card, 0, index)
            self.metric_values.append(value)
        root.addLayout(metrics)

        content = QGridLayout()
        content.setSpacing(12)
        chart_card = QFrame()
        chart_card.setObjectName("contentCard")
        chart_layout = QVBoxLayout(chart_card)
        chart_layout.setContentsMargins(18, 16, 18, 14)
        chart_title = QLabel("Certificate generation")
        chart_title.setObjectName("cardTitle")
        chart_subtitle = QLabel("Generated certificates by month · last six months")
        chart_subtitle.setObjectName("mutedText")
        self.chart = MonthlyChart([])
        chart_layout.addWidget(chart_title)
        chart_layout.addWidget(chart_subtitle)
        chart_layout.addWidget(self.chart, 1)
        content.addWidget(chart_card, 0, 0, 1, 2)

        actions_card = QFrame()
        actions_card.setObjectName("contentCard")
        actions_layout = QVBoxLayout(actions_card)
        actions_layout.setContentsMargins(18, 16, 18, 16)
        actions_layout.setSpacing(10)
        actions_title = QLabel("Quick actions")
        actions_title.setObjectName("cardTitle")
        actions_layout.addWidget(actions_title)
        self.add_student_button = QPushButton("+  Add student")
        self.add_student_button.setObjectName("primaryButton")
        self.add_course_button = QPushButton("+  Add course")
        self.history_button = QPushButton("View certificate history")
        for button in (
            self.add_student_button,
            self.add_course_button,
            self.history_button,
        ):
            button.setMinimumHeight(40)
            actions_layout.addWidget(button)
        actions_layout.addStretch(1)
        content.addWidget(actions_card, 0, 2)
        root.addLayout(content)

        recent_card = QFrame()
        recent_card.setObjectName("contentCard")
        recent_layout = QVBoxLayout(recent_card)
        recent_layout.setContentsMargins(18, 15, 18, 15)
        recent_header = QHBoxLayout()
        recent_title = QLabel("Recent transfer certificates")
        recent_title.setObjectName("cardTitle")
        history_link = QPushButton("View history")
        history_link.setObjectName("textButton")
        history_link.clicked.connect(self.on_open_history)
        recent_header.addWidget(recent_title)
        recent_header.addStretch(1)
        recent_header.addWidget(history_link)
        recent_layout.addLayout(recent_header)
        self.recent_table = QTableWidget(0, 5)
        self.recent_table.setHorizontalHeaderLabels(
            ["TC serial", "Student", "Admission no.", "Issue date", "Status"]
        )
        _configure_table(self.recent_table)
        recent_layout.addWidget(self.recent_table)
        root.addWidget(recent_card, 1)
        self.refresh()

    def refresh(self) -> None:
        counts = self.certificate_service.dashboard_counts()
        for label, value in zip(self.metric_values, counts):
            label.setText(f"{value:,}")
        self.chart.values = self.certificate_service.monthly_volume()
        self.chart.update()

        records = self.certificate_service.history(limit=6)
        self.recent_table.setRowCount(len(records))
        for row, record in enumerate(records):
            values = [
                record.serial_number,
                record.student_name,
                record.student.admission_number,
                record.issue_date.strftime("%d/%m/%Y"),
                "Generated",
            ]
            for column, value in enumerate(values):
                self.recent_table.setItem(row, column, QTableWidgetItem(value))


class CertificateHistoryPage(QWidget):
    def __init__(self, certificate_service: CertificateService, parent=None) -> None:
        super().__init__(parent)
        self.certificate_service = certificate_service
        self._records = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Certificate history")
        title.setObjectName("sectionTitle")
        subtitle = QLabel("Generated certificates saved on this computer.")
        subtitle.setObjectName("mutedText")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        self.open_pdf_button = QPushButton("Open PDF")
        self.open_pdf_button.setEnabled(False)
        self.open_pdf_button.clicked.connect(self._open_pdf)
        header.addWidget(self.open_pdf_button)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        header.addWidget(self.refresh_button)
        layout.addLayout(header)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["TC serial", "Student", "Admission no.", "Course", "Issue date", "Status"]
        )
        _configure_table(self.table)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.itemDoubleClicked.connect(lambda _item: self._open_pdf())
        layout.addWidget(self.table, 1)
        self.refresh()

    def refresh(self) -> None:
        self._records = self.certificate_service.history()
        self.table.setRowCount(len(self._records))
        for row, record in enumerate(self._records):
            values = [
                record.serial_number,
                record.student_name,
                record.student.admission_number,
                record.course_name,
                record.issue_date.strftime("%d/%m/%Y"),
                "Generated",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row)
                self.table.setItem(row, column, item)
        self._selection_changed()

    def _selected_record(self):
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            return None
        return self._records[selected_rows[0].row()]

    def _selection_changed(self) -> None:
        record = self._selected_record()
        self.open_pdf_button.setEnabled(
            record is not None and Path(record.pdf_path).is_file()
        )

    def _open_pdf(self) -> None:
        record = self._selected_record()
        if record is None:
            return
        path = Path(record.pdf_path)
        if not path.is_file():
            QMessageBox.warning(
                self,
                "Certificate file not found",
                f"The saved PDF is no longer available:\n{path}",
            )
            self.refresh()
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(
                self,
                "Could not open certificate",
                f"No application could open the PDF:\n{path}",
            )


def _configure_table(table: QTableWidget) -> None:
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
