"""Render official Unicode transfer certificates from the local Word template."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import re
import tempfile

from docxtpl import DocxTemplate, InlineImage
from PIL import Image, ImageOps
from docx.shared import Mm

from app.services.certificates import CertificateError, CertificateService


class OfficialCertificateService:
    def __init__(self, template_path: Path) -> None:
        self.template_path = Path(template_path)

    def generate(
        self,
        snapshot: dict,
        docx_path: Path,
        pdf_path: Path,
        photo_path: Path | None,
    ) -> dict[str, Path]:
        if not self.template_path.is_file():
            raise CertificateError(
                "The Unicode TC template was not found. Select it in Settings."
            )
        if docx_path.exists() or pdf_path.exists():
            raise CertificateError("A certificate output with this serial already exists.")
        docx_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(
                prefix="tc-render-",
                dir=docx_path.parent,
            ) as temporary_directory:
                temporary_dir = Path(temporary_directory)
                template = DocxTemplate(self.template_path)
                context = self._context(snapshot, template, photo_path, temporary_dir)
                template.render(context)
                temporary_docx = temporary_dir / "certificate.docx"
                template.save(temporary_docx)
                CertificateService._convert_to_pdf(temporary_docx, temporary_dir)
                temporary_pdf = temporary_dir / "certificate.pdf"
                if not temporary_pdf.is_file() or temporary_pdf.stat().st_size == 0:
                    raise CertificateError("LibreOffice did not produce a PDF certificate.")
                temporary_docx.replace(docx_path)
                temporary_pdf.replace(pdf_path)
        except CertificateError:
            docx_path.unlink(missing_ok=True)
            pdf_path.unlink(missing_ok=True)
            raise
        except (OSError, ValueError) as error:
            docx_path.unlink(missing_ok=True)
            pdf_path.unlink(missing_ok=True)
            raise CertificateError("The official certificate could not be generated.") from error
        return {"docx_path": docx_path, "pdf_path": pdf_path}

    @staticmethod
    def _context(
        snapshot: dict,
        template: DocxTemplate,
        photo_path: Path | None,
        temporary_dir: Path,
    ) -> dict:
        category = str(snapshot.get("community_category", "OC")).upper()
        category_template_keys = {
            "SC": "comm_sc_st",
            "ST": "comm_sc_st",
            "BC": "comm_bc",
            "MBC": "comm_mbc",
            "CONVERTED": "comm_converted",
            "DNT": "comm_dnt",
        }
        selected_category_key = category_template_keys.get(category)
        photo = ""
        if photo_path is not None and Path(photo_path).is_file():
            fitted_path = temporary_dir / "student_photo.jpg"
            with Image.open(photo_path) as image:
                ImageOps.fit(image.convert("RGB"), (520, 640)).save(
                    fitted_path,
                    format="JPEG",
                    quality=92,
                    optimize=True,
                )
            photo = InlineImage(
                template,
                str(fitted_path),
                width=Mm(26),
                height=Mm(32),
            )
        dob = _as_date(snapshot["date_of_birth"])
        admission_date = _as_date(snapshot["date_of_admission"])
        duration = str(snapshot["course_duration"])
        year_start, year_end = duration.split("-", maxsplit=1)
        return {
            "student_photo": photo,
            "serial_no": snapshot["serial_no"],
            "admission_no": snapshot["admission_number"],
            "student_name": snapshot["full_name"].upper(),
            "parent_name": snapshot["parent_name"].upper(),
            "nationality_religion_caste": " - ".join(
                value
                for value in (
                    snapshot.get("nationality", ""),
                    snapshot.get("religion", ""),
                    snapshot.get("caste", ""),
                )
                if value
            ),
            "community_flag": "NO" if category == "OC" else "YES",
            "comm_sc_st": "YES" if selected_category_key == "comm_sc_st" else "",
            "comm_bc": "YES" if selected_category_key == "comm_bc" else "",
            "comm_mbc": "YES" if selected_category_key == "comm_mbc" else "",
            "comm_converted": (
                "YES" if selected_category_key == "comm_converted" else ""
            ),
            "comm_dnt": "YES" if selected_category_key == "comm_dnt" else "",
            "sex": snapshot["sex"].upper(),
            "dob_figure_words": (
                f"{dob:%d-%m-%Y} ({_number_to_words(dob.day)} "
                f"{dob.strftime('%B')} {_number_to_words(dob.year)})"
            ).upper(),
            "id_mark_1": snapshot.get("id_mark_1", ""),
            "id_mark_2": snapshot.get("id_mark_2", ""),
            "admission_date_and_class": (
                f"{admission_date:%d-%m-%Y} "
                f"{_number_to_words(admission_date.year).upper()} "
                f"{snapshot['class_admitted']}"
            ),
            "leaving_class": snapshot["class_at_leaving"],
            "courses_offered": snapshot["course_name"],
            "part1_language": snapshot["part_i_language"],
            "medium_of_instruction": snapshot["medium"],
            "fees_paid": snapshot["fees_paid"],
            "scholarship_details": snapshot["scholarship"],
            "medical_inspection": snapshot["medical_inspection"],
            "date_of_leaving": _as_date(snapshot["date_of_leaving"]).strftime("%d-%m-%Y"),
            "conduct_character": snapshot["conduct"],
            "application_date": _as_date(snapshot["application_date"]).strftime(
                "%d-%m-%Y"
            ),
            "tc_issue_date": _as_date(snapshot["issue_date"]).strftime("%d-%m-%Y"),
            "course_of_study": duration,
            "prev_year": duration,
            "prev_class": snapshot["class_at_leaving"],
            "prev_lang": snapshot["part_i_language"],
            "prev_medium": snapshot["medium"],
        }


def _as_date(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def _number_to_words(value: int) -> str:
    ones = (
        "Zero",
        "One",
        "Two",
        "Three",
        "Four",
        "Five",
        "Six",
        "Seven",
        "Eight",
        "Nine",
        "Ten",
        "Eleven",
        "Twelve",
        "Thirteen",
        "Fourteen",
        "Fifteen",
        "Sixteen",
        "Seventeen",
        "Eighteen",
        "Nineteen",
    )
    tens = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")
    if value < 20:
        return ones[value]
    if value < 100:
        return tens[value // 10] + (" " + ones[value % 10] if value % 10 else "")
    if value < 1000:
        return ones[value // 100] + " Hundred" + (
            " " + _number_to_words(value % 100) if value % 100 else ""
        )
    if value < 10000:
        return ones[value // 1000] + " Thousand" + (
            " " + _number_to_words(value % 1000) if value % 1000 else ""
        )
    return str(value)


def _safe_file_name(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value.strip())
    return cleaned.rstrip(". ")[:100] or "unnamed"
