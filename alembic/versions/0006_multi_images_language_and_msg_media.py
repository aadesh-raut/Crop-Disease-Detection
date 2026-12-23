"""Add preferred_language, crop_report_images table, and case message attachment columns.

Revision ID: 0006_multi_images_language_and_msg_media
Revises: 0005_phase4_verification_and_cases
Create Date: 2026-12-22
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_multi_images_language_and_msg_media"
down_revision: Union[str, None] = "0005_phase4_verification_and_cases"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    cr_cols = {c["name"] for c in insp.get_columns("crop_reports")}
    if "preferred_language" not in cr_cols:
        with op.batch_alter_table("crop_reports") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "preferred_language",
                    sa.String(length=16),
                    nullable=False,
                    server_default="en",
                )
            )

    if "crop_report_images" not in insp.get_table_names():
        op.create_table(
            "crop_report_images",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("crop_report_id", sa.Integer(), nullable=False),
            sa.Column("original_filename", sa.String(length=255), nullable=False),
            sa.Column("stored_filename", sa.String(length=255), nullable=False),
            sa.Column("file_path", sa.String(length=500), nullable=False),
            sa.Column("content_type", sa.String(length=100), nullable=False),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False),
            sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["crop_report_id"], ["crop_reports.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("stored_filename"),
        )
        op.create_index("ix_crop_report_images_id", "crop_report_images", ["id"])
        op.create_index(
            "ix_crop_report_images_crop_report_id", "crop_report_images", ["crop_report_id"]
        )

    cm_cols = {c["name"] for c in insp.get_columns("case_messages")}
    missing_cm = [
        ("attachment_original_filename", sa.String(length=255)),
        ("attachment_stored_filename", sa.String(length=255)),
        ("attachment_path", sa.String(length=500)),
        ("attachment_content_type", sa.String(length=100)),
        ("attachment_size_bytes", sa.Integer()),
    ]
    to_add = [(name, typ) for name, typ in missing_cm if name not in cm_cols]
    if to_add:
        with op.batch_alter_table("case_messages") as batch_op:
            for name, typ in to_add:
                batch_op.add_column(sa.Column(name, typ, nullable=True))
            if "attachment_stored_filename" not in cm_cols:
                batch_op.create_unique_constraint(
                    "uq_case_messages_attachment_stored_filename", ["attachment_stored_filename"]
                )


def downgrade() -> None:
    with op.batch_alter_table("case_messages") as batch_op:
        batch_op.drop_constraint("uq_case_messages_attachment_stored_filename", type_="unique")
        batch_op.drop_column("attachment_size_bytes")
        batch_op.drop_column("attachment_content_type")
        batch_op.drop_column("attachment_path")
        batch_op.drop_column("attachment_stored_filename")
        batch_op.drop_column("attachment_original_filename")

    op.drop_index("ix_crop_report_images_crop_report_id", table_name="crop_report_images")
    op.drop_index("ix_crop_report_images_id", table_name="crop_report_images")
    op.drop_table("crop_report_images")

    with op.batch_alter_table("crop_reports") as batch_op:
        batch_op.drop_column("preferred_language")
