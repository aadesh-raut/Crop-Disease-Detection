import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import app
from backend.models import RiskCategory
from backend.risk_engine import (
    FertilizerEntryContext,
    SoilContext,
    WeatherContext,
    assess_crop_disease_risks,
)
from backend.scripts.create_admin import create_admin_user

STRONG_PASSWORD = "FieldGuard@2026"
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def _make_isolated_db(db_path: Path):
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine)


def test_risk_engine_soil_ph_and_fertilizer_evidence_safeguards():
    warm_humid = WeatherContext(
        data_status="OK",
        period_start="2026-12-01",
        period_end="2026-12-14",
        temperature_c=27.0,
        relative_humidity_pct=92.0,
        max_consecutive_hours_rh_gte_90_pct=12,
    )

    # 13 & 14. Missing soil/fertilizer leaves existing weather-only calculations IDENTICAL
    base_tomato = assess_crop_disease_risks(crop_name="Tomato", growth_stage="Flowering", weather=warm_humid)
    none_tomato = assess_crop_disease_risks(crop_name="Tomato", growth_stage="Flowering", weather=warm_humid, soil=None)
    assert [(r.disease_name, r.risk_category, r.explanation) for r in base_tomato] == [
        (r.disease_name, r.risk_category, r.explanation) for r in none_tomato
    ]

    # 10 & 12. Soil pH outside crop preferred range is PROVISIONAL/UNSUPPORTED -> NEVER modifies risk category
    low_ph = SoilContext(soil_ph=4.8, soil_ph_source="SOIL_HEALTH_CARD", soil_test_date="2026-11-20")
    ph_tomato = assess_crop_disease_risks(crop_name="Tomato", growth_stage="Flowering", weather=warm_humid, soil=low_ph)
    for base_r, ph_r in zip(base_tomato, ph_tomato):
        assert ph_r.risk_category == base_r.risk_category  # unchanged!
        assert "4.8" in ph_r.explanation
        assert "no numerical risk adjustment" in ph_r.explanation.lower() or "did not modify" in ph_r.explanation.lower()

    # 11. Rice Bacterial Leaf Blight / Leaf Blast / Sheath Blight: Urea name WITHOUT quantity NEVER triggers excess-N adjustment
    urea_no_qty = SoilContext(
        fertilizers=[FertilizerEntryContext(fertilizer_name="Urea", fertilizer_category="CHEMICAL")]
    )
    base_rice = assess_crop_disease_risks(crop_name="Rice", growth_stage="Tillering", weather=warm_humid)
    urea_rice = assess_crop_disease_risks(crop_name="Rice", growth_stage="Tillering", weather=warm_humid, soil=urea_no_qty)
    by_name_base = {r.disease_name: r for r in base_rice}
    by_name_urea = {r.disease_name: r for r in urea_rice}

    for d in ("Bacterial Leaf Blight", "Leaf Blast", "Sheath Blight"):
        assert by_name_urea[d].risk_category == by_name_base[d].risk_category
        assert "quantity was not provided" in by_name_urea[d].explanation.lower()
        assert "no nitrogen-excess risk adjustment" in by_name_urea[d].explanation.lower()

    # Rice Brown Spot: fertilizer record alone NEVER proves potassium deficiency
    assert by_name_urea["Brown Spot"].risk_category == by_name_base["Brown Spot"].risk_category
    assert "do not establish soil potassium deficiency" in by_name_urea["Brown Spot"].explanation.lower()

    # Organic fertilizer never automatically decreases risk
    org_ctx = SoilContext(
        fertilizers=[FertilizerEntryContext(fertilizer_name="Compost", fertilizer_category="ORGANIC", quantity=100.0, quantity_unit="kg")]
    )
    org_tomato = assess_crop_disease_risks(crop_name="Tomato", growth_stage="Flowering", weather=warm_humid, soil=org_ctx)
    for base_r, org_r in zip(base_tomato, org_tomato):
        assert org_r.risk_category == base_r.risk_category
        assert "no risk adjustment" in org_r.explanation.lower()

    # Missing weather still returns Insufficient Data even if soil pH & fertilizer are provided
    no_wx = WeatherContext(data_status="UNAVAILABLE")
    res_no_wx = assess_crop_disease_risks(crop_name="Potato", growth_stage="Flowering", weather=no_wx, soil=low_ph)
    assert all(r.risk_category == RiskCategory.INSUFFICIENT_DATA for r in res_no_wx)


def test_soil_ph_and_fertilizer_api_end_to_end(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-soil-ph-fertilizers-32bytes!")
    db_file = tmp_path / "soil_fert.db"
    engine, SessionLocal = _make_isolated_db(db_file)

    def override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db

    try:
        with SessionLocal() as db:
            create_admin_user(
                db=db,
                full_name="Soil Admin",
                email="soil.admin@example.com",
                password=STRONG_PASSWORD,
                phone_number="+919000000201",
            )
        client = TestClient(app)

        client.post(
            "/api/auth/register/farmer",
            json={
                "full_name": "Soil Farmer",
                "email": "soil.farmer@example.com",
                "phone_number": "+919000000202",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
        )
        spec_reg = client.post(
            "/api/auth/register/specialist",
            data={
                "full_name": "Soil Spec",
                "email": "soil.spec@example.com",
                "phone_number": "+919000000203",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
                "qualification": "M.Sc. Agronomy",
                "institution_name": "MPKV Rahuri",
                "specialisation": "Soil & Crop Health",
                "years_of_experience": "7",
                "certificate_id": "CERT-SOIL-1",
            },
            files={"document": ("cert.pdf", VALID_PDF_BYTES, "application/pdf")},
        )
        spec_pid = spec_reg.json()["profile"]["id"]

        admin_h = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'email': 'soil.admin@example.com', 'password': STRONG_PASSWORD}).json()['access_token']}"}
        farmer_h = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'email': 'soil.farmer@example.com', 'password': STRONG_PASSWORD}).json()['access_token']}"}
        spec_h = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'email': 'soil.spec@example.com', 'password': STRONG_PASSWORD}).json()['access_token']}"}
        assert client.patch(f"/api/admin/specialists/{spec_pid}/verification", json={"new_status": "APPROVED"}, headers=admin_h).status_code == 200

        # 1. Report without any soil/fertilizer inputs -> stays None / [] (never defaulted to pH 7!)
        r_none = client.post(
            "/api/farmer/reports",
            data={"crop_name": "Tomato", "growth_stage": "Flowering", "symptom_description": "Spots on lower leaves."},
            headers=farmer_h,
        )
        assert r_none.status_code == 201
        assert r_none.json()["soil_ph"] is None
        assert r_none.json()["soil_ph_source"] is None
        assert r_none.json()["pre_sowing_fertilizers"] == []

        # 2. Report with Soil pH only (decimal 5.5)
        r_ph = client.post(
            "/api/farmer/reports",
            data={
                "crop_name": "Potato",
                "growth_stage": "Tuber bulking",
                "symptom_description": "Dark spots on older potato leaves.",
                "soil_ph": "5.5",
                "soil_ph_source": "SOIL_HEALTH_CARD",
                "soil_test_date": "2026-11-10",
            },
            headers=farmer_h,
        )
        assert r_ph.status_code == 201
        assert r_ph.json()["soil_ph"] == 5.5
        assert r_ph.json()["soil_ph_source"] == "SOIL_HEALTH_CARD"
        assert r_ph.json()["pre_sowing_fertilizers"] == []

        # 3, 8, 9. Report with fertilizer only (missing quantity and nutrient composition)
        r_fert = client.post(
            "/api/farmer/reports",
            data={
                "crop_name": "Rice",
                "growth_stage": "Tillering",
                "symptom_description": "Yellowing leaf margins in paddy.",
                "fertilizers_json": json.dumps([{"fertilizer_name": "Urea", "fertilizer_category": "CHEMICAL"}]),
            },
            headers=farmer_h,
        )
        assert r_fert.status_code == 201
        assert r_fert.json()["soil_ph"] is None
        assert len(r_fert.json()["pre_sowing_fertilizers"]) == 1
        assert r_fert.json()["pre_sowing_fertilizers"][0]["quantity"] is None
        assert r_fert.json()["pre_sowing_fertilizers"][0]["nutrient_n_pct"] is None

        # 4 & 5. Report with Soil pH AND multiple fertilizers + specialist sees both
        r_both = client.post(
            "/api/farmer/reports",
            data={
                "crop_name": "Rice",
                "growth_stage": "Booting",
                "symptom_description": "Spindle lesions on rice foliage.",
                "soil_ph": "6.2",
                "soil_ph_source": "LABORATORY_TEST",
                "soil_test_date": "2026-10-01",
                "fertilizers_json": json.dumps([
                    {
                        "fertilizer_name": "DAP",
                        "fertilizer_category": "CHEMICAL",
                        "nutrient_n_pct": 18,
                        "nutrient_p_pct": 46,
                        "quantity": 50,
                        "quantity_unit": "kg",
                        "application_timing": "5 days before sowing",
                        "application_method": "SOIL_INCORPORATION",
                    },
                    {
                        "fertilizer_name": "Farmyard manure (FYM)",
                        "fertilizer_category": "ORGANIC",
                        "quantity": 200,
                        "quantity_unit": "kg",
                        "application_method": "BROADCASTING",
                    },
                ]),
            },
            headers=farmer_h,
        )
        assert r_both.status_code == 201
        both_body = r_both.json()
        assert both_body["soil_ph"] == 6.2
        assert len(both_body["pre_sowing_fertilizers"]) == 2

        # 6. Invalid pH values rejected (422)
        for bad_ph in ("-0.5", "14.1", "abc"):
            res = client.post(
                "/api/farmer/reports",
                data={"crop_name": "Tomato", "growth_stage": "Flowering", "symptom_description": "Valid symptom text.", "soil_ph": bad_ph},
                headers=farmer_h,
            )
            assert res.status_code == 422, f"Expected 422 for pH={bad_ph}"

        # 7. Invalid negative fertilizer quantity rejected (422)
        res_neg = client.post(
            "/api/farmer/reports",
            data={
                "crop_name": "Rice",
                "growth_stage": "Tillering",
                "symptom_description": "Valid symptom text.",
                "fertilizers_json": json.dumps([{"fertilizer_name": "Urea", "quantity": -10, "quantity_unit": "kg"}]),
            },
            headers=farmer_h,
        )
        assert res_neg.status_code == 422

        # 15. Specialist can open case and inspect soil pH + fertilizers
        case_res = client.post("/api/farmer/cases", json={"crop_report_id": both_body["id"], "priority": "NORMAL"}, headers=farmer_h)
        assert case_res.status_code == 201
        cid = case_res.json()["id"]
        assert client.post(f"/api/specialist/cases/{cid}/accept", headers=spec_h).status_code == 200
        spec_detail = client.get(f"/api/specialist/cases/{cid}", headers=spec_h)
        assert spec_detail.status_code == 200
        cr = spec_detail.json()["crop_report"]
        assert cr["soil_ph"] == 6.2
        assert cr["soil_ph_source"] == "LABORATORY_TEST"
        assert len(cr["pre_sowing_fertilizers"]) == 2
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
