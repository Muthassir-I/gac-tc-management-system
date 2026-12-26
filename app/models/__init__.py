"""Application database models."""

from app.models.activity_log import ActivityLog
from app.models.certificate_record import CertificateRecord
from app.models.course import Course
from app.models.identification_marks import IdentificationMarks
from app.models.import_batch import ImportBatch
from app.models.role import Role
from app.models.setting import Setting
from app.models.student import Student
from app.models.student_academic import StudentAcademic
from app.models.student_community import StudentCommunity
from app.models.tc_details import TCDetails
from app.models.tc_record import TCRecord
from app.models.user import User

__all__ = [
    "ActivityLog",
    "CertificateRecord",
    "Course",
    "IdentificationMarks",
    "ImportBatch",
    "Role",
    "Setting",
    "Student",
    "StudentAcademic",
    "StudentCommunity",
    "TCDetails",
    "TCRecord",
    "User",
]