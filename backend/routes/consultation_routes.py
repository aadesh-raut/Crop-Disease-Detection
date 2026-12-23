from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.auth import require_approved_specialist, require_farmer
from backend.database import get_db
from backend.file_storage import remove_stored_file, resolve_crop_image_path, save_crop_image
from backend.models import (
    CaseAssignmentHistory,
    CaseMessage,
    CaseStatus,
    CropReport,
    CropReportImage,
    RiskAssessment,
    SpecialistCase,
    SpecialistResponse,
    User,
    UserRole,
    WeatherRecord,
)
from backend.routes.farmer_routes import (
    _build_report_read,
    _build_risk_item_read,
    _build_weather_read,
)
from backend.schemas import (
    AssignedSpecialistPublicRead,
    CaseAssignmentHistoryRead,
    CaseCreateRequest,
    CaseMessageCreateRequest,
    CaseMessageRead,
    CaseStatusUpdateRequest,
    CaseSummaryRead,
    FarmerCaseDetailRead,
    FarmerPublicSummaryRead,
    MessageAttachmentRead,
    PaginatedMessagesRead,
    SpecialistCaseDetailRead,
    SpecialistRequestInfoPayload,
    SpecialistResponseCreateRequest,
    SpecialistResponseRead,
)
from backend.workflows import validate_case_transition

farmer_cases_router = APIRouter(prefix="/api/farmer/cases", tags=["Farmer Consultation Cases"])
specialist_cases_router = APIRouter(
    prefix="/api/specialist/cases", tags=["Specialist Consultation Cases"]
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def build_case_summary(case: SpecialistCase) -> CaseSummaryRead:
    report = case.crop_report
    return CaseSummaryRead(
        id=case.id,
        crop_report_id=case.crop_report_id,
        farmer_id=report.farmer_id,
        crop_name=report.crop_name,
        growth_stage=report.growth_stage,
        district=report.district,
        state=report.state,
        location_label=report.location_label,
        status=case.status,
        priority=case.priority,
        specialist_id=case.specialist_id,
        accepted_at=case.accepted_at,
        resolved_at=case.resolved_at,
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


def build_message_read(msg: CaseMessage, *, attachment_endpoint_prefix: str = "/api/farmer/cases") -> CaseMessageRead:
    attachment = None
    if msg.attachment_stored_filename:
        attachment = MessageAttachmentRead(
            original_filename=msg.attachment_original_filename or "attachment",
            content_type=msg.attachment_content_type or "application/octet-stream",
            size_bytes=msg.attachment_size_bytes or 0,
            download_endpoint=f"{attachment_endpoint_prefix}/{msg.case_id}/messages/{msg.id}/image",
        )
    return CaseMessageRead(
        id=msg.id,
        case_id=msg.case_id,
        sender_id=msg.sender_id,
        sender_role=msg.sender.role,
        sender_name=msg.sender.full_name,
        message_text=msg.message_text,
        attachment=attachment,
        created_at=msg.created_at,
    )


def _get_latest_weather_and_risks(db: Session, report_id: int):
    latest_weather = db.scalar(
        select(WeatherRecord)
        .where(WeatherRecord.crop_report_id == report_id)
        .order_by(WeatherRecord.fetched_at.desc(), WeatherRecord.id.desc())
    )
    risks = db.scalars(
        select(RiskAssessment)
        .where(RiskAssessment.crop_report_id == report_id)
        .order_by(RiskAssessment.assessed_at.desc(), RiskAssessment.id.desc())
    ).all()
    return _build_weather_read(latest_weather), [_build_risk_item_read(r) for r in risks]


def _get_case_responses(db: Session, case_id: int) -> list[SpecialistResponseRead]:
    rows = db.scalars(
        select(SpecialistResponse)
        .where(SpecialistResponse.case_id == case_id)
        .order_by(SpecialistResponse.created_at.asc(), SpecialistResponse.id.asc())
    ).all()
    return [SpecialistResponseRead.model_validate(r) for r in rows]


def _get_case_history(db: Session, case_id: int) -> list[CaseAssignmentHistoryRead]:
    rows = db.scalars(
        select(CaseAssignmentHistory)
        .where(CaseAssignmentHistory.case_id == case_id)
        .order_by(CaseAssignmentHistory.created_at.asc(), CaseAssignmentHistory.id.asc())
    ).all()
    return [CaseAssignmentHistoryRead.model_validate(r) for r in rows]


def fetch_paginated_messages(
    db: Session,
    case_id: int,
    limit: int,
    offset: int,
    *,
    attachment_endpoint_prefix: str = "/api/farmer/cases",
) -> PaginatedMessagesRead:
    total = db.scalar(
        select(func.count(CaseMessage.id)).where(CaseMessage.case_id == case_id)
    ) or 0
    rows = db.scalars(
        select(CaseMessage)
        .where(CaseMessage.case_id == case_id)
        .order_by(CaseMessage.created_at.asc(), CaseMessage.id.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return PaginatedMessagesRead(
        total=total,
        limit=limit,
        offset=offset,
        messages=[
            build_message_read(m, attachment_endpoint_prefix=attachment_endpoint_prefix)
            for m in rows
        ],
    )


def build_farmer_case_detail(db: Session, case: SpecialistCase) -> FarmerCaseDetailRead:
    report = case.crop_report
    weather_read, risks_read = _get_latest_weather_and_risks(db, report.id)

    assigned_public: AssignedSpecialistPublicRead | None = None
    if case.specialist is not None and case.specialist.specialist_profile is not None:
        sp = case.specialist.specialist_profile
        assigned_public = AssignedSpecialistPublicRead(
            id=case.specialist.id,
            full_name=case.specialist.full_name,
            qualification=sp.qualification,
            institution_name=sp.institution_name,
            specialisation=sp.specialisation,
            years_of_experience=sp.years_of_experience,
        )

    msg_count = db.scalar(
        select(func.count(CaseMessage.id)).where(CaseMessage.case_id == case.id)
    ) or 0

    return FarmerCaseDetailRead(
        id=case.id,
        crop_report_id=case.crop_report_id,
        status=case.status,
        priority=case.priority,
        accepted_at=case.accepted_at,
        resolved_at=case.resolved_at,
        created_at=case.created_at,
        updated_at=case.updated_at,
        crop_report=_build_report_read(report),
        weather_observations=weather_read,
        environmental_risk_assessments=risks_read,
        assigned_specialist=assigned_public,
        specialist_responses=_get_case_responses(db, case.id),
        message_count=msg_count,
    )


def build_specialist_case_detail(
    db: Session, case: SpecialistCase, *, image_endpoint_prefix: str
) -> SpecialistCaseDetailRead:
    report = case.crop_report
    farmer = report.farmer
    weather_read, risks_read = _get_latest_weather_and_risks(db, report.id)
    msgs = db.scalars(
        select(CaseMessage)
        .where(CaseMessage.case_id == case.id)
        .order_by(CaseMessage.created_at.asc(), CaseMessage.id.asc())
    ).all()

    image_url = (
        f"{image_endpoint_prefix}/{case.id}/image"
        if report.image_stored_filename
        else None
    )

    return SpecialistCaseDetailRead(
        id=case.id,
        crop_report_id=case.crop_report_id,
        status=case.status,
        priority=case.priority,
        specialist_id=case.specialist_id,
        accepted_at=case.accepted_at,
        resolved_at=case.resolved_at,
        created_at=case.created_at,
        updated_at=case.updated_at,
        farmer=FarmerPublicSummaryRead(
            id=farmer.id,
            full_name=farmer.full_name,
            phone_number=farmer.phone_number,
        ),
        crop_report=_build_report_read(report),
        image_download_endpoint=image_url,
        weather_observations=weather_read,
        environmental_risk_assessments=risks_read,
        specialist_responses=_get_case_responses(db, case.id),
        messages=[
            build_message_read(m, attachment_endpoint_prefix=image_endpoint_prefix)
            for m in msgs
        ],
        history=_get_case_history(db, case.id),
    )


def _get_farmer_owned_case(db: Session, case_id: int, farmer: User) -> SpecialistCase:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    if case.crop_report.farmer_id != farmer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this consultation case.",
        )
    return case


def _get_specialist_assigned_case(
    db: Session, case_id: int, specialist: User
) -> SpecialistCase:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    if case.specialist_id != specialist.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to this consultation case.",
        )
    return case


def _record_case_history(
    db: Session,
    *,
    case_id: int,
    actor_user_id: int,
    event_type: str,
    previous_specialist_id: int | None = None,
    new_specialist_id: int | None = None,
    previous_status: CaseStatus | None = None,
    new_status: CaseStatus | None = None,
    notes: str | None = None,
) -> None:
    db.add(
        CaseAssignmentHistory(
            case_id=case_id,
            actor_user_id=actor_user_id,
            event_type=event_type,
            previous_specialist_id=previous_specialist_id,
            new_specialist_id=new_specialist_id,
            previous_status=previous_status,
            new_status=new_status,
            notes=notes.strip() if notes and notes.strip() else None,
        )
    )


# ---------------------------------------------------------------------------
# Farmer Consultation Endpoints
# ---------------------------------------------------------------------------


@farmer_cases_router.post(
    "",
    response_model=FarmerCaseDetailRead,
    status_code=status.HTTP_201_CREATED,
)
def farmer_create_case(
    payload: CaseCreateRequest,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> FarmerCaseDetailRead:
    """Create a consultation case from one of the farmer's own crop reports."""
    report = db.get(CropReport, payload.crop_report_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Crop report not found.",
        )
    if report.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only create consultation cases for your own crop reports.",
        )

    existing = db.scalar(
        select(SpecialistCase).where(SpecialistCase.crop_report_id == report.id)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"A consultation case (id={existing.id}, status={existing.status.value}) "
                "already exists for this crop report."
            ),
        )

    case = SpecialistCase(
        crop_report_id=report.id,
        specialist_id=None,
        status=CaseStatus.OPEN,
        priority=payload.priority,
    )
    db.add(case)
    db.flush()
    _record_case_history(
        db,
        case_id=case.id,
        actor_user_id=current_user.id,
        event_type="CREATED",
        previous_status=None,
        new_status=CaseStatus.OPEN,
        notes="Consultation case created by farmer.",
    )
    db.commit()
    db.refresh(case)
    return build_farmer_case_detail(db, case)


@farmer_cases_router.get("", response_model=list[CaseSummaryRead])
def farmer_list_cases(
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> list[CaseSummaryRead]:
    """List consultation cases owned by the authenticated farmer."""
    cases = db.scalars(
        select(SpecialistCase)
        .join(CropReport, SpecialistCase.crop_report_id == CropReport.id)
        .where(CropReport.farmer_id == current_user.id)
        .order_by(SpecialistCase.created_at.desc(), SpecialistCase.id.desc())
    ).all()
    return [build_case_summary(c) for c in cases]


@farmer_cases_router.get("/{case_id}", response_model=FarmerCaseDetailRead)
def farmer_get_case(
    case_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> FarmerCaseDetailRead:
    case = _get_farmer_owned_case(db, case_id, current_user)
    return build_farmer_case_detail(db, case)


@farmer_cases_router.get("/{case_id}/responses", response_model=list[SpecialistResponseRead])
def farmer_get_case_responses(
    case_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> list[SpecialistResponseRead]:
    case = _get_farmer_owned_case(db, case_id, current_user)
    return _get_case_responses(db, case.id)


@farmer_cases_router.get("/{case_id}/messages", response_model=PaginatedMessagesRead)
def farmer_list_case_messages(
    case_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> PaginatedMessagesRead:
    case = _get_farmer_owned_case(db, case_id, current_user)
    return fetch_paginated_messages(db, case.id, limit, offset)


@farmer_cases_router.post(
    "/{case_id}/messages",
    response_model=CaseMessageRead,
    status_code=status.HTTP_201_CREATED,
)
def farmer_send_case_message(
    case_id: int,
    payload: CaseMessageCreateRequest,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> CaseMessageRead:
    case = _get_farmer_owned_case(db, case_id, current_user)
    if case.status in {CaseStatus.CLOSED, CaseStatus.CANCELLED}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot send messages on a '{case.status.value}' case.",
        )

    msg = CaseMessage(
        case_id=case.id,
        sender_id=current_user.id,
        message_text=payload.message_text,
    )
    db.add(msg)

    if case.status == CaseStatus.WAITING_FOR_FARMER:
        prev = case.status
        case.status = CaseStatus.UNDER_REVIEW
        _record_case_history(
            db,
            case_id=case.id,
            actor_user_id=current_user.id,
            event_type="STATUS_CHANGED",
            previous_specialist_id=case.specialist_id,
            new_specialist_id=case.specialist_id,
            previous_status=prev,
            new_status=CaseStatus.UNDER_REVIEW,
            notes="Farmer replied with requested information.",
        )

    db.commit()
    db.refresh(msg)
    return build_message_read(msg, attachment_endpoint_prefix="/api/farmer/cases")


@farmer_cases_router.post(
    "/{case_id}/messages/with-image",
    response_model=CaseMessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def farmer_send_case_message_with_image(
    case_id: int,
    message_text: str = Form(..., min_length=1, max_length=2000),
    image: UploadFile | None = File(default=None),
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> CaseMessageRead:
    """Allow a farmer to send a follow-up message with an optional crop photograph."""
    cleaned_text = message_text.strip()
    if not cleaned_text:
        if image is not None:
            await image.close()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Message cannot be empty or whitespace only.",
        )

    case = _get_farmer_owned_case(db, case_id, current_user)
    if case.status in {CaseStatus.CLOSED, CaseStatus.CANCELLED}:
        if image is not None:
            await image.close()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot send messages on a '{case.status.value}' case.",
        )

    stored_attachment = None
    if image is not None and (image.filename or "").strip():
        stored_attachment = await save_crop_image(image)
    elif image is not None:
        await image.close()

    try:
        msg = CaseMessage(
            case_id=case.id,
            sender_id=current_user.id,
            message_text=cleaned_text,
            attachment_original_filename=stored_attachment.original_filename if stored_attachment else None,
            attachment_stored_filename=stored_attachment.stored_filename if stored_attachment else None,
            attachment_path=stored_attachment.relative_path if stored_attachment else None,
            attachment_content_type=stored_attachment.content_type if stored_attachment else None,
            attachment_size_bytes=stored_attachment.size_bytes if stored_attachment else None,
        )
        db.add(msg)

        if case.status == CaseStatus.WAITING_FOR_FARMER:
            prev = case.status
            case.status = CaseStatus.UNDER_REVIEW
            _record_case_history(
                db,
                case_id=case.id,
                actor_user_id=current_user.id,
                event_type="STATUS_CHANGED",
                previous_specialist_id=case.specialist_id,
                new_specialist_id=case.specialist_id,
                previous_status=prev,
                new_status=CaseStatus.UNDER_REVIEW,
                notes="Farmer replied with follow-up details/photo.",
            )

        db.commit()
        db.refresh(msg)
    except Exception:
        db.rollback()
        if stored_attachment is not None:
            remove_stored_file(stored_attachment.absolute_path)
        raise

    return build_message_read(msg, attachment_endpoint_prefix="/api/farmer/cases")


@farmer_cases_router.get("/{case_id}/messages/{message_id}/image")
def farmer_get_case_message_image(
    case_id: int,
    message_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> FileResponse:
    case = _get_farmer_owned_case(db, case_id, current_user)
    msg = db.scalar(
        select(CaseMessage).where(CaseMessage.id == message_id, CaseMessage.case_id == case.id)
    )
    if msg is None or not msg.attachment_stored_filename:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message attachment not found.",
        )
    path = resolve_crop_image_path(msg.attachment_stored_filename)
    return FileResponse(
        path=path,
        media_type=msg.attachment_content_type or "application/octet-stream",
        filename=msg.attachment_original_filename or "followup_photo",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@farmer_cases_router.post("/{case_id}/cancel", response_model=CaseSummaryRead)
def farmer_cancel_case(
    case_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
) -> CaseSummaryRead:
    case = _get_farmer_owned_case(db, case_id, current_user)
    validate_case_transition(UserRole.FARMER, case.status, CaseStatus.CANCELLED)

    prev = case.status
    case.status = CaseStatus.CANCELLED
    _record_case_history(
        db,
        case_id=case.id,
        actor_user_id=current_user.id,
        event_type="CANCELLED",
        previous_specialist_id=case.specialist_id,
        new_specialist_id=case.specialist_id,
        previous_status=prev,
        new_status=CaseStatus.CANCELLED,
        notes="Case cancelled by farmer while OPEN.",
    )
    db.commit()
    db.refresh(case)
    return build_case_summary(case)


# ---------------------------------------------------------------------------
# Specialist Consultation Endpoints (APPROVED specialists ONLY)
# ---------------------------------------------------------------------------


@specialist_cases_router.get("/available", response_model=list[CaseSummaryRead])
def specialist_list_available_cases(
    crop_name: str | None = Query(default=None),
    _specialist: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> list[CaseSummaryRead]:
    stmt = (
        select(SpecialistCase)
        .join(CropReport, SpecialistCase.crop_report_id == CropReport.id)
        .where(
            SpecialistCase.status == CaseStatus.OPEN,
            SpecialistCase.specialist_id.is_(None),
        )
        .order_by(SpecialistCase.created_at.asc(), SpecialistCase.id.asc())
    )
    if crop_name and crop_name.strip():
        stmt = stmt.where(func.lower(CropReport.crop_name) == crop_name.strip().lower())
    cases = db.scalars(stmt).all()
    return [build_case_summary(c) for c in cases]


@specialist_cases_router.get("/assigned", response_model=list[CaseSummaryRead])
def specialist_list_assigned_cases(
    status_filter: CaseStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> list[CaseSummaryRead]:
    stmt = (
        select(SpecialistCase)
        .where(SpecialistCase.specialist_id == current_user.id)
        .order_by(SpecialistCase.updated_at.desc(), SpecialistCase.id.desc())
    )
    if status_filter is not None:
        stmt = stmt.where(SpecialistCase.status == status_filter)
    cases = db.scalars(stmt).all()
    return [build_case_summary(c) for c in cases]


@specialist_cases_router.post("/{case_id}/accept", response_model=SpecialistCaseDetailRead)
def specialist_accept_case(
    case_id: int,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> SpecialistCaseDetailRead:
    """Atomically claim an OPEN unassigned case (prevents concurrent double-acceptance)."""
    exists = db.scalar(select(SpecialistCase.id).where(SpecialistCase.id == case_id))
    if exists is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )

    now = _utc_now()
    result = db.execute(
        update(SpecialistCase)
        .where(
            SpecialistCase.id == case_id,
            SpecialistCase.specialist_id.is_(None),
            SpecialistCase.status == CaseStatus.OPEN,
        )
        .values(
            specialist_id=current_user.id,
            status=CaseStatus.ACCEPTED,
            accepted_at=now,
            updated_at=now,
        )
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Case is already assigned to another specialist or no longer OPEN.",
        )

    _record_case_history(
        db,
        case_id=case_id,
        actor_user_id=current_user.id,
        event_type="ACCEPTED",
        previous_specialist_id=None,
        new_specialist_id=current_user.id,
        previous_status=CaseStatus.OPEN,
        new_status=CaseStatus.ACCEPTED,
        notes="Case accepted atomically by approved specialist.",
    )
    db.commit()

    case = db.get(SpecialistCase, case_id)
    return build_specialist_case_detail(db, case, image_endpoint_prefix="/api/specialist/cases")


@specialist_cases_router.get("/{case_id}", response_model=SpecialistCaseDetailRead)
def specialist_get_case(
    case_id: int,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> SpecialistCaseDetailRead:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    is_open_queue = case.status == CaseStatus.OPEN and case.specialist_id is None
    if not is_open_queue and case.specialist_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to view another specialist's assigned case.",
        )
    return build_specialist_case_detail(db, case, image_endpoint_prefix="/api/specialist/cases")


@specialist_cases_router.get("/{case_id}/image")
def specialist_get_case_image(
    case_id: int,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> FileResponse:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    is_open_queue = case.status == CaseStatus.OPEN and case.specialist_id is None
    if not is_open_queue and case.specialist_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to access images for this case.",
        )

    report = case.crop_report
    if not report.image_stored_filename:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No crop image is attached to this case.",
        )

    path = resolve_crop_image_path(report.image_stored_filename)
    return FileResponse(
        path=path,
        media_type=report.image_content_type or "application/octet-stream",
        filename=report.image_original_filename or "crop_image",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@specialist_cases_router.patch("/{case_id}/status", response_model=CaseSummaryRead)
def specialist_update_case_status(
    case_id: int,
    payload: CaseStatusUpdateRequest,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> CaseSummaryRead:
    case = _get_specialist_assigned_case(db, case_id, current_user)
    validate_case_transition(UserRole.SPECIALIST, case.status, payload.new_status)

    prev = case.status
    case.status = payload.new_status
    if payload.new_status == CaseStatus.RESOLVED and case.resolved_at is None:
        case.resolved_at = _utc_now()

    _record_case_history(
        db,
        case_id=case.id,
        actor_user_id=current_user.id,
        event_type="STATUS_CHANGED",
        previous_specialist_id=current_user.id,
        new_specialist_id=current_user.id,
        previous_status=prev,
        new_status=payload.new_status,
        notes=payload.notes,
    )
    db.commit()
    db.refresh(case)
    return build_case_summary(case)


@specialist_cases_router.post(
    "/{case_id}/responses",
    response_model=SpecialistResponseRead,
    status_code=status.HTTP_201_CREATED,
)
def specialist_submit_response(
    case_id: int,
    payload: SpecialistResponseCreateRequest,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> SpecialistResponseRead:
    """Append a structured specialist response (never overwrites historical responses)."""
    case = _get_specialist_assigned_case(db, case_id, current_user)
    if case.status in {CaseStatus.CLOSED, CaseStatus.CANCELLED}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot submit a response on a '{case.status.value}' case.",
        )

    response = SpecialistResponse(
        case_id=case.id,
        specialist_id=current_user.id,
        observations=payload.observations,
        preliminary_assessment=payload.preliminary_assessment.strip()
        if payload.preliminary_assessment and payload.preliminary_assessment.strip()
        else None,
        recommendations=payload.recommendations,
        additional_info_requested=payload.additional_info_requested.strip()
        if payload.additional_info_requested and payload.additional_info_requested.strip()
        else None,
        follow_up_instructions=payload.follow_up_instructions.strip()
        if payload.follow_up_instructions and payload.follow_up_instructions.strip()
        else None,
        confirmed_disease=payload.confirmed_disease.strip()
        if payload.confirmed_disease and payload.confirmed_disease.strip()
        else None,
        follow_up_required=payload.follow_up_required,
    )
    db.add(response)

    prev = case.status
    if payload.resolve_case:
        target = CaseStatus.RESOLVED
        case.resolved_at = _utc_now()
    elif response.additional_info_requested:
        target = CaseStatus.WAITING_FOR_FARMER
    else:
        target = CaseStatus.RESPONDED

    case.status = target
    _record_case_history(
        db,
        case_id=case.id,
        actor_user_id=current_user.id,
        event_type="RESPONSE_SUBMITTED",
        previous_specialist_id=current_user.id,
        new_specialist_id=current_user.id,
        previous_status=prev,
        new_status=target,
        notes="Structured specialist response submitted.",
    )
    db.commit()
    db.refresh(response)
    return SpecialistResponseRead.model_validate(response)


@specialist_cases_router.post(
    "/{case_id}/request-info",
    response_model=SpecialistResponseRead,
    status_code=status.HTTP_201_CREATED,
)
def specialist_request_additional_info(
    case_id: int,
    payload: SpecialistRequestInfoPayload,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> SpecialistResponseRead:
    """Request more information from the farmer and move case to WAITING_FOR_FARMER."""
    case = _get_specialist_assigned_case(db, case_id, current_user)
    validate_case_transition(UserRole.SPECIALIST, case.status, CaseStatus.WAITING_FOR_FARMER)

    response = SpecialistResponse(
        case_id=case.id,
        specialist_id=current_user.id,
        observations=payload.observations.strip(),
        recommendations="Awaiting additional information from the farmer before final guidance.",
        additional_info_requested=payload.additional_info_requested.strip(),
        follow_up_required=True,
    )
    db.add(response)

    prev = case.status
    case.status = CaseStatus.WAITING_FOR_FARMER
    _record_case_history(
        db,
        case_id=case.id,
        actor_user_id=current_user.id,
        event_type="STATUS_CHANGED",
        previous_specialist_id=current_user.id,
        new_specialist_id=current_user.id,
        previous_status=prev,
        new_status=CaseStatus.WAITING_FOR_FARMER,
        notes="Specialist requested additional information from farmer.",
    )
    db.commit()
    db.refresh(response)
    return SpecialistResponseRead.model_validate(response)


@specialist_cases_router.get("/{case_id}/messages", response_model=PaginatedMessagesRead)
def specialist_list_case_messages(
    case_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> PaginatedMessagesRead:
    case = _get_specialist_assigned_case(db, case_id, current_user)
    return fetch_paginated_messages(
        db, case.id, limit, offset, attachment_endpoint_prefix="/api/specialist/cases"
    )


@specialist_cases_router.get("/{case_id}/messages/{message_id}/image")
def specialist_get_case_message_image(
    case_id: int,
    message_id: int,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> FileResponse:
    case = _get_specialist_assigned_case(db, case_id, current_user)
    msg = db.scalar(
        select(CaseMessage).where(CaseMessage.id == message_id, CaseMessage.case_id == case.id)
    )
    if msg is None or not msg.attachment_stored_filename:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message attachment not found.",
        )
    path = resolve_crop_image_path(msg.attachment_stored_filename)
    return FileResponse(
        path=path,
        media_type=msg.attachment_content_type or "application/octet-stream",
        filename=msg.attachment_original_filename or "followup_photo",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@specialist_cases_router.get("/{case_id}/images/{image_id}")
def specialist_get_case_report_image_by_id(
    case_id: int,
    image_id: int,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> FileResponse:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    is_open_queue = case.status == CaseStatus.OPEN and case.specialist_id is None
    if not is_open_queue and case.specialist_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to access images for this case.",
        )
    img = db.scalar(
        select(CropReportImage).where(
            CropReportImage.id == image_id,
            CropReportImage.crop_report_id == case.crop_report_id,
        )
    )
    if img is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Crop report image not found.",
        )
    path = resolve_crop_image_path(img.stored_filename)
    return FileResponse(
        path=path,
        media_type=img.content_type or "application/octet-stream",
        filename=img.original_filename or "crop_image",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@specialist_cases_router.post(
    "/{case_id}/messages",
    response_model=CaseMessageRead,
    status_code=status.HTTP_201_CREATED,
)
def specialist_send_case_message(
    case_id: int,
    payload: CaseMessageCreateRequest,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> CaseMessageRead:
    case = _get_specialist_assigned_case(db, case_id, current_user)
    if case.status in {CaseStatus.CLOSED, CaseStatus.CANCELLED}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot send messages on a '{case.status.value}' case.",
        )

    msg = CaseMessage(
        case_id=case.id,
        sender_id=current_user.id,
        message_text=payload.message_text,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return build_message_read(msg, attachment_endpoint_prefix="/api/specialist/cases")


@specialist_cases_router.get("/{case_id}/history", response_model=list[CaseAssignmentHistoryRead])
def specialist_get_case_history(
    case_id: int,
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> list[CaseAssignmentHistoryRead]:
    case = _get_specialist_assigned_case(db, case_id, current_user)
    return _get_case_history(db, case.id)
