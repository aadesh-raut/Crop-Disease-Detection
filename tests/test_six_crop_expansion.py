import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.crop_registry import (
    canonicalize_crop_name,
    get_allowed_conditions_for_crop,
    get_supported_conditions_map,
    get_supported_crop_names,
    is_disease_valid_for_crop,
)
from backend.database import Base, get_db
from backend.gemini_service import GeminiConfig, GeminiService, _build_user_prompt
from backend.main import app
from backend.models import RiskCategory
from backend.risk_engine import (
    INSUFFICIENT_EVIDENCE_MSG,
    UnsupportedCropError,
    WeatherContext,
    assess_crop_disease_risks,
    assess_grape_black_rot,
    assess_grape_esca,
    assess_grape_leaf_blight,
    assess_maize_common_rust,
    assess_maize_gray_leaf_spot,
    assess_maize_northern_leaf_blight,
    assess_potato_early_blight,
    assess_potato_late_blight,
    assess_rice_bacterial_leaf_blight,
    assess_rice_brown_spot,
    assess_rice_leaf_blast,
    assess_rice_sheath_blight,
)
from backend.routes.ai_analysis_routes import get_gemini_service
from backend.scripts.create_admin import create_admin_user

STRONG_PASSWORD = "FieldGuard@2026"
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def _make_sharp_png() -> bytes:
    img = Image.new("RGB", (320, 320), (48, 120, 56))
    draw = ImageDraw.Draw(img)
    for x in range(0, 320, 24):
        draw.line([(x, 0), (x, 320)], fill=(210, 220, 120), width=3)
    for y in range(0, 320, 24):
        draw.line([(0, y), (320, y)], fill=(90, 55, 25), width=3)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_isolated_db(db_path: Path):
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine)


class CapturingFakeClient:
    def __init__(self, crop: str):
        self.calls = 0
        self.last_kwargs = None
        self.crop = crop
        self.models = self

    def generate_content(self, **kwargs):
        self.calls += 1
        self.last_kwargs = kwargs
        payload = {
            "analysis_status": "COMPLETED",
            "crop_name": self.crop,
            "image_quality_observations": "Clear leaf image.",
            "visible_symptoms": ["Irregular dark foliar spots"],
            "possible_conditions": get_allowed_conditions_for_crop(self.crop)[:2],
            "most_likely_condition": get_allowed_conditions_for_crop(self.crop)[1],
            "confidence_label": "MODERATE",
            "reasoning_summary": "Preliminary observation only.",
            "alternative_explanations": ["Nutrient or environmental stress"],
            "missing_information": ["Close-up of leaf underside"],
            "follow_up_questions": ["When did spots first appear?"],
            "farmer_friendly_explanation": "Preliminary visual observation — consult a specialist.",
            "specialist_review_required": True,
            "disclaimer": "overridden-server-side",
        }
        return SimpleNamespace(text=json.dumps(payload))


def test_registry_has_all_six_crops_and_preserves_existing():
    crops = get_supported_crop_names()
    assert crops == ["Tomato", "Soybean", "Potato", "Grape", "Maize", "Rice"]

    for crop in crops:
        allowed = get_allowed_conditions_for_crop(crop)
        assert "Healthy" in allowed, f"{crop} missing Healthy class"

    # Existing Tomato & Soybean categories preserved verbatim
    assert get_allowed_conditions_for_crop("Tomato") == ["Healthy", "Early blight", "Late blight"]
    assert get_allowed_conditions_for_crop("Soybean") == ["Healthy", "Yellow mosaic disease", "Soybean rust"]

    # New crops exact categories
    assert get_allowed_conditions_for_crop("Potato") == ["Healthy", "Early blight", "Late blight"]
    assert get_allowed_conditions_for_crop("Grape") == ["Healthy", "Black Rot", "Esca", "Leaf Blight"]
    assert get_allowed_conditions_for_crop("Maize") == [
        "Healthy",
        "Common Rust",
        "Gray Leaf Spot",
        "Northern Leaf Blight",
    ]
    assert get_allowed_conditions_for_crop("Rice") == [
        "Healthy",
        "Bacterial Leaf Blight",
        "Brown Spot",
        "Leaf Blast",
        "Sheath Blight",
    ]
    # Rice Hispa is an insect pest and MUST NOT be in disease classes
    assert "Rice Hispa" not in get_allowed_conditions_for_crop("Rice")

    # Cross-crop disease isolation
    assert is_disease_valid_for_crop("Potato", "Early blight") is True
    assert is_disease_valid_for_crop("Potato", "Leaf Blast") is False
    assert is_disease_valid_for_crop("Grape", "Common Rust") is False
    assert is_disease_valid_for_crop("Maize", "Black Rot") is False
    assert canonicalize_crop_name("rice") == "Rice"
    assert canonicalize_crop_name("banana") is None


def test_risk_engine_cross_crop_guard_and_unsupported_rules():
    cool_humid = WeatherContext(
        data_status="OK",
        period_start="2026-12-01",
        period_end="2026-12-14",
        temperature_c=16.0,
        relative_humidity_pct=92.0,
        max_consecutive_hours_rh_gte_90_pct=14,
        precipitation_mm=20.0,
        source="Open-Meteo (mocked)",
    )
    warm_humid = WeatherContext(
        data_status="OK",
        period_start="2026-12-01",
        period_end="2026-12-14",
        temperature_c=27.0,
        relative_humidity_pct=92.0,
        precipitation_mm=15.0,
        source="Open-Meteo (mocked)",
    )
    missing_weather = WeatherContext(data_status="UNAVAILABLE")

    # Cross-crop disease requests rejected
    with pytest.raises(UnsupportedCropError):
        assess_crop_disease_risks(crop_name="Potato", growth_stage="Vegetative", weather=cool_humid, disease_name="Leaf Blast")
    with pytest.raises(UnsupportedCropError):
        assess_crop_disease_risks(crop_name="Grape", growth_stage="Flowering", weather=warm_humid, disease_name="Common Rust")

    # Missing weather never crashes and returns Insufficient Data
    for crop in ["Potato", "Maize", "Rice"]:
        res_list = assess_crop_disease_risks(crop_name=crop, growth_stage="Vegetative", weather=missing_weather)
        assert len(res_list) >= 2
        for item in res_list:
            assert item.risk_category == RiskCategory.INSUFFICIENT_DATA

    # Grape Leaf Blight & Esca ALWAYS return Insufficient Data (unsupported / disease complex)
    gl = assess_grape_leaf_blight(growth_stage="Flowering", weather=warm_humid)
    assert gl.risk_category == RiskCategory.INSUFFICIENT_DATA
    assert INSUFFICIENT_EVIDENCE_MSG in gl.explanation

    ge = assess_grape_esca(growth_stage="Fruiting", weather=warm_humid)
    assert ge.risk_category == RiskCategory.INSUFFICIENT_DATA
    assert "complex" in ge.pathogen_scientific_name.lower()

    # Potato Late Blight (ESTABLISHED cool temp + RH proxy) & Grape Black Rot
    assert assess_potato_late_blight(growth_stage="Tuber bulking", weather=cool_humid).risk_category == RiskCategory.ELEVATED
    assert assess_potato_early_blight(growth_stage="Mature", weather=warm_humid).risk_category == RiskCategory.MODERATE
    assert assess_grape_black_rot(growth_stage="Flowering", weather=warm_humid).risk_category == RiskCategory.ELEVATED

    # Maize & Rice provisional assessments capped at Moderate (no fabricated Elevated from provisional temp/RH)
    assert assess_maize_common_rust(growth_stage="Tasseling", weather=warm_humid).risk_category == RiskCategory.MODERATE
    assert assess_maize_gray_leaf_spot(growth_stage="Silking", weather=warm_humid).risk_category == RiskCategory.MODERATE
    assert assess_maize_northern_leaf_blight(growth_stage="Vegetative", weather=warm_humid).risk_category == RiskCategory.MODERATE
    assert assess_rice_bacterial_leaf_blight(growth_stage="Tillering", weather=warm_humid).risk_category == RiskCategory.MODERATE
    assert assess_rice_brown_spot(growth_stage="Booting", weather=warm_humid).risk_category == RiskCategory.MODERATE
    assert assess_rice_leaf_blast(growth_stage="Tillering", weather=warm_humid).risk_category == RiskCategory.MODERATE
    assert assess_rice_sheath_blight(growth_stage="Booting", weather=WeatherContext(data_status="OK", temperature_c=30.0, relative_humidity_pct=97.0)).risk_category == RiskCategory.MODERATE


def test_gemini_prompt_is_crop_specific_for_all_six_crops():
    supported_map = get_supported_conditions_map()
    for crop in ["Tomato", "Soybean", "Potato", "Grape", "Maize", "Rice"]:
        prompt = _build_user_prompt({"crop_name": crop, "symptom_description": "Spots on leaves"}, supported_map)
        assert f"Reported crop: {crop}" in prompt
        for cond in supported_map[crop]:
            assert cond in prompt
    grape_prompt = _build_user_prompt({"crop_name": "Grape"}, supported_map)
    assert "Rice Blast" not in grape_prompt and "Leaf Blast" not in grape_prompt
    assert "disease complex" in grape_prompt.lower()
    rice_prompt = _build_user_prompt({"crop_name": "Rice"}, supported_map)
    assert "Rice Hispa" in rice_prompt and "NOT a disease" in rice_prompt


def test_end_to_end_api_six_crops_farmer_specialist_and_gemini(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-six-crops-expansion-32bytes!")
    db_file = tmp_path / "six_crops.db"
    engine, SessionLocal = _make_isolated_db(db_file)
    fake_client = CapturingFakeClient("Potato")
    fake_svc = GeminiService(
        config=GeminiConfig(
            enabled=True,
            api_key="fake-key",
            model_name="gemini-3.5-flash-lite",
            timeout_seconds=10.0,
            max_output_tokens=1200,
            min_reanalyze_seconds=0,
        ),
        client_factory=lambda _c: fake_client,
    )

    def override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_gemini_service] = lambda: fake_svc

    try:
        with SessionLocal() as db:
            create_admin_user(
                db=db,
                full_name="Crop Admin",
                email="crops.admin@example.com",
                password=STRONG_PASSWORD,
                phone_number="+919000000101",
            )
        client = TestClient(app)

        # Public crop registry endpoint returns all 6 crops
        reg = client.get("/api/crops")
        assert reg.status_code == 200
        assert reg.json()["total_crops"] == 6
        assert [c["name"] for c in reg.json()["crops"]] == [
            "Tomato", "Soybean", "Potato", "Grape", "Maize", "Rice"
        ]

        client.post(
            "/api/auth/register/farmer",
            json={
                "full_name": "Six Crop Farmer",
                "email": "six.farmer@example.com",
                "phone_number": "+919000000102",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
        )
        spec_reg = client.post(
            "/api/auth/register/specialist",
            data={
                "full_name": "Six Crop Spec",
                "email": "six.spec@example.com",
                "phone_number": "+919000000103",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
                "qualification": "M.Sc. Plant Pathology",
                "institution_name": "MPKV Rahuri",
                "specialisation": "Multi-crop diseases",
                "years_of_experience": "6",
                "certificate_id": "CERT-6C-1",
            },
            files={"document": ("cert.pdf", VALID_PDF_BYTES, "application/pdf")},
        )
        spec_pid = spec_reg.json()["profile"]["id"]

        admin_h = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'email': 'crops.admin@example.com', 'password': STRONG_PASSWORD}).json()['access_token']}"}
        farmer_h = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'email': 'six.farmer@example.com', 'password': STRONG_PASSWORD}).json()['access_token']}"}
        spec_h = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'email': 'six.spec@example.com', 'password': STRONG_PASSWORD}).json()['access_token']}"}

        assert client.patch(f"/api/admin/specialists/{spec_pid}/verification", json={"new_status": "APPROVED"}, headers=admin_h).status_code == 200

        # Invalid crop rejected safely
        bad = client.post(
            "/api/farmer/reports",
            data={"crop_name": "Sugarcane", "growth_stage": "Vegetative", "symptom_description": "Yellow streaks on leaves."},
            headers=farmer_h,
        )
        assert bad.status_code == 422

        # All 4 new crops submit cleanly + existing Tomato still works
        created_ids = {}
        for crop in ["Tomato", "Potato", "Grape", "Maize", "Rice"]:
            r = client.post(
                "/api/farmer/reports",
                data={
                    "crop_name": crop,
                    "growth_stage": "Flowering",
                    "symptom_description": f"Observed leaf spots on {crop} plot.",
                },
                files={"image": (f"{crop.lower()}.png", _make_sharp_png(), "image/png")},
                headers=farmer_h,
            )
            assert r.status_code == 201, r.text
            assert r.json()["crop_name"] == crop
            created_ids[crop] = r.json()["id"]

        # Gemini analysis on Potato report passes Potato-specific context only
        ai_res = client.post(f"/api/farmer/reports/{created_ids['Potato']}/ai-analysis", headers=farmer_h)
        assert ai_res.status_code == 201
        assert fake_client.calls == 1
        sent_contents = str(fake_client.last_kwargs.get("contents", ""))
        assert "Reported crop: Potato" in sent_contents
        assert "Bacterial Leaf Blight" not in sent_contents

        # Open a Grape consultation case & filter specialist queue by crop='Grape'
        case_res = client.post("/api/farmer/cases", json={"crop_report_id": created_ids["Grape"], "priority": "NORMAL"}, headers=farmer_h)
        assert case_res.status_code == 201
        case_id = case_res.json()["id"]

        avail = client.get("/api/specialist/cases/available?crop_name=Grape", headers=spec_h)
        assert avail.status_code == 200 and len(avail.json()) == 1
        assert avail.json()[0]["crop_name"] == "Grape"
        assert client.post(f"/api/specialist/cases/{case_id}/accept", headers=spec_h).status_code == 200
        detail = client.get(f"/api/specialist/cases/{case_id}", headers=spec_h)
        assert detail.status_code == 200 and detail.json()["crop_report"]["crop_name"] == "Grape"

        # Historical Tomato report still accessible
        old_rep = client.get(f"/api/farmer/reports/{created_ids['Tomato']}", headers=farmer_h)
        assert old_rep.status_code == 200 and old_rep.json()["crop_name"] == "Tomato"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
