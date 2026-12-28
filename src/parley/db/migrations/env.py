from alembic import context
from sqlalchemy import create_engine, pool

from parley.config import settings
from parley.db.engine import to_sqlalchemy_url
from parley.db.tables import metadata


def database_url() -> str:
    """The URL to migrate: an explicit -x url=..., else the direct settings URL."""
    url = context.get_x_argument(as_dictionary=True).get("url") or settings.migration_url
    if not url:
        raise RuntimeError("No database URL: set DATABASE_URL_DIRECT or DATABASE_URL.")
    return to_sqlalchemy_url(url)


def include_name(name: str | None, type_: str, parent_names: object) -> bool:
    """Compare only parley's tables; LangGraph owns its checkpoint and store tables."""
    if type_ == "table":
        return name in metadata.tables
    return True


def run_migrations_offline() -> None:
    """Print the migration SQL instead of running it."""
    context.configure(
        url=database_url(),
        target_metadata=metadata,
        include_name=include_name,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run the migrations against the database."""
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=metadata, include_name=include_name
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
