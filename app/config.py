"""Application settings and local data paths."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.engine import URL


@dataclass(frozen=True)
class Settings:
    """Paths and database configuration for a local application install."""

    data_dir: Path

    @classmethod
    def from_environment(cls) -> Settings:
        configured_dir = os.environ.get("TCMS_DATA_DIR")
        if configured_dir:
            return cls(data_dir=Path(configured_dir).expanduser())

        local_app_data = os.environ.get("LOCALAPPDATA")
        base_dir = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        return cls(data_dir=base_dir / "ElevateTCManagementSystem")

    @property
    def database_path(self) -> Path:
        return self.data_dir / "tc_management.db"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def certificate_dir(self) -> Path:
        return self.generated_tc_dir

    @property
    def generated_tc_dir(self) -> Path:
        return self.data_dir / "generated_tcs"

    @property
    def photos_dir(self) -> Path:
        return self.data_dir / "photos"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def web_assets_dir(self) -> Path:
        return Path(__file__).resolve().parent / "ui" / "web"

    @property
    def window_icon_path(self) -> Path:
        return self.web_assets_dir / "tc_desk_logo.ico"

    @property
    def template_path(self) -> Path:
        configured_template = os.environ.get("TCMS_TEMPLATE_PATH")
        if configured_template:
            return Path(configured_template).expanduser()

        project_root = Path(__file__).resolve().parents[1]
        unicode_template = (
            project_root / "PG_TC_FORMAT_2026_Unicode_Template.docx"
        )
        if unicode_template.is_file():
            return unicode_template
        return project_root / "templates" / "PG_TC_FORMAT_2026_Unicode_Template.docx"

    @property
    def database_url(self) -> URL:
        return URL.create("sqlite", database=str(self.database_path))

    def ensure_directories(self) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.photos_dir.mkdir(parents=True, exist_ok=True)
        self.generated_tc_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
