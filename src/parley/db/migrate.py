from alembic import command
from alembic.config import Config


def alembic_config(url: str | None = None) -> Config:
    """Alembic config built in code, so it works from the installed package."""
    config = Config()
    config.set_main_option("script_location", "parley.db:migrations")
    if url:
        # configparser treats % as interpolation, so escape it in passwords.
        config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def upgrade(url: str | None = None) -> None:
    """Apply every pending migration."""
    command.upgrade(alembic_config(url), "head")


if __name__ == "__main__":
    upgrade()
