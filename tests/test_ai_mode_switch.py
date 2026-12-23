import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.gemini_service import GeminiConfig, GeminiService
from backend.main import app
from backend.models import AIAnalysisResult, AppSetting
from backend.routes.ai_analysis_routes import AI_MODE_SETTING_KEY, get_gemini_service
from backend.scripts.create_admin import create_admin_user

STRONG_PASSWORD = "FieldGuard@2026"
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def _make_sharp_png(size: tuple[int, int] = (320, 320)) -> bytes:
    img = Image.new("RGB", size, (48, 120, 56))
    draw = ImageDraw.Draw(img)
    for x in range(0, size[0], 24):
        draw.line([(x, 0), (x, size[1])], fill=(210, 220, 120), width=3)
    for y in range(0, size[1], 24):
        draw.line([(0, y), (size[0], y)], fill=(90, 55, 25), width=3)
    draw.ellipse([90, 90, 230, 230], fill=(160, 85, 30), outline=(245, 235, 160), width=4)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _valid_gemini_json(crop: str = "Tomato") -> str:
    return json.dumps(
        {
            "analysis_status": "COMPLETED",
            "crop_name": crop,
            "image_quality_observations": "Sharp close-up.",
            "visible_symptoms": ["Dark brown circular lesions"],
            "possible_conditions": ["Early blight"],
            "most_likely_condition": "Early blight",
            "confidence_label": "MODERATE",
            "reasoning_summary": "Discrete spots on leaf surface; lab confirmation unavailable.",
            "alternative_explanations": ["Nutrient stress"],
            "missing_information": ["Underside of leaf"],
            "follow_up_questions": ["Are lower leaves affected first?"],
            "farmer_friendly_explanation": "Spots resemble early blight; consult a specialist.",
            "specialist_review_required": True,
            "disclaimer": "server-overrides",
        }
    )


class FakeClient:
    def __init__(self, handler):
        self.calls = 0
        self._handler = handler
        self.models = self

    def generate_content(self, **kwargs):
        self.calls += 1
        return self._handler(self.calls, kwargs)


def _make_fake_gemini_service(model: str = "gemini-3.5-flash"):
    fake_client = FakeClient(lambda _n, _kw: SimpleNamespace(text=_valid_gemini_json("Tomato")))
    cfg = GeminiConfig(
        enabled=True,
        api_key="fake-test-key",
        model_name=model,
        timeout_seconds=10.0,
        max_output_tokens=1200,
        min_reanalyze_seconds=0,
    )
    return GeminiService(config=cfg, client_factory=lambda _c: fake_client), fake_client


def _make_isolated_db(db_path: Path):
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, SessionLocal


def test_ai_mode_switch_rbac_gating_history_and_persistence(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-for-ai-mode-switch-32bytes!")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    db_file = tmp_path / "ai_mode_test.db"
    engine, SessionLocal = _make_isolated_db(db_file)
    fake_svc, fake_client = _make_fake_gemini_service(model="gemini-3.5-flash-lite")

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_gemini_service] = lambda: fake_svc

    try:
        with SessionLocal() as db:
            create_admin_user(
                db=db,
                full_name="Mode Admin",
                email="mode.admin@example.com",
                password=STRONG_PASSWORD,
                phone_number="+919000000001",
            )

        client = TestClient(app)

        # Register Farmer & Specialist
        client.post(
            "/api/auth/register/farmer",
            json={
                "full_name": "Mode Farmer",
                "email": "mode.farmer@example.com",
                "phone_number": "+919000000002",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
        )
        spec_reg = client.post(
            "/api/auth/register/specialist",
            data={
                "full_name": "Mode Specialist",
                "email": "mode.spec@example.com",
                "phone_number": "+919000000003",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
                "qualification": "M.Sc. Plant Pathology",
                "institution_name": "MPKV Rahuri",
                "specialisation": "Tomato",
                "years_of_experience": "5",
                "certificate_id": "CERT-AI-MODE-1",
            },
            files={"document": ("cert.pdf", VALID_PDF_BYTES, "application/pdf")},
        )
        spec_profile_id = spec_reg.json()["profile"]["id"]

        admin_tok = client.post(
            "/api/auth/login",
            json={"email": "mode.admin@example.com", "password": STRONG_PASSWORD},
        ).json()["access_token"]
        farmer_tok = client.post(
            "/api/auth/login",
            json={"email": "mode.farmer@example.com", "password": STRONG_PASSWORD},
        ).json()["access_token"]
        spec_tok = client.post(
            "/api/auth/login",
            json={"email": "mode.spec@example.com", "password": STRONG_PASSWORD},
        ).json()["access_token"]

        admin_h = {"Authorization": f"Bearer {admin_tok}"}
        farmer_h = {"Authorization": f"Bearer {farmer_tok}"}
        spec_h = {"Authorization": f"Bearer {spec_tok}"}

        # Approve specialist
        assert (
            client.patch(
                f"/api/admin/specialists/{spec_profile_id}/verification",
                json={"new_status": "APPROVED", "remarks": "Verified"},
                headers=admin_h,
            ).status_code
            == 200
        )

        # 1. Admin retrieves default AI mode (GEMINI_DEMO) + honest 8-row implementation status
        get_res = client.get("/api/admin/ai-mode", headers=admin_h)
        assert get_res.status_code == 200
        cfg = get_res.json()
        assert cfg["active_mode"] == "GEMINI_DEMO"
        assert cfg["configured_gemini_model"] == "gemini-3.5-flash-lite"
        impl_map = {item["component"]: item["status"] for item in cfg["implementation_status"]}
        assert impl_map["Gemini image understanding"] == "Implemented"
        assert impl_map["CNN disease classification"] == "Not implemented"
        assert impl_map["YOLO object detection"] == "Not implemented"
        assert impl_map["Custom dataset training"] == "Pending"
        assert impl_map["CNN/YOLO integration"] == "Pending"

        # 4 & 5. Farmer and Specialist cannot change global mode (403)
        assert (
            client.put(
                "/api/admin/ai-mode",
                json={"mode": "CNN_YOLO_DEVELOPMENT"},
                headers=farmer_h,
            ).status_code
            == 403
        )
        assert (
            client.put(
                "/api/admin/ai-mode",
                json={"mode": "CNN_YOLO_DEVELOPMENT"},
                headers=spec_h,
            ).status_code
            == 403
        )
        assert client.put("/api/admin/ai-mode", json={"mode": "CNN_YOLO_DEVELOPMENT"}).status_code == 401

        # 6. Invalid mode values are rejected (422)
        assert (
            client.put(
                "/api/admin/ai-mode",
                json={"mode": "RANDOM_FAKE_MODEL"},
                headers=admin_h,
            ).status_code
            == 422
        )

        # Create a farmer report with a sharp image and open a case assigned to specialist
        rep_res = client.post(
            "/api/farmer/reports",
            data={
                "crop_name": "Tomato",
                "growth_stage": "Flowering",
                "symptom_description": "Circular dark brown spots on older leaves.",
            },
            files={"image": ("leaf.png", _make_sharp_png(), "image/png")},
            headers=farmer_h,
        )
        assert rep_res.status_code == 201
        report_id = rep_res.json()["id"]

        case_res = client.post(
            "/api/farmer/cases",
            json={"crop_report_id": report_id, "priority": "NORMAL"},
            headers=farmer_h,
        )
        assert case_res.status_code == 201
        case_id = case_res.json()["id"]
        assert client.post(f"/api/specialist/cases/{case_id}/accept", headers=spec_h).status_code == 200

        # 7. Gemini analysis works when GEMINI_DEMO is active
        ai_ok = client.post(f"/api/farmer/reports/{report_id}/ai-analysis", headers=farmer_h)
        assert ai_ok.status_code == 201
        assert fake_client.calls == 1
        assert ai_ok.json()["provider"] == "google-gemini"
        assert ai_ok.json()["model_name"] == "gemini-3.5-flash-lite"

        # 2. Admin switches to CNN_YOLO_DEVELOPMENT
        sw_dev = client.put(
            "/api/admin/ai-mode",
            json={"mode": "CNN_YOLO_DEVELOPMENT"},
            headers=admin_h,
        )
        assert sw_dev.status_code == 200
        assert sw_dev.json()["active_mode"] == "CNN_YOLO_DEVELOPMENT"
        assert sw_dev.json()["active_status"] == "UNDER_DEVELOPMENT"

        # Authenticated farmer/specialist read-only endpoint reflects new mode
        assert client.get("/api/ai-mode", headers=farmer_h).json()["active_mode"] == "CNN_YOLO_DEVELOPMENT"
        assert client.get("/api/ai-mode", headers=spec_h).json()["active_mode"] == "CNN_YOLO_DEVELOPMENT"

        # 8 & 9. Gemini is NEVER called and NO fake record is created in CNN_YOLO_DEVELOPMENT
        ai_blocked = client.post(f"/api/farmer/reports/{report_id}/ai-analysis", headers=farmer_h)
        assert ai_blocked.status_code == 503
        detail = ai_blocked.json()["detail"]
        assert detail["code"] == "CNN_YOLO_NOT_IMPLEMENTED"
        assert detail["active_mode"] == "CNN_YOLO_DEVELOPMENT"
        assert fake_client.calls == 1  # unchanged!

        with SessionLocal() as db:
            all_rows = db.scalars(select(AIAnalysisResult)).all()
            assert len(all_rows) == 1
            assert all_rows[0].provider == "google-gemini"

        # 10. Historical Gemini results remain accessible to farmer & assigned specialist
        f_hist = client.get(f"/api/farmer/reports/{report_id}/ai-analyses", headers=farmer_h)
        assert f_hist.status_code == 200 and len(f_hist.json()) == 1
        assert f_hist.json()[0]["model_name"] == "gemini-3.5-flash-lite"

        s_hist = client.get(f"/api/specialist/cases/{case_id}/ai-analyses", headers=spec_h)
        assert s_hist.status_code == 200 and len(s_hist.json()) == 1
        assert s_hist.json()[0]["provider"] == "google-gemini"

        # 11. Mode persists across a simulated backend restart (new engine + session)
        engine.dispose()
        engine2, SessionLocal2 = _make_isolated_db(db_file)
        with SessionLocal2() as db2:
            setting = db2.get(AppSetting, AI_MODE_SETTING_KEY)
            assert setting is not None
            assert setting.value == "CNN_YOLO_DEVELOPMENT"

        def override_get_db_2():
            db = SessionLocal2()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db_2
        restarted_client = TestClient(app)
        assert (
            restarted_client.get("/api/admin/ai-mode", headers=admin_h).json()["active_mode"]
            == "CNN_YOLO_DEVELOPMENT"
        )

        # 3. Admin switches back to GEMINI_DEMO and analysis works again
        sw_back = restarted_client.put(
            "/api/admin/ai-mode",
            json={"mode": "GEMINI_DEMO"},
            headers=admin_h,
        )
        assert sw_back.status_code == 200
        assert sw_back.json()["active_mode"] == "GEMINI_DEMO"

        ai_again = restarted_client.post(f"/api/farmer/reports/{report_id}/ai-analysis", headers=farmer_h)
        assert ai_again.status_code == 201
        assert fake_client.calls == 2

        engine2.dispose()
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
