"""Structured logging with sensitive-field redaction and an in-memory log buffer."""

from __future__ import annotations

import logging
import re
import threading
from collections import deque
from pathlib import Path
from typing import Any

SENSITIVE_PATTERNS = [
    (re.compile(r"(password\s*[=:]\s*)(\S+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(sessionid\s*[=:]\s*)([^;\s]+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(Bearer\s+)([A-Za-z0-9._-]+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(gh[pousr]_[A-Za-z0-9_]+)"), "[REDACTED_TOKEN]"),
]


def redact_sensitive(message: str) -> str:
    """Mask accidental credentials or tokens in log strings."""
    cleaned = message
    for pattern, replacement in SENSITIVE_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


class InMemoryLogHandler(logging.Handler):
    """Thread-safe bounded ring buffer for recent log entries."""

    def __init__(self, maxlen: int = 250) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._records: deque[dict[str, Any]] = deque(maxlen=maxlen)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = redact_sensitive(self.format(record))
            entry = {
                "timestamp": self.formatter.formatTime(record, "%Y-%m-%dT%H:%M:%S")
                if self.formatter
                else "",
                "level": record.levelname,
                "logger": record.name,
                "message": redact_sensitive(record.getMessage()),
                "formatted": msg,
            }
            with self._lock:
                self._records.appendleft(entry)
        except Exception:
            self.handleError(record)

    def list_entries(self, limit: int = 100) -> list[dict[str, Any]]:
        """Return newest log entries first."""
        with self._lock:
            return list(self._records)[: max(1, limit)]


_memory_handler: InMemoryLogHandler | None = None
_setup_lock = threading.Lock()


def configure_logging(
    log_path: Path | str = Path("data/app.log"),
    level: int = logging.INFO,
) -> logging.Logger:
    """Configure application logger with file and in-memory handlers."""
    global _memory_handler
    with _setup_lock:
        logger = logging.getLogger("instagram_downloader")
        logger.setLevel(level)
        logger.propagate = False

        if _memory_handler is None:
            formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

            _memory_handler = InMemoryLogHandler(maxlen=250)
            _memory_handler.setFormatter(formatter)
            logger.addHandler(_memory_handler)

            target_path = Path(log_path)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(target_path, encoding="utf-8")
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

        return logger


def get_recent_logs(limit: int = 100) -> list[dict[str, Any]]:
    """Return recent logs from the in-memory ring buffer."""
    if _memory_handler is None:
        return []
    return _memory_handler.list_entries(limit=limit)
