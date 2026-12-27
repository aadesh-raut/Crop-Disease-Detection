from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import app
from backend.scripts.create_admin import create_admin_user

STRONG_PASSWORD = "AdminVerify@2026"
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture()
def admin_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "admin_verify_test.db"
    crop_dir = tmp_path / "crop_images"
    docs_dir = tmp_path / "specialist_docs"
    crop_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("JWT_SECRET_KEY", "test-admin-verify-strong-secret-key-0123456789abcdef")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("CROP_IMAGES_DIR", str(crop_dir))
    monkeypatch.setenv("SPECIALIST_DOCS_DIR", str(docs_dir))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")

    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 15},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db

    with SessionLocal() as db:
        create_admin_user(
            db,
            full_name="Lead Verification Admin",
            email="lead.admin@example.com",
            password=STRONG_PASSWORD,
        )

    with TestClient(app) as client:
        yield {"client": client, "docs_dir": docs_dir}

    app.dependency_overrides.clear()
    engine.dispose()


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient, email: str, password: str = STRONG_PASSWORD) -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _register_farmer(client: TestClient, email: str, name: str = "Farmer User") -> str:
    resp = client.post(
        "/api/auth/register/farmer",
        json={
            "full_name": name,
            "email": email,
            "phone_number": "+919800002222",
            "password": STRONG_PASSWORD,
            "confirm_password": STRONG_PASSWORD,
        },
    )
    assert resp.status_code == 201, resp.text
    return _login(client, email)


def _register_specialist(
    client: TestClient,
    *,
    email: str,
    name: str,
    specialisation: str = "Plant Pathology",
    state: str = "Maharashtra",
    district: str = "Pune",
    graduation_year: str = "2018",
    document_type: str = "DEGREE_CERTIFICATE",
) -> tuple[dict, str]:
    resp = client.post(
        "/api/auth/register/specialist",
        data={
            "full_name": name,
            "email": email,
            "phone_number": "+919111113333",
            "password": STRONG_PASSWORD,
            "confirm_password": STRONG_PASSWORD,
            "qualification": "M.Sc. Agriculture",
            "institution_name": "MPKV Rahuri",
            "specialisation": specialisation,
            "years_of_experience": "5",
            "certificate_id": f"REG-{email.split('@')[0].upper()}",
            "state": state,
            "district": district,
            "graduation_year": graduation_year,
            "document_type": document_type,
        },
        files={"document": ("degree.pdf", VALID_PDF_BYTES, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    tok = _login(client, email)
    return resp.json(), tok


def test_admin_dashboard_rbac_search_filter_and_document_security(admin_env):
    client = admin_env["client"]

    # 1. Unauthenticated blocked
    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/api/admin/specialists").status_code == 401

    # 2. Admin login works
    admin_tok = _login(client, "lead.admin@example.com")

    # 3. Farmer & pending specialist registered
    farmer_tok = _register_farmer(client, "farmer.rbac@example.com")
    sp1, sp1_tok = _register_specialist(
        client,
        email="anita.path@example.com",
        name="Dr. Anita Deshmukh",
        specialisation="Grape Pathology",
        district="Nashik",
        graduation_year="2016",
        document_type="DEGREE_CERTIFICATE",
    )
    sp2, sp2_tok = _register_specialist(
        client,
        email="rohit.rice@example.com",
        name="Dr. Rohit Patil",
        specialisation="Rice Agronomy",
        district="Kolhapur",
        graduation_year="2019",
        document_type="DIPLOMA_CERTIFICATE",
    )

    sp1_pid = sp1["profile"]["id"]
    sp1_doc_id = sp1["profile"]["documents"][0]["id"]
    assert sp1["profile"]["verification_status"] == "PENDING"
    assert sp1["profile"]["state"] == "Maharashtra"
    assert sp1["profile"]["district"] == "Nashik"
    assert sp1["profile"]["graduation_year"] == 2016
    assert sp1["profile"]["documents"][0]["document_type"] == "DEGREE_CERTIFICATE"

    # 4. Non-admins blocked from admin endpoints
    for tok in (farmer_tok, sp1_tok):
        assert client.get("/api/admin/stats", headers=_h(tok)).status_code == 403
        assert client.get("/api/admin/specialists", headers=_h(tok)).status_code == 403
        assert client.get(f"/api/admin/specialists/{sp1_pid}", headers=_h(tok)).status_code == 403

    # 5. Unauthorized document access blocked
    assert client.get(f"/api/admin/specialists/{sp1_pid}/documents/{sp1_doc_id}").status_code == 401
    assert (
        client.get(
            f"/api/admin/specialists/{sp1_pid}/documents/{sp1_doc_id}", headers=_h(farmer_tok)
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/admin/specialists/{sp1_pid}/documents/{sp1_doc_id}", headers=_h(sp2_tok)
        ).status_code
        == 403
    )
    assert (
        client.get(f"/api/specialist/documents/{sp1_doc_id}", headers=_h(sp2_tok)).status_code == 403
    )
    assert (
        client.get(f"/api/specialist/documents/{sp1_doc_id}", headers=_h(farmer_tok)).status_code
        == 403
    )

    # Admin and owning specialist CAN download private document safely
    admin_doc = client.get(
        f"/api/admin/specialists/{sp1_pid}/documents/{sp1_doc_id}", headers=_h(admin_tok)
    )
    assert admin_doc.status_code == 200
    assert admin_doc.content == VALID_PDF_BYTES
    assert admin_doc.headers["x-content-type-options"] == "nosniff"
    owner_doc = client.get(f"/api/specialist/documents/{sp1_doc_id}", headers=_h(sp1_tok))
    assert owner_doc.status_code == 200
    assert owner_doc.content == VALID_PDF_BYTES

    # 6. Admin filtering & search
    by_dist = client.get("/api/admin/specialists?district=nashik", headers=_h(admin_tok)).json()
    assert [a["profile"]["id"] for a in by_dist] == [sp1_pid]

    by_spec = client.get("/api/admin/specialists?specialisation=rice", headers=_h(admin_tok)).json()
    assert [a["profile"]["id"] for a in by_spec] == [sp2["profile"]["id"]]

    by_q_email = client.get(
        "/api/admin/specialists?q=anita.path", headers=_h(admin_tok)
    ).json()
    assert [a["profile"]["id"] for a in by_q_email] == [sp1_pid]

    by_q_id = client.get(
        f"/api/admin/specialists?q={sp2['profile']['id']}", headers=_h(admin_tok)
    ).json()
    assert [a["profile"]["id"] for a in by_q_id] == [sp2["profile"]["id"]]

    # 7. Pending specialists blocked from case management
    assert client.get("/api/specialist/dashboard", headers=_h(sp1_tok)).status_code == 403
    assert client.get("/api/specialist/cases/available", headers=_h(sp1_tok)).status_code == 403


def test_verification_more_info_additional_doc_approve_suspend_and_reject(admin_env):
    client = admin_env["client"]
    admin_tok = _login(client, "lead.admin@example.com")
    farmer_tok = _register_farmer(client, "farmer.flow@example.com")

    sp1, sp1_tok = _register_specialist(
        client, email="sp.suspend@example.com", name="Dr. Sunita Pawar", district="Pune"
    )
    sp2, sp2_tok = _register_specialist(
        client, email="sp.reject@example.com", name="Dr. Mahesh More", district="Satara"
    )
    sp1_pid = sp1["profile"]["id"]
    sp2_pid = sp2["profile"]["id"]

    # Farmer creates a report & consultation case (existing flow preserved)
    report = client.post(
        "/api/farmer/reports",
        headers=_h(farmer_tok),
        data={
            "crop_name": "Tomato",
            "growth_stage": "Flowering",
            "latitude": "18.52",
            "longitude": "73.85",
            "district": "Pune",
            "state": "Maharashtra",
            "symptom_description": "Dark lesions on lower tomato foliage.",
        },
        files={"image": ("leaf.png", VALID_PNG_BYTES, "image/png")},
    )
    assert report.status_code == 201
    report_id = report.json()["id"]
    case_resp = client.post(
        "/api/farmer/cases", headers=_h(farmer_tok), json={"crop_report_id": report_id}
    )
    assert case_resp.status_code == 201
    case_id = case_resp.json()["id"]

    # Request more info (reason required)
    assert (
        client.patch(
            f"/api/admin/specialists/{sp1_pid}/verification",
            headers=_h(admin_tok),
            json={"new_status": "MORE_INFORMATION_REQUIRED"},
        ).status_code
        == 422
    )
    r_info = client.patch(
        f"/api/admin/specialists/{sp1_pid}/verification",
        headers=_h(admin_tok),
        json={
            "new_status": "MORE_INFORMATION_REQUIRED",
            "reason": "Please upload the back side of your degree certificate.",
            "remarks": "Awaiting clearer scan.",
        },
    )
    assert r_info.status_code == 200

    # Specialist sees requested info and can upload an additional document
    status_view = client.get("/api/specialist/verification-status", headers=_h(sp1_tok)).json()
    assert status_view["verification_status"] == "MORE_INFORMATION_REQUIRED"
    assert status_view["decision_reason"] == "Please upload the back side of your degree certificate."
    assert status_view["can_upload_documents"] is True
    assert status_view["dashboard_access_granted"] is False

    extra_upload = client.post(
        "/api/specialist/documents",
        headers=_h(sp1_tok),
        data={"document_type": "PROFESSIONAL_REGISTRATION"},
        files={"document": ("reg_card.png", VALID_PNG_BYTES, "image/png")},
    )
    assert extra_upload.status_code == 201
    assert extra_upload.json()["document_type"] == "PROFESSIONAL_REGISTRATION"

    # Admin reviews and approves
    assert (
        client.patch(
            f"/api/admin/specialists/{sp1_pid}/verification",
            headers=_h(admin_tok),
            json={"new_status": "APPROVED", "remarks": "Credentials confirmed manually."},
        ).status_code
        == 200
    )
    assert client.get("/api/specialist/dashboard", headers=_h(sp1_tok)).status_code == 200
    assert client.get("/api/specialist/cases/available", headers=_h(sp1_tok)).status_code == 200

    # Suspend approved specialist (reason required!)
    assert (
        client.patch(
            f"/api/admin/specialists/{sp1_pid}/verification",
            headers=_h(admin_tok),
            json={"new_status": "SUSPENDED"},
        ).status_code
        == 422
    )
    r_susp = client.patch(
        f"/api/admin/specialists/{sp1_pid}/verification",
        headers=_h(admin_tok),
        json={
            "new_status": "SUSPENDED",
            "reason": "Temporary pause pending annual credential re-check.",
        },
    )
    assert r_susp.status_code == 200
    assert r_susp.json()["profile"]["verification_status"] == "SUSPENDED"
    assert r_susp.json()["profile"]["suspended_at"] is not None

    # Suspended specialist IMMEDIATELY loses case-management & doc-upload access
    assert client.get("/api/specialist/dashboard", headers=_h(sp1_tok)).status_code == 403
    assert client.get("/api/specialist/cases/available", headers=_h(sp1_tok)).status_code == 403
    susp_status = client.get("/api/specialist/verification-status", headers=_h(sp1_tok)).json()
    assert susp_status["verification_status"] == "SUSPENDED"
    assert susp_status["suspension_reason"] == "Temporary pause pending annual credential re-check."
    assert susp_status["can_upload_documents"] is False
    assert (
        client.post(
            "/api/specialist/documents",
            headers=_h(sp1_tok),
            data={"document_type": "OTHER_SUPPORTING"},
            files={"document": ("extra.pdf", VALID_PDF_BYTES, "application/pdf")},
        ).status_code
        == 403
    )
    # Admin cannot reassign a case to a suspended specialist
    assert (
        client.post(
            f"/api/admin/cases/{case_id}/reassign",
            headers=_h(admin_tok),
            json={"new_specialist_id": sp1["user"]["id"]},
        ).status_code
        == 409
    )

    # Reject sp2 (reason required)
    assert (
        client.patch(
            f"/api/admin/specialists/{sp2_pid}/verification",
            headers=_h(admin_tok),
            json={"new_status": "REJECTED", "reason": "Could not verify institution record."},
        ).status_code
        == 200
    )
    assert client.get("/api/specialist/cases/available", headers=_h(sp2_tok)).status_code == 403
    rej_status = client.get("/api/specialist/verification-status", headers=_h(sp2_tok)).json()
    assert rej_status["decision_reason"] == "Could not verify institution record."

    # Stats include SUSPENDED & REJECTED counts accurately
    stats = client.get("/api/admin/stats", headers=_h(admin_tok)).json()
    assert stats["specialists_by_status"]["SUSPENDED"] == 1
    assert stats["specialists_by_status"]["REJECTED"] == 1

    # Audit trail records admin name and full transition sequence
    hist = client.get(
        f"/api/admin/specialists/{sp1_pid}/verification-history", headers=_h(admin_tok)
    ).json()
    assert [(h["previous_status"], h["new_status"]) for h in hist] == [
        ("PENDING", "MORE_INFORMATION_REQUIRED"),
        ("MORE_INFORMATION_REQUIRED", "APPROVED"),
        ("APPROVED", "SUSPENDED"),
    ]
    assert all(h["admin_name"] == "Lead Verification Admin" for h in hist)

    # Reinstate suspended specialist -> APPROVED clears suspension fields
    r_reinstate = client.patch(
        f"/api/admin/specialists/{sp1_pid}/verification",
        headers=_h(admin_tok),
        json={"new_status": "APPROVED", "remarks": "Re-check passed."},
    )
    assert r_reinstate.status_code == 200
    assert r_reinstate.json()["profile"]["suspension_reason"] is None
    assert r_reinstate.json()["profile"]["suspended_at"] is None
    assert client.get("/api/specialist/cases/available", headers=_h(sp1_tok)).status_code == 200

    # Existing historical farmer report remains accessible
    assert client.get(f"/api/farmer/reports/{report_id}", headers=_h(farmer_tok)).status_code == 200


def test_demo_admin_login_is_allowlisted_and_env_gated(admin_env, monkeypatch: pytest.MonkeyPatch):
    client = admin_env["client"]
    monkeypatch.setenv("ENABLE_DEMO_LOGIN", "false")
    assert client.get("/api/auth/demo-accounts").status_code == 403
    assert (
        client.post("/api/auth/demo-login", json={"email": "demo.admin@example.com"}).status_code
        == 403
    )

    # Enable demo login and create only the allowlisted demo admin account
    monkeypatch.setenv("ENABLE_DEMO_LOGIN", "true")
    with client.app.dependency_overrides[get_db].__closure__[0].cell_contents() as db:
        create_admin_user(
            db,
            full_name="Platform Admin (Demo)",
            email="demo.admin@example.com",
            password=STRONG_PASSWORD,
        )

    accts = client.get("/api/auth/demo-accounts")
    assert accts.status_code == 200
    emails = [u["email"] for u in accts.json()]
    assert "demo.admin@example.com" in emails
    # Non-allowlisted real admin account is never exposed or loginable via demo-login
    assert "lead.admin@example.com" not in emails
    assert (
        client.post("/api/auth/demo-login", json={"email": "lead.admin@example.com"}).status_code
        == 403
    )

    demo_resp = client.post("/api/auth/demo-login", json={"email": "demo.admin@example.com"})
    assert demo_resp.status_code == 200
    demo_tok = demo_resp.json()["access_token"]
    assert demo_resp.json()["user"]["role"] == "ADMIN"
    assert client.get("/api/admin/stats", headers=_h(demo_tok)).status_code == 200

