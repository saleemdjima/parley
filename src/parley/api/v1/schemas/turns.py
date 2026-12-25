from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import Field

from parley.api.v1.schemas.common import ApiModel, Language
from parley.api.v1.schemas.datasets import Column

Scalar = str | int | float | bool | None


class Route(StrEnum):
    """How a question was answered."""

    sql = "sql"
    rag = "rag"
    hybrid = "hybrid"
    clarify = "clarify"


class QueryResult(ApiModel):
    """The SQL that ran and a preview of its results."""

    sql: str
    params: list[Scalar]
    columns: list[Column]
    rows: list[list[Scalar]]
    row_count: int
    truncated: bool


class Source(ApiModel):
    """A documentation passage used in the answer."""

    document: str
    page: int | None


class Usage(ApiModel):
    """Cost and timing of one answer."""

    input_tokens: int
    output_tokens: int
    cost_usd: float
    bytes_processed: int | None
    latency_ms: int
    first_progress_ms: int | None


class Turn(ApiModel):
    """One question and its answer."""

    id: str
    question: str
    language: Language
    route: Route
    answer: str
    verified: bool
    query: QueryResult | None
    chart: dict[str, Any] | None
    sources: list[Source]
    usage: Usage
    created_at: datetime


class MessageCreate(ApiModel):
    """A new question in a conversation."""

    message: Annotated[str, Field(min_length=1, max_length=2000)]
    language: Language | None = None
