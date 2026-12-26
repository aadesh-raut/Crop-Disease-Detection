import json
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import require_farmer
from backend.crop_registry import (
    build_public_crop_list,
    canonicalize_crop_name,
    get_supported_crop_names,
)
from backend.database import get_db
from backend.file_storage import remove_stored_file, resolve_crop_image_path, save_crop_image
from backend.models import (
    CropReport,
    CropReportFertilizer,
    CropReportImage,
    RiskAssessment,
    User,
    WeatherRecord,
)
from backend.risk_engine import (
    FertilizerEntryContext,
    SoilContext,
    UnsupportedCropError,
    WeatherContext,
    assess_crop_disease_risks,
)
from backend.schemas import (
    ALLOWED_SOIL_PH_SOURCES,
    CropReportFertilizerCreate,
    CropReportFertilizerRead,
    CropReportImageRead,
    CropReportRead,
    FarmerReportedSymptomsRead,
    ImageEvidenceRead,
    RiskAssessmentItemRead,
    RiskAssessmentReportResponse,
    WeatherObservationRead,
)
from backend.weather import fetch_and_store_weather

crops_router = APIRouter(prefix="/api", tags=["Crop Registry"])
router = APIRouter(prefix="/api/farmer", tags=["Farmer Reports & Risk Assessment"])

SUPPORTED_LANGUAGES = {"en", "mr", "hi"}
MAX_REPORT_IMAGES = 5


@crops_router.get("/crops")
def list_supported_crops() -> dict:
    """Return the central single-source-of-truth registry of all supported crops and diseases."""
    return {
        "total_crops": len(get_supported_crop_names()),
        "crops": build_public_crop_list(),
    }


def _build_image_evidence(report: CropReport) -> ImageEvidenceRead:
    if not report.image_stored_filename:
        return ImageEvidenceRead(
            has_image=False,
            analysis_status="NO_IMAGE_UPLOADED",
            note="No crop image was uploaded with this report.",
        )
    return ImageEvidenceRead(
        has_image=True,
        original_filename=report.image_original_filename,
        content_type=report.image_content_type,
        size_bytes=report.image_size_bytes,
        download_endpoint=f"/api/farmer/reports/{report.id}/image",
        analysis_status="NOT_ANALYZED_IN_PHASE_3",
        note=(
            "Image is stored strictly as farmer-submitted evidence. "
            "No automated image classification or diagnosis is performed in Phase 3."
        ),
    )


def _build_report_read(report: CropReport) -> CropReportRead:
    extra_images = [
        CropReportImageRead(
            id=img.id,
            original_filename=img.original_filename,
            content_type=img.content_type,
            size_bytes=img.file_size_bytes,
            download_endpoint=f"/api/farmer/reports/{report.id}/images/{img.id}",
            uploaded_at=img.uploaded_at,
        )
        for img in (report.images or [])
    ]
    return CropReportRead(
        id=report.id,
        farmer_id=report.farmer_id,
        crop_name=report.crop_name,
        crop_variety=report.crop_variety,
        sowing_date=report.sowing_date,
        crop_age_days=report.crop_age_days,
        crop_age_confirmed=report.crop_age_confirmed,
        growth_stage=report.growth_stage,
        soil_type=report.soil_type,
        soil_ph=report.soil_ph,
        soil_ph_source=report.soil_ph_source,
        soil_test_date=report.soil_test_date,
        pre_sowing_fertilizers=[
            CropReportFertilizerRead.model_validate(f)
            for f in (report.pre_sowing_fertilizers or [])
        ],
        latitude=report.latitude,
        longitude=report.longitude,
        location_label=report.location_label,
        district=report.district,
        state=report.state,
        symptom_description=report.symptom_description,
        symptoms_first_noticed=report.symptoms_first_noticed,
        pest_observations=report.pest_observations,
        whitefly_observed=report.whitefly_observed,
        additional_observations=report.additional_observations,
        preferred_language=report.preferred_language or "en",
        image_evidence=_build_image_evidence(report),
        images=extra_images,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _build_weather_read(record: WeatherRecord | None) -> WeatherObservationRead | None:
    if record is None:
        return None
    payload = record.raw_payload or {}
    return WeatherObservationRead(
        id=record.id,
        source=record.source,
        data_status=record.data_status,
        latitude=record.latitude,
        longitude=record.longitude,
        period_start=record.period_start,
        period_end=record.period_end,
        temperature_c=record.temperature_c,
        temp_min_c=record.temp_min_c,
        temp_max_c=record.temp_max_c,
        relative_humidity_pct=record.relative_humidity_pct,
        precipitation_mm=record.precipitation_mm,
        rainfall_mm=record.rainfall_mm,
        wind_speed_kmh=record.wind_speed_kmh,
        leaf_wetness_hours=record.leaf_wetness_hours,
        derived_indicators=payload.get("derived_indicators"),
        unavailable_variables=payload.get("unavailable_variables") or [],
        error_message=record.error_message,
        fetched_at=record.fetched_at,
    )


def _build_risk_item_read(row: RiskAssessment) -> RiskAssessmentItemRead:
    ev_meta = row.evidence_metadata or {}
    return RiskAssessmentItemRead(
        id=row.id,
        crop_name=row.crop_name,
        disease_name=row.disease_name,
        pathogen_scientific_name=row.pathogen_name,
        environmental_risk_category=row.risk_category,
        factors_increasing_risk=row.contributing_factors or [],
        factors_reducing_risk=row.factors_reducing_risk or [],
        established_factors=ev_meta.get("established_factors") or [],
        provisional_factors=ev_meta.get("provisional_factors") or [],
        unsupported_parameters=ev_meta.get("unsupported_parameters") or [],
        conflicting_evidence_notes=ev_meta.get("conflicting_evidence_notes") or [],
        evidence_classification_summary=ev_meta.get("evidence_classification_summary") or {},
        missing_information=row.unavailable_factors or [],
        weather_period_assessed=row.data_period,
        explanation=row.explanation,
        limitations=row.limitations,
        threshold_status=ev_meta.get("threshold_status", "EVIDENCE_TIERED"),
        rules_version=row.rules_version,
        assessed_at=row.assessed_at,
    )


def _get_owned_report(db: Session, report_id: int, farmer: User) -> CropReport:
    report = db.get(CropReport, report_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Crop report not found.",
        )
    if report.farmer_id != farmer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this crop report.",
        )
    return report


def _parse_optional_date(raw: str | None, field_name: str) -> date | None:
    if raw is None or not raw.strip():
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid date format for '{field_name}'. Expected YYYY-MM-DD.",
        ) from exc


def _parse_optional_bool(raw: str | None, field_name: str) -> bool | None:
    if raw is None or not raw.strip():
        return None
    lowered = raw.strip().lower()
    if lowered in {"true", "1", "yes"}:
        return True
    if lowered in {"false", "0", "no"}:
        return False
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=f"Invalid boolean value for '{field_name}'. Use true/false.",
    )


def _clean_optional_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    return cleaned if cleaned else None


def _weather_record_to_context(record: WeatherRecord) -> WeatherContext:
    payload = record.raw_payload or {}
    derived = payload.get("derived_indicators") or {}
    return WeatherContext(
        data_status=record.data_status,
        period_start=record.period_start.isoformat() if record.period_start else None,
        period_end=record.period_end.isoformat() if record.period_end else None,
        temperature_c=record.temperature_c,
        temp_min_c=record.temp_min_c,
        temp_max_c=record.temp_max_c,
        relative_humidity_pct=record.relative_humidity_pct,
        precipitation_mm=record.precipitation_mm,
        wind_speed_kmh=record.wind_speed_kmh,
        leaf_wetness_hours=record.leaf_wetness_hours,
        high_humidity_hours_indirect=derived.get("hours_relative_humidity_gte_80_pct"),
        max_consecutive_hours_rh_gte_90_pct=derived.get("max_consecutive_hours_rh_gte_90_pct"),
        max_consecutive_dry_days=derived.get("max_consecutive_dry_days"),
        days_tmax_gt_33c=derived.get("days_tmax_gt_33c"),
        days_with_precipitation_gt_1mm=derived.get("days_with_precipitation_gt_1mm"),
        source=record.source,
    )


@router.post(
    "/reports",
    response_model=CropReportRead,
    status_code=status.HTTP_201_CREATED,
)
async def submit_crop_report(
    crop_name: str = Form(..., max_length=100),
    growth_stage: str = Form(..., min_length=2, max_length=100),
    symptom_description: str = Form(..., min_length=5, max_length=4000),
    crop_variety: str | None = Form(default=None, max_length=150),
    sowing_date: str | None = Form(default=None),
    crop_age_days: int | None = Form(default=None, ge=0, le=1000),
    crop_age_confirmed: bool = Form(default=False),
    soil_type: str | None = Form(default=None, max_length=100),
    soil_ph: str | None = Form(default=None),
    soil_ph_source: str | None = Form(default=None, max_length=60),
    soil_test_date: str | None = Form(default=None),
    fertilizers_json: str | None = Form(default=None),
    latitude: float | None = Form(default=None),
    longitude: float | None = Form(default=None),
    location_label: str | None = Form(default=None, max_length=255),
    district: str | None = Form(default=None, max_length=120),
    state: str | None = Form(default=None, max_length=120),
    symptoms_first_noticed: str | None = Form(default=None),
    pest_observations: str | None = Form(default=None, max_length=2000),
    whitefly_observed: str | None = Form(default=None),
    additional_observations: str | None = Form(default=None, max_length=2000),
    preferred_language: str | None = Form(default=None, max_length=16),
    image: UploadFile | None = File(default=None),
    images: list[UploadFile] = File(default=[]),
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> CropReportRead:
    """Submit a farmer crop-health report. Uploaded image is stored strictly as evidence."""
    canonical_crop = canonicalize_crop_name(crop_name)
    if canonical_crop is None:
        allowed_list = ", ".join(get_supported_crop_names())
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported crop type. Currently supported crops: {allowed_list}.",
        )

    cleaned_stage = growth_stage.strip()
    cleaned_symptoms = symptom_description.strip()
    if not cleaned_stage or not cleaned_symptoms:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="growth_stage and symptom_description cannot be blank.",
        )

    # Validate GPS coordinates (both required if either is supplied)
    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Both latitude and longitude must be provided together.",
        )
    if latitude is not None and not (-90.0 <= latitude <= 90.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Latitude must be between -90 and 90 degrees.",
        )
    if longitude is not None and not (-180.0 <= longitude <= 180.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Longitude must be between -180 and 180 degrees.",
        )

    # Validate dates
    today = datetime.now(timezone.utc).date()
    parsed_sowing = _parse_optional_date(sowing_date, "sowing_date")
    parsed_noticed = _parse_optional_date(symptoms_first_noticed, "symptoms_first_noticed")

    if parsed_sowing is not None and parsed_sowing > today:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="sowing_date cannot be in the future.",
        )
    if parsed_noticed is not None and parsed_noticed > today:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="symptoms_first_noticed cannot be in the future.",
        )
    if parsed_sowing is not None and parsed_noticed is not None and parsed_noticed < parsed_sowing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="symptoms_first_noticed cannot be earlier than sowing_date.",
        )

    computed_age = crop_age_days
    if computed_age is None and parsed_sowing is not None:
        computed_age = (today - parsed_sowing).days

    parsed_whitefly = _parse_optional_bool(whitefly_observed, "whitefly_observed")

    # Validate optional Soil pH (never defaulted to 7!)
    parsed_soil_ph: float | None = None
    if soil_ph is not None and soil_ph.strip():
        try:
            parsed_soil_ph = float(soil_ph.strip())
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="soil_ph must be a valid number between 0 and 14.",
            ) from exc
        if not (0.0 <= parsed_soil_ph <= 14.0):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="soil_ph must be between 0 and 14.",
            )

    parsed_soil_ph_source: str | None = None
    if soil_ph_source is not None and soil_ph_source.strip():
        code = soil_ph_source.strip().upper()
        if code not in ALLOWED_SOIL_PH_SOURCES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid soil_ph_source '{soil_ph_source}'.",
            )
        parsed_soil_ph_source = code

    parsed_soil_test_date = _parse_optional_date(soil_test_date, "soil_test_date")
    if parsed_soil_test_date is not None and parsed_soil_test_date > today:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="soil_test_date cannot be in the future.",
        )

    # Validate optional pre-sowing fertilizers JSON array
    parsed_fertilizers: list[CropReportFertilizerCreate] = []
    if fertilizers_json is not None and fertilizers_json.strip():
        try:
            raw_list = json.loads(fertilizers_json)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="fertilizers_json must be valid JSON.",
            ) from exc
        if not isinstance(raw_list, list):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="fertilizers_json must be a JSON array of fertilizer entries.",
            )
        if len(raw_list) > 25:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="A maximum of 25 fertilizer entries can be submitted per report.",
            )
        for idx, item in enumerate(raw_list):
            if not isinstance(item, dict):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Fertilizer entry #{idx + 1} must be an object.",
                )
            try:
                fert_obj = CropReportFertilizerCreate.model_validate(item)
            except ValidationError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Invalid fertilizer entry #{idx + 1}: {exc.errors()[0]['msg']}",
                ) from exc
            if fert_obj.application_date is not None and fert_obj.application_date > today:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Fertilizer entry #{idx + 1} application_date cannot be in the future.",
                )
            parsed_fertilizers.append(fert_obj)

    raw_lang = preferred_language if preferred_language is not None else current_user.preferred_language
    lang_code = (raw_lang or "en").strip().lower() or "en"
    if lang_code not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Unsupported preferred_language. Allowed: en (English), mr (Marathi), hi (Hindi).",
        )

    incoming_uploads: list[UploadFile] = []
    if image is not None:
        if (image.filename or "").strip():
            incoming_uploads.append(image)
        else:
            await image.close()
    for extra in images or []:
        if (extra.filename or "").strip():
            incoming_uploads.append(extra)
        else:
            await extra.close()

    if len(incoming_uploads) > MAX_REPORT_IMAGES:
        for u in incoming_uploads:
            await u.close()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"You can upload at most {MAX_REPORT_IMAGES} images per crop report.",
        )

    stored_images = []
    try:
        for upload in incoming_uploads:
            stored_images.append(await save_crop_image(upload))
    except Exception:
        for s in stored_images:
            remove_stored_file(s.absolute_path)
        raise

    primary_image = stored_images[0] if stored_images else None

    try:
        report = CropReport(
            farmer_id=current_user.id,
            crop_name=canonical_crop,
            crop_variety=_clean_optional_text(crop_variety),
            sowing_date=parsed_sowing,
            crop_age_days=computed_age,
            crop_age_confirmed=crop_age_confirmed,
            growth_stage=cleaned_stage,
            soil_type=_clean_optional_text(soil_type),
            soil_ph=parsed_soil_ph,
            soil_ph_source=parsed_soil_ph_source,
            soil_test_date=parsed_soil_test_date,
            latitude=latitude,
            longitude=longitude,
            location_label=_clean_optional_text(location_label),
            district=_clean_optional_text(district),
            state=_clean_optional_text(state),
            symptom_description=cleaned_symptoms,
            symptoms_first_noticed=parsed_noticed,
            pest_observations=_clean_optional_text(pest_observations),
            whitefly_observed=parsed_whitefly,
            additional_observations=_clean_optional_text(additional_observations),
            preferred_language=lang_code,
            image_original_filename=primary_image.original_filename if primary_image else None,
            image_stored_filename=primary_image.stored_filename if primary_image else None,
            image_path=primary_image.relative_path if primary_image else None,
            image_content_type=primary_image.content_type if primary_image else None,
            image_size_bytes=primary_image.size_bytes if primary_image else None,
        )
        db.add(report)
        db.flush()
        for saved in stored_images:
            db.add(
                CropReportImage(
                    crop_report_id=report.id,
                    original_filename=saved.original_filename,
                    stored_filename=saved.stored_filename,
                    file_path=saved.relative_path,
                    content_type=saved.content_type,
                    file_size_bytes=saved.size_bytes,
                )
            )
        for fert in parsed_fertilizers:
            db.add(
                CropReportFertilizer(
                    crop_report_id=report.id,
                    fertilizer_name=fert.fertilizer_name,
                    fertilizer_category=fert.fertilizer_category,
                    nutrient_composition=_clean_optional_text(fert.nutrient_composition),
                    nutrient_n_pct=fert.nutrient_n_pct,
                    nutrient_p_pct=fert.nutrient_p_pct,
                    nutrient_k_pct=fert.nutrient_k_pct,
                    other_nutrients=_clean_optional_text(fert.other_nutrients),
                    quantity=fert.quantity,
                    quantity_unit=fert.quantity_unit,
                    application_date=fert.application_date,
                    application_timing=_clean_optional_text(fert.application_timing),
                    application_method=fert.application_method,
                )
            )
        db.commit()
        db.refresh(report)
    except Exception:
        db.rollback()
        for s in stored_images:
            remove_stored_file(s.absolute_path)
        raise

    return _build_report_read(report)


@router.get("/reports", response_model=list[CropReportRead])
def list_my_reports(
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> list[CropReportRead]:
    """List crop reports owned by the authenticated farmer."""
    reports = db.scalars(
        select(CropReport)
        .where(CropReport.farmer_id == current_user.id)
        .order_by(CropReport.created_at.desc(), CropReport.id.desc())
    ).all()
    return [_build_report_read(report) for report in reports]


@router.get("/reports/{report_id}", response_model=CropReportRead)
def get_my_report(
    report_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> CropReportRead:
    """Retrieve a single crop report owned by the authenticated farmer."""
    report = _get_owned_report(db, report_id, current_user)
    return _build_report_read(report)


@router.get("/reports/{report_id}/image")
def get_my_report_image(
    report_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Securely retrieve the uploaded crop evidence image for an owned report."""
    report = _get_owned_report(db, report_id, current_user)
    if not report.image_stored_filename:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No crop image is attached to this report.",
        )

    file_path = resolve_crop_image_path(report.image_stored_filename)
    return FileResponse(
        path=file_path,
        media_type=report.image_content_type or "application/octet-stream",
        filename=report.image_original_filename or "crop_image",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/reports/{report_id}/images/{image_id}")
def get_my_report_image_by_id(
    report_id: int,
    image_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Securely retrieve any individual uploaded evidence photo from an owned report."""
    report = _get_owned_report(db, report_id, current_user)
    img = db.scalar(
        select(CropReportImage).where(
            CropReportImage.id == image_id,
            CropReportImage.crop_report_id == report.id,
        )
    )
    if img is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Crop report image not found.",
        )
    file_path = resolve_crop_image_path(img.stored_filename)
    return FileResponse(
        path=file_path,
        media_type=img.content_type or "application/octet-stream",
        filename=img.original_filename or "crop_image",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post(
    "/reports/{report_id}/assess-risk",
    response_model=RiskAssessmentReportResponse,
)
def run_environmental_risk_assessment(
    report_id: int,
    refresh_weather: bool = Query(
        default=False,
        description="Set true to bypass recent cached Open-Meteo data and re-fetch.",
    ),
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> RiskAssessmentReportResponse:
    """Fetch/reuse Open-Meteo weather data and persist rule-based environmental risk assessments."""
    report = _get_owned_report(db, report_id, current_user)

    weather_record = fetch_and_store_weather(
        db,
        report,
        force_refresh=refresh_weather,
    )
    weather_ctx = _weather_record_to_context(weather_record)

    soil_ctx = SoilContext(
        soil_ph=report.soil_ph,
        soil_ph_source=report.soil_ph_source,
        soil_test_date=report.soil_test_date.isoformat() if report.soil_test_date else None,
        fertilizers=[
            FertilizerEntryContext(
                fertilizer_name=f.fertilizer_name,
                fertilizer_category=f.fertilizer_category,
                nutrient_composition=f.nutrient_composition,
                nutrient_n_pct=f.nutrient_n_pct,
                nutrient_p_pct=f.nutrient_p_pct,
                nutrient_k_pct=f.nutrient_k_pct,
                other_nutrients=f.other_nutrients,
                quantity=f.quantity,
                quantity_unit=f.quantity_unit,
                application_date=f.application_date.isoformat() if f.application_date else None,
                application_timing=f.application_timing,
                application_method=f.application_method,
            )
            for f in (report.pre_sowing_fertilizers or [])
        ],
    )

    try:
        results = assess_crop_disease_risks(
            crop_name=report.crop_name,
            growth_stage=report.growth_stage,
            weather=weather_ctx,
            pest_observations=report.pest_observations,
            whitefly_observed=report.whitefly_observed,
            soil=soil_ctx,
        )
    except UnsupportedCropError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    stored_rows: list[RiskAssessment] = []
    for item in results:
        row = RiskAssessment(
            crop_report_id=report.id,
            weather_record_id=weather_record.id,
            crop_name=item.crop_name,
            disease_name=item.disease_name,
            pathogen_name=item.pathogen_scientific_name,
            risk_category=item.risk_category,
            contributing_factors=item.factors_increasing_risk,
            factors_reducing_risk=item.factors_reducing_risk,
            unavailable_factors=item.missing_information,
            evidence_metadata={
                "established_factors": item.established_factors,
                "provisional_factors": item.provisional_factors,
                "unsupported_parameters": item.unsupported_parameters,
                "conflicting_evidence_notes": item.conflicting_evidence_notes,
                "evidence_classification_summary": item.evidence_classification_summary,
                "threshold_status": item.threshold_status,
            },
            explanation=item.explanation,
            data_period=item.weather_period_assessed,
            limitations=item.limitations,
            rules_version=item.rules_version,
        )
        db.add(row)
        stored_rows.append(row)

    db.commit()
    for row in stored_rows:
        db.refresh(row)

    return RiskAssessmentReportResponse(
        report_id=report.id,
        farmer_reported_symptoms=FarmerReportedSymptomsRead(
            crop_name=report.crop_name,
            growth_stage=report.growth_stage,
            symptom_description=report.symptom_description,
            symptoms_first_noticed=report.symptoms_first_noticed,
            pest_observations=report.pest_observations,
            whitefly_observed=report.whitefly_observed,
            additional_observations=report.additional_observations,
        ),
        image_evidence=_build_image_evidence(report),
        weather_observations=_build_weather_read(weather_record),
        environmental_risk_assessments=[_build_risk_item_read(row) for row in stored_rows],
    )


@router.get(
    "/reports/{report_id}/assessments",
    response_model=RiskAssessmentReportResponse,
)
def get_report_assessments(
    report_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> RiskAssessmentReportResponse:
    """Retrieve stored weather observations and environmental risk assessments for an owned report."""
    report = _get_owned_report(db, report_id, current_user)

    latest_weather = db.scalar(
        select(WeatherRecord)
        .where(WeatherRecord.crop_report_id == report.id)
        .order_by(WeatherRecord.fetched_at.desc(), WeatherRecord.id.desc())
    )
    assessments = db.scalars(
        select(RiskAssessment)
        .where(RiskAssessment.crop_report_id == report.id)
        .order_by(RiskAssessment.assessed_at.desc(), RiskAssessment.id.desc())
    ).all()

    return RiskAssessmentReportResponse(
        report_id=report.id,
        farmer_reported_symptoms=FarmerReportedSymptomsRead(
            crop_name=report.crop_name,
            growth_stage=report.growth_stage,
            symptom_description=report.symptom_description,
            symptoms_first_noticed=report.symptoms_first_noticed,
            pest_observations=report.pest_observations,
            whitefly_observed=report.whitefly_observed,
            additional_observations=report.additional_observations,
        ),
        image_evidence=_build_image_evidence(report),
        weather_observations=_build_weather_read(latest_weather),
        environmental_risk_assessments=[_build_risk_item_read(row) for row in assessments],
    )
