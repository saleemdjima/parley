from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import BYTEA, JSONB

# Deterministic constraint names, so Alembic can find and drop them later.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_N_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)


def created_at() -> sa.Column[datetime]:
    """A creation timestamp set by the database."""
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )


users = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("google_sub", sa.Text, unique=True),
    sa.Column("email", sa.Text),
    sa.Column("display_name", sa.Text),
    created_at(),
    sa.Column("deleted_at", sa.DateTime(timezone=True)),
    sa.CheckConstraint("kind in ('guest', 'member')", name="kind"),
)

sessions = sa.Table(
    "sessions",
    metadata,
    sa.Column("token_hash", BYTEA, primary_key=True),
    sa.Column(
        "user_id",
        sa.Text,
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    created_at(),
    sa.Column(
        "last_seen_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
)

datasets = sa.Table(
    "datasets",
    metadata,
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column("owner_id", sa.Text, sa.ForeignKey("users.id", ondelete="CASCADE")),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("source_type", sa.Text, nullable=False),
    sa.Column("source_url", sa.Text),
    sa.Column("original_filename", sa.Text),
    sa.Column("storage_uri", sa.Text),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("columns", JSONB, nullable=False),
    sa.Column("metrics", JSONB, nullable=False),
    sa.Column("row_count", sa.BigInteger, nullable=False),
    sa.Column("size_bytes", sa.BigInteger),
    sa.Column("coverage", JSONB),
    created_at(),
    sa.Column("deleted_at", sa.DateTime(timezone=True)),
    sa.CheckConstraint("source_type in ('sample', 'url', 'upload')", name="source_type"),
    sa.CheckConstraint("status in ('importing', 'ready', 'failed')", name="status"),
    sa.Index(
        "uq_datasets_owner_source_url",
        "owner_id",
        "source_url",
        unique=True,
        postgresql_where=sa.text("deleted_at is null"),
    ),
)

conversations = sa.Table(
    "conversations",
    metadata,
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column(
        "owner_id", sa.Text, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    ),
    sa.Column("dataset_id", sa.Text, sa.ForeignKey("datasets.id"), nullable=False),
    sa.Column("title", sa.Text, nullable=False),
    created_at(),
    sa.Column(
        "updated_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    ),
)
sa.Index(
    "ix_conversations_owner_dataset_updated",
    conversations.c.owner_id,
    conversations.c.dataset_id,
    conversations.c.updated_at.desc(),
)

turns = sa.Table(
    "turns",
    metadata,
    sa.Column("id", sa.Text, primary_key=True),
    sa.Column(
        "conversation_id",
        sa.Text,
        sa.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    ),
    sa.Column("question", sa.Text, nullable=False),
    sa.Column("language", sa.Text, nullable=False),
    sa.Column("route", sa.Text, nullable=False),
    sa.Column("answer", sa.Text, nullable=False),
    sa.Column("verified", sa.Boolean, nullable=False),
    sa.Column("query", JSONB),
    sa.Column("chart", JSONB),
    sa.Column("sources", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
    sa.Column("usage", JSONB, nullable=False),
    created_at(),
    sa.Index("ix_turns_conversation_created", "conversation_id", "created_at"),
)

usage_daily = sa.Table(
    "usage_daily",
    metadata,
    sa.Column(
        "user_id",
        sa.Text,
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    sa.Column("day", sa.Date, primary_key=True),
    sa.Column("questions", sa.Integer, nullable=False, server_default="0"),
    sa.Column("input_tokens", sa.BigInteger, nullable=False, server_default="0"),
    sa.Column("output_tokens", sa.BigInteger, nullable=False, server_default="0"),
    sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False, server_default="0"),
    sa.Column("bytes_processed", sa.BigInteger, nullable=False, server_default="0"),
)
