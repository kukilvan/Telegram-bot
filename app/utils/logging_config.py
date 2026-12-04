"""Logging of the application: the console and the rotated file `data/logs/bot.log`, both with secrets masked.

The file keeps 5 copies of 10 MB. Third-party loggers (httpx logs full URLs with api_key=..., aiogram logs tracebacks)
reach the same handlers, so the masking sits in the formatter (`MaskingFormatter`).
"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.utils.secrets_mask import mask_secrets

# Everything to keep lives in data/: the database, its copies and the log (one folder to mount in Docker). The old
# app/logs on the owner's PC stays as it is; nothing writes there any more
LOG_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "logs"
MAX_BYTES = 10 * 1024 * 1024  # 10 MB
BACKUP_COUNT = 5


class MaskingFormatter(logging.Formatter):
    """Formatter that masks secrets in the whole line, tracebacks included.

    Third-party loggers (httpx logs full URLs with api_key=..., aiogram logs tracebacks)
    propagate to the root handlers, so masking at the formatter covers them all.
    """

    def format(self, record: logging.LogRecord) -> str:
        return mask_secrets(super().format(record))


_formatter = MaskingFormatter(
    "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def setup_logging(level: str = "INFO") -> None:
    """Configure structured logging with console + rotated file handler."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    LOG_FILE = LOG_DIR / "bot.log"

    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Console handler
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.DEBUG)
    console.setFormatter(_formatter)
    root.addHandler(console)

    # File handler with rotation
    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(_formatter)
    root.addHandler(file_handler)

    # APScheduler writes two lines for every run of every job, a dozen a minute; its warnings and errors stay. The
    # polling passes and the deliveries are summed up once an hour instead (`app/tracker/hour_log.py`)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
