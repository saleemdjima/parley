"""LLM analysis of a user dataset: queryability verdict and validated metrics."""

import logging
import re
from dataclasses import dataclass

from pydantic import BaseModel, Field

from parley import llm
from parley.sql.builder import MetricRegistry

logger = logging.getLogger(__name__)

MAX_METRICS = 6
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
DISALLOWED = (";", "--", "/*", "*/")
EMPTY_REGISTRY = MetricRegistry(expressions={}, descriptions={})

ALLOWED_TOKENS = frozenset(
    {
        "AVG",
        "SUM",
        "COUNT",
        "MIN",
        "MAX",
        "MEDIAN",
        "STDDEV",
        "VARIANCE",
        "NULLIF",
        "COALESCE",
        "ABS",
        "ROUND",
        "FLOOR",
        "CEIL",
        "GREATEST",
        "LEAST",
        "CAST",
        "AS",
        "DISTINCT",
        "CASE",
        "WHEN",
        "THEN",
        "ELSE",
        "END",
        "AND",
        "OR",
        "NOT",
        "NULL",
        "IS",
        "IN",
        "BETWEEN",
        "INT",
        "INTEGER",
        "BIGINT",
        "DOUBLE",
        "FLOAT",
        "DECIMAL",
        "NUMERIC",
        "REAL",
    }
)

ANALYSIS_PROMPT = """You are given the columns of {description}. First decide whether this
dataset can answer analytical questions with SQL aggregations (counts, sums, averages,
groupings). A normal tabular dataset with numeric, temporal or categorical columns is
queryable; set queryable=false only if the columns cannot support meaningful aggregate
analysis (for example a single opaque blob/text column, or no usable columns).

Columns (name: type):
{columns}

If queryable, propose up to {max} useful metrics a user might ask for, each a SINGLE
DuckDB SQL aggregate expression over ONLY these columns:
- One aggregate expression, e.g. AVG(fare_amount) or SUM(a) / NULLIF(SUM(b), 0). No
  SELECT, FROM, subqueries, semicolons or comments.
- Use only the column names listed above, spelled exactly.
- name: a short snake_case identifier. description: a brief phrase.

Always set reason to a brief justification (required when not queryable). If not
queryable, return an empty metrics list."""


class _Metric(BaseModel):
    """A metric proposed by the model."""

    name: str = Field(description="short snake_case identifier")
    expression: str = Field(description="single DuckDB aggregate expression")
    description: str = Field(description="brief phrase describing the metric")


class _Analysis(BaseModel):
    """Analysis as returned by the model."""

    queryable: bool = Field(
        description="whether the dataset supports analytical SQL aggregation questions"
    )
    reason: str = Field(description="brief justification, required when not queryable")
    metrics: list[_Metric] = Field(default_factory=list)


@dataclass(frozen=True)
class DatasetAnalysis:
    """Validated analysis of a dataset."""

    queryable: bool
    reason: str
    metrics: MetricRegistry


def _slug(name: str) -> str:
    """Normalize a metric name to snake_case."""
    return re.sub(r"[^a-z0-9_]+", "_", name.strip().lower()).strip("_")


def _expression_is_safe(expression: str, columns_upper: set[str]) -> bool:
    """Whether an expression uses only known columns and allowed functions."""
    if any(bad in expression for bad in DISALLOWED):
        return False
    for token in IDENT_RE.findall(expression):
        upper = token.upper()
        if upper in columns_upper or upper in ALLOWED_TOKENS:
            continue
        return False
    return True


def _build_registry(metrics: list[_Metric], columns_upper: set[str]) -> MetricRegistry:
    """Keep the safe, unique metrics as a registry."""
    expressions: dict[str, str] = {}
    descriptions: dict[str, str] = {}
    for metric in metrics[:MAX_METRICS]:
        name = _slug(metric.name)
        if not name or name in expressions:
            continue
        if not _expression_is_safe(metric.expression, columns_upper):
            logger.debug("rejected generated metric %s expr=%r", name, metric.expression)
            continue
        expressions[name] = metric.expression
        descriptions[name] = metric.description.strip()
    return MetricRegistry(expressions=expressions, descriptions=descriptions)


def analyze_dataset(columns: dict[str, str], description: str) -> DatasetAnalysis:
    """Decide whether a dataset is queryable and propose validated metrics."""
    columns_upper = {name.upper() for name in columns}
    rendered = "\n".join(f"- {name}: {typ}" for name, typ in columns.items())
    prompt = ANALYSIS_PROMPT.format(
        description=description, max=MAX_METRICS, columns=rendered
    )
    result = llm.extract(prompt, _Analysis)

    if not result.queryable:
        reason = result.reason.strip() or "Not suitable for analytical queries."
        logger.debug("dataset deemed not queryable: %s", reason)
        return DatasetAnalysis(False, reason, EMPTY_REGISTRY)

    registry = _build_registry(result.metrics, columns_upper)
    logger.debug("analyze_dataset queryable metrics=%d", len(registry.expressions))
    return DatasetAnalysis(True, result.reason.strip(), registry)
