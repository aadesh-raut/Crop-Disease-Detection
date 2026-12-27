import enum
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    FARMER = "FARMER"
    SPECIALIST = "SPECIALIST"
    ADMIN = "ADMIN"


class VerificationStatus(str, enum.Enum):
    PENDING = "PENDING"
    UNDER_REVIEW = "UNDER_REVIEW"
    AI_REVIEWED = "AI_REVIEWED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    MORE_INFORMATION_REQUIRED = "MORE_INFORMATION_REQUIRED"
    SUSPENDED = "SUSPENDED"


class CaseStatus(str, enum.Enum):
    OPEN = "OPEN"
    ACCEPTED = "ACCEPTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    WAITING_FOR_FARMER = "WAITING_FOR_FARMER"
    RESPONDED = "RESPONDED"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class AnalysisType(str, enum.Enum):
    DOCUMENT_SCREENING = "DOCUMENT_SCREENING"
    CROP_IMAGE_ANALYSIS = "CROP_IMAGE_ANALYSIS"
    ASSISTANT_SUMMARY = "ASSISTANT_SUMMARY"


class RiskCategory(str, enum.Enum):
    LOW = "Low"
    MODERATE = "Moderate"
    ELEVATED = "Elevated"
    INSUFFICIENT_DATA = "Insufficient Data"


class AIAnalysisMode(str, enum.Enum):
    GEMINI_DEMO = "GEMINI_DEMO"
    CNN_YOLO_DEVELOPMENT = "CNN_YOLO_DEVELOPMENT"


class User(Base):
    """Core user account table for farmers, specialists, and administrators."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    phone_number: Mapped[str | None] = mapped_column(String(30), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role"),
        nullable=False,
        default=UserRole.FARMER,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    preferred_language: Mapped[str] = mapped_column(
        String(16), nullable=False, default="en"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    specialist_profile: Mapped["SpecialistProfile | None"] = relationship(
        back_populates="user",
        foreign_keys="SpecialistProfile.user_id",
        uselist=False,
        cascade="all, delete-orphan",
    )
    verified_specialists: Mapped[list["SpecialistProfile"]] = relationship(
        back_populates="verified_by_admin",
        foreign_keys="SpecialistProfile.verified_by_admin_id",
    )
    crop_reports: Mapped[list["CropReport"]] = relationship(
        back_populates="farmer",
        cascade="all, delete-orphan",
    )
    assigned_cases: Mapped[list["SpecialistCase"]] = relationship(
        back_populates="specialist",
        foreign_keys="SpecialistCase.specialist_id",
    )
    specialist_responses: Mapped[list["SpecialistResponse"]] = relationship(
        back_populates="specialist",
        cascade="all, delete-orphan",
    )
    case_messages: Mapped[list["CaseMessage"]] = relationship(
        back_populates="sender",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email!r} role={self.role.value}>"


class SpecialistProfile(Base):
    """Professional credentials and administrator verification state for specialists."""

    __tablename__ = "specialist_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    qualification: Mapped[str] = mapped_column(String(200), nullable=False)
    institution_name: Mapped[str] = mapped_column(String(255), nullable=False)
    specialisation: Mapped[str] = mapped_column(String(200), nullable=False)
    years_of_experience: Mapped[int] = mapped_column(Integer, nullable=False)
    certificate_id: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    district: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    additional_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, name="verification_status"),
        nullable=False,
        default=VerificationStatus.PENDING,
        index=True,
    )
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    suspension_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by_admin_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    user: Mapped["User"] = relationship(
        back_populates="specialist_profile", foreign_keys=[user_id]
    )
    verified_by_admin: Mapped["User | None"] = relationship(
        back_populates="verified_specialists", foreign_keys=[verified_by_admin_id]
    )
    documents: Mapped[list["SpecialistDocument"]] = relationship(
        back_populates="specialist_profile",
        cascade="all, delete-orphan",
    )
    verification_history: Mapped[list["SpecialistVerificationHistory"]] = relationship(
        back_populates="specialist_profile",
        cascade="all, delete-orphan",
    )


class SpecialistVerificationHistory(Base):
    """Immutable audit trail for administrator specialist verification decisions."""

    __tablename__ = "specialist_verification_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    specialist_profile_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("specialist_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    admin_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    previous_status: Mapped[VerificationStatus | None] = mapped_column(
        Enum(VerificationStatus, name="verification_status"), nullable=True
    )
    new_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, name="verification_status"), nullable=False
    )
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    specialist_profile: Mapped["SpecialistProfile"] = relationship(
        back_populates="verification_history"
    )
    admin: Mapped["User | None"] = relationship(foreign_keys=[admin_id])


class SpecialistDocument(Base):
    """Metadata for private qualification documents uploaded by specialists."""

    __tablename__ = "specialist_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    specialist_profile_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("specialist_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_type: Mapped[str] = mapped_column(
        String(100), nullable=False, default="QUALIFICATION_CERTIFICATE"
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    specialist_profile: Mapped["SpecialistProfile"] = relationship(back_populates="documents")
    ai_analyses: Mapped[list["AIAnalysisResult"]] = relationship(
        back_populates="specialist_document",
        cascade="all, delete-orphan",
    )


class CropReport(Base):
    """Farmer-submitted crop health report with crop metadata and image reference."""

    __tablename__ = "crop_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farmer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    crop_variety: Mapped[str | None] = mapped_column(String(150), nullable=True)
    sowing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    crop_age_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    crop_age_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    growth_stage: Mapped[str] = mapped_column(String(100), nullable=False)
    soil_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    soil_ph: Mapped[float | None] = mapped_column(Float, nullable=True)
    soil_ph_source: Mapped[str | None] = mapped_column(String(60), nullable=True)
    soil_test_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    district: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    symptom_description: Mapped[str] = mapped_column(Text, nullable=False)
    symptoms_first_noticed: Mapped[date | None] = mapped_column(Date, nullable=True)
    pest_observations: Mapped[str | None] = mapped_column(Text, nullable=True)
    whitefly_observed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    additional_observations: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")

    image_original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    image_stored_filename: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True
    )
    image_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    image_content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    image_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    farmer: Mapped["User"] = relationship(back_populates="crop_reports")
    weather_records: Mapped[list["WeatherRecord"]] = relationship(
        back_populates="crop_report",
        cascade="all, delete-orphan",
    )
    risk_assessments: Mapped[list["RiskAssessment"]] = relationship(
        back_populates="crop_report",
        cascade="all, delete-orphan",
    )
    ai_analyses: Mapped[list["AIAnalysisResult"]] = relationship(
        back_populates="crop_report",
        cascade="all, delete-orphan",
    )
    ml_predictions: Mapped[list["MLModelPrediction"]] = relationship(
        back_populates="crop_report",
        cascade="all, delete-orphan",
    )
    specialist_case: Mapped["SpecialistCase | None"] = relationship(
        back_populates="crop_report",
        uselist=False,
        cascade="all, delete-orphan",
    )
    images: Mapped[list["CropReportImage"]] = relationship(
        back_populates="crop_report",
        cascade="all, delete-orphan",
        order_by="CropReportImage.id",
    )
    pre_sowing_fertilizers: Mapped[list["CropReportFertilizer"]] = relationship(
        back_populates="crop_report",
        cascade="all, delete-orphan",
        order_by="CropReportFertilizer.id",
    )


class CropReportFertilizer(Base):
    """Optional farmer-reported pre-sowing fertilizer / amendment entry for a crop report."""

    __tablename__ = "crop_report_fertilizers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    crop_report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("crop_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fertilizer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    fertilizer_category: Mapped[str | None] = mapped_column(String(60), nullable=True)
    nutrient_composition: Mapped[str | None] = mapped_column(String(255), nullable=True)
    nutrient_n_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    nutrient_p_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    nutrient_k_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    other_nutrients: Mapped[str | None] = mapped_column(String(255), nullable=True)
    quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    quantity_unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    application_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    application_timing: Mapped[str | None] = mapped_column(String(120), nullable=True)
    application_method: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    crop_report: Mapped["CropReport"] = relationship(back_populates="pre_sowing_fertilizers")


class CropReportImage(Base):
    """Stores multiple evidence photographs attached to a single crop report."""

    __tablename__ = "crop_report_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    crop_report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("crop_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    crop_report: Mapped["CropReport"] = relationship(back_populates="images")


class WeatherRecord(Base):
    """Retrieved weather observations associated with a farmer's crop report."""

    __tablename__ = "weather_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    crop_report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("crop_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(100), nullable=False, default="Open-Meteo")
    data_status: Mapped[str] = mapped_column(String(50), nullable=False, default="UNAVAILABLE")
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp_min_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp_max_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    relative_humidity_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    rainfall_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    precipitation_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_speed_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    leaf_wetness_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    crop_report: Mapped["CropReport"] = relationship(back_populates="weather_records")
    risk_assessments: Mapped[list["RiskAssessment"]] = relationship(
        back_populates="weather_record"
    )


class RiskAssessment(Base):
    """Rule-based environmental disease risk assessment (independent of Gemini)."""

    __tablename__ = "risk_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    crop_report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("crop_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    weather_record_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("weather_records.id", ondelete="SET NULL"), nullable=True
    )
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False)
    disease_name: Mapped[str] = mapped_column(String(150), nullable=False)
    pathogen_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    risk_category: Mapped[RiskCategory] = mapped_column(
        Enum(RiskCategory, name="risk_category"),
        nullable=False,
        default=RiskCategory.INSUFFICIENT_DATA,
    )
    contributing_factors: Mapped[list | None] = mapped_column(JSON, nullable=True)
    factors_reducing_risk: Mapped[list | None] = mapped_column(JSON, nullable=True)
    unavailable_factors: Mapped[list | None] = mapped_column(JSON, nullable=True)
    evidence_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    data_period: Mapped[str | None] = mapped_column(String(150), nullable=True)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    rules_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    crop_report: Mapped["CropReport"] = relationship(back_populates="risk_assessments")
    weather_record: Mapped["WeatherRecord | None"] = relationship(
        back_populates="risk_assessments"
    )


class AIAnalysisResult(Base):
    """Preliminary Gemini analysis results for documents, crop images, or summaries."""

    __tablename__ = "ai_analysis_results"
    __table_args__ = (
        CheckConstraint(
            "(crop_report_id IS NOT NULL) OR (specialist_document_id IS NOT NULL)",
            name="ck_ai_analysis_target",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    crop_report_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("crop_reports.id", ondelete="CASCADE"), nullable=True, index=True
    )
    specialist_document_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("specialist_documents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    analysis_type: Mapped[AnalysisType] = mapped_column(
        Enum(AnalysisType, name="analysis_type"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(80), nullable=False, default="google-gemini")
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="UNAVAILABLE")
    is_preliminary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    structured_output: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    crop_report: Mapped["CropReport | None"] = relationship(back_populates="ai_analyses")
    specialist_document: Mapped["SpecialistDocument | None"] = relationship(
        back_populates="ai_analyses"
    )


class MLModelPrediction(Base):
    """Custom computer-vision model predictions stored separately from Gemini output."""

    __tablename__ = "ml_model_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    crop_report_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("crop_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_type: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    predicted_class: Mapped[str | None] = mapped_column(String(150), nullable=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    bounding_boxes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    model_status: Mapped[str] = mapped_column(String(50), nullable=False, default="NOT_CONFIGURED")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    inference_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    crop_report: Mapped["CropReport"] = relationship(back_populates="ml_predictions")


class SpecialistCase(Base):
    """Consultation case linking a farmer's crop report to an assigned specialist."""

    __tablename__ = "specialist_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    crop_report_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("crop_reports.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    specialist_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[CaseStatus] = mapped_column(
        Enum(CaseStatus, name="case_status"),
        nullable=False,
        default=CaseStatus.OPEN,
        index=True,
    )
    priority: Mapped[str] = mapped_column(String(30), nullable=False, default="NORMAL")
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    crop_report: Mapped["CropReport"] = relationship(back_populates="specialist_case")
    specialist: Mapped["User | None"] = relationship(
        back_populates="assigned_cases", foreign_keys=[specialist_id]
    )
    responses: Mapped[list["SpecialistResponse"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
    )
    messages: Mapped[list["CaseMessage"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
    )
    assignment_history: Mapped[list["CaseAssignmentHistory"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
    )


class CaseAssignmentHistory(Base):
    """Immutable audit trail for case assignment, reassignment, and status transitions."""

    __tablename__ = "case_assignment_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("specialist_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    previous_specialist_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    new_specialist_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    previous_status: Mapped[CaseStatus | None] = mapped_column(
        Enum(CaseStatus, name="case_status"), nullable=True
    )
    new_status: Mapped[CaseStatus | None] = mapped_column(
        Enum(CaseStatus, name="case_status"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    case: Mapped["SpecialistCase"] = relationship(back_populates="assignment_history")
    actor: Mapped["User | None"] = relationship(foreign_keys=[actor_user_id])
    previous_specialist: Mapped["User | None"] = relationship(foreign_keys=[previous_specialist_id])
    new_specialist: Mapped["User | None"] = relationship(foreign_keys=[new_specialist_id])


class SpecialistResponse(Base):
    """Verified specialist observations and recommendations on a case."""

    __tablename__ = "specialist_responses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("specialist_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    specialist_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    observations: Mapped[str] = mapped_column(Text, nullable=False)
    preliminary_assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommendations: Mapped[str] = mapped_column(Text, nullable=False)
    additional_info_requested: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_disease: Mapped[str | None] = mapped_column(String(150), nullable=True)
    follow_up_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    case: Mapped["SpecialistCase"] = relationship(back_populates="responses")
    specialist: Mapped["User"] = relationship(back_populates="specialist_responses")


class CaseMessage(Base):
    """Farmer-specialist communication messages within a consultation case."""

    __tablename__ = "case_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("specialist_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    attachment_original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attachment_stored_filename: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True
    )
    attachment_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    attachment_content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    attachment_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    case: Mapped["SpecialistCase"] = relationship(back_populates="messages")
    sender: Mapped["User"] = relationship(back_populates="case_messages")


class AppSetting(Base):
    """Persistent global application settings (e.g. active AI analysis mode)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    updated_by: Mapped["User | None"] = relationship(foreign_keys=[updated_by_user_id])
