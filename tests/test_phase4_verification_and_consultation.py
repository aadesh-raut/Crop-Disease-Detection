from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import app
from backend.scripts.create_admin import create_admin_user

STRONG_PASSWORD = "FieldGuard@2026"
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture()
def p4_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "phase4_test.db"
    crop_dir = tmp_path / "crop_images"
    docs_dir = tmp_path / "specialist_docs"
    crop_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("JWT_SECRET_KEY", "test-phase4-super-strong-secret-key-0123456789abcdef")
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
        create_admin_user(db, full_name="Chief Admin", email="admin@example.com", password=STRONG_PASSWORD)

    with TestClient(app) as client:
        admin_token = client.post(
            "/api/auth/login", json={"email": "admin@example.com", "password": STRONG_PASSWORD}
        ).json()["access_token"]
        yield {
            "client": client,
            "session_factory": SessionLocal,
            "admin_token": admin_token,
        }

    app.dependency_overrides.clear()
    engine.dispose()


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_and_login_farmer(client: TestClient, email: str, name: str = "Farmer") -> str:
    r = client.post(
        "/api/auth/register/farmer",
        json={
            "full_name": name,
            "email": email,
            "phone_number": "+919800001111",
            "password": STRONG_PASSWORD,
            "confirm_password": STRONG_PASSWORD,
        },
    )
    assert r.status_code == 201
    return client.post("/api/auth/login", json={"email": email, "password": STRONG_PASSWORD}).json()[
        "access_token"
    ]


def _register_specialist(client: TestClient, email: str, name: str = "Dr. Specialist") -> tuple[dict, str]:
    r = client.post(
        "/api/auth/register/specialist",
        data={
            "full_name": name,
            "email": email,
            "phone_number": "+919111112222",
            "password": STRONG_PASSWORD,
            "confirm_password": STRONG_PASSWORD,
            "qualification": "M.Sc. Plant Pathology",
            "institution_name": "MPKV Rahuri",
            "specialisation": "Soybean & Tomato",
            "years_of_experience": "6",
            "certificate_id": f"CERT-{email.split('@')[0].upper()}",
            "additional_details": "Field extension work in Pune district.",
        },
        files={"document": ("cert.pdf", VALID_PDF_BYTES, "application/pdf")},
    )
    assert r.status_code == 201
    token = client.post("/api/auth/login", json={"email": email, "password": STRONG_PASSWORD}).json()[
        "access_token"
    ]
    return r.json(), token


def _create_report(client: TestClient, farmer_token: str, crop: str = "Tomato") -> dict:
    r = client.post(
        "/api/farmer/reports",
        headers=_h(farmer_token),
        data={
            "crop_name": crop,
            "growth_stage": "Flowering",
            "latitude": "18.52",
            "longitude": "73.85",
            "district": "Pune",
            "state": "Maharashtra",
            "symptom_description": "Brown spots observed on older lower leaves.",
        },
        files={"image": ("evidence.png", VALID_PNG_BYTES, "image/png")},
    )
    assert r.status_code == 201
    return r.json()


# ---------------------------------------------------------------------------
# 1. Specialist Verification Workflow Tests
# ---------------------------------------------------------------------------


def test_specialist_verification_lifecycle_and_audit_trail(p4_env):
    client = p4_env["client"]
    admin_tok = p4_env["admin_token"]
    farmer_tok = _register_and_login_farmer(client, "vf@example.com")

    spec1_body, spec1_tok = _register_specialist(client, "s1@example.com", "Dr. One")
    spec1_pid = spec1_body["profile"]["id"]
    assert spec1_body["profile"]["verification_status"] == "PENDING"
    assert spec1_body["profile"]["additional_details"] == "Field extension work in Pune district."

    spec2_body, spec2_tok = _register_specialist(client, "s2@example.com", "Dr. Two")
    spec2_pid = spec2_body["profile"]["id"]

    # Non-admins cannot view pending list or modify verification status
    assert client.get("/api/admin/specialists/pending", headers=_h(spec1_tok)).status_code == 403
    assert client.get("/api/admin/specialists/pending", headers=_h(farmer_tok)).status_code == 403
    assert (
        client.patch(
            f"/api/admin/specialists/{spec1_pid}/verification",
            headers=_h(spec1_tok),
            json={"new_status": "APPROVED"},
        ).status_code
        == 403
    )

    # Pending specialist blocked from case queue
    assert client.get("/api/specialist/cases/available", headers=_h(spec1_tok)).status_code == 403

    # Admin lists pending applications
    pending = client.get("/api/admin/specialists/pending", headers=_h(admin_tok))
    assert pending.status_code == 200
    assert len(pending.json()) == 2

    # Transition: PENDING -> UNDER_REVIEW
    r1 = client.patch(
        f"/api/admin/specialists/{spec1_pid}/verification",
        headers=_h(admin_tok),
        json={"new_status": "UNDER_REVIEW", "remarks": "Checking university registry."},
    )
    assert r1.status_code == 200
    assert r1.json()["profile"]["verification_status"] == "UNDER_REVIEW"

    # Missing reason for MORE_INFORMATION_REQUIRED -> 422
    bad_info = client.patch(
        f"/api/admin/specialists/{spec1_pid}/verification",
        headers=_h(admin_tok),
        json={"new_status": "MORE_INFORMATION_REQUIRED"},
    )
    assert bad_info.status_code == 422

    # UNDER_REVIEW -> MORE_INFORMATION_REQUIRED (with reason)
    r2 = client.patch(
        f"/api/admin/specialists/{spec1_pid}/verification",
        headers=_h(admin_tok),
        json={
            "new_status": "MORE_INFORMATION_REQUIRED",
            "reason": "Certificate scan is cropped at the bottom.",
            "remarks": "Internal note: verify seal after resubmission.",
        },
    )
    assert r2.status_code == 200
    assert client.get("/api/specialist/cases/available", headers=_h(spec1_tok)).status_code == 403

    # MORE_INFORMATION_REQUIRED -> UNDER_REVIEW -> APPROVED
    assert (
        client.patch(
            f"/api/admin/specialists/{spec1_pid}/verification",
            headers=_h(admin_tok),
            json={"new_status": "UNDER_REVIEW", "remarks": "Applicant clarified."},
        ).status_code
        == 200
    )
    r_app = client.patch(
        f"/api/admin/specialists/{spec1_pid}/verification",
        headers=_h(admin_tok),
        json={"new_status": "APPROVED", "remarks": "Verified against MPKV records."},
    )
    assert r_app.status_code == 200
    assert r_app.json()["profile"]["verification_status"] == "APPROVED"

    # Approved specialist CAN access case queue
    assert client.get("/api/specialist/cases/available", headers=_h(spec1_tok)).status_code == 200

    # Verification history recorded in order
    hist = client.get(
        f"/api/admin/specialists/{spec1_pid}/verification-history", headers=_h(admin_tok)
    )
    assert hist.status_code == 200
    transitions = [(h["previous_status"], h["new_status"]) for h in hist.json()]
    assert transitions == [
        ("PENDING", "UNDER_REVIEW"),
        ("UNDER_REVIEW", "MORE_INFORMATION_REQUIRED"),
        ("MORE_INFORMATION_REQUIRED", "UNDER_REVIEW"),
        ("UNDER_REVIEW", "APPROVED"),
    ]

    # Reject specialist 2 (reason required)
    assert (
        client.patch(
            f"/api/admin/specialists/{spec2_pid}/verification",
            headers=_h(admin_tok),
            json={"new_status": "REJECTED"},
        ).status_code
        == 422
    )
    r_rej = client.patch(
        f"/api/admin/specialists/{spec2_pid}/verification",
        headers=_h(admin_tok),
        json={"new_status": "REJECTED", "reason": "Certificate ID could not be verified."},
    )
    assert r_rej.status_code == 200
    assert r_rej.json()["profile"]["verification_status"] == "REJECTED"
    assert client.get("/api/specialist/cases/available", headers=_h(spec2_tok)).status_code == 403

    # Invalid transition from REJECTED directly to APPROVED -> 409
    assert (
        client.patch(
            f"/api/admin/specialists/{spec2_pid}/verification",
            headers=_h(admin_tok),
            json={"new_status": "APPROVED"},
        ).status_code
        == 409
    )


# ---------------------------------------------------------------------------
# 2. Consultation Workflow, Atomic Acceptance, Messaging & Admin Reassignment
# ---------------------------------------------------------------------------


def test_consultation_workflow_permissions_messaging_and_reassignment(p4_env):
    client = p4_env["client"]
    admin_tok = p4_env["admin_token"]

    f1_tok = _register_and_login_farmer(client, "f1@example.com", "Farmer One")
    f2_tok = _register_and_login_farmer(client, "f2@example.com", "Farmer Two")

    s1_body, s1_tok = _register_specialist(client, "sp1@example.com", "Dr. Approved One")
    s2_body, s2_tok = _register_specialist(client, "sp2@example.com", "Dr. Approved Two")
    s3_body, s3_tok = _register_specialist(client, "sp3@example.com", "Dr. Pending Three")

    for pid in (s1_body["profile"]["id"], s2_body["profile"]["id"]):
        assert (
            client.patch(
                f"/api/admin/specialists/{pid}/verification",
                headers=_h(admin_tok),
                json={"new_status": "APPROVED", "remarks": "Internal verified note."},
            ).status_code
            == 200
        )

    rep1 = _create_report(client, f1_tok, "Tomato")
    rep2 = _create_report(client, f2_tok, "Soybean")

    # Farmer 2 cannot create case from Farmer 1's report
    assert (
        client.post(
            "/api/farmer/cases", headers=_h(f2_tok), json={"crop_report_id": rep1["id"]}
        ).status_code
        == 403
    )

    # Farmer 1 creates case; duplicate prevented
    c1_resp = client.post(
        "/api/farmer/cases",
        headers=_h(f1_tok),
        json={"crop_report_id": rep1["id"], "priority": "HIGH"},
    )
    assert c1_resp.status_code == 201
    c1_id = c1_resp.json()["id"]
    assert c1_resp.json()["status"] == "OPEN"

    assert (
        client.post(
            "/api/farmer/cases", headers=_h(f1_tok), json={"crop_report_id": rep1["id"]}
        ).status_code
        == 409
    )

    # Farmer ownership checks
    assert len(client.get("/api/farmer/cases", headers=_h(f1_tok)).json()) == 1
    assert client.get("/api/farmer/cases", headers=_h(f2_tok)).json() == []
    assert client.get(f"/api/farmer/cases/{c1_id}", headers=_h(f2_tok)).status_code == 403

    # Approved specialist sees available queue; pending specialist is blocked
    avail = client.get("/api/specialist/cases/available?crop_name=Tomato", headers=_h(s1_tok))
    assert avail.status_code == 200
    assert [c["id"] for c in avail.json()] == [c1_id]
    assert client.get("/api/specialist/cases/available", headers=_h(s3_tok)).status_code == 403

    # Concurrent double-acceptance attempt — exactly ONE succeeds, ONE gets 409
    def _attempt_accept(tok: str) -> int:
        return client.post(f"/api/specialist/cases/{c1_id}/accept", headers=_h(tok)).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(_attempt_accept, [s1_tok, s2_tok]))
    assert results == [200, 409]

    # Identify winner & other specialist
    c1_admin = client.get(f"/api/admin/cases/{c1_id}", headers=_h(admin_tok)).json()
    if c1_admin["specialist_id"] == s1_body["user"]["id"]:
        winner_tok, loser_tok, loser_uid = s1_tok, s2_tok, s2_body["user"]["id"]
    else:
        winner_tok, loser_tok, loser_uid = s2_tok, s1_tok, s1_body["user"]["id"]

    # Losing specialist CANNOT view, download image, update, respond, or message assigned case
    assert client.get(f"/api/specialist/cases/{c1_id}", headers=_h(loser_tok)).status_code == 403
    assert client.get(f"/api/specialist/cases/{c1_id}/image", headers=_h(loser_tok)).status_code == 403
    assert (
        client.patch(
            f"/api/specialist/cases/{c1_id}/status",
            headers=_h(loser_tok),
            json={"new_status": "UNDER_REVIEW"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/specialist/cases/{c1_id}/responses",
            headers=_h(loser_tok),
            json={"observations": "Unauthorized note", "recommendations": "None here."},
        ).status_code
        == 403
    )
    assert (
        client.get(f"/api/specialist/cases/{c1_id}/messages", headers=_h(loser_tok)).status_code == 403
    )

    # Assigned specialist can download crop image
    sp_img = client.get(f"/api/specialist/cases/{c1_id}/image", headers=_h(winner_tok))
    assert sp_img.status_code == 200
    assert sp_img.content == VALID_PNG_BYTES
    assert sp_img.headers["x-content-type-options"] == "nosniff"

    # Farmer cannot see internal admin_notes or private specialist documents
    f1_case_view = client.get(f"/api/farmer/cases/{c1_id}", headers=_h(f1_tok)).json()
    assert f1_case_view["assigned_specialist"] is not None
    assert "admin_notes" not in str(f1_case_view["assigned_specialist"])
    assert "certificate_id" not in f1_case_view["assigned_specialist"]

    # Specialist requests more info -> WAITING_FOR_FARMER; farmer replies -> auto back to UNDER_REVIEW
    req_info = client.post(
        f"/api/specialist/cases/{c1_id}/request-info",
        headers=_h(winner_tok),
        json={
            "observations": "Spots are partially obscured.",
            "additional_info_requested": "Please describe leaf undersides.",
        },
    )
    assert req_info.status_code == 201

    assert (
        client.get(f"/api/farmer/cases/{c1_id}", headers=_h(f1_tok)).json()["status"]
        == "WAITING_FOR_FARMER"
    )

    # Empty message rejected
    assert (
        client.post(
            f"/api/farmer/cases/{c1_id}/messages",
            headers=_h(f1_tok),
            json={"message_text": "   "},
        ).status_code
        == 422
    )

    # Farmer and assigned specialist exchange messages; unrelated users blocked
    assert (
        client.post(
            f"/api/farmer/cases/{c1_id}/messages",
            headers=_h(f1_tok),
            json={"message_text": "Leaf undersides have concentric rings, no mold fuzz."},
        ).status_code
        == 201
    )
    assert (
        client.get(f"/api/farmer/cases/{c1_id}", headers=_h(f1_tok)).json()["status"]
        == "UNDER_REVIEW"
    )
    assert (
        client.post(
            f"/api/specialist/cases/{c1_id}/messages",
            headers=_h(winner_tok),
            json={"message_text": "Thank you, reviewing now."},
        ).status_code
        == 201
    )
    assert client.get(f"/api/farmer/cases/{c1_id}/messages", headers=_h(f2_tok)).status_code == 403

    # Paginated messages
    p_msgs = client.get(
        f"/api/farmer/cases/{c1_id}/messages?limit=1&offset=0", headers=_h(f1_tok)
    ).json()
    assert p_msgs["total"] == 2
    assert len(p_msgs["messages"]) == 1

    # Specialist submits final response (previous request-info response is preserved!)
    final_resp = client.post(
        f"/api/specialist/cases/{c1_id}/responses",
        headers=_h(winner_tok),
        json={
            "observations": "Concentric brown rings on lower senescing leaves.",
            "preliminary_assessment": "Symptoms consistent with early blight.",
            "recommendations": "Remove severely infected lower leaves and consult local extension.",
            "follow_up_instructions": "Re-check new canopy growth in 7 days.",
            "follow_up_required": True,
        },
    )
    assert final_resp.status_code == 201
    assert final_resp.json()["source_label"] == "VERIFIED_SPECIALIST"

    farmer_responses = client.get(f"/api/farmer/cases/{c1_id}/responses", headers=_h(f1_tok)).json()
    assert len(farmer_responses) == 2

    # Admin cannot reassign to pending specialist (409)
    assert (
        client.post(
            f"/api/admin/cases/{c1_id}/reassign",
            headers=_h(admin_tok),
            json={"new_specialist_id": s3_body["user"]["id"]},
        ).status_code
        == 409
    )

    # Admin reassigns to the other APPROVED specialist; history preserved
    reassign = client.post(
        f"/api/admin/cases/{c1_id}/reassign",
        headers=_h(admin_tok),
        json={"new_specialist_id": loser_uid, "notes": "Balancing specialist workload."},
    )
    assert reassign.status_code == 200
    assert reassign.json()["specialist_id"] == loser_uid

    # Former specialist loses access; newly assigned specialist gains access
    assert client.get(f"/api/specialist/cases/{c1_id}", headers=_h(winner_tok)).status_code == 403
    assert client.get(f"/api/specialist/cases/{c1_id}", headers=_h(loser_tok)).status_code == 200

    # History contains CREATED, ACCEPTED, STATUS_CHANGED, RESPONSE_SUBMITTED, REASSIGNED
    hist = client.get(f"/api/admin/cases/{c1_id}/history", headers=_h(admin_tok)).json()
    event_types = [h["event_type"] for h in hist]
    assert "CREATED" in event_types
    assert "ACCEPTED" in event_types
    assert "RESPONSE_SUBMITTED" in event_types
    assert "REASSIGNED" in event_types

    # Admin platform stats endpoint
    stats = client.get("/api/admin/stats", headers=_h(admin_tok)).json()
    assert stats["total_reports"] == 2
    assert stats["total_cases"] == 1
    assert stats["total_messages"] == 2

    # Farmer can cancel an OPEN case (rep2)
    c2 = client.post(
        "/api/farmer/cases", headers=_h(f2_tok), json={"crop_report_id": rep2["id"]}
    ).json()
    cancel = client.post(f"/api/farmer/cases/{c2['id']}/cancel", headers=_h(f2_tok))
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"
