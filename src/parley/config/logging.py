import logging
import os
import sys
from contextvars import ContextVar
from logging.config import dictConfig

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Add the current request ID to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": RequestIdFilter},
    },
    "formatters": {
        "standard": {
            "format": "%(asctime)s %(levelname)-8s [%(name)s] rid=%(request_id)s %(filename)s:%(lineno)d %(message)s",  # noqa: E501
        },
    },
    "handlers": {
        "stdout": {
            "class": "logging.StreamHandler",
            "level": "DEBUG",
            "formatter": "standard",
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
