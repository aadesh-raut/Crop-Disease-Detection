"""Add Phase 3 crop report, weather wind speed, and risk assessment columns.

Revision ID: 0003_phase3_report_weather_risk
Revises: 0002_expand_domain_models
Create Date: 2026-12-22
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_phase3_report_weather_risk"
down_revision: Union[str, None] = "0002_expand_domain_models"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("crop_reports") as batch_op:
        batch_op.add_column(sa.Column("district", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("state", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("symptoms_first_noticed", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("pest_observations", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("whitefly_observed", sa.Boolean(), nullable=True))

    with op.batch_alter_table("weather_records") as batch_op:
        batch_op.add_column(sa.Column("wind_speed_kmh", sa.Float(), nullable=True))

    with op.batch_alter_table("risk_assessments") as batch_op:
        batch_op.add_column(sa.Column("factors_reducing_risk", sa.JSON(), nullable=True))
        batch_op.alter_column(
            "risk_category",
            existing_type=sa.Enum(
                "FEW_FAVOURABLE_CONDITIONS",
                "SOME_FAVOURABLE_CONDITIONS",
                "SEVERAL_FAVOURABLE_CONDITIONS",
                "INSUFFICIENT_DATA",
                name="risk_category",
            ),
            type_=sa.Enum(
                "LOW",
                "MODERATE",
                "ELEVATED",
                "INSUFFICIENT_DATA",
                name="risk_category",
            ),
            existing_nullable=False,
        )

    # Safely remap any pre-existing enum names if rows already exist
    op.execute(
        "UPDATE risk_assessments SET risk_category = 'LOW' "
        "WHERE risk_category = 'FEW_FAVOURABLE_CONDITIONS'"
    )
    op.execute(
        "UPDATE risk_assessments SET risk_category = 'MODERATE' "
        "WHERE risk_category = 'SOME_FAVOURABLE_CONDITIONS'"
    )
    op.execute(
        "UPDATE risk_assessments SET risk_category = 'ELEVATED' "
        "WHERE risk_category = 'SEVERAL_FAVOURABLE_CONDITIONS'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE risk_assessments SET risk_category = 'FEW_FAVOURABLE_CONDITIONS' "
        "WHERE risk_category = 'LOW'"
    )
    op.execute(
        "UPDATE risk_assessments SET risk_category = 'SOME_FAVOURABLE_CONDITIONS' "
        "WHERE risk_category = 'MODERATE'"
    )
    op.execute(
        "UPDATE risk_assessments SET risk_category = 'SEVERAL_FAVOURABLE_CONDITIONS' "
        "WHERE risk_category = 'ELEVATED'"
    )

    with op.batch_alter_table("risk_assessments") as batch_op:
        batch_op.alter_column(
            "risk_category",
            existing_type=sa.Enum(
                "LOW",
                "MODERATE",
                "ELEVATED",
                "INSUFFICIENT_DATA",
                name="risk_category",
            ),
            type_=sa.Enum(
                "FEW_FAVOURABLE_CONDITIONS",
                "SOME_FAVOURABLE_CONDITIONS",
                "SEVERAL_FAVOURABLE_CONDITIONS",
                "INSUFFICIENT_DATA",
                name="risk_category",
            ),
            existing_nullable=False,
        )
        batch_op.drop_column("factors_reducing_risk")

    with op.batch_alter_table("weather_records") as batch_op:
        batch_op.drop_column("wind_speed_kmh")

    with op.batch_alter_table("crop_reports") as batch_op:
        batch_op.drop_column("whitefly_observed")
        batch_op.drop_column("pest_observations")
        batch_op.drop_column("symptoms_first_noticed")
        batch_op.drop_column("state")
        batch_op.drop_column("district")
