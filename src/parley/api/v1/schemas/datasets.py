from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from parley.api.v1.schemas.common import ApiModel


class ColumnKind(StrEnum):
    """Engine-independent family of a column type."""

    integer = "integer"
    number = "number"
    text = "text"
    boolean = "boolean"
    date = "date"
    timestamp = "timestamp"
    other = "other"


class Column(ApiModel):
    """A column with its original name and engine type."""

    name: str
    type: str
    kind: ColumnKind
    description: str | None = None


class Metric(ApiModel):
    """A predefined computed measure the user ask for."""

    name: str
    description: str


class Coverage(ApiModel):
    """Years covered by the data."""

    start_year: int
    end_year: int


class DatasetSource(ApiModel):
    """Where the dataset came from."""

    type: Literal["sample", "url", "upload"]
    url: str | None = None
    filename: str | None = None


class DatasetCapabilities(ApiModel):
    """Optional features available on this dataset."""

    documentation: bool


class DatasetSummary(ApiModel):
    """A dataset as shown in a list."""

    id: str
    name: str
    source: DatasetSource
    status: Literal["importing", "ready", "failed"]
    row_count: int
    is_owned: bool
    created_at: datetime


class Dataset(DatasetSummary):
    """A dataset with its schema and metrics."""

    columns: list[Column]
    metrics: list[Metric]
    coverage: Coverage | None
    size_bytes: int | None
    capabilities: DatasetCapabilities


class UrlSource(ApiModel):
    """Import from a public https Parquet URL."""

    type: Literal["url"]
    url: Annotated[str, Field(min_length=1, max_length=2048)]


class DatasetCreate(ApiModel):
    """Request to add a dataset."""

    source: UrlSource
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
