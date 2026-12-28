import json
import logging
import sys

import pytest
from pydantic import ValidationError

from parley.config import Settings
from parley.config.logging import JsonFormatter
from parley.llm.google import google_kwargs


def make_record(exc_info: bool = False) -> logging.LogRecord:
    """A log record like the request middleware writes."""
    info = None
    if exc_info:
        try:
            raise ValueError("boom")
        except ValueError:
            info = sys.exc_info()
    record = logging.LogRecord(
        "parley.api", logging.WARNING, "app.py", 42, "slow %s", ("query",), info
    )
    record.request_id = "abc123"
    return record


def test_json_log_line_is_what_cloud_logging_reads() -> None:
    """Severity, message and request ID are top-level JSON fields."""
    entry = json.loads(JsonFormatter().format(make_record()))

    assert entry["severity"] == "WARNING"
    assert entry["message"] == "slow query"
    assert entry["request_id"] == "abc123"
    assert entry["logging.googleapis.com/sourceLocation"]["line"] == 42


def test_json_log_line_keeps_the_stack_trace_in_the_message() -> None:
    """Error Reporting needs the traceback inside the message, on one JSON line."""
    line = JsonFormatter().format(make_record(exc_info=True))

    assert "\n" not in line
    assert "ValueError: boom" in json.loads(line)["message"]


def test_vertex_backend_uses_project_and_no_api_key() -> None:
    """On Vertex AI the service account authenticates, never the API key."""
    config = Settings(
        google_backend="vertex", gcp_project="parley-prod", google_api_key="k"
    )

    assert google_kwargs(config) == {
        "vertexai": True,
        "project": "parley-prod",
        "location": "global",
    }


def test_api_key_backend_passes_the_key() -> None:
    """The Gemini API backend sends the key explicitly."""
    config = Settings(google_backend="api_key", google_api_key="k")

    assert google_kwargs(config) == {"google_api_key": "k"}


def test_vertex_without_project_fails_at_startup() -> None:
    """A missing project is a config error, not a failed first request."""
    with pytest.raises(ValidationError, match="GCP_PROJECT"):
        Settings(google_backend="vertex", gcp_project="")
