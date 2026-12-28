from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection

from parley.db.ids import IdPrefix, new_id
from parley.db.tables import users


@dataclass(frozen=True)
class UserRow:
    """A user as stored in the database."""

    id: str
    kind: str
    google_sub: str | None
    email: str | None
    display_name: str | None
    created_at: datetime


async def create_guest(conn: AsyncConnection) -> UserRow:
    """Insert a new guest user and return it."""
    statement = (
        sa.insert(users)
        .values(id=new_id(IdPrefix.USER), kind="guest")
        .returning(*user_columns())
    )
    result = await conn.execute(statement)
    return UserRow(**result.one()._mapping)


async def get_user(conn: AsyncConnection, user_id: str) -> UserRow | None:
    """Return a live (not deleted) user, or None."""
    statement = sa.select(*user_columns()).where(
        users.c.id == user_id, users.c.deleted_at.is_(None)
    )
    row = (await conn.execute(statement)).one_or_none()
    return UserRow(**row._mapping) if row else None


def user_columns() -> list[sa.Column[object]]:
    """The columns that make up a UserRow."""
    return [users.c[name] for name in UserRow.__dataclass_fields__]
