"""Create app_settings table for persistent global AI analysis mode.

Revision ID: 0008_app_settings
Revises: 0007_user_preferred_language
Create Date: 2026-12-22
"""

from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_app_settings"
down_revision: Union[str, None] = "0007_user_preferred_language"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "app_settings" not in insp.get_table_names():
        op.create_table(
            "app_settings",
            sa.Column("key", sa.String(length=100), nullable=False),
            sa.Column("value", sa.String(length=255), nullable=False),
            sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("key"),
        )

    existing = bind.execute(
        sa.text("SELECT value FROM app_settings WHERE key = :k"),
        {"k": "ai_analysis_mode"},
    ).fetchone()
    if existing is None:
        bind.execute(
            sa.text(
                "INSERT INTO app_settings (key, value, updated_by_user_id, updated_at) "
                "VALUES (:k, :v, NULL, :ts)"
            ),
            {
                "k": "ai_analysis_mode",
                "v": "GEMINI_DEMO",
                "ts": datetime.now(timezone.utc).isoformat(),
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "app_settings" in insp.get_table_names():
        op.drop_table("app_settings")
