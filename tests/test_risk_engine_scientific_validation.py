from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import app
from backend.models import RiskCategory, WeatherRecord
from backend.risk_engine import (
    INSUFFICIENT_EVIDENCE_MSG,
    WeatherContext,
    assess_soybean_rust,
    assess_soybean_yellow_mosaic,
    assess_tomato_early_blight,
    assess_tomato_late_blight,
    load_disease_evidence,
    load_disease_rules,
)
from backend.weather import fetch_and_store_weather

STRONG_PASSWORD = "FieldGuard@2026"
VALID_TIERS = {"ESTABLISHED", "PROVISIONAL", "UNSUPPORTED"}


def test_disease_evidence_file_integrity():
    ev = load_disease_evidence()
    assert ev["schema_version"] == "1.0.0"
    assert any(
        d["title"] == "Revised DAESI Study Material" and d["status"] == "NOT_ACCESSIBLE"
        for d in ev["unavailable_reference_documents"]
    )

    entries = ev["entries"]
    assert len(entries) >= 20

    required_keys = {
        "disease_name",
        "crop_name",
        "pathogen_scientific_name",
        "parameter_name",
        "units",
        "evidence_classification",
        "source_title",
        "publishing_organisation_or_journal",
        "publication_year",
        "source_url",
        "page_or_section",
        "geographic_applicability",
        "explanation_and_limitations",
    }

    for entry in entries:
        assert required_keys.issubset(entry.keys())
        assert entry["evidence_classification"] in VALID_TIERS
        if entry["evidence_classification"] == "UNSUPPORTED":
            assert entry["minimum_value"] is None
            assert entry["maximum_value"] is None
        if entry["source_url"] is not None:
            assert entry["source_url"].startswith("https://")
            assert "vertexaisearch" not in entry["source_url"]


def test_established_vs_provisional_separation():
    # Late blight: temperature is ESTABLISHED, consecutive RH >= 90% is PROVISIONAL
    ctx_opt = WeatherContext(
        data_status="OK",
        period_start="2026-12-09",
        period_end="2026-12-22",
        temperature_c=18.0,
        relative_humidity_pct=93.0,
        max_consecutive_hours_rh_gte_90_pct=12,
    )
    lb = assess_tomato_late_blight(growth_stage="Fruiting", weather=ctx_opt)
    assert lb.pathogen_scientific_name == "Phytophthora infestans"
    assert lb.risk_category == RiskCategory.ELEVATED
    assert any("[ESTABLISHED]" in f for f in lb.established_factors)
    assert any("[PROVISIONAL]" in f for f in lb.provisional_factors)
    assert "consecutive_wet_days" in lb.unsupported_parameters
    assert lb.evidence_classification_summary["ESTABLISHED"]
    assert lb.evidence_classification_summary["PROVISIONAL"]
    assert "consecutive_wet_days" in lb.evidence_classification_summary["UNSUPPORTED"]

    # Early blight: no Open-Meteo-measurable ESTABLISHED weather cutoff -> caps at Moderate
    ctx_eb = WeatherContext(
        data_status="OK",
        period_start="2026-12-09",
        period_end="2026-12-22",
        temperature_c=26.0,
        relative_humidity_pct=92.0,
        precipitation_mm=50.0,
    )
    eb = assess_tomato_early_blight(growth_stage="Fruiting", weather=ctx_eb)
    assert eb.pathogen_scientific_name == "Alternaria solani"
    assert eb.risk_category == RiskCategory.MODERATE
    assert any("unmeasured" in f.lower() for f in eb.established_factors)
    assert any("[PROVISIONAL]" in f for f in eb.provisional_factors)

    # Soybean rust: rainfall is UNSUPPORTED and must NOT push risk from LOW to MODERATE/ELEVATED
    ctx_rust_dry_rh_huge_rain = WeatherContext(
        data_status="OK",
        period_start="2026-12-09",
        period_end="2026-12-22",
        temperature_c=22.0,
        relative_humidity_pct=60.0,
        precipitation_mm=200.0,  # UNSUPPORTED -> zero numerical weight!
    )
    rust = assess_soybean_rust(growth_stage="Pod fill R3", weather=ctx_rust_dry_rh_huge_rain)
    assert rust.pathogen_scientific_name == "Phakopsora pachyrhizi"
    assert rust.risk_category == RiskCategory.LOW
    assert "rainfall_precipitation" in rust.unsupported_parameters
    assert "consecutive_wet_days" in rust.unsupported_parameters


def test_unsupported_parameters_and_conflicting_evidence_documented():
    rules = load_disease_rules()
    assert rules["rules_version"] == "0.2.0-evidence-tiered"

    eb = assess_tomato_early_blight(growth_stage="Flowering", weather=WeatherContext(data_status="UNAVAILABLE"))
    lb = assess_tomato_late_blight(growth_stage="Flowering", weather=WeatherContext(data_status="UNAVAILABLE"))
    rust = assess_soybean_rust(growth_stage="Flowering", weather=WeatherContext(data_status="UNAVAILABLE"))
    ymv = assess_soybean_yellow_mosaic(growth_stage="Vegetative", weather=WeatherContext(data_status="UNAVAILABLE"))

    for res in (eb, lb, rust, ymv):
        assert res.risk_category == RiskCategory.INSUFFICIENT_DATA
        assert INSUFFICIENT_EVIDENCE_MSG in res.explanation
        assert len(res.conflicting_evidence_notes) >= 1
        assert len(res.unsupported_parameters) >= 1

    # Verify explicit MYMIV vs MYMV pathogen identification (not mungbean-blind reuse)
    assert "MYMIV" in ymv.pathogen_scientific_name
    assert "MYMV" in ymv.pathogen_scientific_name
    assert "Bemisia tabaci" in ymv.explanation
    assert "relative_humidity_threshold" in ymv.unsupported_parameters
    assert "leaf_wetness_duration" in ymv.unsupported_parameters

    # Verify weather alone (even >33 C + long dry spell) NEVER establishes YMD risk without vector observation
    hot_dry_spell = WeatherContext(
        data_status="OK",
        period_start="2026-08-01",
        period_end="2026-08-14",
        temperature_c=30.0,
        temp_max_c=36.0,
        days_tmax_gt_33c=8,
        max_consecutive_dry_days=9,
    )
    ymv_weather_only = assess_soybean_yellow_mosaic(growth_stage="V2", weather=hot_dry_spell)
    assert ymv_weather_only.risk_category == RiskCategory.INSUFFICIENT_DATA
    assert INSUFFICIENT_EVIDENCE_MSG in ymv_weather_only.explanation

    # Verify cross-source disagreement explicitly noted for Late blight & Early blight
    assert any("15–20" in note and "18–22" in note for note in lb.conflicting_evidence_notes)
    assert any("25–30" in note and "24–29" in note for note in eb.conflicting_evidence_notes)


def test_missing_consecutive_rh_returns_insufficient_data_for_late_blight():
    # Temperature alone without consecutive RH >= 90% hours must return Insufficient Data
    ctx_no_hourly = WeatherContext(
        data_status="PARTIAL",
        temperature_c=18.0,
        relative_humidity_pct=92.0,
        max_consecutive_hours_rh_gte_90_pct=None,
    )
    lb = assess_tomato_late_blight(growth_stage="Flowering", weather=ctx_no_hourly)
    assert lb.risk_category == RiskCategory.INSUFFICIENT_DATA
    assert INSUFFICIENT_EVIDENCE_MSG in lb.explanation


def test_weather_derived_indicators_for_evidence_rules(tmp_path: Path):
    db_file = tmp_path / "ev_weather.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    SessionLocal = sessionmaker(bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    # 3 days: 2 dry days + 1 wet day; 12 consecutive hours RH >= 90%
    daily_times = ["2026-12-20", "2026-12-21", "2026-12-22"]
    hourly_times = [f"{d}T{h:02d}:00" for d in daily_times for h in range(24)]
    hourly_rh = [70.0] * 10 + [92.0] * 12 + [75.0] * (72 - 22)
    payload = {
        "timezone": "UTC",
        "daily": {
            "time": daily_times,
            "temperature_2m_mean": [19.0, 20.0, 21.0],
            "temperature_2m_min": [14.0, 15.0, 16.0],
            "temperature_2m_max": [34.0, 35.0, 29.0],
            "relative_humidity_2m_mean": [85.0, 88.0, 80.0],
            "precipitation_sum": [0.0, 0.2, 5.0],
            "wind_speed_10m_max": [10.0, 11.0, 12.0],
        },
        "hourly": {
            "time": hourly_times,
            "temperature_2m": [20.0] * 72,
            "relative_humidity_2m": hourly_rh,
            "precipitation": [0.0] * 72,
            "wind_speed_10m": [10.0] * 72,
        },
    }

    mock_client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=payload)))
    from backend.models import CropReport, User, UserRole

    with SessionLocal() as db:
        u = User(full_name="F", email="f@e.com", password_hash="x", role=UserRole.FARMER)
        db.add(u)
        db.flush()
        r = CropReport(
            farmer_id=u.id,
            crop_name="Soybean",
            growth_stage="V2",
            symptom_description="Yellow mottling",
            latitude=22.7,
            longitude=75.8,
            created_at=datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc),
        )
        db.add(r)
        db.commit()

        rec = fetch_and_store_weather(db, r, http_client=mock_client, today_utc=date(2026, 12, 22))
        derived = rec.raw_payload["derived_indicators"]
        assert rec.leaf_wetness_hours is None
        assert derived["max_consecutive_hours_rh_gte_90_pct"] == 12
        assert derived["max_consecutive_dry_days"] == 2
        assert derived["days_tmax_gt_33c"] == 2

    mock_client.close()
    engine.dispose()


def test_api_returns_and_persists_evidence_metadata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "ev_api.db"
    monkeypatch.setenv("JWT_SECRET_KEY", "test-evidence-jwt-secret-key-0123456789abcdef")
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True)
    SessionLocal = sessionmaker(bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db

    def fake_fetch(db, report, *, force_refresh=False, **_kwargs):
        rec = WeatherRecord(
            crop_report_id=report.id,
            source="Open-Meteo (mocked)",
            data_status="OK",
            latitude=report.latitude,
            longitude=report.longitude,
            period_start=date(2026, 12, 9),
            period_end=date(2026, 12, 22),
            temperature_c=19.0,
            temp_max_c=25.0,
            relative_humidity_pct=91.0,
            precipitation_mm=8.0,
            leaf_wetness_hours=None,
            raw_payload={
                "derived_indicators": {
                    "hours_relative_humidity_gte_80_pct": 48,
                    "max_consecutive_hours_rh_gte_90_pct": 14,
                    "max_consecutive_dry_days": 2,
                    "days_tmax_gt_33c": 0,
                },
                "unavailable_variables": ["leaf_wetness_hours (not measured by Open-Meteo)"],
            },
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec

    monkeypatch.setattr("backend.routes.farmer_routes.fetch_and_store_weather", fake_fetch)

    with TestClient(app) as client:
        client.post(
            "/api/auth/register/farmer",
            json={
                "full_name": "Evidence Farmer",
                "email": "ev@example.com",
                "phone_number": "+919800000009",
                "password": STRONG_PASSWORD,
                "confirm_password": STRONG_PASSWORD,
            },
        )
        token = client.post(
            "/api/auth/login", json={"email": "ev@example.com", "password": STRONG_PASSWORD}
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        rep = client.post(
            "/api/farmer/reports",
            headers=headers,
            data={
                "crop_name": "Tomato",
                "growth_stage": "Fruiting",
                "latitude": "18.52",
                "longitude": "73.85",
                "symptom_description": "Water-soaked dark patches on lower leaves.",
            },
        ).json()

        resp = client.post(f"/api/farmer/reports/{rep['id']}/assess-risk", headers=headers)
        assert resp.status_code == 200
        items = {i["disease_name"]: i for i in resp.json()["environmental_risk_assessments"]}

        lb = items["Late blight"]
        assert lb["pathogen_scientific_name"] == "Phytophthora infestans"
        assert lb["environmental_risk_category"] == "Elevated"
        assert lb["threshold_status"] == "EVIDENCE_TIERED"
        assert lb["rules_version"] == "0.2.0-evidence-tiered"
        assert any("[ESTABLISHED]" in f for f in lb["established_factors"])
        assert any("[PROVISIONAL]" in f for f in lb["provisional_factors"])
        assert "consecutive_wet_days" in lb["unsupported_parameters"]
        assert len(lb["conflicting_evidence_notes"]) >= 1
        assert "ESTABLISHED" in lb["evidence_classification_summary"]

        # Verify persisted retrieval returns identical metadata
        get_resp = client.get(f"/api/farmer/reports/{rep['id']}/assessments", headers=headers)
        assert get_resp.status_code == 200
        get_items = {i["disease_name"]: i for i in get_resp.json()["environmental_risk_assessments"]}
        assert get_items["Late blight"]["pathogen_scientific_name"] == "Phytophthora infestans"
        assert "consecutive_wet_days" in get_items["Late blight"]["unsupported_parameters"]

    app.dependency_overrides.clear()
    engine.dispose()
