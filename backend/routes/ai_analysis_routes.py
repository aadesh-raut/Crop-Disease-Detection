"""Phase 6 routes: explicit user-triggered Gemini crop image analysis.

Reuses the existing `AIAnalysisResult` model (no duplicate tables, no migration needed).
- Farmers can explicitly analyze their own crop report image and view analysis history.
- Approved specialists assigned to a case can inspect analysis history (read-only).
- Admins can monitor analysis records and usage counts.
- Never sends personal farmer details (name/email/phone) or specialist documents to Gemini.
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.auth import (
    get_current_user,
    require_admin,
    require_approved_specialist,
    require_farmer,
)
from backend.database import get_db
from backend.file_storage import get_max_upload_size_bytes, resolve_crop_image_path
from backend.gemini_service import (
    AI_DISCLAIMER,
    GeminiService,
    GeminiServiceError,
    load_gemini_config,
)
from backend.image_quality import inspect_image_quality
from backend.models import (
    AIAnalysisMode,
    AIAnalysisResult,
    AnalysisType,
    AppSetting,
    CropReport,
    SpecialistCase,
    User,
)
from backend.routes.farmer_routes import _get_owned_report
from backend.schemas import (
    AIAnalysisRead,
    AIAnalysisStatsRead,
    AIModeConfigRead,
    AIModeOptionRead,
    AIModeUpdateRequest,
    ImplementationComponentStatusRead,
)

AI_MODE_SETTING_KEY = "ai_analysis_mode"

IMPLEMENTATION_STATUS_ITEMS: list[tuple[str, str]] = [
    ("Gemini image understanding", "Implemented"),
    ("Gemini API integration", "Implemented"),
    ("Image quality checking", "Implemented"),
    ("Rule-based environmental risk engine", "Implemented"),
    ("CNN disease classification", "Not implemented"),
    ("YOLO object detection", "Not implemented"),
    ("Custom dataset training", "Pending"),
    ("CNN/YOLO integration", "Pending"),
]

ai_mode_router = APIRouter(prefix="/api", tags=["AI Analysis Mode"])
farmer_ai_router = APIRouter(prefix="/api/farmer", tags=["Farmer AI Image Analysis"])
specialist_ai_router = APIRouter(
    prefix="/api/specialist", tags=["Specialist AI Observations (Read-Only)"]
)
admin_ai_router = APIRouter(prefix="/api/admin", tags=["Administrator AI Oversight"])


def get_gemini_service() -> GeminiService:
    """FastAPI dependency so tests can override GeminiService cleanly."""
    return GeminiService()


def get_active_ai_mode(db: Session) -> AIAnalysisMode:
    """Read the persisted global AI analysis mode (defaults safely to GEMINI_DEMO)."""
    row = db.get(AppSetting, AI_MODE_SETTING_KEY)
    if row is not None:
        try:
            return AIAnalysisMode(row.value.strip().upper())
        except ValueError:
            pass
    return AIAnalysisMode.GEMINI_DEMO


def build_ai_mode_response(db: Session) -> AIModeConfigRead:
    """Build honest configuration and implementation status payload for both AI modes."""
    cfg = load_gemini_config()
    row = db.get(AppSetting, AI_MODE_SETTING_KEY)
    active = get_active_ai_mode(db)

    gemini_option = AIModeOptionRead(
        id=AIAnalysisMode.GEMINI_DEMO.value,
        label="Gemini Demo Mode",
        status="IMPLEMENTED",
        provider="Google Gemini",
        model_name=cfg.model_name,
        description="Uses Gemini API for preliminary crop image understanding.",
        available=bool(cfg.enabled and cfg.api_key),
    )
    cnn_yolo_option = AIModeOptionRead(
        id=AIAnalysisMode.CNN_YOLO_DEVELOPMENT.value,
        label="CNN / YOLO Development Mode",
        status="UNDER_DEVELOPMENT",
        provider="Custom Machine Learning Models",
        model_name=None,
        description=(
            "Custom CNN classification and YOLO object detection are planned "
            "but not yet integrated."
        ),
        available=False,
    )
    active_option = (
        gemini_option if active == AIAnalysisMode.GEMINI_DEMO else cnn_yolo_option
    )

    return AIModeConfigRead(
        active_mode=active.value,
        active_label=active_option.label,
        active_status=active_option.status,
        provider=active_option.provider,
        model_name=active_option.model_name,
        description=active_option.description,
        gemini_enabled=cfg.enabled,
        gemini_configured=bool(cfg.api_key),
        configured_gemini_model=cfg.model_name,
        updated_at=row.updated_at if row is not None else None,
        updated_by_user_id=row.updated_by_user_id if row is not None else None,
        modes=[gemini_option, cnn_yolo_option],
        implementation_status=[
            ImplementationComponentStatusRead(component=name, status=st)
            for name, st in IMPLEMENTATION_STATUS_ITEMS
        ],
    )


@ai_mode_router.get("/ai-mode", response_model=AIModeConfigRead)
def get_public_ai_mode(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIModeConfigRead:
    """Return the active global AI analysis mode (read-only) for authenticated users."""
    return build_ai_mode_response(db)


@admin_ai_router.get("/ai-mode", response_model=AIModeConfigRead)
def admin_get_ai_mode(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AIModeConfigRead:
    """Return the active global AI analysis mode and implementation statuses."""
    return build_ai_mode_response(db)


@admin_ai_router.put("/ai-mode", response_model=AIModeConfigRead)
def admin_update_ai_mode(
    payload: AIModeUpdateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AIModeConfigRead:
    """Persistently switch the global AI analysis mode (ADMIN only)."""
    now = datetime.now(timezone.utc)
    row = db.get(AppSetting, AI_MODE_SETTING_KEY)
    if row is None:
        row = AppSetting(
            key=AI_MODE_SETTING_KEY,
            value=payload.mode,
            updated_by_user_id=admin.id,
            updated_at=now,
        )
        db.add(row)
    else:
        row.value = payload.mode
        row.updated_by_user_id = admin.id
        row.updated_at = now
    db.commit()
    return build_ai_mode_response(db)


def _to_read(row: AIAnalysisResult) -> AIAnalysisRead:
    return AIAnalysisRead(
        id=row.id,
        crop_report_id=row.crop_report_id,
        analysis_type=row.analysis_type.value,
        provider=row.provider,
        model_name=row.model_name,
        status=row.status,
        is_preliminary=row.is_preliminary,
        summary=row.summary,
        structured_output=row.structured_output,
        limitations=row.limitations,
        error_message=row.error_message,
        created_at=row.created_at,
    )


def _check_reanalyze_cooldown(db: Session, report_id: int, cooldown_seconds: int) -> None:
    if cooldown_seconds <= 0:
        return
    latest = db.scalar(
        select(AIAnalysisResult)
        .where(
            AIAnalysisResult.crop_report_id == report_id,
            AIAnalysisResult.analysis_type == AnalysisType.CROP_IMAGE_ANALYSIS,
            AIAnalysisResult.status != "FAILED",
        )
        .order_by(AIAnalysisResult.created_at.desc(), AIAnalysisResult.id.desc())
    )
    if latest is None:
        return
    created = latest.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=cooldown_seconds)
    if created > cutoff:
        wait_s = int((created - cutoff).total_seconds()) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"This report image was analyzed recently. Please wait {wait_s} second(s) "
                "before requesting another analysis."
            ),
        )


@farmer_ai_router.post(
    "/reports/{report_id}/ai-analysis",
    response_model=AIAnalysisRead,
    status_code=status.HTTP_201_CREATED,
)
def trigger_crop_image_analysis(
    report_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
) -> AIAnalysisRead:
    """Explicitly run basic image-quality checks and preliminary Gemini crop image analysis."""
    report = _get_owned_report(db, report_id, current_user)

    # Capture active AI analysis mode ONCE at the start of the request so mid-flight
    # mode switches cannot cause inconsistent execution or model attribution.
    active_mode = get_active_ai_mode(db)
    if active_mode == AIAnalysisMode.CNN_YOLO_DEVELOPMENT:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "CNN_YOLO_NOT_IMPLEMENTED",
                "active_mode": AIAnalysisMode.CNN_YOLO_DEVELOPMENT.value,
                "status": "UNDER_DEVELOPMENT",
                "message": (
                    "Custom CNN disease classification and YOLO object detection are "
                    "under development and not yet implemented. No inference was performed "
                    "and no AI analysis record was created."
                ),
                "components": {
                    "cnn_classification": "Not implemented",
                    "yolo_object_detection": "Not implemented",
                    "model_training": "Pending",
                    "model_integration": "Pending",
                },
            },
        )

    if not report.image_stored_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No crop image is attached to this report. Please upload an image first.",
        )

    _check_reanalyze_cooldown(db, report.id, gemini.config.min_reanalyze_seconds)

    file_path = resolve_crop_image_path(report.image_stored_filename)
    try:
        image_bytes = file_path.read_bytes()
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to read the stored crop image for analysis.",
        ) from exc

    # Step 1: Independent image-quality validation (does NOT call Gemini if unsuitable)
    quality = inspect_image_quality(
        image_bytes,
        report.image_content_type,
        max_size_bytes=get_max_upload_size_bytes(),
    )
    if not quality.is_suitable_for_analysis:
        issue_summary = " ".join(quality.issues) or "Image did not pass basic quality checks."
        record = AIAnalysisResult(
            crop_report_id=report.id,
            analysis_type=AnalysisType.CROP_IMAGE_ANALYSIS,
            provider="local-image-quality-check",
            model_name=None,
            status="INSUFFICIENT_IMAGE",
            is_preliminary=True,
            summary=f"Image quality check flagged issues: {issue_summary}",
            structured_output={
                "analysis_status": "INSUFFICIENT_IMAGE",
                "crop_name": report.crop_name,
                "image_quality_check": quality.to_dict(),
                "image_quality_observations": issue_summary,
                "visible_symptoms": [],
                "possible_conditions": [],
                "most_likely_condition": None,
                "confidence_label": "UNCERTAIN",
                "reasoning_summary": "Gemini API was not called because basic image checks flagged the photograph as unsuitable.",
                "alternative_explanations": [],
                "missing_information": ["A clearer, well-lit, focused photograph of the affected crop/leaf."],
                "follow_up_questions": [
                    "Can you upload a sharper close-up photo taken in natural daylight?",
                    "Can you capture both the affected leaf area and part of the surrounding plant?",
                ],
                "farmer_friendly_explanation": (
                    f"Please upload a clearer photograph before running AI analysis. {issue_summary}"
                ),
                "specialist_review_required": True,
                "disclaimer": AI_DISCLAIMER,
            },
            limitations=AI_DISCLAIMER,
            error_message=None,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return _to_read(record)

    # Step 2: Build minimal privacy-safe context (no personal farmer details!)
    region_parts = [p for p in (report.district, report.state) if p]
    context = {
        "crop_name": report.crop_name,
        "crop_variety": report.crop_variety,
        "growth_stage": report.growth_stage,
        "region_summary": ", ".join(region_parts) if region_parts else None,
        "symptom_description": report.symptom_description,
        "pest_observations": report.pest_observations,
        "whitefly_observed": report.whitefly_observed,
        "preferred_language": current_user.preferred_language or report.preferred_language or "en",
    }

    # Step 3: Check readiness before creating a FAILED record for missing key/disabled
    if not gemini.config.enabled or not gemini.config.api_key:
        try:
            gemini._ensure_ready()
        except GeminiServiceError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    try:
        analysis = gemini.analyze_crop_image(
            image_bytes=image_bytes,
            mime_type=quality.mime_type or report.image_content_type or "image/jpeg",
            context=context,
        )
    except GeminiServiceError as exc:
        failed_record = AIAnalysisResult(
            crop_report_id=report.id,
            analysis_type=AnalysisType.CROP_IMAGE_ANALYSIS,
            provider="google-gemini",
            model_name=gemini.config.model_name,
            status="FAILED",
            is_preliminary=True,
            summary=None,
            structured_output={"image_quality_check": quality.to_dict(), "error_code": exc.error_code},
            limitations=AI_DISCLAIMER,
            error_message=exc.message,
        )
        db.add(failed_record)
        db.commit()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    payload = analysis.model_dump()
    payload["image_quality_check"] = quality.to_dict()

    record = AIAnalysisResult(
        crop_report_id=report.id,
        analysis_type=AnalysisType.CROP_IMAGE_ANALYSIS,
        provider="google-gemini",
        model_name=gemini.config.model_name,
        status=analysis.analysis_status,
        is_preliminary=True,
        summary=analysis.farmer_friendly_explanation,
        structured_output=payload,
        limitations=AI_DISCLAIMER,
        error_message=None,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _to_read(record)


@farmer_ai_router.get(
    "/reports/{report_id}/ai-analyses",
    response_model=list[AIAnalysisRead],
)
def farmer_list_ai_analyses(
    report_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> list[AIAnalysisRead]:
    """List Gemini analysis history for a crop report owned by the authenticated farmer."""
    report = _get_owned_report(db, report_id, current_user)
    rows = db.scalars(
        select(AIAnalysisResult)
        .where(
            AIAnalysisResult.crop_report_id == report.id,
            AIAnalysisResult.analysis_type == AnalysisType.CROP_IMAGE_ANALYSIS,
        )
        .order_by(AIAnalysisResult.created_at.desc(), AIAnalysisResult.id.desc())
    ).all()
    return [_to_read(r) for r in rows]


@farmer_ai_router.get(
    "/reports/{report_id}/ai-analyses/{analysis_id}",
    response_model=AIAnalysisRead,
)
def farmer_get_ai_analysis(
    report_id: int,
    analysis_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> AIAnalysisRead:
    """Retrieve a specific analysis result belonging to the authenticated farmer's report."""
    report = _get_owned_report(db, report_id, current_user)
    row = db.scalar(
        select(AIAnalysisResult).where(
            AIAnalysisResult.id == analysis_id,
            AIAnalysisResult.crop_report_id == report.id,
            AIAnalysisResult.analysis_type == AnalysisType.CROP_IMAGE_ANALYSIS,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="AI analysis record not found for this report.",
        )
    return _to_read(row)


@specialist_ai_router.get(
    "/cases/{case_id}/ai-analyses",
    response_model=list[AIAnalysisRead],
)
def specialist_list_case_ai_analyses(
    case_id: int,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> list[AIAnalysisRead]:
    """Read-only AI preliminary observations for an approved specialist's assigned case."""
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    if case.specialist_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to view AI analyses for another specialist's case.",
        )
    rows = db.scalars(
        select(AIAnalysisResult)
        .where(
            AIAnalysisResult.crop_report_id == case.crop_report_id,
            AIAnalysisResult.analysis_type == AnalysisType.CROP_IMAGE_ANALYSIS,
        )
        .order_by(AIAnalysisResult.created_at.desc(), AIAnalysisResult.id.desc())
    ).all()
    return [_to_read(r) for r in rows]


@admin_ai_router.get("/ai-analyses/stats", response_model=AIAnalysisStatsRead)
def admin_ai_analysis_stats(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AIAnalysisStatsRead:
    """Admin oversight metrics for Gemini crop image analysis usage."""
    cfg = load_gemini_config()
    total = db.scalar(
        select(func.count(AIAnalysisResult.id)).where(
            AIAnalysisResult.analysis_type == AnalysisType.CROP_IMAGE_ANALYSIS
        )
    ) or 0

    by_status = {
        row_status: cnt
        for row_status, cnt in db.execute(
            select(AIAnalysisResult.status, func.count(AIAnalysisResult.id))
            .where(AIAnalysisResult.analysis_type == AnalysisType.CROP_IMAGE_ANALYSIS)
            .group_by(AIAnalysisResult.status)
        ).all()
    }
    by_model = {
        (model_name or "local-quality-check"): cnt
        for model_name, cnt in db.execute(
            select(AIAnalysisResult.model_name, func.count(AIAnalysisResult.id))
            .where(AIAnalysisResult.analysis_type == AnalysisType.CROP_IMAGE_ANALYSIS)
            .group_by(AIAnalysisResult.model_name)
        ).all()
    }
    return AIAnalysisStatsRead(
        gemini_enabled=cfg.enabled,
        gemini_configured=bool(cfg.api_key),
        configured_model=cfg.model_name,
        total_analyses=total,
        by_status=by_status,
        by_model=by_model,
    )


@admin_ai_router.get("/ai-analyses", response_model=list[AIAnalysisRead])
def admin_list_ai_analyses(
    status_filter: str | None = Query(default=None, alias="status"),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AIAnalysisRead]:
    """List AI analysis records for administrator oversight (no credentials or raw paths)."""
    stmt = (
        select(AIAnalysisResult)
        .where(AIAnalysisResult.analysis_type == AnalysisType.CROP_IMAGE_ANALYSIS)
        .order_by(AIAnalysisResult.created_at.desc(), AIAnalysisResult.id.desc())
        .limit(200)
    )
    if status_filter and status_filter.strip():
        stmt = stmt.where(AIAnalysisResult.status == status_filter.strip().upper())
    rows = db.scalars(stmt).all()
    return [_to_read(r) for r in rows]
