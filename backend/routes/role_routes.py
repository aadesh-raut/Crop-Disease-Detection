from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.auth import (
    get_current_user,
    require_admin,
    require_approved_specialist,
    require_farmer,
    require_specialist_account,
)
from backend.database import get_db
from backend.file_storage import (
    remove_stored_file,
    resolve_specialist_document_path,
    save_specialist_document,
)
from backend.models import (
    CropReport,
    SpecialistCase,
    SpecialistDocument,
    SpecialistProfile,
    User,
    UserRole,
    VerificationStatus,
)
from backend.routes.auth_routes import build_user_read, normalize_specialist_doc_type
from backend.schemas import (
    AdminOverviewResponse,
    SpecialistApplicationRead,
    SpecialistDocumentRead,
    SpecialistProfileRead,
    SpecialistVerificationStatusResponse,
    UserRead,
)

farmer_router = APIRouter(prefix="/api/farmer", tags=["Farmer"])
specialist_router = APIRouter(prefix="/api/specialist", tags=["Specialist"])
admin_router = APIRouter(prefix="/api/admin", tags=["Administrator"])


@farmer_router.get("/me", response_model=UserRead)
def farmer_profile(current_user: User = Depends(require_farmer)) -> UserRead:
    """Protected farmer-only endpoint verifying FARMER RBAC."""
    return build_user_read(current_user)


@specialist_router.get(
    "/verification-status",
    response_model=SpecialistVerificationStatusResponse,
)
def specialist_verification_status(
    current_user: User = Depends(require_specialist_account),
) -> SpecialistVerificationStatusResponse:
    """Allow specialist applicants to check their own verification status before approval."""
    profile = current_user.specialist_profile
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specialist profile not found.",
        )

    st = profile.verification_status
    approved = st == VerificationStatus.APPROVED
    status_notes = {
        VerificationStatus.APPROVED: "Your account is verified and approved to access the specialist dashboard and farmer consultation cases.",
        VerificationStatus.PENDING: "Your application has been submitted and is awaiting administrator review.",
        VerificationStatus.UNDER_REVIEW: "An administrator is currently reviewing your qualification details and supporting documents.",
        VerificationStatus.AI_REVIEWED: "Your application is awaiting manual administrator verification.",
        VerificationStatus.MORE_INFORMATION_REQUIRED: "An administrator has requested additional information or clearer supporting documents before approval.",
        VerificationStatus.REJECTED: "Your specialist application was not approved by an administrator.",
        VerificationStatus.SUSPENDED: "Your specialist account has been temporarily suspended pending further administrator review. Case-management access is disabled.",
    }
    can_upload = st in {
        VerificationStatus.PENDING,
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.MORE_INFORMATION_REQUIRED,
    }
    return SpecialistVerificationStatusResponse(
        user_id=current_user.id,
        role=current_user.role,
        verification_status=st,
        dashboard_access_granted=approved,
        note=status_notes.get(st, f"Current verification status: {st.value}."),
        decision_reason=profile.last_decision_reason,
        suspension_reason=profile.suspension_reason,
        suspended_at=profile.suspended_at,
        can_upload_documents=can_upload,
        profile=SpecialistProfileRead.model_validate(profile),
    )


@specialist_router.post(
    "/documents",
    response_model=SpecialistDocumentRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_additional_specialist_document(
    document_type: str = Form(default="OTHER_SUPPORTING", max_length=100),
    document: UploadFile = File(...),
    current_user: User = Depends(require_specialist_account),
    db: Session = Depends(get_db),
) -> SpecialistDocumentRead:
    """Allow specialists awaiting review or asked for more info to upload supporting documents."""
    profile = current_user.specialist_profile
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specialist profile not found.",
        )

    allowed_upload_statuses = {
        VerificationStatus.PENDING,
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.MORE_INFORMATION_REQUIRED,
    }
    if profile.verification_status not in allowed_upload_statuses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Additional qualification documents can only be uploaded when status is "
                "PENDING, UNDER_REVIEW, or MORE_INFORMATION_REQUIRED."
            ),
        )

    cleaned_doc_type = normalize_specialist_doc_type(document_type)
    stored = await save_specialist_document(document)
    try:
        doc = SpecialistDocument(
            specialist_profile_id=profile.id,
            document_type=cleaned_doc_type,
            original_filename=stored.original_filename,
            stored_filename=stored.stored_filename,
            file_path=stored.relative_path,
            content_type=stored.content_type,
            file_size_bytes=stored.size_bytes,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
    except Exception:
        db.rollback()
        remove_stored_file(stored.absolute_path)
        raise

    return SpecialistDocumentRead.model_validate(doc)


@specialist_router.get("/dashboard")
def specialist_dashboard(
    current_user: User = Depends(require_approved_specialist),
    db: Session = Depends(get_db),
) -> dict:
    """Protected specialist dashboard endpoint — requires APPROVED status."""
    assigned_count = db.scalar(
        select(func.count(SpecialistCase.id)).where(
            SpecialistCase.specialist_id == current_user.id
        )
    ) or 0
    return {
        "message": "Specialist dashboard access granted.",
        "specialist_id": current_user.id,
        "verification_status": current_user.specialist_profile.verification_status.value,
        "assigned_cases_count": assigned_count,
    }


@specialist_router.get("/documents/{document_id}")
def download_own_specialist_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Allow only the owning specialist or an administrator to download a credential document."""
    doc = db.get(SpecialistDocument, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    is_admin = current_user.role == UserRole.ADMIN
    is_owner = (
        current_user.role == UserRole.SPECIALIST
        and doc.specialist_profile.user_id == current_user.id
    )
    if not (is_admin or is_owner):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to access this document.",
        )

    file_path = resolve_specialist_document_path(doc.stored_filename)
    return FileResponse(
        path=file_path,
        media_type=doc.content_type,
        filename=doc.original_filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@admin_router.get("/overview", response_model=AdminOverviewResponse)
def admin_overview(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminOverviewResponse:
    """Administrator-only platform summary counts."""
    role_rows = db.execute(
        select(User.role, func.count(User.id)).group_by(User.role)
    ).all()
    users_by_role = {role.value: 0 for role in UserRole}
    for role, count in role_rows:
        users_by_role[role.value] = count

    status_rows = db.execute(
        select(
            SpecialistProfile.verification_status,
            func.count(SpecialistProfile.id),
        ).group_by(SpecialistProfile.verification_status)
    ).all()
    specialists_by_status = {st.value: 0 for st in VerificationStatus}
    for st, count in status_rows:
        specialists_by_status[st.value] = count

    total_reports = db.scalar(select(func.count(CropReport.id))) or 0
    total_cases = db.scalar(select(func.count(SpecialistCase.id))) or 0

    return AdminOverviewResponse(
        users_by_role=users_by_role,
        specialists_by_status=specialists_by_status,
        total_reports=total_reports,
        total_cases=total_cases,
    )


@admin_router.get("/users", response_model=list[UserRead])
def admin_list_users(
    role: UserRole | None = Query(default=None),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[UserRead]:
    """List platform users (optionally filtered by validated UserRole)."""
    stmt = select(User).order_by(User.created_at.desc())
    if role is not None:
        stmt = stmt.where(User.role == role)
    users = db.scalars(stmt).all()
    return [build_user_read(user) for user in users]


@admin_router.get(
    "/specialists/pending",
    response_model=list[SpecialistApplicationRead],
)
def admin_list_pending_specialists(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[SpecialistApplicationRead]:
    """List specialist applications awaiting administrator review."""
    profiles = db.scalars(
        select(SpecialistProfile)
        .where(
            SpecialistProfile.verification_status.in_(
                [
                    VerificationStatus.PENDING,
                    VerificationStatus.UNDER_REVIEW,
                    VerificationStatus.AI_REVIEWED,
                    VerificationStatus.MORE_INFORMATION_REQUIRED,
                ]
            )
        )
        .order_by(SpecialistProfile.created_at.asc())
    ).all()

    return [
        SpecialistApplicationRead(
            user=build_user_read(profile.user),
            profile=SpecialistProfileRead.model_validate(profile),
        )
        for profile in profiles
    ]


@admin_router.get("/specialists/{profile_id}/documents/{document_id}")
def admin_download_specialist_document(
    profile_id: int,
    document_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Administrator-only private download endpoint for specialist qualification documents."""
    doc = db.scalar(
        select(SpecialistDocument).where(
            SpecialistDocument.id == document_id,
            SpecialistDocument.specialist_profile_id == profile_id,
        )
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specialist document not found.",
        )

    file_path = resolve_specialist_document_path(doc.stored_filename)
    return FileResponse(
        path=file_path,
        media_type=doc.content_type,
        filename=doc.original_filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )
