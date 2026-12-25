from enum import StrEnum

from pydantic import BaseModel, Field


class Comparator(StrEnum):
    """Comparison operators allowed in filters."""

    eq = "="
    ne = "!="
    lt = "<"
    lte = "<="
    gt = ">"
    gte = ">="


class Aggregation(StrEnum):
    """Aggregations allowed on a column."""

    COUNT = "count"
    SUM = "sum"
    AVG = "avg"
    MIN = "min"
    MAX = "max"


class Filter(BaseModel):
    """One `column op value` condition."""

    column: str
    op: Comparator
    value: float | int | str


class QueryIntent(BaseModel):
    """Typed query request: exactly one of `metric` or `aggregation`."""

    metric: str | None = None
    aggregation: Aggregation | None = None
    measure: str | None = Field(
        default=None,
        description="Column to aggregate. Null with aggregation=count means count rows.",
    )
    group_by: str | None = None
    filters: list[Filter] = Field(default_factory=list)
    order_desc: bool = Field(
        default=True,
        description="Sort direction for a ranking; only has effect when top_n is set. "
        "True for highest-first (top), false for lowest-first (bottom/cheapest).",
    )
    top_n: int | None = Field(
        default=None,
        description="Only set when the user explicitly asks for a fixed number of "
        "ranked results (e.g. 'top 5 payment types'). Leave null otherwise.",
    )
