import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import app
from backend.models import CropReport, RiskAssessment, RiskCategory, User, UserRole, WeatherRecord
from backend.risk_engine import (
    UnsupportedCropError,
    WeatherContext,
    assess_crop_disease_risks,
    assess_soybean_rust,
    assess_soybean_yellow_mosaic,
    assess_tomato_early_blight,
    assess_tomato_late_blight,
)
from backend.scripts.create_admin import create_admin_user
from backend.weather import (
    OPEN_METEO_ARCHIVE_URL,
    OPEN_METEO_FORECAST_URL,
    compute_weather_window,
    fetch_and_store_weather,
)

STRONG_PASSWORD = "FieldGuard@2026"
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _make_open_meteo_payload(
    start: date,
    days: int = 3,
    temp: float = 24.0,
    rh: float = 82.0,
    precip: float = 6.0,
    wind: float = 14.0,
) -> dict:
    daily_times = [(start + timedelta(days=i)).isoformat() for i in range(days)]
    hourly_times = [f"{d}T{h:02d}:00" for d in daily_times for h in range(24)]
    return {
        "timezone": "UTC",
        "elevation": 560.0,
        "daily": {
            "time": daily_times,
            "temperature_2m_mean": [temp] * days,
            "temperature_2m_min": [temp - 4.0] * days,
            "temperature_2m_max": [temp + 4.0] * days,
            "relative_humidity_2m_mean": [rh] * days,
            "precipitation_sum": [precip] * days,
            "wind_speed_10m_max": [wind] * days,
        },
        "hourly": {
            "time": hourly_times,
            "temperature_2m": [temp] * len(hourly_times),
            "relative_humidity_2m": [rh] * len(hourly_times),
            "precipitation": [round(precip / 24.0, 2)] * len(hourly_times),
            "wind_speed_10m": [wind] * len(hourly_times),
        },
    }


@pytest.fixture()
def phase3_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "phase3_test.db"
    crop_dir = tmp_path / "crop_images"
    docs_dir = tmp_path / "specialist_docs"
    crop_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("JWT_SECRET_KEY", "test-phase3-super-strong-secret-key-0123456789abcdef")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("CROP_IMAGES_DIR", str(crop_dir))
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

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db

    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": SessionLocal,
            "crop_dir": crop_dir,
        }

    app.dependency_overrides.clear()
    engine.dispose()


def _create_farmer_token(client: TestClient, email: str) -> str:
    reg = client.post(
        "/api/auth/register/farmer",
        json={
            "full_name": "Test Farmer",
            "email": email,
            "phone_number": "+919800000001",
            "password": STRONG_PASSWORD,
            "confirm_password": STRONG_PASSWORD,
        },
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": STRONG_PASSWORD},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. Farmer Report Management Tests
# ---------------------------------------------------------------------------


def test_farmer_report_submission_and_ownership(phase3_env):
    client = phase3_env["client"]
    crop_dir: Path = phase3_env["crop_dir"]

    f1_token = _create_farmer_token(client, "farmer1@example.com")
    f2_token = _create_farmer_token(client, "farmer2@example.com")

    today = datetime.now(timezone.utc).date()
    sowing = today - timedelta(days=45)
    noticed = today - timedelta(days=4)

    resp = client.post(
        "/api/farmer/reports",
        headers=_headers(f1_token),
        data={
            "crop_name": "tomato",
            "crop_variety": "Arka Rakshak",
            "sowing_date": sowing.isoformat(),
            "crop_age_confirmed": "true",
            "growth_stage": "Flowering",
            "soil_type": "Black cotton",
            "latitude": "18.5204",
            "longitude": "73.8567",
            "location_label": "Near Baramati",
            "district": "Pune",
            "state": "Maharashtra",
            "symptom_description": "Dark concentric spots on older lower leaves.",
            "symptoms_first_noticed": noticed.isoformat(),
            "pest_observations": "No insects visible",
            "additional_observations": "Morning dew observed.",
        },
        files={"image": ("leaf_photo.png", VALID_PNG_BYTES, "image/png")},
    )
    assert resp.status_code == 201
    body = resp.json()
    report_id = body["id"]
    assert body["crop_name"] == "Tomato"
    assert body["crop_age_days"] == 45
    assert body["crop_age_confirmed"] is True
    assert body["district"] == "Pune"
    assert body["state"] == "Maharashtra"
    assert "image_path" not in body
    assert body["image_evidence"]["has_image"] is True
    assert body["image_evidence"]["analysis_status"] == "NOT_ANALYZED_IN_PHASE_3"
    assert body["image_evidence"]["download_endpoint"] == f"/api/farmer/reports/{report_id}/image"

    # Stored with UUID filename, not original filename
    stored = list(crop_dir.iterdir())
    assert len(stored) == 1
    assert stored[0].name != "leaf_photo.png"

    # Listing isolates reports per farmer
    f1_list = client.get("/api/farmer/reports", headers=_headers(f1_token))
    assert f1_list.status_code == 200
    assert len(f1_list.json()) == 1

    f2_list = client.get("/api/farmer/reports", headers=_headers(f2_token))
    assert f2_list.status_code == 200
    assert f2_list.json() == []

    # Farmer 1 can fetch report & private image
    assert client.get(f"/api/farmer/reports/{report_id}", headers=_headers(f1_token)).status_code == 200
    img_resp = client.get(f"/api/farmer/reports/{report_id}/image", headers=_headers(f1_token))
    assert img_resp.status_code == 200
    assert img_resp.content == VALID_PNG_BYTES
    assert img_resp.headers["x-content-type-options"] == "nosniff"

    # Farmer 2 is denied access to Farmer 1's report and image
    assert client.get(f"/api/farmer/reports/{report_id}", headers=_headers(f2_token)).status_code == 403
    assert client.get(f"/api/farmer/reports/{report_id}/image", headers=_headers(f2_token)).status_code == 403


def test_farmer_report_validation_errors(phase3_env):
    client = phase3_env["client"]
    crop_dir: Path = phase3_env["crop_dir"]
    token = _create_farmer_token(client, "val@example.com")
    today = datetime.now(timezone.utc).date()

    base = {
        "crop_name": "Tomato",
        "growth_stage": "Vegetative",
        "symptom_description": "Yellowing observed along leaf margins.",
    }

    # Invalid crop type
    r = client.post("/api/farmer/reports", headers=_headers(token), data={**base, "crop_name": "Wheat"})
    assert r.status_code == 422

    # Invalid GPS coordinates
    assert (
        client.post("/api/farmer/reports", headers=_headers(token), data={**base, "latitude": "95.0", "longitude": "73.0"}).status_code
        == 422
    )
    assert (
        client.post("/api/farmer/reports", headers=_headers(token), data={**base, "latitude": "18.5", "longitude": "190.0"}).status_code
        == 422
    )
    assert (
        client.post("/api/farmer/reports", headers=_headers(token), data={**base, "latitude": "18.5"}).status_code
        == 422
    )

    # Invalid dates
    assert (
        client.post("/api/farmer/reports", headers=_headers(token), data={**base, "sowing_date": "not-a-date"}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/farmer/reports",
            headers=_headers(token),
            data={**base, "sowing_date": (today + timedelta(days=5)).isoformat()},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/farmer/reports",
            headers=_headers(token),
            data={
                **base,
                "sowing_date": (today - timedelta(days=10)).isoformat(),
                "symptoms_first_noticed": (today - timedelta(days=20)).isoformat(),
            },
        ).status_code
        == 422
    )

    # Reject PDF for crop image upload
    bad_type = client.post(
        "/api/farmer/reports",
        headers=_headers(token),
        data=base,
        files={"image": ("doc.pdf", VALID_PDF_BYTES, "application/pdf")},
    )
    assert bad_type.status_code == 400

    # Reject spoofed PNG magic bytes
    spoof = client.post(
        "/api/farmer/reports",
        headers=_headers(token),
        data=base,
        files={"image": ("fake.png", b"not-a-real-png", "image/png")},
    )
    assert spoof.status_code == 400

    # Reject oversized image (> 1 MB in test env)
    oversized = client.post(
        "/api/farmer/reports",
        headers=_headers(token),
        data=base,
        files={"image": ("big.png", VALID_PNG_BYTES + (b"X" * (1024 * 1024 + 100)), "image/png")},
    )
    assert oversized.status_code == 413
    assert list(crop_dir.iterdir()) == []


# ---------------------------------------------------------------------------
# 2. Weather Integration Tests (Mocked Open-Meteo — no live calls)
# ---------------------------------------------------------------------------


def test_weather_date_window_computation():
    today = date(2026, 12, 22)
    start, end = compute_weather_window(today, today_utc=today)
    assert (end - start).days == 13
    assert end == today

    # Earlier symptoms extend window, capped at 30 days
    very_old = today - timedelta(days=60)
    start2, end2 = compute_weather_window(today, symptoms_first_noticed=very_old, today_utc=today)
    assert (end2 - start2).days == 29
    assert end2 == today

    # Future reference date capped at today
    start3, end3 = compute_weather_window(today + timedelta(days=5), today_utc=today)
    assert end3 == today
    assert start3 <= end3


def test_weather_fetch_success_archive_and_caching(phase3_env):
    calls: list[str] = []
    today = date(2026, 12, 22)

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        start = date.fromisoformat(request.url.params["start_date"])
        return httpx.Response(200, json=_make_open_meteo_payload(start, days=14, temp=23.5, rh=81.0, precip=4.0))

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))

    with phase3_env["session_factory"]() as db:
        farmer = User(
            full_name="W Farmer",
            email="wf@example.com",
            password_hash="hash",
            role=UserRole.FARMER,
        )
        db.add(farmer)
        db.flush()

        recent_report = CropReport(
            farmer_id=farmer.id,
            crop_name="Tomato",
            growth_stage="Flowering",
            symptom_description="Leaf spots",
            latitude=18.52,
            longitude=73.85,
            created_at=datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc),
        )
        old_report = CropReport(
            farmer_id=farmer.id,
            crop_name="Soybean",
            growth_stage="Pod fill",
            symptom_description="Rust pustules",
            latitude=19.0,
            longitude=74.0,
            created_at=datetime(2026, 10, 1, 8, 0, tzinfo=timezone.utc),
        )
        db.add_all([recent_report, old_report])
        db.commit()

        rec1 = fetch_and_store_weather(db, recent_report, http_client=mock_client, today_utc=today)
        assert rec1.data_status == "OK"
        assert rec1.leaf_wetness_hours is None  # Never fabricated
        assert rec1.precipitation_mm == 56.0
        assert rec1.wind_speed_kmh == 14.0
        assert rec1.raw_payload["derived_indicators"]["hours_relative_humidity_gte_80_pct"] == 14 * 24
        assert OPEN_METEO_FORECAST_URL in calls[0]

        # Second call reuses cached WeatherRecord (no duplicate API request)
        rec1_cached = fetch_and_store_weather(db, recent_report, http_client=mock_client, today_utc=today)
        assert rec1_cached.id == rec1.id
        assert len(calls) == 1

        # Older historical report uses Archive API
        rec_old = fetch_and_store_weather(db, old_report, http_client=mock_client, today_utc=today)
        assert rec_old.data_status == "OK"
        assert len(calls) == 2
        assert OPEN_METEO_ARCHIVE_URL in calls[1]

    mock_client.close()


def test_weather_failure_timeout_and_partial_data(phase3_env):
    today = date(2026, 12, 22)

    with phase3_env["session_factory"]() as db:
        farmer = User(full_name="Err Farmer", email="errf@example.com", password_hash="h", role=UserRole.FARMER)
        db.add(farmer)
        db.flush()
        report = CropReport(
            farmer_id=farmer.id,
            crop_name="Tomato",
            growth_stage="Fruiting",
            symptom_description="Lesions on stems.",
            latitude=18.5,
            longitude=73.8,
        )
        db.add(report)
        db.commit()

        # HTTP 500 failure
        err_client = httpx.Client(
            transport=httpx.MockTransport(lambda req: httpx.Response(500, json={"error": True}))
        )
        rec_err = fetch_and_store_weather(db, report, force_refresh=True, http_client=err_client, today_utc=today)
        assert rec_err.data_status == "ERROR"
        assert rec_err.temperature_c is None
        err_client.close()

        # Timeout
        def raise_timeout(_req):
            raise httpx.ReadTimeout("timed out")

        timeout_client = httpx.Client(transport=httpx.MockTransport(raise_timeout))
        rec_to = fetch_and_store_weather(db, report, force_refresh=True, http_client=timeout_client, today_utc=today)
        assert rec_to.data_status == "TIMEOUT"
        timeout_client.close()

        # Partial payload (only temperature available)
        partial_payload = {
            "daily": {
                "time": ["2026-12-20", "2026-12-21"],
                "temperature_2m_mean": [22.0, 23.0],
                "relative_humidity_2m_mean": [None, None],
                "precipitation_sum": [None, None],
            },
            "hourly": {"time": [], "relative_humidity_2m": []},
        }
        part_client = httpx.Client(
            transport=httpx.MockTransport(lambda req: httpx.Response(200, json=partial_payload))
        )
        rec_part = fetch_and_store_weather(db, report, force_refresh=True, http_client=part_client, today_utc=today)
        assert rec_part.data_status == "PARTIAL"
        assert rec_part.temperature_c == 22.5
        assert rec_part.relative_humidity_pct is None
        assert "relative_humidity_pct" in rec_part.raw_payload["unavailable_variables"]
        part_client.close()


# ---------------------------------------------------------------------------
# 3. Rule-Based Disease Risk Engine Tests
# ---------------------------------------------------------------------------


def test_risk_engine_all_four_diseases_and_edge_cases():
    warm_humid = WeatherContext(
        data_status="OK",
        period_start="2026-12-09",
        period_end="2026-12-22",
        temperature_c=25.0,
        temp_max_c=34.0,
        relative_humidity_pct=92.0,
        precipitation_mm=18.0,
        max_consecutive_hours_rh_gte_90_pct=14,
        max_consecutive_dry_days=6,
        days_tmax_gt_33c=3,
    )
    cool_humid = WeatherContext(
        data_status="OK",
        period_start="2026-12-09",
        period_end="2026-12-22",
        temperature_c=18.0,
        temp_max_c=24.0,
        relative_humidity_pct=92.0,
        precipitation_mm=24.0,
        max_consecutive_hours_rh_gte_90_pct=14,
        max_consecutive_dry_days=1,
        days_tmax_gt_33c=0,
    )
    hot_dry = WeatherContext(
        data_status="OK",
        period_start="2026-12-09",
        period_end="2026-12-22",
        temperature_c=36.0,
        temp_max_c=40.0,
        relative_humidity_pct=35.0,
        precipitation_mm=0.0,
        max_consecutive_hours_rh_gte_90_pct=0,
        max_consecutive_dry_days=14,
        days_tmax_gt_33c=14,
    )

    # Tomato Early Blight — capped at Moderate because leaf wetness is unmeasured & temp/RH are provisional
    eb_mod = assess_tomato_early_blight(growth_stage="Flowering", weather=warm_humid)
    assert eb_mod.risk_category == RiskCategory.MODERATE
    assert any("leaf wetness" in m.lower() for m in eb_mod.missing_information)
    eb_low = assess_tomato_early_blight(growth_stage="Seedling", weather=hot_dry)
    assert eb_low.risk_category == RiskCategory.LOW

    # Tomato Late Blight — Elevated when ESTABLISHED cool optimum + PROVISIONAL RH>=90% >=10h
    lb_high = assess_tomato_late_blight(growth_stage="Fruiting", weather=cool_humid)
    assert lb_high.risk_category == RiskCategory.ELEVATED
    assert "not measured leaf wetness" in json.dumps(lb_high.provisional_factors).lower()
    lb_low = assess_tomato_late_blight(growth_stage="Mature", weather=hot_dry)
    assert lb_low.risk_category == RiskCategory.LOW

    # Soybean Yellow Mosaic Disease — missing vector info MUST return Insufficient Data
    ymv_missing = assess_soybean_yellow_mosaic(growth_stage="Vegetative", weather=warm_humid)
    assert ymv_missing.risk_category == RiskCategory.INSUFFICIENT_DATA
    assert "insufficient scientific evidence" in ymv_missing.explanation.lower()

    ymv_pos = assess_soybean_yellow_mosaic(
        growth_stage="Vegetative V2",
        weather=warm_humid,
        whitefly_observed=True,
    )
    assert ymv_pos.risk_category == RiskCategory.ELEVATED

    ymv_text = assess_soybean_yellow_mosaic(
        growth_stage="Vegetative",
        weather=cool_humid,
        pest_observations="Saw several whiteflies on leaf undersides.",
    )
    assert ymv_text.risk_category == RiskCategory.MODERATE

    ymv_neg = assess_soybean_yellow_mosaic(
        growth_stage="Vegetative",
        weather=warm_humid,
        whitefly_observed=False,
    )
    assert ymv_neg.risk_category == RiskCategory.LOW

    # Soybean Rust — capped at Moderate because ESTABLISHED dew duration (6-12h) is unmeasured
    rust_mod = assess_soybean_rust(growth_stage="Pod fill R3", weather=cool_humid)
    assert rust_mod.risk_category == RiskCategory.MODERATE
    rust_low = assess_soybean_rust(growth_stage="Emergence", weather=hot_dry)
    assert rust_low.risk_category == RiskCategory.LOW

    # Missing weather -> Insufficient Data for fungal disease
    no_weather = WeatherContext(data_status="UNAVAILABLE")
    assert assess_tomato_early_blight(growth_stage="Flowering", weather=no_weather).risk_category == RiskCategory.INSUFFICIENT_DATA

    # Only 1 core weather variable -> Insufficient Data
    one_metric = WeatherContext(data_status="PARTIAL", temperature_c=24.0)
    assert assess_soybean_rust(growth_stage="Flowering", weather=one_metric).risk_category == RiskCategory.INSUFFICIENT_DATA

    # Unsupported crop / disease
    with pytest.raises(UnsupportedCropError):
        assess_crop_disease_risks(crop_name="Sugarcane", growth_stage="Tillering", weather=warm_humid)
    with pytest.raises(UnsupportedCropError):
        assess_crop_disease_risks(
            crop_name="Tomato",
            growth_stage="Flowering",
            weather=warm_humid,
            disease_name="Soybean rust",
        )


# ---------------------------------------------------------------------------
# 4. Risk Assessment API Tests
# ---------------------------------------------------------------------------


def test_risk_assessment_api_storage_and_access_control(phase3_env, monkeypatch: pytest.MonkeyPatch):
    client = phase3_env["client"]
    f1_token = _create_farmer_token(client, "assess1@example.com")
    f2_token = _create_farmer_token(client, "assess2@example.com")

    with phase3_env["session_factory"]() as db:
        create_admin_user(db, full_name="Admin User", email="adm3@example.com", password=STRONG_PASSWORD)
    admin_token = client.post(
        "/api/auth/login", json={"email": "adm3@example.com", "password": STRONG_PASSWORD}
    ).json()["access_token"]

    # Create Tomato report with GPS and image
    create_resp = client.post(
        "/api/farmer/reports",
        headers=_headers(f1_token),
        data={
            "crop_name": "Tomato",
            "growth_stage": "Flowering",
            "latitude": "18.5204",
            "longitude": "73.8567",
            "symptom_description": "Brown spots appearing on lower tomato leaves.",
        },
        files={"image": ("tomato.png", VALID_PNG_BYTES, "image/png")},
    )
    assert create_resp.status_code == 201
    report_id = create_resp.json()["id"]

    # Stub fetch_and_store_weather to avoid live network calls
    def fake_fetch(db, report, *, force_refresh=False, **_kwargs):
        rec = WeatherRecord(
            crop_report_id=report.id,
            source="Open-Meteo (mocked)",
            data_status="OK",
            latitude=report.latitude,
            longitude=report.longitude,
            period_start=date(2026, 12, 9),
            period_end=date(2026, 12, 22),
            temperature_c=23.0,
            relative_humidity_pct=76.0,
            precipitation_mm=16.0,
            wind_speed_kmh=12.0,
            leaf_wetness_hours=None,
            raw_payload={
                "derived_indicators": {
                    "hours_relative_humidity_gte_80_pct": 28,
                    "note": "Indirect indicator only.",
                },
                "unavailable_variables": ["leaf_wetness_hours (not measured by Open-Meteo)"],
            },
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec

    monkeypatch.setattr("backend.routes.farmer_routes.fetch_and_store_weather", fake_fetch)

    # Unauthorized / wrong role / wrong owner
    assert client.post(f"/api/farmer/reports/{report_id}/assess-risk").status_code == 401
    assert (
        client.post(f"/api/farmer/reports/{report_id}/assess-risk", headers=_headers(admin_token)).status_code
        == 403
    )
    assert (
        client.post(f"/api/farmer/reports/{report_id}/assess-risk", headers=_headers(f2_token)).status_code
        == 403
    )
    assert (
        client.get(f"/api/farmer/reports/{report_id}/assessments", headers=_headers(f2_token)).status_code
        == 403
    )

    # Successful assessment
    assess_resp = client.post(
        f"/api/farmer/reports/{report_id}/assess-risk",
        headers=_headers(f1_token),
    )
    assert assess_resp.status_code == 200
    data = assess_resp.json()
    assert data["report_id"] == report_id
    assert data["farmer_reported_symptoms"]["crop_name"] == "Tomato"
    assert data["image_evidence"]["analysis_status"] == "NOT_ANALYZED_IN_PHASE_3"
    assert data["weather_observations"]["data_status"] == "OK"
    assert data["weather_observations"]["leaf_wetness_hours"] is None
    assert len(data["environmental_risk_assessments"]) == 2
    diseases = {item["disease_name"] for item in data["environmental_risk_assessments"]}
    assert diseases == {"Early blight", "Late blight"}

    # Verify DB persistence & retrieval endpoint
    with phase3_env["session_factory"]() as db:
        assert len(db.scalars(select(WeatherRecord).where(WeatherRecord.crop_report_id == report_id)).all()) == 1
        assert len(db.scalars(select(RiskAssessment).where(RiskAssessment.crop_report_id == report_id)).all()) == 2

    get_resp = client.get(f"/api/farmer/reports/{report_id}/assessments", headers=_headers(f1_token))
    assert get_resp.status_code == 200
    assert len(get_resp.json()["environmental_risk_assessments"]) == 2
