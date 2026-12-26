"""Add optional soil pH fields on crop_reports and crop_report_fertilizers table.

Revision ID: 0009_soil_ph_and_fertilizers
Revises: 0008_app_settings
Create Date: 2026-12-26
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_soil_ph_and_fertilizers"
down_revision: Union[str, None] = "0008_app_settings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    cr_cols = {c["name"] for c in insp.get_columns("crop_reports")}
    missing = [
        ("soil_ph", sa.Float()),
        ("soil_ph_source", sa.String(length=60)),
        ("soil_test_date", sa.Date()),
    ]
    to_add = [(n, t) for n, t in missing if n not in cr_cols]
    if to_add:
        with op.batch_alter_table("crop_reports") as batch_op:
            for name, typ in to_add:
                batch_op.add_column(sa.Column(name, typ, nullable=True))

    if "crop_report_fertilizers" not in insp.get_table_names():
        op.create_table(
            "crop_report_fertilizers",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("crop_report_id", sa.Integer(), nullable=False),
            sa.Column("fertilizer_name", sa.String(length=150), nullable=False),
            sa.Column("fertilizer_category", sa.String(length=60), nullable=True),
            sa.Column("nutrient_composition", sa.String(length=255), nullable=True),
            sa.Column("nutrient_n_pct", sa.Float(), nullable=True),
            sa.Column("nutrient_p_pct", sa.Float(), nullable=True),
            sa.Column("nutrient_k_pct", sa.Float(), nullable=True),
            sa.Column("other_nutrients", sa.String(length=255), nullable=True),
            sa.Column("quantity", sa.Float(), nullable=True),
            sa.Column("quantity_unit", sa.String(length=40), nullable=True),
            sa.Column("application_date", sa.Date(), nullable=True),
            sa.Column("application_timing", sa.String(length=120), nullable=True),
            sa.Column("application_method", sa.String(length=60), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["crop_report_id"], ["crop_reports.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_crop_report_fertilizers_id", "crop_report_fertilizers", ["id"])
        op.create_index(
            "ix_crop_report_fertilizers_crop_report_id",
            "crop_report_fertilizers",
            ["crop_report_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if "crop_report_fertilizers" in insp.get_table_names():
        op.drop_index("ix_crop_report_fertilizers_crop_report_id", table_name="crop_report_fertilizers")
        op.drop_index("ix_crop_report_fertilizers_id", table_name="crop_report_fertilizers")
        op.drop_table("crop_report_fertilizers")

    cr_cols = {c["name"] for c in insp.get_columns("crop_reports")}
    drop_list = [n for n in ("soil_test_date", "soil_ph_source", "soil_ph") if n in cr_cols]
    if drop_list:
        with op.batch_alter_table("crop_reports") as batch_op:
            for name in drop_list:
                batch_op.drop_column(name)
