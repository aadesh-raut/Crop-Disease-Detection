import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from backend.auth import get_jwt_algorithm, get_jwt_secret_key, hash_password
from backend.database import Base, get_db
from backend.main import app
from backend.models import (
    AIAnalysisResult,
    AnalysisType,
    CaseMessage,
    CaseStatus,
    CropReport,
    MLModelPrediction,
    RiskAssessment,
    RiskCategory,
    SpecialistCase,
    SpecialistProfile,
    SpecialistResponse,
    User,
    UserRole,
    VerificationStatus,
    WeatherRecord,
)
from backend.scripts.create_admin import create_admin_user

STRONG_PASSWORD = "FieldGuard@2026"
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide an isolated SQLite DB, private upload dir, and JWT secret per test."""
    db_file = tmp_path / "test_crop_health.db"
    docs_dir = tmp_path / "specialist_docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-super-strong-jwt-secret-key-1234567890")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
    monkeypatch.setenv("SPECIALIST_DOCS_DIR", str(docs_dir))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")

    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=engine, future=True
    )
    Base.metadata.create_all(bind=engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": TestingSessionLocal,
            "docs_dir": docs_dir,
            "db_file": db_file,
        }

    app.dependency_overrides.clear()
    engine.dispose()


def _register_farmer(client: TestClient, email: str = "farmer@example.com", **overrides):
    payload = {
        "full_name": "Asha Patil",
        "email": email,
        "phone_number": "+919876543210",
        "password": STRONG_PASSWORD,
        "confirm_password": STRONG_PASSWORD,
    }
    payload.update(overrides)
    return client.post("/api/auth/register/farmer", json=payload)


def _register_specialist(
    client: TestClient,
    email: str = "specialist@example.com",
    filename: str = "degree.pdf",
    content: bytes = VALID_PDF_BYTES,
    mime_type: str = "application/pdf",
    **overrides,
):
    data = {
        "full_name": "Dr. Vikram Deshmukh",
        "email": email,
        "phone_number": "+919123456780",
        "password": STRONG_PASSWORD,
        "confirm_password": STRONG_PASSWORD,
        "qualification": "Ph.D. Plant Pathology",
        "institution_name": "Mahatma Phule Krishi Vidyapeeth",
        "specialisation": "Tomato and Soybean Diseases",
        "years_of_experience": "8",
        "certificate_id": "MPKV-2018-042",
    }
    data.update(overrides)
    files = {"document": (filename, content, mime_type)}
    return client.post("/api/auth/register/specialist", data=data, files=files)


def _login(client: TestClient, email: str, password: str = STRONG_PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_existing_system_endpoints_still_work(test_env):
    client = test_env["client"]
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert r_root.json()["docs_url"] == "/docs"

    r_health = client.get("/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert isinstance(body["gemini_configured"], bool)


def test_farmer_registration_login_and_duplicate_prevention(test_env):
    client = test_env["client"]

    # Successful registration
    resp = _register_farmer(client, email="Farmer@Example.COM")
    assert resp.status_code == 201
    user_data = resp.json()
    assert user_data["email"] == "farmer@example.com"
    assert user_data["role"] == "FARMER"
    assert user_data["verification_status"] is None
    assert "password_hash" not in user_data
    assert "password" not in user_data

    # Verify Argon2id hash stored in DB (never plaintext)
    with test_env["session_factory"]() as db:
        db_user = db.scalar(select(User).where(User.email == "farmer@example.com"))
        assert db_user is not None
        assert db_user.password_hash != STRONG_PASSWORD
        assert db_user.password_hash.startswith("$argon2")

    # Duplicate email (case-insensitive)
    dup = _register_farmer(client, email="farmer@example.com")
    assert dup.status_code == 409

    # Reject role injection in farmer registration
    injected = _register_farmer(client, email="hacker@example.com", role="ADMIN")
    assert injected.status_code == 422

    # Reject weak password and mismatch
    weak = _register_farmer(
        client,
        email="weak@example.com",
        password="short",
        confirm_password="short",
    )
    assert weak.status_code == 422

    mismatch = _register_farmer(
        client,
        email="mismatch@example.com",
        confirm_password="Different@Password1",
    )
    assert mismatch.status_code == 422

    # Successful login
    login_resp = _login(client, "farmer@example.com")
    assert login_resp.status_code == 200
    login_body = login_resp.json()
    assert login_body["token_type"] == "bearer"
    assert login_body["access_token"]
    assert login_body["user"]["id"] == user_data["id"]
    assert login_body["user"]["role"] == "FARMER"
    assert login_body["user"]["verification_status"] is None
    assert "password_hash" not in login_body["user"]


def test_specialist_registration_upload_validation_and_duplicate(test_env):
    client = test_env["client"]
    docs_dir: Path = test_env["docs_dir"]

    # Reject unsupported extension
    bad_ext = _register_specialist(
        client,
        email="badext@example.com",
        filename="script.exe",
        content=b"MZfake",
        mime_type="application/octet-stream",
    )
    assert bad_ext.status_code == 400
    assert list(docs_dir.iterdir()) == []

    # Reject spoofed content (PDF extension with non-PDF bytes)
    spoofed = _register_specialist(
        client,
        email="spoof@example.com",
        filename="fake.pdf",
        content=b"not really a pdf",
        mime_type="application/pdf",
    )
    assert spoofed.status_code == 400
    assert list(docs_dir.iterdir()) == []

    # Reject oversized document (> 1 MB in test env)
    oversized = _register_specialist(
        client,
        email="big@example.com",
        filename="huge.pdf",
        content=b"%PDF-1.4\n" + (b"A" * (1024 * 1024 + 100)),
        mime_type="application/pdf",
    )
    assert oversized.status_code == 413
    assert list(docs_dir.iterdir()) == []

    # Valid PDF specialist registration
    ok_resp = _register_specialist(client)
    assert ok_resp.status_code == 201
    body = ok_resp.json()
    assert body["user"]["role"] == "SPECIALIST"
    assert body["user"]["verification_status"] == "PENDING"
    assert body["profile"]["verification_status"] == "PENDING"
    assert "password_hash" not in body["user"]
    assert len(body["profile"]["documents"]) == 1
    doc_meta = body["profile"]["documents"][0]
    assert "file_path" not in doc_meta  # Raw server path not exposed
    assert doc_meta["original_filename"] == "degree.pdf"

    stored_files = list(docs_dir.iterdir())
    assert len(stored_files) == 1
    assert stored_files[0].name != "degree.pdf"  # Renamed with UUID

    # Duplicate email leaves no extra orphan file on disk
    dup_resp = _register_specialist(
        client,
        email="SPECIALIST@example.com",
        filename="cert.png",
        content=VALID_PNG_BYTES,
        mime_type="image/png",
    )
    assert dup_resp.status_code == 409
    assert len(list(docs_dir.iterdir())) == 1


def test_invalid_login_and_jwt_validation(test_env):
    client = test_env["client"]
    reg = _register_farmer(client, email="jwtuser@example.com")
    user_id = reg.json()["id"]

    # Wrong password
    assert _login(client, "jwtuser@example.com", "Wrong@Pass123").status_code == 401
    # Unknown email
    assert _login(client, "nobody@example.com", STRONG_PASSWORD).status_code == 401

    # Missing token
    assert client.get("/api/auth/me").status_code == 401
    # Malformed token
    assert client.get("/api/auth/me", headers=_auth_headers("not.a.jwt")).status_code == 401

    # Wrong signature
    wrong_sig = jwt.encode(
        {
            "sub": str(user_id),
            "role": "FARMER",
            "type": "access",
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
        },
        "completely-wrong-secret-key",
        algorithm="HS256",
    )
    assert client.get("/api/auth/me", headers=_auth_headers(wrong_sig)).status_code == 401

    # Expired token
    expired = jwt.encode(
        {
            "sub": str(user_id),
            "role": "FARMER",
            "type": "access",
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        get_jwt_secret_key(),
        algorithm=get_jwt_algorithm(),
    )
    assert client.get("/api/auth/me", headers=_auth_headers(expired)).status_code == 401

    # Role-tampered token
    tampered_role = jwt.encode(
        {
            "sub": str(user_id),
            "role": "ADMIN",
            "type": "access",
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
        },
        get_jwt_secret_key(),
        algorithm=get_jwt_algorithm(),
    )
    assert client.get("/api/auth/me", headers=_auth_headers(tampered_role)).status_code == 401

    # Valid token
    token = _login(client, "jwtuser@example.com").json()["access_token"]
    me_resp = client.get("/api/auth/me", headers=_auth_headers(token))
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "jwtuser@example.com"

    logout_resp = client.post("/api/auth/logout", headers=_auth_headers(token))
    assert logout_resp.status_code == 200


def test_rbac_farmer_specialist_and_admin_permissions(test_env):
    client = test_env["client"]

    # Create users
    _register_farmer(client, email="f1@example.com")
    spec1_body = _register_specialist(client, email="s1@example.com").json()
    spec1_profile_id = spec1_body["profile"]["id"]
    spec1_doc_id = spec1_body["profile"]["documents"][0]["id"]
    _register_specialist(client, email="s2@example.com")

    with test_env["session_factory"]() as db:
        admin = create_admin_user(
            db,
            full_name="Chief Admin",
            email="admin@example.com",
            phone_number="+919999900000",
            password=STRONG_PASSWORD,
        )
        assert admin.role == UserRole.ADMIN

        # Duplicate admin creation must fail
        with pytest.raises(ValueError, match="already exists"):
            create_admin_user(
                db,
                full_name="Duplicate Admin",
                email="ADMIN@example.com",
                password=STRONG_PASSWORD,
            )

    farmer_token = _login(client, "f1@example.com").json()["access_token"]
    spec1_login = _login(client, "s1@example.com").json()
    assert spec1_login["user"]["verification_status"] == "PENDING"
    spec1_token = spec1_login["access_token"]
    spec2_token = _login(client, "s2@example.com").json()["access_token"]
    admin_token = _login(client, "admin@example.com").json()["access_token"]

    # --- Farmer restrictions ---
    assert client.get("/api/farmer/me", headers=_auth_headers(farmer_token)).status_code == 200
    assert (
        client.get(
            "/api/specialist/verification-status", headers=_auth_headers(farmer_token)
        ).status_code
        == 403
    )
    assert (
        client.get("/api/specialist/dashboard", headers=_auth_headers(farmer_token)).status_code
        == 403
    )
    assert client.get("/api/admin/overview", headers=_auth_headers(farmer_token)).status_code == 403
    assert client.get("/api/admin/users", headers=_auth_headers(farmer_token)).status_code == 403
    assert (
        client.get(
            f"/api/specialist/documents/{spec1_doc_id}", headers=_auth_headers(farmer_token)
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/admin/specialists/{spec1_profile_id}/documents/{spec1_doc_id}",
            headers=_auth_headers(farmer_token),
        ).status_code
        == 403
    )

    # --- Unapproved specialist restrictions (PENDING, AI_REVIEWED, MORE_INFO, REJECTED) ---
    for non_approved in (
        VerificationStatus.PENDING,
        VerificationStatus.AI_REVIEWED,
        VerificationStatus.MORE_INFORMATION_REQUIRED,
        VerificationStatus.REJECTED,
    ):
        with test_env["session_factory"]() as db:
            profile = db.get(SpecialistProfile, spec1_profile_id)
            profile.verification_status = non_approved
            db.commit()

        status_resp = client.get(
            "/api/specialist/verification-status", headers=_auth_headers(spec1_token)
        )
        assert status_resp.status_code == 200
        assert status_resp.json()["verification_status"] == non_approved.value
        assert status_resp.json()["dashboard_access_granted"] is False

        dash_resp = client.get(
            "/api/specialist/dashboard", headers=_auth_headers(spec1_token)
        )
        assert dash_resp.status_code == 403
        assert non_approved.value in dash_resp.json()["detail"]

    # Owning specialist can view own doc; unrelated specialist cannot
    assert (
        client.get(
            f"/api/specialist/documents/{spec1_doc_id}", headers=_auth_headers(spec1_token)
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/specialist/documents/{spec1_doc_id}", headers=_auth_headers(spec2_token)
        ).status_code
        == 403
    )
    assert client.get("/api/farmer/me", headers=_auth_headers(spec1_token)).status_code == 403
    assert client.get("/api/admin/overview", headers=_auth_headers(spec1_token)).status_code == 403

    # --- Approved specialist can access specialist dashboard, still blocked from admin/farmer ---
    with test_env["session_factory"]() as db:
        profile = db.get(SpecialistProfile, spec1_profile_id)
        profile.verification_status = VerificationStatus.APPROVED
        db.commit()

    approved_dash = client.get(
        "/api/specialist/dashboard", headers=_auth_headers(spec1_token)
    )
    assert approved_dash.status_code == 200
    assert approved_dash.json()["verification_status"] == "APPROVED"
    assert client.get("/api/admin/overview", headers=_auth_headers(spec1_token)).status_code == 403
    assert client.get("/api/farmer/me", headers=_auth_headers(spec1_token)).status_code == 403

    # --- Admin permissions ---
    overview = client.get("/api/admin/overview", headers=_auth_headers(admin_token))
    assert overview.status_code == 200
    ov_data = overview.json()
    assert ov_data["users_by_role"]["FARMER"] == 1
    assert ov_data["users_by_role"]["SPECIALIST"] == 2
    assert ov_data["users_by_role"]["ADMIN"] == 1
    assert ov_data["specialists_by_status"]["APPROVED"] == 1
    assert ov_data["specialists_by_status"]["PENDING"] == 1

    # Pending list contains only non-final s2
    pending = client.get("/api/admin/specialists/pending", headers=_auth_headers(admin_token))
    assert pending.status_code == 200
    assert len(pending.json()) == 1
    assert pending.json()[0]["user"]["email"] == "s2@example.com"

    # Valid role filter & invalid role filter handling
    farmers_only = client.get("/api/admin/users?role=FARMER", headers=_auth_headers(admin_token))
    assert farmers_only.status_code == 200
    assert len(farmers_only.json()) == 1
    assert (
        client.get("/api/admin/users?role=SUPERUSER", headers=_auth_headers(admin_token)).status_code
        == 422
    )

    # Admin can inspect private specialist document
    admin_doc = client.get(
        f"/api/admin/specialists/{spec1_profile_id}/documents/{spec1_doc_id}",
        headers=_auth_headers(admin_token),
    )
    assert admin_doc.status_code == 200
    assert admin_doc.content == VALID_PDF_BYTES
    assert admin_doc.headers["x-content-type-options"] == "nosniff"

    # Admin cannot hit farmer-only or specialist-only endpoints
    assert client.get("/api/farmer/me", headers=_auth_headers(admin_token)).status_code == 403
    assert client.get("/api/specialist/dashboard", headers=_auth_headers(admin_token)).status_code == 403


def test_expanded_models_and_alembic_safe_upgrade(test_env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Verify relationships across all new domain tables
    with test_env["session_factory"]() as db:
        farmer = User(
            full_name="Ramesh Farmer",
            email="ramesh@example.com",
            password_hash=hash_password(STRONG_PASSWORD),
            role=UserRole.FARMER,
        )
        specialist = User(
            full_name="Dr. Meera",
            email="meera@example.com",
            password_hash=hash_password(STRONG_PASSWORD),
            role=UserRole.SPECIALIST,
        )
        db.add_all([farmer, specialist])
        db.flush()

        report = CropReport(
            farmer_id=farmer.id,
            crop_name="Tomato",
            growth_stage="Flowering",
            symptom_description="Brown concentric spots on lower leaves.",
            latitude=18.5204,
            longitude=73.8567,
        )
        db.add(report)
        db.flush()

        weather = WeatherRecord(
            crop_report_id=report.id,
            source="Open-Meteo",
            data_status="OK",
            latitude=18.5204,
            longitude=73.8567,
            temperature_c=24.5,
            relative_humidity_pct=78.0,
        )
        db.add(weather)
        db.flush()

        risk = RiskAssessment(
            crop_report_id=report.id,
            weather_record_id=weather.id,
            crop_name="Tomato",
            disease_name="Early blight",
            risk_category=RiskCategory.MODERATE,
            contributing_factors=["Warm temperature", "Elevated humidity"],
            unavailable_factors=["Leaf wetness hours"],
            explanation="Preliminary rule evaluation only.",
            limitations="Not a confirmed diagnosis.",
        )
        ai = AIAnalysisResult(
            crop_report_id=report.id,
            analysis_type=AnalysisType.CROP_IMAGE_ANALYSIS,
            status="UNAVAILABLE",
            is_preliminary=True,
            limitations="Gemini not configured in Phase 2.",
        )
        ml = MLModelPrediction(
            crop_report_id=report.id,
            task_type="DISEASE_CLASSIFICATION",
            model_name="EfficientNet-placeholder",
            model_status="NOT_CONFIGURED",
        )
        case = SpecialistCase(
            crop_report_id=report.id,
            specialist_id=specialist.id,
            status=CaseStatus.ACCEPTED,
        )
        db.add_all([risk, ai, ml, case])
        db.flush()

        response = SpecialistResponse(
            case_id=case.id,
            specialist_id=specialist.id,
            observations="Consistent with foliar blight symptoms.",
            recommendations="Submit close-up photo of upper canopy.",
        )
        msg = CaseMessage(
            case_id=case.id,
            sender_id=farmer.id,
            message_text="Uploaded details from the north plot.",
        )
        db.add_all([response, msg])
        db.commit()

        assert report.weather_records[0].temperature_c == 24.5
        assert report.risk_assessments[0].risk_category == RiskCategory.MODERATE
        assert report.ai_analyses[0].is_preliminary is True
        assert report.ml_predictions[0].model_status == "NOT_CONFIGURED"
        assert report.specialist_case.responses[0].specialist_id == specialist.id
        assert report.specialist_case.messages[0].sender_id == farmer.id

    # Verify Alembic upgrades a Phase 1 DB with an existing row without data loss
    legacy_db = tmp_path / "legacy_phase1.db"
    conn = sqlite3.connect(legacy_db)
    conn.execute(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            full_name VARCHAR(150) NOT NULL,
            email VARCHAR(255) NOT NULL UNIQUE,
            phone_number VARCHAR(30),
            password_hash VARCHAR(255) NOT NULL,
            role VARCHAR(10) NOT NULL,
            is_active BOOLEAN NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        );
        """
    )
    conn.execute(
        """
        INSERT INTO users (id, full_name, email, phone_number, password_hash, role, is_active, created_at, updated_at)
        VALUES (1, 'Legacy User', 'legacy@example.com', '1234567890', '$argon2id$hash', 'FARMER', 1, '2026-12-22 10:00:00', '2026-12-22 10:00:00');
        """
    )
    conn.commit()
    conn.close()

    import backend.database as db_mod

    monkeypatch.setattr(db_mod, "DATABASE_URL", f"sqlite:///{legacy_db}")
    cfg = Config("alembic.ini")
    command.stamp(cfg, "0001_initial_users")
    command.upgrade(cfg, "head")

    conn = sqlite3.connect(legacy_db)
    tables = {
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table';"
        ).fetchall()
    }
    row = conn.execute("SELECT email, role FROM users WHERE id = 1;").fetchone()
    conn.close()

    assert row == ("legacy@example.com", "FARMER")
    for expected_table in {
        "users",
        "specialist_profiles",
        "specialist_documents",
        "crop_reports",
        "weather_records",
        "risk_assessments",
        "ai_analysis_results",
        "ml_model_predictions",
        "specialist_cases",
        "specialist_responses",
        "case_messages",
    }:
        assert expected_table in tables
