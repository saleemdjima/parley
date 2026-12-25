import logging
from dataclasses import dataclass

from parley.config import settings
from parley.engines.base import Engine
from parley.sql.schema import Aggregation, QueryIntent

logger = logging.getLogger(__name__)

DEFAULT_GROUP_LIMIT = 20

AGG_SQL = {
    Aggregation.COUNT: "COUNT",
    Aggregation.SUM: "SUM",
    Aggregation.AVG: "AVG",
    Aggregation.MIN: "MIN",
    Aggregation.MAX: "MAX",
}
NUMERIC_TYPES = ("INT", "DOUBLE", "FLOAT", "REAL", "DECIMAL", "NUMERIC", "HUGEINT")
TEMPORAL_TYPES = ("TIMESTAMP", "DATE", "TIME")


@dataclass(frozen=True)
class MetricRegistry:
    """Named metric expressions and their descriptions."""

    expressions: dict[str, str]
    descriptions: dict[str, str]


def quote_identifier(name: str) -> str:
    """Quote a column name as a SQL identifier."""
    return '"' + name.replace('"', '""') + '"'


def is_numeric(sql_type: str) -> bool:
    """Whether a SQL type is numeric."""
    return any(t in sql_type.upper() for t in NUMERIC_TYPES)


def is_orderable(sql_type: str) -> bool:
    """Whether a SQL type is numeric or temporal."""
    return is_numeric(sql_type) or any(t in sql_type.upper() for t in TEMPORAL_TYPES)


def measure_expression(
    intent: QueryIntent, catalog: dict[str, str], metrics: MetricRegistry
) -> str:
    """Return the SELECT expression for the intent's measure."""
    if intent.metric is not None:
        if intent.metric not in metrics.expressions:
            raise ValueError(f"Unknown metric: {intent.metric}")
        return metrics.expressions[intent.metric]

    if intent.aggregation is None:
        raise ValueError("intent needs a metric or an aggregation")

    if intent.aggregation is Aggregation.COUNT and intent.measure is None:
        return "COUNT(*)"

    column = intent.measure
    if column is None:
        raise ValueError(f"{intent.aggregation} needs a measure column")
    if column not in catalog:
        raise ValueError(f"Unknown measure column: {column}")

    sql_type = catalog[column]
    if intent.aggregation in (Aggregation.SUM, Aggregation.AVG) and not is_numeric(
        sql_type
    ):
        raise ValueError(
            f"{intent.aggregation} needs a numeric column, got {column} ({sql_type})"
        )
    if intent.aggregation in (Aggregation.MIN, Aggregation.MAX) and not is_orderable(
        sql_type
    ):
        raise ValueError(
            f"{intent.aggregation} needs an orderable column, got {column} ({sql_type})"
        )

    return f"{AGG_SQL[intent.aggregation]}({quote_identifier(column)})"


def build_query(
    intent: QueryIntent,
    catalog: dict[str, str],
    engine: Engine,
    metrics: MetricRegistry,
    source: str | None = None,
) -> tuple[str, list]:
    """Turn a typed intent into a parameterized query."""
    if intent.group_by and intent.group_by not in catalog:
        raise ValueError(f"Unknown group_by column: {intent.group_by}")
    for predicate in intent.filters:
        if predicate.column not in catalog:
            raise ValueError(f"Unknown filter column: {predicate.column}")

    select = f"{measure_expression(intent, catalog, metrics)} AS value"

    group_column = quote_identifier(intent.group_by) if intent.group_by else None
    if group_column:
        select = f"{group_column}, {select}"

    from_target = source if source is not None else engine.source_expr()
    clauses = [f"SELECT {select}", f"FROM {from_target}"]
    params: list = []

    if intent.filters:
        conditions = []
        for index, predicate in enumerate(intent.filters):
            placeholder = engine.placeholder(index)
            column = quote_identifier(predicate.column)
            conditions.append(f"{column} {predicate.op.value} {placeholder}")
            params.append(predicate.value)
        clauses.append("WHERE " + " AND ".join(conditions))

    if group_column:
        clauses.append(f"GROUP BY {group_column}")
        # Fixed order keeps the generated SQL deterministic.
        descending = intent.top_n is None or intent.order_desc
        clauses.append(f"ORDER BY value {'DESC' if descending else 'ASC'}")
        limit = intent.top_n if intent.top_n is not None else DEFAULT_GROUP_LIMIT
        clauses.append(f"LIMIT {max(1, min(limit, settings.max_limit))}")

    sql = " ".join(clauses)
    logger.debug("build_query sql=%s params=%s", sql, params)
    return sql, params
