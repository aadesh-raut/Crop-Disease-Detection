"""Add preferred_language column to users table.

Revision ID: 0007_user_preferred_language
Revises: 0006_multi_images_language_and_msg_media
Create Date: 2026-12-22
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_user_preferred_language"
down_revision: Union[str, None] = "0006_multi_images_language_and_msg_media"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    user_cols = {c["name"] for c in insp.get_columns("users")}
    if "preferred_language" not in user_cols:
        with op.batch_alter_table("users") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "preferred_language",
                    sa.String(length=16),
                    nullable=False,
                    server_default="en",
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    user_cols = {c["name"] for c in insp.get_columns("users")}
    if "preferred_language" in user_cols:
        with op.batch_alter_table("users") as batch_op:
            batch_op.drop_column("preferred_language")
