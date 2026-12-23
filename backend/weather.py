"""Open-Meteo weather client module.

Retrieves historical and recent weather observations for farm GPS coordinates
and persists them in the existing WeatherRecord model. Never fabricates missing
values and never treats relative humidity or precipitation as measured leaf wetness.
"""

import logging
import os
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import CropReport, WeatherRecord

logger = logging.getLogger(__name__)

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

DEFAULT_LOOKBACK_DAYS = 14
MAX_LOOKBACK_DAYS = 30
CACHE_TTL_HOURS = 6
HIGH_HUMIDITY_THRESHOLD_PCT = 80.0

DAILY_VARIABLES = [
    "temperature_2m_mean",
    "temperature_2m_min",
    "temperature_2m_max",
    "relative_humidity_2m_mean",
    "precipitation_sum",
    "wind_speed_10m_max",
]

HOURLY_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
]


def get_open_meteo_timeout() -> float:
    raw = os.getenv("OPEN_METEO_TIMEOUT_SECONDS", "10").strip()
    try:
        return max(float(raw), 1.0)
    except ValueError:
        return 10.0


def compute_weather_window(
    reference_date: date,
    symptoms_first_noticed: date | None = None,
    lookback_days: int = DEFAULT_LOOKBACK_DAYS,
    today_utc: date | None = None,
) -> tuple[date, date]:
    """Compute a bounded (start_date, end_date) weather retrieval window."""
    today = today_utc or datetime.now(timezone.utc).date()
    period_end = min(reference_date, today)
    default_start = period_end - timedelta(days=lookback_days - 1)

    if symptoms_first_noticed is not None and symptoms_first_noticed < default_start:
        # Include a few days prior to noticed symptoms, capped to MAX_LOOKBACK_DAYS
        earliest_wanted = symptoms_first_noticed - timedelta(days=3)
        min_allowed = period_end - timedelta(days=MAX_LOOKBACK_DAYS - 1)
        period_start = max(earliest_wanted, min_allowed)
    else:
        period_start = default_start

    if period_start > period_end:
        period_start = period_end
    return period_start, period_end


def _numeric_values(values: Any) -> list[float]:
    if not isinstance(values, list):
        return []
    result: list[float] = []
    for item in values:
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            result.append(float(item))
    return result


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def _summarize_open_meteo_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract honest summary statistics without inventing missing variables."""
    daily = payload.get("daily") or {}
    hourly = payload.get("hourly") or {}

    daily_temps = _numeric_values(daily.get("temperature_2m_mean"))
    daily_tmin = _numeric_values(daily.get("temperature_2m_min"))
    daily_tmax = _numeric_values(daily.get("temperature_2m_max"))
    daily_rh = _numeric_values(daily.get("relative_humidity_2m_mean"))
    daily_precip = _numeric_values(daily.get("precipitation_sum"))
    daily_wind = _numeric_values(daily.get("wind_speed_10m_max"))

    hourly_temps = _numeric_values(hourly.get("temperature_2m"))
    hourly_rh = _numeric_values(hourly.get("relative_humidity_2m"))
    hourly_precip = _numeric_values(hourly.get("precipitation"))
    hourly_wind = _numeric_values(hourly.get("wind_speed_10m"))

    temp_mean = _mean(daily_temps) if daily_temps else _mean(hourly_temps)
    temp_min = round(min(daily_tmin), 2) if daily_tmin else (
        round(min(hourly_temps), 2) if hourly_temps else None
    )
    temp_max = round(max(daily_tmax), 2) if daily_tmax else (
        round(max(hourly_temps), 2) if hourly_temps else None
    )
    rh_mean = _mean(daily_rh) if daily_rh else _mean(hourly_rh)
    precip_total = (
        round(sum(daily_precip), 2)
        if daily_precip
        else (round(sum(hourly_precip), 2) if hourly_precip else None)
    )
    wind_max = round(max(daily_wind), 2) if daily_wind else (
        round(max(hourly_wind), 2) if hourly_wind else None
    )

    # Indirect moisture indicators only — explicitly NOT measured leaf wetness
    high_rh_hours = (
        sum(1 for val in hourly_rh if val >= HIGH_HUMIDITY_THRESHOLD_PCT)
        if hourly_rh
        else None
    )

    # Longest consecutive hourly block with RH >= 90% (Wallin 1962 proxy reference)
    max_consec_rh_90: int | None = None
    raw_hourly_rh = hourly.get("relative_humidity_2m")
    if isinstance(raw_hourly_rh, list) and hourly_rh:
        best_run = 0
        current_run = 0
        for item in raw_hourly_rh:
            if isinstance(item, (int, float)) and not isinstance(item, bool) and float(item) >= 90.0:
                current_run += 1
                if current_run > best_run:
                    best_run = current_run
            else:
                current_run = 0
        max_consec_rh_90 = best_run

    # Longest consecutive dry spell (daily precipitation_sum < 1.0 mm) for MYMIV vector context
    max_consec_dry_days: int | None = None
    raw_daily_precip = daily.get("precipitation_sum")
    if isinstance(raw_daily_precip, list) and daily_precip:
        best_dry = 0
        current_dry = 0
        for item in raw_daily_precip:
            if isinstance(item, (int, float)) and not isinstance(item, bool) and float(item) < 1.0:
                current_dry += 1
                if current_dry > best_dry:
                    best_dry = current_dry
            else:
                current_dry = 0
        max_consec_dry_days = best_dry

    # Count of days with daily maximum temperature > 33 °C (Srivastava et al., 2021 MP context)
    days_tmax_gt_33c: int | None = (
        sum(1 for val in daily_tmax if val > 33.0) if daily_tmax else None
    )

    unavailable_variables: list[str] = ["leaf_wetness_hours (not measured by Open-Meteo)"]
    if temp_mean is None:
        unavailable_variables.append("temperature_c")
    if temp_min is None:
        unavailable_variables.append("temp_min_c")
    if temp_max is None:
        unavailable_variables.append("temp_max_c")
    if rh_mean is None:
        unavailable_variables.append("relative_humidity_pct")
    if precip_total is None:
        unavailable_variables.append("precipitation_mm")
    if wind_max is None:
        unavailable_variables.append("wind_speed_kmh")
    if high_rh_hours is None:
        unavailable_variables.append("hours_rh_gte_80pct_indirect")
    if max_consec_rh_90 is None:
        unavailable_variables.append("max_consecutive_hours_rh_gte_90_pct_indirect")
    if max_consec_dry_days is None:
        unavailable_variables.append("max_consecutive_dry_days")
    if days_tmax_gt_33c is None:
        unavailable_variables.append("days_tmax_gt_33c")

    core_available = [
        val is not None for val in (temp_mean, rh_mean, precip_total)
    ]
    if all(core_available):
        data_status = "OK"
    elif any(core_available):
        data_status = "PARTIAL"
    else:
        data_status = "UNAVAILABLE"

    dates_list = daily.get("time") or []
    actual_start = dates_list[0] if isinstance(dates_list, list) and dates_list else None
    actual_end = dates_list[-1] if isinstance(dates_list, list) and dates_list else None

    return {
        "data_status": data_status,
        "actual_start": actual_start,
        "actual_end": actual_end,
        "temperature_c": temp_mean,
        "temp_min_c": temp_min,
        "temp_max_c": temp_max,
        "relative_humidity_pct": rh_mean,
        "precipitation_mm": precip_total,
        "rainfall_mm": None,  # Open-Meteo summary uses precipitation_sum (not separate rain-only gauge)
        "wind_speed_kmh": wind_max,
        "leaf_wetness_hours": None,  # Never fabricate or equate to RH/precipitation
        "derived_indicators": {
            "hours_relative_humidity_gte_80_pct": high_rh_hours,
            "max_consecutive_hours_rh_gte_90_pct": max_consec_rh_90,
            "max_consecutive_dry_days": max_consec_dry_days,
            "days_tmax_gt_33c": days_tmax_gt_33c,
            "days_with_precipitation_gt_1mm": (
                sum(1 for val in daily_precip if val > 1.0) if daily_precip else None
            ),
            "note": (
                "Relative humidity duration indicators are indirect atmospheric moisture "
                "proxies only and must NOT be treated as measured leaf wetness duration."
            ),
        },
        "unavailable_variables": unavailable_variables,
        "daily_points_count": len(dates_list) if isinstance(dates_list, list) else 0,
        "hourly_points_count": len(hourly.get("time") or [])
        if isinstance(hourly.get("time"), list)
        else 0,
    }


def _find_cached_weather_record(
    db: Session,
    report: CropReport,
    period_start: date,
    period_end: date,
) -> WeatherRecord | None:
    """Reuse a recent OK/PARTIAL weather record matching coordinates and period."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=CACHE_TTL_HOURS)
    existing = db.scalar(
        select(WeatherRecord)
        .where(
            WeatherRecord.crop_report_id == report.id,
            WeatherRecord.latitude == report.latitude,
            WeatherRecord.longitude == report.longitude,
            WeatherRecord.period_start == period_start,
            WeatherRecord.period_end == period_end,
            WeatherRecord.data_status.in_(["OK", "PARTIAL"]),
        )
        .order_by(WeatherRecord.fetched_at.desc())
    )
    if existing is None:
        return None

    fetched_at = existing.fetched_at
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=timezone.utc)
    if fetched_at >= cutoff:
        return existing
    return None


def _select_endpoint(period_end: date, today_utc: date) -> tuple[str, str]:
    """Choose Open-Meteo Archive API for older windows, Forecast API for recent dates."""
    if period_end < today_utc - timedelta(days=5):
        return OPEN_METEO_ARCHIVE_URL, "Open-Meteo Historical Archive API"
    return OPEN_METEO_FORECAST_URL, "Open-Meteo Forecast/Recent Weather API"


def fetch_and_store_weather(
    db: Session,
    report: CropReport,
    *,
    force_refresh: bool = False,
    http_client: httpx.Client | None = None,
    today_utc: date | None = None,
) -> WeatherRecord:
    """Retrieve Open-Meteo weather observations for a CropReport and store a WeatherRecord.

    Returns an UNAVAILABLE WeatherRecord (without crashing) if coordinates are missing
    or if the external API times out or fails.
    """
    today = today_utc or datetime.now(timezone.utc).date()
    report_date = report.created_at.date() if report.created_at else today

    if report.latitude is None or report.longitude is None:
        record = WeatherRecord(
            crop_report_id=report.id,
            source="Open-Meteo",
            data_status="UNAVAILABLE",
            latitude=0.0,
            longitude=0.0,
            period_start=None,
            period_end=None,
            leaf_wetness_hours=None,
            raw_payload={
                "unavailable_variables": [
                    "temperature_c",
                    "relative_humidity_pct",
                    "precipitation_mm",
                    "wind_speed_kmh",
                    "leaf_wetness_hours (not measured by Open-Meteo)",
                ],
                "note": "No GPS coordinates were supplied with the crop report.",
            },
            error_message="Weather lookup skipped: GPS latitude and longitude were not provided.",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    period_start, period_end = compute_weather_window(
        reference_date=report_date,
        symptoms_first_noticed=report.symptoms_first_noticed,
        today_utc=today,
    )

    if not force_refresh:
        cached = _find_cached_weather_record(db, report, period_start, period_end)
        if cached is not None:
            return cached

    endpoint_url, source_label = _select_endpoint(period_end, today)
    params = {
        "latitude": report.latitude,
        "longitude": report.longitude,
        "start_date": period_start.isoformat(),
        "end_date": period_end.isoformat(),
        "daily": ",".join(DAILY_VARIABLES),
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "UTC",
        "wind_speed_unit": "kmh",
    }

    timeout = get_open_meteo_timeout()
    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=timeout)

    try:
        response = client.get(endpoint_url, params=params, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Unexpected non-object JSON response from Open-Meteo.")
    except httpx.TimeoutException as exc:
        logger.warning("Open-Meteo request timed out for report %s: %s", report.id, exc)
        record = WeatherRecord(
            crop_report_id=report.id,
            source=source_label,
            data_status="TIMEOUT",
            latitude=report.latitude,
            longitude=report.longitude,
            period_start=period_start,
            period_end=period_end,
            leaf_wetness_hours=None,
            raw_payload={
                "endpoint": endpoint_url,
                "unavailable_variables": [
                    "temperature_c",
                    "relative_humidity_pct",
                    "precipitation_mm",
                    "wind_speed_kmh",
                    "leaf_wetness_hours (not measured by Open-Meteo)",
                ],
            },
            error_message="Open-Meteo weather request timed out.",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Open-Meteo request failed for report %s: %s", report.id, exc)
        record = WeatherRecord(
            crop_report_id=report.id,
            source=source_label,
            data_status="ERROR",
            latitude=report.latitude,
            longitude=report.longitude,
            period_start=period_start,
            period_end=period_end,
            leaf_wetness_hours=None,
            raw_payload={
                "endpoint": endpoint_url,
                "unavailable_variables": [
                    "temperature_c",
                    "relative_humidity_pct",
                    "precipitation_mm",
                    "wind_speed_kmh",
                    "leaf_wetness_hours (not measured by Open-Meteo)",
                ],
            },
            error_message=f"Open-Meteo weather request failed: {exc}",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    finally:
        if owns_client:
            client.close()

    summary = _summarize_open_meteo_payload(payload)
    actual_start = (
        date.fromisoformat(summary["actual_start"])
        if summary["actual_start"]
        else period_start
    )
    actual_end = (
        date.fromisoformat(summary["actual_end"])
        if summary["actual_end"]
        else period_end
    )

    stored_payload = {
        "endpoint": endpoint_url,
        "requested_period": {
            "start_date": period_start.isoformat(),
            "end_date": period_end.isoformat(),
        },
        "retrieved_period": {
            "start_date": actual_start.isoformat(),
            "end_date": actual_end.isoformat(),
        },
        "derived_indicators": summary["derived_indicators"],
        "unavailable_variables": summary["unavailable_variables"],
        "daily_points_count": summary["daily_points_count"],
        "hourly_points_count": summary["hourly_points_count"],
        "timezone": payload.get("timezone", "UTC"),
        "elevation_m": payload.get("elevation"),
    }

    error_msg = None
    if summary["data_status"] == "UNAVAILABLE":
        error_msg = "Open-Meteo returned no usable weather observations for the requested period."
    elif summary["data_status"] == "PARTIAL":
        error_msg = "Open-Meteo returned partial weather observations; some core variables are missing."

    record = WeatherRecord(
        crop_report_id=report.id,
        source=source_label,
        data_status=summary["data_status"],
        latitude=report.latitude,
        longitude=report.longitude,
        period_start=actual_start,
        period_end=actual_end,
        temperature_c=summary["temperature_c"],
        temp_min_c=summary["temp_min_c"],
        temp_max_c=summary["temp_max_c"],
        relative_humidity_pct=summary["relative_humidity_pct"],
        rainfall_mm=summary["rainfall_mm"],
        precipitation_mm=summary["precipitation_mm"],
        wind_speed_kmh=summary["wind_speed_kmh"],
        leaf_wetness_hours=None,
        raw_payload=stored_payload,
        error_message=error_msg,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record
