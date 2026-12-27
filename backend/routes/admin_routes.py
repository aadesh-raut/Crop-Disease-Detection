from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.auth import require_admin
from backend.database import get_db
from backend.file_storage import resolve_crop_image_path
from backend.models import (
    CaseAssignmentHistory,
    CaseMessage,
    CaseStatus,
    CropReport,
    CropReportImage,
    SpecialistCase,
    SpecialistProfile,
    SpecialistVerificationHistory,
    User,
    UserRole,
    VerificationStatus,
)
from backend.routes.auth_routes import build_user_read
from backend.routes.consultation_routes import (
    _get_case_history,
    _record_case_history,
    build_case_summary,
    build_specialist_case_detail,
    fetch_paginated_messages,
)
from backend.schemas import (
    AdminPlatformStatsResponse,
    AdminSpecialistDetailRead,
    AdminVerificationUpdateRequest,
    CaseAssignmentHistoryRead,
    CaseReassignRequest,
    CaseStatusUpdateRequest,
    CaseSummaryRead,
    PaginatedMessagesRead,
    SpecialistApplicationRead,
    SpecialistCaseDetailRead,
    SpecialistProfileRead,
    VerificationHistoryRead,
)
from backend.workflows import validate_case_transition, validate_verification_transition

router = APIRouter(prefix="/api/admin", tags=["Administrator Management"])


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@router.get("/stats", response_model=AdminPlatformStatsResponse)
def admin_platform_stats(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminPlatformStatsResponse:
    """Comprehensive platform statistics for administrators."""
    users_by_role = {r.value: 0 for r in UserRole}
    for role, cnt in db.execute(select(User.role, func.count(User.id)).group_by(User.role)).all():
        users_by_role[role.value] = cnt

    specialists_by_status = {s.value: 0 for s in VerificationStatus}
    for st, cnt in db.execute(
        select(SpecialistProfile.verification_status, func.count(SpecialistProfile.id)).group_by(
            SpecialistProfile.verification_status
        )
    ).all():
        specialists_by_status[st.value] = cnt

    cases_by_status = {cs.value: 0 for cs in CaseStatus}
    for cs, cnt in db.execute(
        select(SpecialistCase.status, func.count(SpecialistCase.id)).group_by(SpecialistCase.status)
    ).all():
        cases_by_status[cs.value] = cnt

    total_reports = db.scalar(select(func.count(CropReport.id))) or 0
    total_cases = db.scalar(select(func.count(SpecialistCase.id))) or 0
    total_messages = db.scalar(select(func.count(CaseMessage.id))) or 0

    return AdminPlatformStatsResponse(
        users_by_role=users_by_role,
        specialists_by_status=specialists_by_status,
        cases_by_status=cases_by_status,
        total_reports=total_reports,
        total_cases=total_cases,
        total_messages=total_messages,
    )


def _serialize_verification_history(h: SpecialistVerificationHistory) -> VerificationHistoryRead:
    return VerificationHistoryRead(
        id=h.id,
        specialist_profile_id=h.specialist_profile_id,
        admin_id=h.admin_id,
        admin_name=h.admin.full_name if h.admin is not None else None,
        previous_status=h.previous_status,
        new_status=h.new_status,
        remarks=h.remarks,
        reason=h.reason,
        decided_at=h.decided_at,
    )


@router.get("/specialists", response_model=list[SpecialistApplicationRead])
def admin_list_all_specialists(
    status_filter: VerificationStatus | None = Query(default=None, alias="status"),
    specialisation: str | None = Query(default=None),
    district: str | None = Query(default=None),
    q: str | None = Query(default=None, description="Search by name, email, or application ID"),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[SpecialistApplicationRead]:
    """List all specialist applications with optional status, specialisation, district, and text search."""
    stmt = (
        select(SpecialistProfile)
        .join(User, SpecialistProfile.user_id == User.id)
        .order_by(SpecialistProfile.created_at.desc(), SpecialistProfile.id.desc())
    )
    if status_filter is not None:
        stmt = stmt.where(SpecialistProfile.verification_status == status_filter)
    if specialisation and specialisation.strip():
        spec_term = f"%{specialisation.strip().lower()}%"
        stmt = stmt.where(func.lower(SpecialistProfile.specialisation).like(spec_term))
    if district and district.strip():
        dist_term = f"%{district.strip().lower()}%"
        stmt = stmt.where(func.lower(func.coalesce(SpecialistProfile.district, "")).like(dist_term))
    if q and q.strip():
        raw_q = q.strip()
        like_term = f"%{raw_q.lower()}%"
        clauses = [
            func.lower(User.full_name).like(like_term),
            func.lower(User.email).like(like_term),
        ]
        cleaned_id = raw_q.lstrip("#")
        if cleaned_id.isdigit():
            clauses.append(SpecialistProfile.id == int(cleaned_id))
        stmt = stmt.where(or_(*clauses))

    profiles = db.scalars(stmt).all()
    return [
        SpecialistApplicationRead(
            user=build_user_read(p.user),
            profile=SpecialistProfileRead.model_validate(p),
        )
        for p in profiles
    ]


@router.get("/specialists/{profile_id}", response_model=AdminSpecialistDetailRead)
def admin_get_specialist_detail(
    profile_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminSpecialistDetailRead:
    profile = db.get(SpecialistProfile, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specialist application not found.",
        )
    history = db.scalars(
        select(SpecialistVerificationHistory)
        .where(SpecialistVerificationHistory.specialist_profile_id == profile.id)
        .order_by(
            SpecialistVerificationHistory.decided_at.asc(),
            SpecialistVerificationHistory.id.asc(),
        )
    ).all()
    return AdminSpecialistDetailRead(
        user=build_user_read(profile.user),
        profile=SpecialistProfileRead.model_validate(profile),
        verification_history=[_serialize_verification_history(h) for h in history],
    )


@router.patch(
    "/specialists/{profile_id}/verification",
    response_model=AdminSpecialistDetailRead,
)
def admin_update_specialist_verification(
    profile_id: int,
    payload: AdminVerificationUpdateRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminSpecialistDetailRead:
    """Human administrator decision updating verification status with immutable audit log."""
    profile = db.get(SpecialistProfile, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specialist application not found.",
        )

    validate_verification_transition(
        profile.verification_status, payload.new_status, payload.reason
    )

    previous_status = profile.verification_status
    now = _utc_now()
    reason_clean = payload.reason.strip() if payload.reason and payload.reason.strip() else None
    remarks_clean = payload.remarks.strip() if payload.remarks and payload.remarks.strip() else None

    profile.verification_status = payload.new_status
    if remarks_clean:
        profile.admin_notes = remarks_clean

    if payload.new_status == VerificationStatus.APPROVED:
        profile.verified_by_admin_id = admin_user.id
        profile.verified_at = now
        profile.suspended_at = None
        profile.suspension_reason = None
        profile.last_decision_reason = None
    elif payload.new_status == VerificationStatus.REJECTED:
        profile.verified_by_admin_id = admin_user.id
        profile.verified_at = now
        profile.last_decision_reason = reason_clean
    elif payload.new_status == VerificationStatus.SUSPENDED:
        profile.verified_by_admin_id = admin_user.id
        profile.suspended_at = now
        profile.suspension_reason = reason_clean
        profile.last_decision_reason = reason_clean
    elif payload.new_status == VerificationStatus.MORE_INFORMATION_REQUIRED:
        profile.verified_by_admin_id = admin_user.id
        profile.verified_at = None
        profile.last_decision_reason = reason_clean
    elif payload.new_status == VerificationStatus.UNDER_REVIEW:
        profile.verified_by_admin_id = admin_user.id
        profile.verified_at = None

    audit = SpecialistVerificationHistory(
        specialist_profile_id=profile.id,
        admin_id=admin_user.id,
        previous_status=previous_status,
        new_status=payload.new_status,
        remarks=remarks_clean,
        reason=reason_clean,
        decided_at=now,
    )
    db.add(audit)
    db.commit()
    db.refresh(profile)

    return admin_get_specialist_detail(profile.id, admin_user, db)


@router.get(
    "/specialists/{profile_id}/verification-history",
    response_model=list[VerificationHistoryRead],
)
def admin_get_verification_history(
    profile_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[VerificationHistoryRead]:
    profile = db.get(SpecialistProfile, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specialist application not found.",
        )
    rows = db.scalars(
        select(SpecialistVerificationHistory)
        .where(SpecialistVerificationHistory.specialist_profile_id == profile.id)
        .order_by(
            SpecialistVerificationHistory.decided_at.asc(),
            SpecialistVerificationHistory.id.asc(),
        )
    ).all()
    return [_serialize_verification_history(h) for h in rows]


@router.get("/cases", response_model=list[CaseSummaryRead])
def admin_list_all_cases(
    status_filter: CaseStatus | None = Query(default=None, alias="status"),
    crop_name: str | None = Query(default=None),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[CaseSummaryRead]:
    stmt = (
        select(SpecialistCase)
        .join(CropReport, SpecialistCase.crop_report_id == CropReport.id)
        .order_by(SpecialistCase.created_at.desc(), SpecialistCase.id.desc())
    )
    if status_filter is not None:
        stmt = stmt.where(SpecialistCase.status == status_filter)
    if crop_name and crop_name.strip():
        stmt = stmt.where(func.lower(CropReport.crop_name) == crop_name.strip().lower())
    cases = db.scalars(stmt).all()
    return [build_case_summary(c) for c in cases]


@router.get("/cases/{case_id}", response_model=SpecialistCaseDetailRead)
def admin_get_case_detail(
    case_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SpecialistCaseDetailRead:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    return build_specialist_case_detail(db, case, image_endpoint_prefix="/api/admin/cases")


@router.get("/cases/{case_id}/image")
def admin_get_case_image(
    case_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FileResponse:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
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


@router.get("/cases/{case_id}/messages", response_model=PaginatedMessagesRead)
def admin_get_case_messages(
    case_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaginatedMessagesRead:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    return fetch_paginated_messages(
        db, case.id, limit, offset, attachment_endpoint_prefix="/api/admin/cases"
    )


@router.get("/cases/{case_id}/images/{image_id}")
def admin_get_case_report_image_by_id(
    case_id: int,
    image_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FileResponse:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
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


@router.get("/cases/{case_id}/messages/{message_id}/image")
def admin_get_case_message_image(
    case_id: int,
    message_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FileResponse:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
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


@router.post("/cases/{case_id}/reassign", response_model=SpecialistCaseDetailRead)
def admin_reassign_case(
    case_id: int,
    payload: CaseReassignRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SpecialistCaseDetailRead:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    if case.status in {CaseStatus.CLOSED, CaseStatus.CANCELLED}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reassign a '{case.status.value}' case.",
        )

    target = db.get(User, payload.new_specialist_id)
    if target is None or target.role != UserRole.SPECIALIST or not target.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target specialist account not found or inactive.",
        )
    if (
        target.specialist_profile is None
        or target.specialist_profile.verification_status != VerificationStatus.APPROVED
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cases can only be assigned to APPROVED specialists.",
        )
    if case.specialist_id == target.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Case is already assigned to this specialist.",
        )

    prev_specialist = case.specialist_id
    prev_status = case.status
    case.specialist_id = target.id
    if case.status == CaseStatus.OPEN:
        case.status = CaseStatus.ACCEPTED
    case.accepted_at = _utc_now()

    _record_case_history(
        db,
        case_id=case.id,
        actor_user_id=admin_user.id,
        event_type="REASSIGNED",
        previous_specialist_id=prev_specialist,
        new_specialist_id=target.id,
        previous_status=prev_status,
        new_status=case.status,
        notes=payload.notes or f"Case reassigned to specialist id={target.id}.",
    )
    db.commit()
    db.refresh(case)
    return build_specialist_case_detail(db, case, image_endpoint_prefix="/api/admin/cases")


@router.patch("/cases/{case_id}/status", response_model=CaseSummaryRead)
def admin_update_case_status(
    case_id: int,
    payload: CaseStatusUpdateRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CaseSummaryRead:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    validate_case_transition(UserRole.ADMIN, case.status, payload.new_status)

    prev = case.status
    case.status = payload.new_status
    if payload.new_status == CaseStatus.RESOLVED and case.resolved_at is None:
        case.resolved_at = _utc_now()

    _record_case_history(
        db,
        case_id=case.id,
        actor_user_id=admin_user.id,
        event_type="STATUS_CHANGED",
        previous_specialist_id=case.specialist_id,
        new_specialist_id=case.specialist_id,
        previous_status=prev,
        new_status=payload.new_status,
        notes=payload.notes,
    )
    db.commit()
    db.refresh(case)
    return build_case_summary(case)


@router.get("/cases/{case_id}/history", response_model=list[CaseAssignmentHistoryRead])
def admin_get_case_history(
    case_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[CaseAssignmentHistoryRead]:
    case = db.get(SpecialistCase, case_id)
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation case not found.",
        )
    return _get_case_history(db, case.id)
