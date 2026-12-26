"""Rotating file logging setup."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure_logging(log_dir: Path) -> logging.Logger:
    """Configure the application logger without adding duplicate handlers."""
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("tcms")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    log_path = (log_dir / "application.log").resolve()
    for handler in tuple(logger.handlers):
        if not isinstance(handler, RotatingFileHandler):
            continue
        if Path(handler.baseFilename) == log_path:
            return logger
        logger.removeHandler(handler)
        handler.close()

    handler = RotatingFileHandler(
        log_path,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(handler)
    return logger
