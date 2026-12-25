from typing import Protocol, runtime_checkable


@runtime_checkable
class Engine(Protocol):
    """Interface every query engine implements."""

    name: str

    def source_expr(self) -> str:
        """Return the FROM target of the dataset."""
        ...

    def placeholder(self, index: int) -> str:
        """Return the parameter placeholder for the value at `index`."""
        ...

    def catalog(self) -> dict[str, str]:
        """Return the column name -> type whitelist."""
        ...

    def execute(self, sql: str, params: list) -> list[dict]:
        """Run a parameterized query and return rows as dicts."""
        ...
