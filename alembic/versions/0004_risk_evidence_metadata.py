"""Add scientific evidence metadata columns to risk_assessments.

Revision ID: 0004_risk_evidence_metadata
Revises: 0003_phase3_report_weather_risk
Create Date: 2026-12-22
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_risk_evidence_metadata"
down_revision: Union[str, None] = "0003_phase3_report_weather_risk"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("risk_assessments") as batch_op:
        batch_op.add_column(sa.Column("pathogen_name", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("evidence_metadata", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("risk_assessments") as batch_op:
        batch_op.drop_column("evidence_metadata")
        batch_op.drop_column("pathogen_name")
