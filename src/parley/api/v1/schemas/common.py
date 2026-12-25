from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict

Language = Literal["fr", "en"]
T = TypeVar("T")


class ApiModel(BaseModel):
    """Base class of every contract model."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Page(ApiModel, Generic[T]):
    """A page of results with an opaque cursor to the next one."""

    items: list[T]
    next_cursor: str | None = None
