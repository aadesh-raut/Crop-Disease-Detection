"""Add Phase 4 specialist verification history, case assignment history, and structured response columns.

Revision ID: 0005_phase4_verification_and_cases
Revises: 0004_risk_evidence_metadata
Create Date: 2026-12-22
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_phase4_verification_and_cases"
down_revision: Union[str, None] = "0004_risk_evidence_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("specialist_profiles") as batch_op:
        batch_op.add_column(sa.Column("additional_details", sa.Text(), nullable=True))
        batch_op.alter_column(
            "verification_status",
            existing_type=sa.Enum(
                "PENDING",
                "AI_REVIEWED",
                "APPROVED",
                "REJECTED",
                "MORE_INFORMATION_REQUIRED",
                name="verification_status",
            ),
            type_=sa.Enum(
                "PENDING",
                "UNDER_REVIEW",
                "AI_REVIEWED",
                "APPROVED",
                "REJECTED",
                "MORE_INFORMATION_REQUIRED",
                name="verification_status",
            ),
            existing_nullable=False,
        )

    # Remap any legacy case statuses before altering the enum
    op.execute(
        "UPDATE specialist_cases SET status = 'WAITING_FOR_FARMER' "
        "WHERE status IN ('AWAITING_RESPONSE', 'MORE_INFORMATION_REQUIRED')"
    )
    with op.batch_alter_table("specialist_cases") as batch_op:
        batch_op.alter_column(
            "status",
            existing_type=sa.Enum(
                "OPEN",
                "ACCEPTED",
                "AWAITING_RESPONSE",
                "MORE_INFORMATION_REQUIRED",
                "RESOLVED",
                "CLOSED",
                name="case_status",
            ),
            type_=sa.Enum(
                "OPEN",
                "ACCEPTED",
                "UNDER_REVIEW",
                "WAITING_FOR_FARMER",
                "RESPONDED",
                "RESOLVED",
                "CLOSED",
                "CANCELLED",
                name="case_status",
            ),
            existing_nullable=False,
        )

    with op.batch_alter_table("specialist_responses") as batch_op:
        batch_op.add_column(sa.Column("preliminary_assessment", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("additional_info_requested", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("follow_up_instructions", sa.Text(), nullable=True))

    op.create_table(
        "specialist_verification_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("specialist_profile_id", sa.Integer(), nullable=False),
        sa.Column("admin_id", sa.Integer(), nullable=True),
        sa.Column(
            "previous_status",
            sa.Enum(
                "PENDING",
                "UNDER_REVIEW",
                "AI_REVIEWED",
                "APPROVED",
                "REJECTED",
                "MORE_INFORMATION_REQUIRED",
                name="verification_status",
            ),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            sa.Enum(
                "PENDING",
                "UNDER_REVIEW",
                "AI_REVIEWED",
                "APPROVED",
                "REJECTED",
                "MORE_INFORMATION_REQUIRED",
                name="verification_status",
            ),
            nullable=False,
        ),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["admin_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["specialist_profile_id"], ["specialist_profiles.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_specialist_verification_history_id", "specialist_verification_history", ["id"]
    )
    op.create_index(
        "ix_specialist_verification_history_specialist_profile_id",
        "specialist_verification_history",
        ["specialist_profile_id"],
    )
    op.create_index(
        "ix_specialist_verification_history_admin_id",
        "specialist_verification_history",
        ["admin_id"],
    )

    op.create_table(
        "case_assignment_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("previous_specialist_id", sa.Integer(), nullable=True),
        sa.Column("new_specialist_id", sa.Integer(), nullable=True),
        sa.Column(
            "previous_status",
            sa.Enum(
                "OPEN",
                "ACCEPTED",
                "UNDER_REVIEW",
                "WAITING_FOR_FARMER",
                "RESPONDED",
                "RESOLVED",
                "CLOSED",
                "CANCELLED",
                name="case_status",
            ),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            sa.Enum(
                "OPEN",
                "ACCEPTED",
                "UNDER_REVIEW",
                "WAITING_FOR_FARMER",
                "RESPONDED",
                "RESOLVED",
                "CLOSED",
                "CANCELLED",
                name="case_status",
            ),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_id"], ["specialist_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["new_specialist_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["previous_specialist_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_assignment_history_id", "case_assignment_history", ["id"])
    op.create_index("ix_case_assignment_history_case_id", "case_assignment_history", ["case_id"])
    op.create_index(
        "ix_case_assignment_history_actor_user_id", "case_assignment_history", ["actor_user_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_case_assignment_history_actor_user_id", table_name="case_assignment_history")
    op.drop_index("ix_case_assignment_history_case_id", table_name="case_assignment_history")
    op.drop_index("ix_case_assignment_history_id", table_name="case_assignment_history")
    op.drop_table("case_assignment_history")

    op.drop_index(
        "ix_specialist_verification_history_admin_id", table_name="specialist_verification_history"
    )
    op.drop_index(
        "ix_specialist_verification_history_specialist_profile_id",
        table_name="specialist_verification_history",
    )
    op.drop_index(
        "ix_specialist_verification_history_id", table_name="specialist_verification_history"
    )
    op.drop_table("specialist_verification_history")

    with op.batch_alter_table("specialist_responses") as batch_op:
        batch_op.drop_column("follow_up_instructions")
        batch_op.drop_column("additional_info_requested")
        batch_op.drop_column("preliminary_assessment")

    op.execute(
        "UPDATE specialist_cases SET status = 'AWAITING_RESPONSE' "
        "WHERE status IN ('UNDER_REVIEW', 'WAITING_FOR_FARMER', 'RESPONDED')"
    )
    op.execute(
        "UPDATE specialist_cases SET status = 'CLOSED' WHERE status = 'CANCELLED'"
    )
    with op.batch_alter_table("specialist_cases") as batch_op:
        batch_op.alter_column(
            "status",
            existing_type=sa.Enum(
                "OPEN",
                "ACCEPTED",
                "UNDER_REVIEW",
                "WAITING_FOR_FARMER",
                "RESPONDED",
                "RESOLVED",
                "CLOSED",
                "CANCELLED",
                name="case_status",
            ),
            type_=sa.Enum(
                "OPEN",
                "ACCEPTED",
                "AWAITING_RESPONSE",
                "MORE_INFORMATION_REQUIRED",
                "RESOLVED",
                "CLOSED",
                name="case_status",
            ),
            existing_nullable=False,
        )

    op.execute(
        "UPDATE specialist_profiles SET verification_status = 'PENDING' "
        "WHERE verification_status = 'UNDER_REVIEW'"
    )
    with op.batch_alter_table("specialist_profiles") as batch_op:
        batch_op.alter_column(
            "verification_status",
            existing_type=sa.Enum(
                "PENDING",
                "UNDER_REVIEW",
                "AI_REVIEWED",
                "APPROVED",
                "REJECTED",
                "MORE_INFORMATION_REQUIRED",
                name="verification_status",
            ),
            type_=sa.Enum(
                "PENDING",
                "AI_REVIEWED",
                "APPROVED",
                "REJECTED",
                "MORE_INFORMATION_REQUIRED",
                name="verification_status",
            ),
            existing_nullable=False,
        )
        batch_op.drop_column("additional_details")
