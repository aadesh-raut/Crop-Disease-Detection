import os

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import TypeAdapter, EmailStr, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.database import get_db
from backend.file_storage import remove_stored_file, save_specialist_document
from backend.models import (
    SpecialistDocument,
    SpecialistProfile,
    User,
    UserRole,
    VerificationStatus,
)
from backend.schemas import (
    FarmerRegisterRequest,
    LanguageUpdateRequest,
    LoginRequest,
    MessageResponse,
    SpecialistApplicationRead,
    SpecialistDocumentRead,
    SpecialistProfileRead,
    TokenResponse,
    UserRead,
    validate_language_code,
    validate_password_strength,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

_email_adapter = TypeAdapter(EmailStr)


def build_user_read(user: User) -> UserRead:
    verification_status = (
        user.specialist_profile.verification_status
        if user.role == UserRole.SPECIALIST and user.specialist_profile is not None
        else None
    )
    return UserRead(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        role=user.role,
        is_active=user.is_active,
        preferred_language=user.preferred_language or "en",
        verification_status=verification_status,
        created_at=user.created_at,
    )


def _ensure_email_available(db: Session, normalized_email: str) -> None:
    existing = db.scalar(
        select(User.id).where(func.lower(User.email) == normalized_email)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )


@router.post(
    "/register/farmer",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def register_farmer(
    payload: FarmerRegisterRequest,
    db: Session = Depends(get_db),
) -> UserRead:
    """Register a new farmer account (always assigned role FARMER)."""
    _ensure_email_available(db, payload.email)

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        phone_number=payload.phone_number,
        password_hash=hash_password(payload.password),
        role=UserRole.FARMER,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return build_user_read(user)


ALLOWED_SPECIALIST_DOC_TYPES = {
    "DEGREE_CERTIFICATE",
    "DIPLOMA_CERTIFICATE",
    "QUALIFICATION_CERTIFICATE",
    "PROFESSIONAL_REGISTRATION",
    "OTHER_SUPPORTING",
}


def normalize_specialist_doc_type(value: str | None) -> str:
    cleaned = (value or "QUALIFICATION_CERTIFICATE").strip().upper()
    if cleaned not in ALLOWED_SPECIALIST_DOC_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Unsupported document_type '{value}'. Allowed: "
                + ", ".join(sorted(ALLOWED_SPECIALIST_DOC_TYPES))
            ),
        )
    return cleaned


@router.post(
    "/register/specialist",
    response_model=SpecialistApplicationRead,
    status_code=status.HTTP_201_CREATED,
)
async def register_specialist(
    full_name: str = Form(..., min_length=2, max_length=150),
    email: str = Form(...),
    phone_number: str = Form(..., min_length=7, max_length=30),
    password: str = Form(...),
    confirm_password: str = Form(...),
    qualification: str = Form(..., min_length=2, max_length=200),
    institution_name: str = Form(..., min_length=2, max_length=255),
    specialisation: str = Form(..., min_length=2, max_length=200),
    years_of_experience: int = Form(..., ge=0, le=80),
    certificate_id: str = Form(..., min_length=2, max_length=120),
    state: str | None = Form(default=None, max_length=120),
    district: str | None = Form(default=None, max_length=120),
    graduation_year: int | None = Form(default=None, ge=1950, le=2035),
    additional_details: str | None = Form(default=None, max_length=2000),
    document_type: str | None = Form(default="QUALIFICATION_CERTIFICATE", max_length=100),
    document: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> SpecialistApplicationRead:
    """Register a specialist application with private document upload (status PENDING)."""
    try:
        normalized_email = str(_email_adapter.validate_python(email.strip())).lower()
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please provide a valid email address.",
        ) from exc

    cleaned_name = full_name.strip()
    cleaned_phone = phone_number.strip()
    cleaned_qualification = qualification.strip()
    cleaned_institution = institution_name.strip()
    cleaned_specialisation = specialisation.strip()
    cleaned_certificate_id = certificate_id.strip()

    if not all(
        [
            cleaned_name,
            cleaned_phone,
            cleaned_qualification,
            cleaned_institution,
            cleaned_specialisation,
            cleaned_certificate_id,
        ]
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Required text fields cannot be blank.",
        )

    try:
        validate_password_strength(password)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    if password != confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Passwords do not match.",
        )

    # Check duplicate email and document type before saving uploaded file to disk
    cleaned_doc_type = normalize_specialist_doc_type(document_type)
    _ensure_email_available(db, normalized_email)

    stored = await save_specialist_document(document)

    try:
        user = User(
            full_name=cleaned_name,
            email=normalized_email,
            phone_number=cleaned_phone,
            password_hash=hash_password(password),
            role=UserRole.SPECIALIST,
            is_active=True,
        )
        db.add(user)
        db.flush()

        profile = SpecialistProfile(
            user_id=user.id,
            qualification=cleaned_qualification,
            institution_name=cleaned_institution,
            specialisation=cleaned_specialisation,
            years_of_experience=years_of_experience,
            certificate_id=cleaned_certificate_id,
            state=state.strip() if state and state.strip() else None,
            district=district.strip() if district and district.strip() else None,
            graduation_year=graduation_year,
            additional_details=additional_details.strip() if additional_details and additional_details.strip() else None,
            verification_status=VerificationStatus.PENDING,
        )
        db.add(profile)
        db.flush()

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
        db.refresh(user)
        db.refresh(profile)
        db.refresh(doc)
    except Exception:
        db.rollback()
        remove_stored_file(stored.absolute_path)
        raise

    return SpecialistApplicationRead(
        user=build_user_read(user),
        profile=SpecialistProfileRead.model_validate(profile),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate a user by email and password and issue a JWT access token."""
    user = db.scalar(select(User).where(func.lower(User.email) == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    if payload.preferred_language is not None:
        user.preferred_language = payload.preferred_language
        db.commit()
        db.refresh(user)

    access_token, expires_in = create_access_token(user)
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        user=build_user_read(user),
    )


_DEMO_ALLOWLIST_EMAILS = (
    "demo.farmer1@example.com",
    "demo.farmer2@example.com",
    "demo.farmer3@example.com",
    "demo.specialist@example.com",
    "demo.specialist2@example.com",
    "demo.specialist3@example.com",
    "demo.admin@example.com",
)


def _ensure_demo_login_enabled() -> None:
    enabled = os.getenv("ENABLE_DEMO_LOGIN", "false").strip().lower() in {
        "true",
        "1",
        "yes",
    }
    if not enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is disabled on this server (set ENABLE_DEMO_LOGIN=true for local demos only).",
        )


@router.get("/demo-accounts", response_model=list[UserRead])
def list_demo_accounts(db: Session = Depends(get_db)) -> list[UserRead]:
    """List allowlisted local hackathon demo accounts ONLY when ENABLE_DEMO_LOGIN=true."""
    _ensure_demo_login_enabled()
    users = db.scalars(
        select(User)
        .where(
            func.lower(User.email).in_(_DEMO_ALLOWLIST_EMAILS),
            User.is_active.is_(True),
        )
        .order_by(User.role.asc(), User.id.asc())
    ).all()
    return [build_user_read(u) for u in users]


@router.post("/demo-login", response_model=TokenResponse)
def demo_account_login(payload: dict, db: Session = Depends(get_db)) -> TokenResponse:
    """One-click login for allowlisted local demo accounts ONLY (when ENABLE_DEMO_LOGIN=true)."""
    _ensure_demo_login_enabled()
    email = str(payload.get("email") or "").strip().lower()
    if email not in _DEMO_ALLOWLIST_EMAILS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="One-click demo login is only permitted for allowlisted demo accounts.",
        )

    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requested demo account is not available.",
        )

    raw_lang = payload.get("preferred_language")
    if isinstance(raw_lang, str) and raw_lang.strip():
        try:
            user.preferred_language = validate_language_code(raw_lang)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        db.commit()
        db.refresh(user)

    access_token, expires_in = create_access_token(user)
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        user=build_user_read(user),
    )


@router.post("/demo-specialist-login", response_model=TokenResponse)
def demo_specialist_login(
    payload: dict | None = Body(default=None),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Backwards-compatible one-click login for the primary local demo specialist."""
    _ensure_demo_login_enabled()

    demo_email = "demo.specialist@example.com"
    user = db.scalar(select(User).where(func.lower(User.email) == demo_email))
    if (
        user is None
        or not user.is_active
        or user.role != UserRole.SPECIALIST
        or user.specialist_profile is None
        or user.specialist_profile.verification_status != VerificationStatus.APPROVED
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demo approved specialist account is not available.",
        )

    raw_lang = (payload or {}).get("preferred_language")
    if isinstance(raw_lang, str) and raw_lang.strip():
        try:
            user.preferred_language = validate_language_code(raw_lang)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        db.commit()
        db.refresh(user)

    access_token, expires_in = create_access_token(user)
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        user=build_user_read(user),
    )


@router.patch("/me/language", response_model=UserRead)
def update_my_language(
    payload: LanguageUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserRead:
    """Persist the authenticated user's preferred website and AI explanation language."""
    current_user.preferred_language = payload.preferred_language
    db.commit()
    db.refresh(current_user)
    return build_user_read(current_user)


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    """Return the authenticated user's profile and specialist verification status."""
    return build_user_read(current_user)


@router.post("/logout", response_model=MessageResponse)
def logout(_current_user: User = Depends(get_current_user)) -> MessageResponse:
    """Acknowledge logout. Clients should discard the stateless JWT access token."""
    return MessageResponse(
        message="Logged out successfully. Please discard the access token on the client."
    )
