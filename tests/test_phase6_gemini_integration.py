import json
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.gemini_service import (
    AI_DISCLAIMER,
    GeminiConfig,
    GeminiService,
    GeminiServiceError,
)
from backend.image_quality import inspect_image_quality
from backend.main import app
from backend.models import AIAnalysisResult, User
from backend.routes.ai_analysis_routes import get_gemini_service
from backend.scripts.create_admin import create_admin_user

STRONG_PASSWORD = "FieldGuard@2026"
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def _make_sharp_png(size: tuple[int, int] = (320, 320)) -> bytes:
    """Generate a high-contrast patterned PNG that passes basic Pillow quality checks."""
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


def _make_dark_blurry_png() -> bytes:
    img = Image.new("RGB", (300, 300), (5, 5, 5))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_tiny_png() -> bytes:
    img = Image.new("RGB", (80, 80), (60, 140, 60))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _valid_gemini_json(crop: str = "Tomato") -> str:
    return json.dumps(
        {
            "analysis_status": "COMPLETED",
            "crop_name": crop,
            "image_quality_observations": "Sharp, evenly lit close-up of a single leaf.",
            "visible_symptoms": ["Dark brown circular lesions", "Faint yellow halo around spots"],
            "possible_conditions": ["Early blight", "Late blight"],
            "most_likely_condition": "Early blight",
            "confidence_label": "MODERATE",
            "reasoning_summary": "Visual pattern shows discrete spots on leaf surface; laboratory confirmation is unavailable.",
            "alternative_explanations": ["Septoria-like foliar stress", "Nutrient deficiency / leaf aging"],
            "missing_information": ["Close-up of leaf underside", "Field irrigation method"],
            "follow_up_questions": [
                "Are the spots appearing first on older lower leaves?",
                "Has there been heavy morning dew or overhead watering?",
            ],
            "farmer_friendly_explanation": "This leaf shows dark spots that could resemble early blight, though other causes are possible. Please ask a verified specialist to review it.",
            "specialist_review_required": True,
            "disclaimer": "ignored-and-overridden-server-side",
        }
    )


class FakeAPIError(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


class FakeClient:
    def __init__(self, handler):
        self.calls = 0
        self.last_kwargs = None
        self._handler = handler
        self.models = self

    def generate_content(self, **kwargs):
        self.calls += 1
        self.last_kwargs = kwargs
        return self._handler(self.calls, kwargs)


def _make_service(handler, *, api_key: str = "fake-test-key", enabled: bool = True, model: str = "gemini-3.5-flash", cooldown: int = 0):
    fake_client = FakeClient(handler)
    cfg = GeminiConfig(
        enabled=enabled,
        api_key=api_key,
        model_name=model,
        timeout_seconds=10.0,
        max_output_tokens=1200,
        min_reanalyze_seconds=cooldown,
    )
    svc = GeminiService(config=cfg, client_factory=lambda _c: fake_client)
    return svc, fake_client


# ---------------------------------------------------------------------------
# 1. Image Quality Unit Tests (Pillow)
# ---------------------------------------------------------------------------


def test_image_quality_checks():
    sharp = inspect_image_quality(_make_sharp_png(), "image/png")
    assert sharp.is_readable is True
    assert sharp.is_suitable_for_analysis is True
    assert sharp.issues == []

    tiny = inspect_image_quality(_make_tiny_png(), "image/png")
    assert tiny.is_readable is True
    assert tiny.is_suitable_for_analysis is False
    assert any("too small" in i.lower() for i in tiny.issues)

    dark = inspect_image_quality(_make_dark_blurry_png(), "image/png")
    assert dark.is_suitable_for_analysis is False
    assert any("dark" in i.lower() for i in dark.issues)
    assert any("blurry" in i.lower() for i in dark.issues)

    corrupt = inspect_image_quality(b"\x89PNG\r\n\x1a\nbroken", "image/png")
    assert corrupt.is_readable is False
    assert corrupt.is_suitable_for_analysis is False

    bad_mime = inspect_image_quality(b"%PDF-1.4", "application/pdf")
    assert bad_mime.is_suitable_for_analysis is False
    assert any("unsupported" in i.lower() for i in bad_mime.issues)


# ---------------------------------------------------------------------------
# 2. Gemini Service Unit Tests (Mocked — zero live API quota consumed)
# ---------------------------------------------------------------------------


def test_gemini_service_initialization_errors_and_retries(monkeypatch):
    # Missing API key
    svc_nokey, client_nokey = _make_service(lambda n, kw: None, api_key="")
    with pytest.raises(GeminiServiceError) as exc_info:
        svc_nokey.analyze_crop_image(image_bytes=_make_sharp_png(), mime_type="image/png", context={"crop_name": "Tomato"})
    assert exc_info.value.error_code == "MISSING_API_KEY"
    assert client_nokey.calls == 0

    # Disabled flag
    svc_off, _ = _make_service(lambda n, kw: None, enabled=False)
    with pytest.raises(GeminiServiceError) as exc_off:
        svc_off.analyze_crop_image(image_bytes=_make_sharp_png(), mime_type="image/png", context={"crop_name": "Tomato"})
    assert exc_off.value.error_code == "GEMINI_DISABLED"

    # Unsupported MIME
    svc_mime, client_mime = _make_service(lambda n, kw: None)
    with pytest.raises(GeminiServiceError) as exc_mime:
        svc_mime.analyze_crop_image(image_bytes=b"pdf", mime_type="application/pdf", context={"crop_name": "Tomato"})
    assert exc_mime.value.status_code == 400
    assert client_mime.calls == 0

    # Successful structured output + enforces authoritative disclaimer + uses configured model
    svc_ok, client_ok = _make_service(
        lambda n, kw: SimpleNamespace(text=_valid_gemini_json("Tomato")),
        model="gemini-3.5-flash",
    )
    res = svc_ok.analyze_crop_image(
        image_bytes=_make_sharp_png(),
        mime_type="image/png",
        context={"crop_name": "Tomato", "growth_stage": "Flowering", "symptom_description": "Dark spots"},
    )
    assert client_ok.calls == 1
    assert client_ok.last_kwargs["model"] == "gemini-3.5-flash"
    assert res.analysis_status == "COMPLETED"
    assert res.disclaimer == AI_DISCLAIMER
    assert res.specialist_review_required is True

    # Invalid JSON rejected safely
    svc_badjson, _ = _make_service(lambda n, kw: SimpleNamespace(text="not json {{{"))
    with pytest.raises(GeminiServiceError) as exc_json:
        svc_badjson.analyze_crop_image(image_bytes=_make_sharp_png(), mime_type="image/png", context={"crop_name": "Tomato"})
    assert exc_json.value.error_code == "INVALID_JSON"

    # Incomplete schema rejected safely
    svc_badschema, _ = _make_service(lambda n, kw: SimpleNamespace(text=json.dumps({"analysis_status": "COMPLETED"})))
    with pytest.raises(GeminiServiceError) as exc_schema:
        svc_badschema.analyze_crop_image(image_bytes=_make_sharp_png(), mime_type="image/png", context={"crop_name": "Tomato"})
    assert exc_schema.value.error_code == "INVALID_SCHEMA"

    # Quota 429 error -> ZERO retries!
    def raise_quota(n, kw):
        raise FakeAPIError("Quota exceeded for fake-test-key", 429)

    svc_quota, client_quota = _make_service(raise_quota)
    with pytest.raises(GeminiServiceError) as exc_q:
        svc_quota.analyze_crop_image(image_bytes=_make_sharp_png(), mime_type="image/png", context={"crop_name": "Tomato"})
    assert exc_q.value.status_code == 429
    assert exc_q.value.error_code == "QUOTA_EXCEEDED"
    assert "fake-test-key" not in exc_q.value.message
    assert client_quota.calls == 1  # Never retries quota!

    # Timeout -> safe 504
    svc_to, _ = _make_service(lambda n, kw: (_ for _ in ()).throw(TimeoutError("deadline exceeded")))
    with pytest.raises(GeminiServiceError) as exc_to:
        svc_to.analyze_crop_image(image_bytes=_make_sharp_png(), mime_type="image/png", context={"crop_name": "Tomato"})
    assert exc_to.value.status_code == 504
    assert exc_to.value.error_code == "TIMEOUT"

    # Unavailable model 404 -> NO silent fallback to another model!
    svc_404, client_404 = _make_service(lambda n, kw: (_ for _ in ()).throw(FakeAPIError("model not found", 404)))
    with pytest.raises(GeminiServiceError) as exc_404:
        svc_404.analyze_crop_image(image_bytes=_make_sharp_png(), mime_type="image/png", context={"crop_name": "Tomato"})
    assert exc_404.value.error_code == "MODEL_UNAVAILABLE"
    assert client_404.calls == 1

    # Transient 503 -> retries exactly once and succeeds!
    monkeypatch.setattr("backend.gemini_service.time.sleep", lambda _s: None)

    def flaky_503(n, kw):
        if n == 1:
            raise FakeAPIError("service unavailable", 503)
        return SimpleNamespace(text=_valid_gemini_json("Tomato"))

    svc_retry, client_retry = _make_service(flaky_503)
    res_retry = svc_retry.analyze_crop_image(image_bytes=_make_sharp_png(), mime_type="image/png", context={"crop_name": "Tomato"})
    assert client_retry.calls == 2
    assert res_retry.analysis_status == "COMPLETED"


# ---------------------------------------------------------------------------
# 3. Full API Integration, RBAC, History & Privacy Tests
# ---------------------------------------------------------------------------


@pytest.fixture()
def p6_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "phase6_test.db"
    crop_dir = tmp_path / "crop_images"
    docs_dir = tmp_path / "specialist_docs"
    crop_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("JWT_SECRET_KEY", "test-phase6-super-strong-secret-key-0123456789abcdef")
    monkeypatch.setenv("CROP_IMAGES_DIR", str(crop_dir))
    monkeypatch.setenv("SPECIALIST_DOCS_DIR", str(docs_dir))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "5")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")

    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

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
        create_admin_user(db, full_name="Admin Six", email="admin6@example.com", password=STRONG_PASSWORD)

    with TestClient(app) as client:
        adm_tok = client.post(
            "/api/auth/login", json={"email": "admin6@example.com", "password": STRONG_PASSWORD}
        ).json()["access_token"]
        yield {"client": client, "session_factory": SessionLocal, "admin_token": adm_tok}

    app.dependency_overrides.clear()
    engine.dispose()


def _h(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def test_ai_analysis_endpoints_rbac_history_quality_and_privacy(p6_env):
    client = p6_env["client"]
    adm_tok = p6_env["admin_token"]

    # Register two farmers and two specialists (one approved, one pending, one approved unassigned)
    def reg_farmer(email: str, name: str) -> str:
        assert client.post(
            "/api/auth/register/farmer",
            json={
                "full_name": name,
                "email": email,
                "phone_number": "+919800000011",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
        ).status_code == 201
        return client.post("/api/auth/login", json={"email": email, "password": STRONG_PASSWORD}).json()["access_token"]

    def reg_spec(email: str, approve: bool) -> tuple[dict, str]:
        r = client.post(
            "/api/auth/register/specialist",
            data={
                "full_name": f"Dr. {email.split('@')[0]}",
                "email": email,
                "phone_number": "+919111111122",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
                "qualification": "Ph.D. Plant Pathology",
                "institution_name": "MPKV Rahuri",
                "specialisation": "Tomato",
                "years_of_experience": "5",
                "certificate_id": f"P6-{email}",
            },
            files={"document": ("cert.pdf", VALID_PDF_BYTES, "application/pdf")},
        )
        assert r.status_code == 201
        if approve:
            pid = r.json()["profile"]["id"]
            assert client.patch(
                f"/api/admin/specialists/{pid}/verification",
                headers=_h(adm_tok),
                json={"new_status": "APPROVED"},
            ).status_code == 200
        tok = client.post("/api/auth/login", json={"email": email, "password": STRONG_PASSWORD}).json()["access_token"]
        return r.json(), tok

    f1_tok = reg_farmer("privatefarmer@example.com", "Secret Farmer Name")
    f2_tok = reg_farmer("otherfarmer@example.com", "Other Farmer")
    _sp1, sp1_tok = reg_spec("assigned@example.com", approve=True)
    _sp2, sp2_tok = reg_spec("unassigned@example.com", approve=True)
    _sp3, sp3_tok = reg_spec("pending@example.com", approve=False)

    # Farmer 1 creates sharp-image report AND blurry/dark-image report
    sharp_rep = client.post(
        "/api/farmer/reports",
        headers=_h(f1_tok),
        data={
            "crop_name": "Tomato",
            "growth_stage": "Flowering",
            "district": "Pune",
            "state": "Maharashtra",
            "symptom_description": "Brown spots on lower leaves.",
        },
        files={"image": ("sharp.png", _make_sharp_png(), "image/png")},
    ).json()
    dark_rep = client.post(
        "/api/farmer/reports",
        headers=_h(f1_tok),
        data={"crop_name": "Tomato", "growth_stage": "Vegetative", "symptom_description": "Spots visible."},
        files={"image": ("dark.png", _make_dark_blurry_png(), "image/png")},
    ).json()

    # Override GeminiService with mock (cooldown=30s)
    mock_svc, fake_client = _make_service(
        lambda n, kw: SimpleNamespace(text=_valid_gemini_json("Tomato")),
        cooldown=30,
    )
    app.dependency_overrides[get_gemini_service] = lambda: mock_svc

    # Low-quality image saved as INSUFFICIENT_IMAGE WITHOUT calling Gemini!
    dark_res = client.post(f"/api/farmer/reports/{dark_rep['id']}/ai-analysis", headers=_h(f1_tok))
    assert dark_res.status_code == 201
    assert dark_res.json()["status"] == "INSUFFICIENT_IMAGE"
    assert fake_client.calls == 0

    # Unauthorized & wrong-owner checks
    assert client.post(f"/api/farmer/reports/{sharp_rep['id']}/ai-analysis").status_code == 401
    assert client.post(f"/api/farmer/reports/{sharp_rep['id']}/ai-analysis", headers=_h(f2_tok)).status_code == 403
    assert client.get(f"/api/farmer/reports/{sharp_rep['id']}/ai-analyses", headers=_h(f2_tok)).status_code == 403

    # Valid analysis succeeds + sends NO personal farmer info (name/email/phone)
    ok_res = client.post(f"/api/farmer/reports/{sharp_rep['id']}/ai-analysis", headers=_h(f1_tok))
    assert ok_res.status_code == 201
    body = ok_res.json()
    analysis_id = body["id"]
    assert body["status"] == "COMPLETED"
    assert body["model_name"] == "gemini-3.5-flash"
    assert body["is_preliminary"] is True
    assert body["structured_output"]["disclaimer"] == AI_DISCLAIMER
    assert fake_client.calls == 1
    sent_prompt = fake_client.last_kwargs["contents"][1]
    assert "Secret Farmer Name" not in sent_prompt
    assert "privatefarmer@example.com" not in sent_prompt
    assert "+919800000011" not in sent_prompt

    # Immediate repeat hits accidental-click cooldown (429) without burning Gemini quota
    cd_res = client.post(f"/api/farmer/reports/{sharp_rep['id']}/ai-analysis", headers=_h(f1_tok))
    assert cd_res.status_code == 429
    assert fake_client.calls == 1

    # Simulate elapsed cooldown -> second analysis preserves first record!
    with p6_env["session_factory"]() as db:
        row = db.get(AIAnalysisResult, analysis_id)
        row.created_at = datetime.now(timezone.utc) - timedelta(seconds=60)
        db.commit()

    second_res = client.post(f"/api/farmer/reports/{sharp_rep['id']}/ai-analysis", headers=_h(f1_tok))
    assert second_res.status_code == 201
    assert fake_client.calls == 2

    hist = client.get(f"/api/farmer/reports/{sharp_rep['id']}/ai-analyses", headers=_h(f1_tok)).json()
    assert len(hist) == 2
    assert {h["id"] for h in hist} == {analysis_id, second_res.json()["id"]}
    assert client.get(f"/api/farmer/reports/{sharp_rep['id']}/ai-analyses/{analysis_id}", headers=_h(f1_tok)).status_code == 200
    assert client.get(f"/api/farmer/reports/{sharp_rep['id']}/ai-analyses/{analysis_id}", headers=_h(f2_tok)).status_code == 403

    # Specialist case access checks
    case = client.post("/api/farmer/cases", headers=_h(f1_tok), json={"crop_report_id": sharp_rep["id"]}).json()
    case_id = case["id"]
    assert client.post(f"/api/specialist/cases/{case_id}/accept", headers=_h(sp1_tok)).status_code == 200

    assert client.get(f"/api/specialist/cases/{case_id}/ai-analyses", headers=_h(sp1_tok)).status_code == 200
    assert len(client.get(f"/api/specialist/cases/{case_id}/ai-analyses", headers=_h(sp1_tok)).json()) == 2
    assert client.get(f"/api/specialist/cases/{case_id}/ai-analyses", headers=_h(sp2_tok)).status_code == 403
    assert client.get(f"/api/specialist/cases/{case_id}/ai-analyses", headers=_h(sp3_tok)).status_code == 403

    # Admin oversight endpoints
    assert client.get("/api/admin/ai-analyses/stats", headers=_h(f1_tok)).status_code == 403
    stats = client.get("/api/admin/ai-analyses/stats", headers=_h(adm_tok)).json()
    assert stats["total_analyses"] == 3  # 1 INSUFFICIENT_IMAGE + 2 COMPLETED
    assert stats["by_status"]["COMPLETED"] == 2
    assert stats["by_status"]["INSUFFICIENT_IMAGE"] == 1
    assert len(client.get("/api/admin/ai-analyses", headers=_h(adm_tok)).json()) == 3
    assert len(client.get("/api/admin/ai-analyses?status=COMPLETED", headers=_h(adm_tok)).json()) == 2

    # Missing API key via route -> 503 safe error without leaking internals
    nokey_svc, _ = _make_service(lambda n, kw: None, api_key="", cooldown=0)
    app.dependency_overrides[get_gemini_service] = lambda: nokey_svc
    err_503 = client.post(f"/api/farmer/reports/{sharp_rep['id']}/ai-analysis", headers=_h(f1_tok))
    assert err_503.status_code == 503
    assert "GEMINI_API_KEY" in err_503.json()["detail"]

    app.dependency_overrides.pop(get_gemini_service, None)
