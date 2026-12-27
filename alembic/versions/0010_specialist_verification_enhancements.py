"""Add SUSPENDED verification status and optional specialist location/graduation/reason columns.

Revision ID: 0010_specialist_verification_enhancements
Revises: 0009_soil_ph_and_fertilizers
Create Date: 2026-12-26
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_specialist_verification_enhancements"
down_revision: Union[str, None] = "0009_soil_ph_and_fertilizers"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_ENUM = sa.Enum(
    "PENDING",
    "UNDER_REVIEW",
    "AI_REVIEWED",
    "APPROVED",
    "REJECTED",
    "MORE_INFORMATION_REQUIRED",
    name="verification_status",
)

_NEW_ENUM = sa.Enum(
    "PENDING",
    "UNDER_REVIEW",
    "AI_REVIEWED",
    "APPROVED",
    "REJECTED",
    "MORE_INFORMATION_REQUIRED",
    "SUSPENDED",
    name="verification_status",
)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    sp_cols = {c["name"] for c in insp.get_columns("specialist_profiles")}
    add_cols = [
        ("state", sa.String(length=120)),
        ("district", sa.String(length=120)),
        ("graduation_year", sa.Integer()),
        ("last_decision_reason", sa.Text()),
        ("suspension_reason", sa.Text()),
        ("suspended_at", sa.DateTime(timezone=True)),
    ]

    with op.batch_alter_table("specialist_profiles") as batch_op:
        for name, typ in add_cols:
            if name not in sp_cols:
                batch_op.add_column(sa.Column(name, typ, nullable=True))
        batch_op.alter_column(
            "verification_status",
            existing_type=_OLD_ENUM,
            type_=_NEW_ENUM,
            existing_nullable=False,
        )

    existing_idx = {ix["name"] for ix in insp.get_indexes("specialist_profiles")}
    if "ix_specialist_profiles_district" not in existing_idx:
        op.create_index("ix_specialist_profiles_district", "specialist_profiles", ["district"])

    with op.batch_alter_table("specialist_verification_history") as batch_op:
        batch_op.alter_column(
            "previous_status",
            existing_type=_OLD_ENUM,
            type_=_NEW_ENUM,
            existing_nullable=True,
        )
        batch_op.alter_column(
            "new_status",
            existing_type=_OLD_ENUM,
            type_=_NEW_ENUM,
            existing_nullable=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    op.execute(
        "UPDATE specialist_profiles SET verification_status = 'UNDER_REVIEW' "
        "WHERE verification_status = 'SUSPENDED'"
    )
    op.execute(
        "UPDATE specialist_verification_history SET previous_status = 'UNDER_REVIEW' "
        "WHERE previous_status = 'SUSPENDED'"
    )
    op.execute(
        "UPDATE specialist_verification_history SET new_status = 'UNDER_REVIEW' "
        "WHERE new_status = 'SUSPENDED'"
    )

    with op.batch_alter_table("specialist_verification_history") as batch_op:
        batch_op.alter_column(
            "previous_status",
            existing_type=_NEW_ENUM,
            type_=_OLD_ENUM,
            existing_nullable=True,
        )
        batch_op.alter_column(
            "new_status",
            existing_type=_NEW_ENUM,
            type_=_OLD_ENUM,
            existing_nullable=False,
        )

    existing_idx = {ix["name"] for ix in insp.get_indexes("specialist_profiles")}
    if "ix_specialist_profiles_district" in existing_idx:
        op.drop_index("ix_specialist_profiles_district", table_name="specialist_profiles")

    sp_cols = {c["name"] for c in insp.get_columns("specialist_profiles")}
    drop_cols = (
        "suspended_at",
        "suspension_reason",
        "last_decision_reason",
        "graduation_year",
        "district",
        "state",
    )
    with op.batch_alter_table("specialist_profiles") as batch_op:
        batch_op.alter_column(
            "verification_status",
            existing_type=_NEW_ENUM,
            type_=_OLD_ENUM,
            existing_nullable=False,
        )
        for name in drop_cols:
            if name in sp_cols:
                batch_op.drop_column(name)
