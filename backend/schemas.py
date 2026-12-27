import re
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from backend.models import CaseStatus, RiskCategory, UserRole, VerificationStatus

_PASSWORD_SPECIAL_RE = re.compile(r"[^A-Za-z0-9]")
SUPPORTED_LANGUAGES = {"en", "mr", "hi"}


def validate_language_code(value: str) -> str:
    code = value.strip().lower()
    if code not in SUPPORTED_LANGUAGES:
        raise ValueError(
            "Unsupported preferred_language. Allowed: en (English), mr (Marathi), hi (Hindi)."
        )
    return code


def validate_password_strength(password: str) -> str:
    """Enforce baseline password requirements across registration and admin CLI."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not any(ch.isupper() for ch in password):
        raise ValueError("Password must contain at least one uppercase letter.")
    if not any(ch.islower() for ch in password):
        raise ValueError("Password must contain at least one lowercase letter.")
    if not any(ch.isdigit() for ch in password):
        raise ValueError("Password must contain at least one digit.")
    if not _PASSWORD_SPECIAL_RE.search(password):
        raise ValueError("Password must contain at least one special character.")
    return password


class HealthResponse(BaseModel):
    status: str
    database: str
    gemini_configured: bool
    phase: str


class UserRead(BaseModel):
    """Public representation of a user account (excludes password hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    phone_number: str | None = None
    role: UserRole
    is_active: bool
    preferred_language: str = "en"
    verification_status: VerificationStatus | None = None
    created_at: datetime


class FarmerRegisterRequest(BaseModel):
    """Public farmer registration payload. Extra fields (e.g. role) are forbidden."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    phone_number: str = Field(..., min_length=7, max_length=30)
    password: str
    confirm_password: str

    @field_validator("full_name", "phone_number")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)

    @model_validator(mode="after")
    def passwords_match(self) -> "FarmerRegisterRequest":
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class SpecialistDocumentRead(BaseModel):
    """Metadata only — never exposes raw server file paths publicly."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    document_type: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    uploaded_at: datetime


class SpecialistProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    qualification: str
    institution_name: str
    specialisation: str
    years_of_experience: int
    certificate_id: str
    state: str | None = None
    district: str | None = None
    graduation_year: int | None = None
    additional_details: str | None = None
    verification_status: VerificationStatus
    admin_notes: str | None = None
    last_decision_reason: str | None = None
    suspension_reason: str | None = None
    suspended_at: datetime | None = None
    verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime | None = None
    documents: list[SpecialistDocumentRead] = []


class SpecialistApplicationRead(BaseModel):
    user: UserRead
    profile: SpecialistProfileRead


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    preferred_language: str | None = Field(default=None, max_length=16)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("preferred_language")
    @classmethod
    def check_language(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return validate_language_code(value)


class LanguageUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_language: str = Field(..., min_length=2, max_length=16)

    @field_validator("preferred_language")
    @classmethod
    def check_language(cls, value: str) -> str:
        return validate_language_code(value)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead


class MessageResponse(BaseModel):
    message: str


class SpecialistVerificationStatusResponse(BaseModel):
    user_id: int
    role: UserRole
    verification_status: VerificationStatus
    dashboard_access_granted: bool
    note: str
    decision_reason: str | None = None
    suspension_reason: str | None = None
    suspended_at: datetime | None = None
    can_upload_documents: bool = False
    profile: SpecialistProfileRead


class AdminOverviewResponse(BaseModel):
    users_by_role: dict[str, int]
    specialists_by_status: dict[str, int]
    total_reports: int
    total_cases: int


class ImageEvidenceRead(BaseModel):
    """Metadata only — never exposes raw server file paths or fake image diagnoses."""

    has_image: bool
    original_filename: str | None = None
    content_type: str | None = None
    size_bytes: int | None = None
    download_endpoint: str | None = None
    analysis_status: str = "NOT_ANALYZED_IN_PHASE_3"
    note: str = (
        "Image is stored strictly as farmer-submitted evidence. "
        "No automated image classification or diagnosis is performed in Phase 3."
    )


class CropReportImageRead(BaseModel):
    """Metadata for one of multiple uploaded crop evidence images."""

    id: int
    original_filename: str
    content_type: str
    size_bytes: int
    download_endpoint: str
    uploaded_at: datetime


ALLOWED_SOIL_PH_SOURCES = {
    "LABORATORY_TEST",
    "SOIL_HEALTH_CARD",
    "FIELD_DEVICE",
    "FARMER_ESTIMATE",
    "NOT_SURE",
}
ALLOWED_FERTILIZER_CATEGORIES = {
    "CHEMICAL",
    "ORGANIC",
    "BIOFERTILIZER",
    "SOIL_AMENDMENT",
    "OTHER",
    "NOT_SURE",
}
ALLOWED_QUANTITY_UNITS = {"kg", "grams", "litres", "other", "not_sure"}
ALLOWED_APPLICATION_METHODS = {
    "BROADCASTING",
    "PLACEMENT_NEAR_SEEDS",
    "SOIL_INCORPORATION",
    "OTHER",
    "NOT_SURE",
}


class CropReportFertilizerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fertilizer_name: str = Field(..., min_length=1, max_length=150)
    fertilizer_category: str | None = Field(default=None, max_length=60)
    nutrient_composition: str | None = Field(default=None, max_length=255)
    nutrient_n_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    nutrient_p_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    nutrient_k_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    other_nutrients: str | None = Field(default=None, max_length=255)
    quantity: float | None = Field(default=None, ge=0.0)
    quantity_unit: str | None = Field(default=None, max_length=40)
    application_date: date | None = None
    application_timing: str | None = Field(default=None, max_length=120)
    application_method: str | None = Field(default=None, max_length=60)

    @field_validator("fertilizer_name")
    @classmethod
    def check_name(cls, v: str) -> str:
        c = v.strip()
        if not c:
            raise ValueError("fertilizer_name cannot be blank.")
        return c

    @field_validator("fertilizer_category")
    @classmethod
    def check_category(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        code = v.strip().upper()
        if code not in ALLOWED_FERTILIZER_CATEGORIES:
            raise ValueError(f"Invalid fertilizer_category '{v}'.")
        return code

    @field_validator("quantity_unit")
    @classmethod
    def check_unit(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        code = v.strip().lower()
        if code not in ALLOWED_QUANTITY_UNITS:
            raise ValueError(f"Invalid quantity_unit '{v}'.")
        return code

    @field_validator("application_method")
    @classmethod
    def check_method(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        code = v.strip().upper()
        if code not in ALLOWED_APPLICATION_METHODS:
            raise ValueError(f"Invalid application_method '{v}'.")
        return code


class CropReportFertilizerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fertilizer_name: str
    fertilizer_category: str | None = None
    nutrient_composition: str | None = None
    nutrient_n_pct: float | None = None
    nutrient_p_pct: float | None = None
    nutrient_k_pct: float | None = None
    other_nutrients: str | None = None
    quantity: float | None = None
    quantity_unit: str | None = None
    application_date: date | None = None
    application_timing: str | None = None
    application_method: str | None = None
    created_at: datetime


class CropReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farmer_id: int
    crop_name: str
    crop_variety: str | None = None
    sowing_date: date | None = None
    crop_age_days: int | None = None
    crop_age_confirmed: bool
    growth_stage: str
    soil_type: str | None = None
    soil_ph: float | None = None
    soil_ph_source: str | None = None
    soil_test_date: date | None = None
    pre_sowing_fertilizers: list[CropReportFertilizerRead] = []
    latitude: float | None = None
    longitude: float | None = None
    location_label: str | None = None
    district: str | None = None
    state: str | None = None
    symptom_description: str
    symptoms_first_noticed: date | None = None
    pest_observations: str | None = None
    whitefly_observed: bool | None = None
    additional_observations: str | None = None
    preferred_language: str = "en"
    image_evidence: ImageEvidenceRead
    images: list[CropReportImageRead] = []
    created_at: datetime
    updated_at: datetime


class WeatherObservationRead(BaseModel):
    """Open-Meteo observations kept separate from farmer-provided observations."""

    id: int
    source: str
    data_status: str
    latitude: float
    longitude: float
    period_start: date | None = None
    period_end: date | None = None
    temperature_c: float | None = None
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    relative_humidity_pct: float | None = None
    precipitation_mm: float | None = None
    rainfall_mm: float | None = None
    wind_speed_kmh: float | None = None
    leaf_wetness_hours: float | None = None
    derived_indicators: dict | None = None
    unavailable_variables: list[str] = []
    error_message: str | None = None
    fetched_at: datetime


class RiskAssessmentItemRead(BaseModel):
    id: int
    crop_name: str
    disease_name: str
    pathogen_scientific_name: str | None = None
    environmental_risk_category: RiskCategory
    factors_increasing_risk: list[str] = []
    factors_reducing_risk: list[str] = []
    established_factors: list[str] = []
    provisional_factors: list[str] = []
    unsupported_parameters: list[str] = []
    conflicting_evidence_notes: list[str] = []
    evidence_classification_summary: dict[str, list[str]] = {}
    missing_information: list[str] = []
    weather_period_assessed: str | None = None
    explanation: str
    limitations: str
    threshold_status: str = "EVIDENCE_TIERED"
    rules_version: str | None = None
    assessed_at: datetime


class FarmerReportedSymptomsRead(BaseModel):
    crop_name: str
    growth_stage: str
    symptom_description: str
    symptoms_first_noticed: date | None = None
    pest_observations: str | None = None
    whitefly_observed: bool | None = None
    additional_observations: str | None = None


class RiskAssessmentReportResponse(BaseModel):
    """Separates environmental risk, farmer symptoms, and uploaded image evidence."""

    report_id: int
    farmer_reported_symptoms: FarmerReportedSymptomsRead
    image_evidence: ImageEvidenceRead
    weather_observations: WeatherObservationRead | None = None
    environmental_risk_assessments: list[RiskAssessmentItemRead] = []
    disclaimer: str = (
        "Environmental risk assessments are preliminary rule-based evaluations based on "
        "provisional thresholds and available weather/field inputs. They do NOT represent "
        "scientifically calibrated probabilities, do NOT confirm infection, and are completely "
        "independent of image analysis or Gemini AI."
    )


# ---------------------------------------------------------------------------
# Phase 4: Specialist Verification, Admin Management & Consultation Workflow
# ---------------------------------------------------------------------------


class VerificationHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    specialist_profile_id: int
    admin_id: int | None = None
    admin_name: str | None = None
    previous_status: VerificationStatus | None = None
    new_status: VerificationStatus
    remarks: str | None = None
    reason: str | None = None
    decided_at: datetime


class AdminVerificationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: VerificationStatus
    remarks: str | None = Field(default=None, max_length=2000)
    reason: str | None = Field(default=None, max_length=2000)


class AdminSpecialistDetailRead(BaseModel):
    user: UserRead
    profile: SpecialistProfileRead
    verification_history: list[VerificationHistoryRead] = []


class AssignedSpecialistPublicRead(BaseModel):
    """Public-safe specialist details shown to farmers (no private docs or admin notes)."""

    id: int
    full_name: str
    qualification: str
    institution_name: str
    specialisation: str
    years_of_experience: int


class FarmerPublicSummaryRead(BaseModel):
    id: int
    full_name: str
    phone_number: str | None = None


class CaseCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_report_id: int = Field(..., gt=0)
    priority: str = Field(default="NORMAL", max_length=30)

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, value: str) -> str:
        upper = value.strip().upper()
        if upper not in {"LOW", "NORMAL", "HIGH"}:
            raise ValueError("priority must be LOW, NORMAL, or HIGH.")
        return upper


class CaseStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: CaseStatus
    notes: str | None = Field(default=None, max_length=1500)


class CaseReassignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_specialist_id: int = Field(..., gt=0)
    notes: str | None = Field(default=None, max_length=1500)


class SpecialistResponseCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observations: str = Field(..., min_length=5, max_length=4000)
    preliminary_assessment: str | None = Field(default=None, max_length=2000)
    recommendations: str = Field(..., min_length=5, max_length=4000)
    additional_info_requested: str | None = Field(default=None, max_length=2000)
    follow_up_instructions: str | None = Field(default=None, max_length=2000)
    confirmed_disease: str | None = Field(default=None, max_length=150)
    follow_up_required: bool = False
    resolve_case: bool = False

    @field_validator("observations", "recommendations")
    @classmethod
    def non_blank_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class SpecialistRequestInfoPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observations: str = Field(..., min_length=3, max_length=2000)
    additional_info_requested: str = Field(..., min_length=5, max_length=2000)


class SpecialistResponseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_id: int
    specialist_id: int
    source_label: str = "VERIFIED_SPECIALIST"
    observations: str
    preliminary_assessment: str | None = None
    recommendations: str
    additional_info_requested: str | None = None
    follow_up_instructions: str | None = None
    confirmed_disease: str | None = None
    follow_up_required: bool
    created_at: datetime
    updated_at: datetime


class CaseMessageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_text: str = Field(..., min_length=1, max_length=2000)

    @field_validator("message_text")
    @classmethod
    def non_blank_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty or whitespace only.")
        return cleaned


class MessageAttachmentRead(BaseModel):
    original_filename: str
    content_type: str
    size_bytes: int
    download_endpoint: str


class CaseMessageRead(BaseModel):
    id: int
    case_id: int
    sender_id: int
    sender_role: UserRole
    sender_name: str
    message_text: str
    attachment: MessageAttachmentRead | None = None
    created_at: datetime


class PaginatedMessagesRead(BaseModel):
    total: int
    limit: int
    offset: int
    messages: list[CaseMessageRead] = []


class CaseAssignmentHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_id: int
    actor_user_id: int | None = None
    event_type: str
    previous_specialist_id: int | None = None
    new_specialist_id: int | None = None
    previous_status: CaseStatus | None = None
    new_status: CaseStatus | None = None
    notes: str | None = None
    created_at: datetime


class CaseSummaryRead(BaseModel):
    id: int
    crop_report_id: int
    farmer_id: int
    crop_name: str
    growth_stage: str
    district: str | None = None
    state: str | None = None
    location_label: str | None = None
    status: CaseStatus
    priority: str
    specialist_id: int | None = None
    accepted_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class FarmerCaseDetailRead(BaseModel):
    id: int
    crop_report_id: int
    status: CaseStatus
    priority: str
    accepted_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    crop_report: CropReportRead
    weather_observations: WeatherObservationRead | None = None
    environmental_risk_assessments: list[RiskAssessmentItemRead] = []
    assigned_specialist: AssignedSpecialistPublicRead | None = None
    specialist_responses: list[SpecialistResponseRead] = []
    message_count: int = 0


class SpecialistCaseDetailRead(BaseModel):
    id: int
    crop_report_id: int
    status: CaseStatus
    priority: str
    specialist_id: int | None = None
    accepted_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    farmer: FarmerPublicSummaryRead
    crop_report: CropReportRead
    image_download_endpoint: str | None = None
    weather_observations: WeatherObservationRead | None = None
    environmental_risk_assessments: list[RiskAssessmentItemRead] = []
    specialist_responses: list[SpecialistResponseRead] = []
    messages: list[CaseMessageRead] = []
    history: list[CaseAssignmentHistoryRead] = []


class AdminPlatformStatsResponse(BaseModel):
    users_by_role: dict[str, int]
    specialists_by_status: dict[str, int]
    cases_by_status: dict[str, int]
    total_reports: int
    total_cases: int
    total_messages: int


# ---------------------------------------------------------------------------
# Phase 6: Google Gemini Crop Image Understanding
# ---------------------------------------------------------------------------


class AIAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    crop_report_id: int | None = None
    analysis_type: str
    provider: str
    model_name: str | None = None
    status: str
    is_preliminary: bool = True
    summary: str | None = None
    structured_output: dict | None = None
    limitations: str | None = None
    error_message: str | None = None
    created_at: datetime


class AIAnalysisStatsRead(BaseModel):
    gemini_enabled: bool
    gemini_configured: bool
    configured_model: str
    total_analyses: int
    by_status: dict[str, int]
    by_model: dict[str, int]


# ---------------------------------------------------------------------------
# AI Analysis Mode Configuration (Gemini Demo / CNN-YOLO Development)
# ---------------------------------------------------------------------------


class AIModeOptionRead(BaseModel):
    id: str
    label: str
    status: str
    provider: str
    model_name: str | None = None
    description: str
    available: bool


class ImplementationComponentStatusRead(BaseModel):
    component: str
    status: str


class AIModeConfigRead(BaseModel):
    active_mode: str
    active_label: str
    active_status: str
    provider: str
    model_name: str | None = None
    description: str
    gemini_enabled: bool
    gemini_configured: bool
    configured_gemini_model: str
    updated_at: datetime | None = None
    updated_by_user_id: int | None = None
    modes: list[AIModeOptionRead]
    implementation_status: list[ImplementationComponentStatusRead]


class AIModeUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: str = Field(..., min_length=1, max_length=64)

    @field_validator("mode")
    @classmethod
    def check_mode(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"GEMINI_DEMO", "CNN_YOLO_DEVELOPMENT"}:
            raise ValueError(
                "Invalid AI analysis mode. Allowed values: GEMINI_DEMO, CNN_YOLO_DEVELOPMENT."
            )
        return normalized
