"""Database engine and session factory helpers."""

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
    """Create tables for all registered application models."""
    from app import models  # noqa: F401

    Base.metadata.create_all(engine)
