import json
import logging
import os
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from logging.config import dictConfig

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Add the current request ID to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line, in the shape Cloud Logging reads."""

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        if record.exc_info:
            message = f"{message}\n{self.formatException(record.exc_info)}"
        entry = {
            "severity": record.levelname,
            "message": message,
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "logger": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "logging.googleapis.com/sourceLocation": {
                "file": record.pathname,
                "line": record.lineno,
                "function": record.funcName,
            },
        }
        return json.dumps(entry, ensure_ascii=False)


LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
LOG_FORMAT = os.environ.get("LOG_FORMAT", "text").lower()

LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": RequestIdFilter},
    },
    "formatters": {
        "text": {
            "format": "%(asctime)s %(levelname)-8s [%(name)s] rid=%(request_id)s %(filename)s:%(lineno)d %(message)s",  # noqa: E501
        },
        "json": {"()": JsonFormatter},
    },
    "handlers": {
        "stdout": {
            "class": "logging.StreamHandler",
            "level": "DEBUG",
            "formatter": "json" if LOG_FORMAT == "json" else "text",
            "filters": ["request_id"],
            "stream": sys.stdout,
        },
    },
    "loggers": {
        "parley": {"level": LOG_LEVEL, "handlers": ["stdout"], "propagate": False},
        "slack_bolt": {"level": LOG_LEVEL, "handlers": ["stdout"], "propagate": False},
        "slack_sdk": {"level": LOG_LEVEL, "handlers": ["stdout"], "propagate": False},
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
        "urllib3": {"level": "WARNING"},
        "google_genai": {"level": "WARNING"},
        "opentelemetry": {"level": "CRITICAL", "propagate": False},
    },
    "root": {"level": "WARNING", "handlers": ["stdout"]},
}


def setup_logging() -> None:
    """Apply the logging configuration."""
    dictConfig(LOGGING_CONFIG)


setup_logging()

logger = logging.getLogger("parley")
