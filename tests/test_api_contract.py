from datetime import datetime

import pytest
from pydantic import ValidationError

from parley.api.v1.schemas.generated import (
    ErrorEvent,
    MessageCreate,
    Quota,
    SqlEvent,
    StreamEvent,
    User,
)


def test_models_are_frozen() -> None:
    """Generated models keep frozen=True from ApiModel."""
    quota = Quota(questions_per_day=15, questions_used_today=0)
    with pytest.raises(ValidationError):
        quota.questions_used_today = 1


def test_unknown_fields_are_rejected() -> None:
    """additionalProperties: false becomes extra='forbid'."""
    with pytest.raises(ValidationError):
        MessageCreate.model_validate({"message": "hi", "admin": True})


def test_message_length_is_enforced() -> None:
    """Field constraints from the spec are applied."""
    with pytest.raises(ValidationError):
        MessageCreate(message="")
    with pytest.raises(ValidationError):
        MessageCreate(message="x" * 2001)


def test_stream_event_is_chosen_by_its_event_field() -> None:
    """The discriminator picks the event model from the event field."""
    event = StreamEvent.model_validate({"event": "sql", "sql": "SELECT 1"})
    assert isinstance(event.root, SqlEvent)

    error = StreamEvent.model_validate(
        {
            "event": "error",
            "error": {"code": "llm_unavailable", "message": "down", "request_id": "r1"},
        }
    )
    assert isinstance(error.root, ErrorEvent)


def test_unknown_stream_event_is_rejected() -> None:
    """An event value outside the union fails validation."""
    with pytest.raises(ValidationError):
        StreamEvent.model_validate({"event": "debug", "state": {}})


def test_datetimes_must_carry_a_timezone() -> None:
    """date-time fields reject naive datetimes."""
    with pytest.raises(ValidationError):
        User(id="usr_1", display_name="Ana", email=None, created_at=datetime(2026, 1, 1))
