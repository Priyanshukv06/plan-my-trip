"""Durable usage reservations, trip management, and geocoder provenance."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("llm_calls", sa.Column("request_id", sa.String(32), nullable=True))
    op.add_column(
        "llm_calls", sa.Column("fallback_count", sa.Integer(), nullable=False, server_default="0")
    )
    op.create_table(
        "usage_days",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("reserved_tokens", sa.Integer(), nullable=False),
    )
    op.add_column(
        "llm_calls",
        sa.Column("usage_complete", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "geocode_cache",
        sa.Column("precision", sa.String(20), nullable=False, server_default="unknown"),
    )
    with op.batch_alter_table("trips") as batch:
        batch.add_column(
            sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1")
        )
        batch.add_column(sa.Column("management_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("save_key_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("payload_hash", sa.String(64), nullable=True))
        batch.add_column(
            sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch.create_unique_constraint("uq_trips_save_key_hash", ["save_key_hash"])


def downgrade():
    op.drop_column("llm_calls", "request_id")
    op.drop_column("llm_calls", "fallback_count")
    with op.batch_alter_table("trips") as batch:
        batch.drop_constraint("uq_trips_save_key_hash", type_="unique")
        for name in (
            "schema_version",
            "management_hash",
            "save_key_hash",
            "payload_hash",
            "revoked",
        ):
            batch.drop_column(name)
    op.drop_column("geocode_cache", "precision")
    op.drop_column("llm_calls", "usage_complete")
    op.drop_table("usage_days")
