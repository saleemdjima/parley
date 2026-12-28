import pytest
import sqlalchemy as sa
from alembic import command
from sqlalchemy.ext.asyncio import AsyncConnection

from parley.db.ids import ALPHABET, RANDOM_LENGTH, IdPrefix, new_id
from parley.db.migrate import alembic_config
from parley.db.tables import users
from parley.db.users import create_guest, get_user

pytestmark = pytest.mark.anyio


def test_new_id_has_prefix_and_random_body() -> None:
    """IDs are prefixed, fixed-length and drawn from the URL-safe alphabet."""
    dataset_id = new_id(IdPrefix.DATASET)

    prefix, body = dataset_id.split("_", 1)
    assert prefix == "ds"
    assert len(body) == RANDOM_LENGTH
    assert set(body) <= set(ALPHABET)


def test_new_ids_do_not_repeat() -> None:
    """Many IDs in a row are all distinct."""
    ids = {new_id(IdPrefix.TURN) for _ in range(10_000)}

    assert len(ids) == 10_000


def test_migrations_match_the_tables_and_downgrade(migrated_url: str) -> None:
    """No drift between tables.py and the migrations, and downgrade works."""
    config = alembic_config(migrated_url)

    command.check(config)
    command.downgrade(config, "base")
    command.upgrade(config, "head")


async def test_create_guest_then_get_it(conn: AsyncConnection) -> None:
    """A new guest can be read back by ID."""
    guest = await create_guest(conn)

    assert guest.id.startswith("usr_")
    assert guest.kind == "guest"
    assert await get_user(conn, guest.id) == guest


async def test_deleted_user_is_not_returned(conn: AsyncConnection) -> None:
    """A soft-deleted user is invisible."""
    guest = await create_guest(conn)
    await conn.execute(
        sa.update(users).where(users.c.id == guest.id).values(deleted_at=sa.func.now())
    )

    assert await get_user(conn, guest.id) is None


async def test_invalid_kind_is_rejected_by_the_database(conn: AsyncConnection) -> None:
    """The CHECK constraint guards the data even if the code is wrong."""
    with pytest.raises(sa.exc.IntegrityError):
        await conn.execute(sa.insert(users).values(id="usr_x", kind="admin"))
