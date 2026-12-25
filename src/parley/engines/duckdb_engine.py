import logging

from parley.sql import catalog as duckdb_catalog
from parley.sql.engine import execute as duckdb_execute

logger = logging.getLogger(__name__)


class DuckDBEngine:
    """Query engine over local or remote Parquet files."""

    name = "duckdb"

    def source_expr(self) -> str:
        """Return the read_parquet(...) target of the configured files."""
        return duckdb_catalog.source_expr()

    def placeholder(self, index: int) -> str:
        """Return the DuckDB placeholder (?)."""
        return "?"

    def catalog(self) -> dict[str, str]:
        """Return the taxi catalog's columns."""
        return duckdb_catalog.build_catalog()

    def execute(self, sql: str, params: list) -> list[dict]:
        """Run a parameterized query and return rows as dicts."""
        return duckdb_execute(sql, params)
