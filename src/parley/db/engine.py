from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

POSTGRES_SCHEME = "postgresql://"
PSYCOPG_SCHEME = "postgresql+psycopg://"


def to_sqlalchemy_url(url: str) -> str:
    """Point a postgresql:// URL at the psycopg 3 driver."""
    if not url.startswith(POSTGRES_SCHEME):
        raise ValueError("Database URL must start with postgresql://")
    return PSYCOPG_SCHEME + url.removeprefix(POSTGRES_SCHEME)


def create_engine(url: str) -> AsyncEngine:
    """Build the async engine used by the app."""
    return create_async_engine(
        to_sqlalchemy_url(url),
        pool_pre_ping=True,
        connect_args={"prepare_threshold": None},
    )
