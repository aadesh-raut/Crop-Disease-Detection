"""Expand schema with specialist, report, weather, risk, AI, ML, and consultation tables.

Revision ID: 0002_expand_domain_models
Revises: 0001_initial_users
Create Date: 2026-12-22
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_expand_domain_models"
down_revision: Union[str, None] = "0001_initial_users"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "specialist_profiles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("qualification", sa.String(length=200), nullable=False),
        sa.Column("institution_name", sa.String(length=255), nullable=False),
        sa.Column("specialisation", sa.String(length=200), nullable=False),
        sa.Column("years_of_experience", sa.Integer(), nullable=False),
        sa.Column("certificate_id", sa.String(length=120), nullable=False),
        sa.Column(
            "verification_status",
            sa.Enum(
                "PENDING",
                "AI_REVIEWED",
                "APPROVED",
                "REJECTED",
                "MORE_INFORMATION_REQUIRED",
                name="verification_status",
            ),
            nullable=False,
        ),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column("verified_by_admin_id", sa.Integer(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["verified_by_admin_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_specialist_profiles_id", "specialist_profiles", ["id"])
    op.create_index("ix_specialist_profiles_user_id", "specialist_profiles", ["user_id"], unique=True)
    op.create_index(
        "ix_specialist_profiles_verification_status",
        "specialist_profiles",
        ["verification_status"],
    )

    op.create_table(
        "specialist_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("specialist_profile_id", sa.Integer(), nullable=False),
        sa.Column("document_type", sa.String(length=100), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["specialist_profile_id"], ["specialist_profiles.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_filename"),
    )
    op.create_index("ix_specialist_documents_id", "specialist_documents", ["id"])
    op.create_index(
        "ix_specialist_documents_specialist_profile_id",
        "specialist_documents",
        ["specialist_profile_id"],
    )

    op.create_table(
        "crop_reports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("farmer_id", sa.Integer(), nullable=False),
        sa.Column("crop_name", sa.String(length=100), nullable=False),
        sa.Column("crop_variety", sa.String(length=150), nullable=True),
        sa.Column("sowing_date", sa.Date(), nullable=True),
        sa.Column("crop_age_days", sa.Integer(), nullable=True),
        sa.Column("crop_age_confirmed", sa.Boolean(), nullable=False),
        sa.Column("growth_stage", sa.String(length=100), nullable=False),
        sa.Column("soil_type", sa.String(length=100), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("location_label", sa.String(length=255), nullable=True),
        sa.Column("symptom_description", sa.Text(), nullable=False),
        sa.Column("additional_observations", sa.Text(), nullable=True),
        sa.Column("image_original_filename", sa.String(length=255), nullable=True),
        sa.Column("image_stored_filename", sa.String(length=255), nullable=True),
        sa.Column("image_path", sa.String(length=500), nullable=True),
        sa.Column("image_content_type", sa.String(length=100), nullable=True),
        sa.Column("image_size_bytes", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["farmer_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("image_stored_filename"),
    )
    op.create_index("ix_crop_reports_id", "crop_reports", ["id"])
    op.create_index("ix_crop_reports_farmer_id", "crop_reports", ["farmer_id"])
    op.create_index("ix_crop_reports_crop_name", "crop_reports", ["crop_name"])

    op.create_table(
        "weather_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("crop_report_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("data_status", sa.String(length=50), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("temperature_c", sa.Float(), nullable=True),
        sa.Column("temp_min_c", sa.Float(), nullable=True),
        sa.Column("temp_max_c", sa.Float(), nullable=True),
        sa.Column("relative_humidity_pct", sa.Float(), nullable=True),
        sa.Column("rainfall_mm", sa.Float(), nullable=True),
        sa.Column("precipitation_mm", sa.Float(), nullable=True),
        sa.Column("leaf_wetness_hours", sa.Float(), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["crop_report_id"], ["crop_reports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_weather_records_id", "weather_records", ["id"])
    op.create_index("ix_weather_records_crop_report_id", "weather_records", ["crop_report_id"])

    op.create_table(
        "risk_assessments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("crop_report_id", sa.Integer(), nullable=False),
        sa.Column("weather_record_id", sa.Integer(), nullable=True),
        sa.Column("crop_name", sa.String(length=100), nullable=False),
        sa.Column("disease_name", sa.String(length=150), nullable=False),
        sa.Column(
            "risk_category",
            sa.Enum(
                "FEW_FAVOURABLE_CONDITIONS",
                "SOME_FAVOURABLE_CONDITIONS",
                "SEVERAL_FAVOURABLE_CONDITIONS",
                "INSUFFICIENT_DATA",
                name="risk_category",
            ),
            nullable=False,
        ),
        sa.Column("contributing_factors", sa.JSON(), nullable=True),
        sa.Column("unavailable_factors", sa.JSON(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("data_period", sa.String(length=150), nullable=True),
        sa.Column("limitations", sa.Text(), nullable=False),
        sa.Column("rules_version", sa.String(length=50), nullable=True),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["crop_report_id"], ["crop_reports.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["weather_record_id"], ["weather_records.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_risk_assessments_id", "risk_assessments", ["id"])
    op.create_index("ix_risk_assessments_crop_report_id", "risk_assessments", ["crop_report_id"])

    op.create_table(
        "ai_analysis_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("crop_report_id", sa.Integer(), nullable=True),
        sa.Column("specialist_document_id", sa.Integer(), nullable=True),
        sa.Column(
            "analysis_type",
            sa.Enum(
                "DOCUMENT_SCREENING",
                "CROP_IMAGE_ANALYSIS",
                "ASSISTANT_SUMMARY",
                name="analysis_type",
            ),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("is_preliminary", sa.Boolean(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("structured_output", sa.JSON(), nullable=True),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(crop_report_id IS NOT NULL) OR (specialist_document_id IS NOT NULL)",
            name="ck_ai_analysis_target",
        ),
        sa.ForeignKeyConstraint(["crop_report_id"], ["crop_reports.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["specialist_document_id"], ["specialist_documents.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_analysis_results_id", "ai_analysis_results", ["id"])
    op.create_index("ix_ai_analysis_results_crop_report_id", "ai_analysis_results", ["crop_report_id"])
    op.create_index(
        "ix_ai_analysis_results_specialist_document_id",
        "ai_analysis_results",
        ["specialist_document_id"],
    )

    op.create_table(
        "ml_model_predictions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("crop_report_id", sa.Integer(), nullable=False),
        sa.Column("task_type", sa.String(length=50), nullable=False),
        sa.Column("model_name", sa.String(length=150), nullable=False),
        sa.Column("model_version", sa.String(length=80), nullable=True),
        sa.Column("predicted_class", sa.String(length=150), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("bounding_boxes", sa.JSON(), nullable=True),
        sa.Column("model_status", sa.String(length=50), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("inference_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["crop_report_id"], ["crop_reports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ml_model_predictions_id", "ml_model_predictions", ["id"])
    op.create_index(
        "ix_ml_model_predictions_crop_report_id", "ml_model_predictions", ["crop_report_id"]
    )

    op.create_table(
        "specialist_cases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("crop_report_id", sa.Integer(), nullable=False),
        sa.Column("specialist_id", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "OPEN",
                "ACCEPTED",
                "AWAITING_RESPONSE",
                "MORE_INFORMATION_REQUIRED",
                "RESOLVED",
                "CLOSED",
                name="case_status",
            ),
            nullable=False,
        ),
        sa.Column("priority", sa.String(length=30), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["crop_report_id"], ["crop_reports.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["specialist_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("crop_report_id"),
    )
    op.create_index("ix_specialist_cases_id", "specialist_cases", ["id"])
    op.create_index(
        "ix_specialist_cases_crop_report_id", "specialist_cases", ["crop_report_id"], unique=True
    )
    op.create_index("ix_specialist_cases_specialist_id", "specialist_cases", ["specialist_id"])
    op.create_index("ix_specialist_cases_status", "specialist_cases", ["status"])

    op.create_table(
        "specialist_responses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("specialist_id", sa.Integer(), nullable=False),
        sa.Column("observations", sa.Text(), nullable=False),
        sa.Column("recommendations", sa.Text(), nullable=False),
        sa.Column("confirmed_disease", sa.String(length=150), nullable=True),
        sa.Column("follow_up_required", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["specialist_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["specialist_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_specialist_responses_id", "specialist_responses", ["id"])
    op.create_index("ix_specialist_responses_case_id", "specialist_responses", ["case_id"])
    op.create_index(
        "ix_specialist_responses_specialist_id", "specialist_responses", ["specialist_id"]
    )

    op.create_table(
        "case_messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("sender_id", sa.Integer(), nullable=False),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["specialist_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_messages_id", "case_messages", ["id"])
    op.create_index("ix_case_messages_case_id", "case_messages", ["case_id"])
    op.create_index("ix_case_messages_sender_id", "case_messages", ["sender_id"])


def downgrade() -> None:
    op.drop_index("ix_case_messages_sender_id", table_name="case_messages")
    op.drop_index("ix_case_messages_case_id", table_name="case_messages")
    op.drop_index("ix_case_messages_id", table_name="case_messages")
    op.drop_table("case_messages")

    op.drop_index("ix_specialist_responses_specialist_id", table_name="specialist_responses")
    op.drop_index("ix_specialist_responses_case_id", table_name="specialist_responses")
    op.drop_index("ix_specialist_responses_id", table_name="specialist_responses")
    op.drop_table("specialist_responses")

    op.drop_index("ix_specialist_cases_status", table_name="specialist_cases")
    op.drop_index("ix_specialist_cases_specialist_id", table_name="specialist_cases")
    op.drop_index("ix_specialist_cases_crop_report_id", table_name="specialist_cases")
    op.drop_index("ix_specialist_cases_id", table_name="specialist_cases")
    op.drop_table("specialist_cases")

    op.drop_index("ix_ml_model_predictions_crop_report_id", table_name="ml_model_predictions")
    op.drop_index("ix_ml_model_predictions_id", table_name="ml_model_predictions")
    op.drop_table("ml_model_predictions")

    op.drop_index("ix_ai_analysis_results_specialist_document_id", table_name="ai_analysis_results")
    op.drop_index("ix_ai_analysis_results_crop_report_id", table_name="ai_analysis_results")
    op.drop_index("ix_ai_analysis_results_id", table_name="ai_analysis_results")
    op.drop_table("ai_analysis_results")

    op.drop_index("ix_risk_assessments_crop_report_id", table_name="risk_assessments")
    op.drop_index("ix_risk_assessments_id", table_name="risk_assessments")
    op.drop_table("risk_assessments")

    op.drop_index("ix_weather_records_crop_report_id", table_name="weather_records")
    op.drop_index("ix_weather_records_id", table_name="weather_records")
    op.drop_table("weather_records")

    op.drop_index("ix_crop_reports_crop_name", table_name="crop_reports")
    op.drop_index("ix_crop_reports_farmer_id", table_name="crop_reports")
    op.drop_index("ix_crop_reports_id", table_name="crop_reports")
    op.drop_table("crop_reports")

    op.drop_index("ix_specialist_documents_specialist_profile_id", table_name="specialist_documents")
    op.drop_index("ix_specialist_documents_id", table_name="specialist_documents")
    op.drop_table("specialist_documents")

    op.drop_index("ix_specialist_profiles_verification_status", table_name="specialist_profiles")
    op.drop_index("ix_specialist_profiles_user_id", table_name="specialist_profiles")
    op.drop_index("ix_specialist_profiles_id", table_name="specialist_profiles")
    op.drop_table("specialist_profiles")
