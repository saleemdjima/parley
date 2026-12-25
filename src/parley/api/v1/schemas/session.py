from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from parley.api.v1.schemas.common import ApiModel


class User(ApiModel):
    """The singed-in member."""

    id: str
    display_name: str
    email: str | None
    created_at: datetime


class Quota(ApiModel):
    """Daily question allowance of the current session."""

    questions_per_day: int
    questions_used_today: int


class Session(ApiModel):
    """Who is calling and what they are allowed to do."""

    kind: Literal["guest", "member"]
    user: User | None
    can_create_datasets: bool
    quota: Quota


class UserUpdate(ApiModel):
    """Editable fields of a member's profile."""

    display_name: Annotated[str, Field(min_length=2, max_length=32)]
