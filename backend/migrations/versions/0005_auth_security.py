"""Add revocable refresh sessions and shared authentication rate-limit counters.

Revision ID: 0005_auth_security
Revises: 0004_spatial_integrity
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0005_auth_security"
down_revision = "0004_spatial_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "refresh_token_sessions" not in tables:
        op.create_table(
        "refresh_token_sessions",
        sa.Column("jti", sa.String(length=36), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_jti", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("jti"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_sessions_token_hash"),
        )
    refresh_indexes = {item["name"] for item in inspect(op.get_bind()).get_indexes("refresh_token_sessions")}
    for name, columns in (
        ("ix_refresh_token_sessions_family_id", ["family_id"]),
        ("ix_refresh_token_sessions_user_id", ["user_id"]),
        ("ix_refresh_token_sessions_expires_at", ["expires_at"]),
        ("ix_refresh_sessions_family_state", ["family_id", "revoked_at", "expires_at"]),
    ):
        if name not in refresh_indexes:
            op.create_index(name, "refresh_token_sessions", columns)

    if "auth_rate_limit_buckets" not in tables:
        op.create_table(
        "auth_rate_limit_buckets",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key"),
        )
    rate_indexes = {item["name"] for item in inspect(op.get_bind()).get_indexes("auth_rate_limit_buckets")}
    if "ix_auth_rate_limit_buckets_expires_at" not in rate_indexes:
        op.create_index("ix_auth_rate_limit_buckets_expires_at", "auth_rate_limit_buckets", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_auth_rate_limit_buckets_expires_at", table_name="auth_rate_limit_buckets")
    op.drop_table("auth_rate_limit_buckets")
    op.drop_index("ix_refresh_sessions_family_state", table_name="refresh_token_sessions")
    op.drop_index("ix_refresh_token_sessions_expires_at", table_name="refresh_token_sessions")
    op.drop_index("ix_refresh_token_sessions_user_id", table_name="refresh_token_sessions")
    op.drop_index("ix_refresh_token_sessions_family_id", table_name="refresh_token_sessions")
    op.drop_table("refresh_token_sessions")
