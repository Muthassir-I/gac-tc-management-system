"""Database engine and session factory helpers."""

from datetime import date

from sqlalchemy import inspect, text
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import sessionmaker

from app.database.base import Base


def create_database_engine(database_url: str | URL) -> Engine:
    """Create an engine with SQLite foreign-key enforcement enabled."""
    is_sqlite = str(database_url).startswith("sqlite:")
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False} if is_sqlite else {},
    )

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(connection, _connection_record) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker:
    """Create sessions that remain usable after commit."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def initialize_database(engine: Engine) -> None:
    """Create the application schema and migrate earlier local databases."""
    from app import models  # noqa: F401

    Base.metadata.create_all(engine)
    _migrate_existing_columns(engine)
    _seed_roles_and_settings(engine)


def _migrate_existing_columns(engine: Engine) -> None:
    """Add columns introduced after the first local release."""
    with engine.begin() as connection:
        tables = set(inspect(connection).get_table_names())

        if "courses" in tables:
            columns = {column["name"] for column in inspect(connection).get_columns("courses")}
            if "course_name" not in columns:
                connection.execute(text("ALTER TABLE courses ADD COLUMN course_name VARCHAR(120)"))
                if "name" in columns:
                    connection.execute(
                        text(
                            "UPDATE courses SET course_name = name "
                            "WHERE course_name IS NULL"
                        )
                    )
            if "program_level" not in columns:
                connection.execute(
                    text(
                        "ALTER TABLE courses ADD COLUMN program_level "
                        "VARCHAR(2) NOT NULL DEFAULT 'UG'"
                    )
                )
            connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "ux_courses_course_name ON courses(course_name)"
                )
            )

        if "users" in tables:
            columns = {column["name"] for column in inspect(connection).get_columns("users")}
            if "display_name" not in columns:
                connection.execute(
                    text(
                        "ALTER TABLE users ADD COLUMN display_name "
                        "VARCHAR(120) NOT NULL DEFAULT ''"
                    )
                )
            if "role_id" not in columns:
                connection.execute(
                    text(
                        "ALTER TABLE users ADD COLUMN role_id INTEGER "
                        "REFERENCES roles(id)"
                    )
                )


def _seed_roles_and_settings(engine: Engine) -> None:
    role_definitions = (
        ("administrator", "Administrator"),
        ("data_entry", "Data Entry Staff"),
        ("tc_officer", "TC Officer"),
        ("principal", "Principal / Approver"),
    )
    with engine.begin() as connection:
        for code, name in role_definitions:
            connection.execute(
                text(
                    "INSERT INTO roles (code, name) VALUES (:code, :name) "
                    "ON CONFLICT(code) DO NOTHING"
                ),
                {"code": code, "name": name},
            )

        admin_role_id = connection.execute(
            text("SELECT id FROM roles WHERE code = 'administrator'")
        ).scalar_one()
        connection.execute(
            text(
                "UPDATE users SET role_id = :role_id "
                "WHERE role_id IS NULL"
            ),
            {"role_id": admin_role_id},
        )

        default_settings = (
            ("next_tc_serial", "1"),
            (
                "active_academic_year",
                f"{date.today().year}-{date.today().year + 1}",
            ),
        )
        for key, value in default_settings:
            connection.execute(
                text(
                    "INSERT INTO settings (key, value) VALUES (:key, :value) "
                    "ON CONFLICT(key) DO NOTHING"
                ),
                {"key": key, "value": value},
            )
