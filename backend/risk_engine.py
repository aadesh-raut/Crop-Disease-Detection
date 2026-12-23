"""Evidence-tiered, rule-based environmental disease risk engine.

This module is completely independent of Google Gemini and any computer vision
model. Every parameter is explicitly classified using `disease_evidence.json`
as ESTABLISHED, PROVISIONAL, or UNSUPPORTED:

- ESTABLISHED parameters are grounded directly in reliable sources.
- PROVISIONAL parameters have partial/regional evidence and are reported
  separately from ESTABLISHED parameters.
- UNSUPPORTED parameters receive ZERO numerical scoring weight.

Outputs evaluate ONLY environmental suitability — never actual disease
occurrence, calibrated probabilities, or confirmed diagnosis.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.models import RiskCategory

CONFIG_DIR = Path(__file__).resolve().parent / "config"
RULES_FILE_PATH = CONFIG_DIR / "disease_rules.json"
EVIDENCE_FILE_PATH = CONFIG_DIR / "disease_evidence.json"

INSUFFICIENT_EVIDENCE_MSG = (
    "Insufficient scientific evidence for a reliable environmental risk assessment."
)


class UnsupportedCropError(ValueError):
    """Raised when a crop or crop-disease combination has no configured rules."""


@dataclass
class WeatherContext:
    data_status: str = "UNAVAILABLE"
    period_start: str | None = None
    period_end: str | None = None
    temperature_c: float | None = None
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    relative_humidity_pct: float | None = None
    precipitation_mm: float | None = None
    wind_speed_kmh: float | None = None
    leaf_wetness_hours: float | None = None
    high_humidity_hours_indirect: int | None = None
    max_consecutive_hours_rh_gte_90_pct: int | None = None
    max_consecutive_dry_days: int | None = None
    days_tmax_gt_33c: int | None = None
    days_with_precipitation_gt_1mm: int | None = None
    source: str | None = None

    @property
    def data_period_label(self) -> str | None:
        if self.period_start and self.period_end:
            return f"{self.period_start} to {self.period_end}"
        return None


@dataclass
class DiseaseRiskResult:
    crop_name: str
    disease_name: str
    pathogen_scientific_name: str
    risk_category: RiskCategory
    factors_increasing_risk: list[str] = field(default_factory=list)
    factors_reducing_risk: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    established_factors: list[str] = field(default_factory=list)
    provisional_factors: list[str] = field(default_factory=list)
    unsupported_parameters: list[str] = field(default_factory=list)
    conflicting_evidence_notes: list[str] = field(default_factory=list)
    evidence_classification_summary: dict[str, list[str]] = field(default_factory=dict)
    weather_period_assessed: str | None = None
    explanation: str = ""
    limitations: str = ""
    threshold_status: str = "EVIDENCE_TIERED"
    rules_version: str = "0.2.0-evidence-tiered"


def load_disease_rules(rules_path: Path | None = None) -> dict[str, Any]:
    """Load configurable evidence-tiered disease rules from JSON."""
    path = rules_path or RULES_FILE_PATH
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_disease_evidence(evidence_path: Path | None = None) -> dict[str, Any]:
    """Load documented scientific citations and evidence tiers from JSON."""
    path = evidence_path or EVIDENCE_FILE_PATH
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def get_evidence_entries_for_disease(
    crop_name: str,
    disease_name: str,
    evidence: dict[str, Any] | None = None,
) -> dict[str, list[str]]:
    """Return parameter names grouped by ESTABLISHED / PROVISIONAL / UNSUPPORTED."""
    ev = evidence or load_disease_evidence()
    grouped: dict[str, list[str]] = {
        "ESTABLISHED": [],
        "PROVISIONAL": [],
        "UNSUPPORTED": [],
    }
    for entry in ev.get("entries", []):
        if (
            entry.get("crop_name", "").lower() == crop_name.lower()
            and entry.get("disease_name", "").lower() == disease_name.lower()
        ):
            tier = entry.get("evidence_classification", "UNSUPPORTED").upper()
            if tier in grouped:
                grouped[tier].append(entry["parameter_name"])
    return grouped


def _normalize_crop_name(crop_name: str, rules: dict[str, Any]) -> str:
    cleaned = crop_name.strip().lower()
    for supported in rules.get("supported_crops", {}):
        if supported.lower() == cleaned:
            return supported
    raise UnsupportedCropError(
        f"Unsupported crop '{crop_name}'. Supported crops: "
        f"{', '.join(rules.get('supported_crops', {}).keys())}."
    )


def _growth_stage_matches(growth_stage: str | None, keywords: list[str]) -> bool:
    if not growth_stage:
        return False
    lowered = growth_stage.lower()
    return any(kw.lower() in lowered for kw in keywords)


def _build_limitations(base_disclaimer: str, disease_rule: dict[str, Any]) -> str:
    parts = [
        base_disclaimer,
        (
            "Distinction: this output reflects weather/context suitability only — "
            "NOT actual disease occurrence, NOT farmer-reported symptoms, NOT image-based "
            "AI observations, and NOT a specialist-confirmed diagnosis."
        ),
    ]
    if disease_rule.get("unsupported_parameters"):
        parts.append(
            "Unsupported parameters excluded from numerical scoring: "
            + ", ".join(disease_rule["unsupported_parameters"])
            + "."
        )
    return " ".join(parts)


def assess_tomato_early_blight(
    *,
    growth_stage: str | None,
    weather: WeatherContext,
    rules: dict[str, Any] | None = None,
    evidence: dict[str, Any] | None = None,
) -> DiseaseRiskResult:
    """Assess Tomato Early Blight (Alternaria solani) with strict evidence separation."""
    cfg = rules or load_disease_rules()
    ev = evidence or load_disease_evidence()
    d_rule = cfg["supported_crops"]["Tomato"]["diseases"]["Early blight"]
    ev_summary = get_evidence_entries_for_disease("Tomato", "Early blight", ev)
    est = d_rule["established_parameters"]
    prov = d_rule["provisional_parameters"]
    unsupported = list(d_rule.get("unsupported_parameters", []))
    conflicts = list(d_rule.get("conflicting_evidence", []))

    increasing: list[str] = []
    reducing: list[str] = []
    established_notes: list[str] = []
    provisional_notes: list[str] = []
    missing: list[str] = [
        "Leaf wetness duration (ESTABLISHED requirement: 3–12 h free moisture; NOT measured by Open-Meteo)",
        "Pathogen inoculum survival/presence in crop debris or seed (ESTABLISHED factor; unmeasured)",
    ]

    if weather.data_status not in {"OK", "PARTIAL"}:
        missing.insert(0, f"Weather observations unavailable (status: {weather.data_status})")
        return DiseaseRiskResult(
            crop_name="Tomato",
            disease_name="Early blight",
            pathogen_scientific_name=d_rule["pathogen_scientific_name"],
            risk_category=RiskCategory.INSUFFICIENT_DATA,
            missing_information=missing,
            unsupported_parameters=unsupported,
            conflicting_evidence_notes=conflicts,
            evidence_classification_summary=ev_summary,
            weather_period_assessed=weather.data_period_label,
            explanation=f"{INSUFFICIENT_EVIDENCE_MSG} Weather observations are unavailable for Alternaria solani assessment.",
            limitations=_build_limitations(cfg.get("disclaimer", ""), d_rule),
            rules_version=cfg.get("rules_version", "0.2.0-evidence-tiered"),
        )

    # Note: Alternaria solani has NO Open-Meteo-measurable ESTABLISHED weather cutoff
    # (leaf wetness duration & inoculum are established but unmeasured). Only PROVISIONAL
    # temperature/RH thresholds are measurable here — handled honestly and NEVER promoted to ESTABLISHED!
    prov_favourable = 0
    prov_unfavourable = 0
    measured_prov_metrics = 0

    if weather.temperature_c is not None:
        measured_prov_metrics += 1
        t_cfg = prov["temperature_favourable_range"]
        if t_cfg["min_c"] <= weather.temperature_c <= t_cfg["max_c"]:
            msg = (
                f"[PROVISIONAL] Mean temperature ({weather.temperature_c:.1f} °C) falls within "
                f"literature-synthesized range ({t_cfg['min_c']:.0f}–{t_cfg['max_c']:.0f} °C; "
                f"optimum ~{t_cfg['optimum_c']:.0f} °C)."
            )
            increasing.append(msg)
            provisional_notes.append(msg)
            prov_favourable += 1
        else:
            msg = (
                f"[PROVISIONAL] Mean temperature ({weather.temperature_c:.1f} °C) is outside "
                f"the synthesized favourable range ({t_cfg['min_c']:.0f}–{t_cfg['max_c']:.0f} °C)."
            )
            reducing.append(msg)
            provisional_notes.append(msg)
            prov_unfavourable += 1
    else:
        missing.append("Mean air temperature (temperature_c)")

    if weather.relative_humidity_pct is not None:
        measured_prov_metrics += 1
        rh_min = prov["relative_humidity_high"]["min_pct"]
        if weather.relative_humidity_pct >= rh_min:
            msg = (
                f"[PROVISIONAL] Mean relative humidity ({weather.relative_humidity_pct:.1f}%) "
                f"meets high-humidity threshold (≥ {rh_min:.0f}%). Indirect atmospheric moisture "
                "indicator only — NOT measured leaf wetness."
            )
            increasing.append(msg)
            provisional_notes.append(msg)
            prov_favourable += 1
        else:
            msg = (
                f"[PROVISIONAL] Mean relative humidity ({weather.relative_humidity_pct:.1f}%) is "
                f"below {rh_min:.0f}% (sporulation/germination peak range in controlled studies)."
            )
            reducing.append(msg)
            provisional_notes.append(msg)
            prov_unfavourable += 1
    else:
        missing.append("Mean relative humidity (relative_humidity_pct)")

    # Rainfall is qualitative PROVISIONAL context only (no fabricated 14-day mm threshold)
    if weather.precipitation_mm is not None:
        note = (
            f"[PROVISIONAL - qualitative only] Total precipitation recorded: "
            f"{weather.precipitation_mm:.1f} mm (no validated cumulative mm cutoff; NOT leaf wetness)."
        )
        provisional_notes.append(note)
    else:
        missing.append("Precipitation total (qualitative context)")

    # Growth stage — qualitative PROVISIONAL context
    if growth_stage and growth_stage.strip():
        gs_keywords = prov["crop_growth_stage"]["susceptible_keywords"]
        if _growth_stage_matches(growth_stage, gs_keywords):
            provisional_notes.append(
                f"[PROVISIONAL - qualitative only] Stage '{growth_stage}' involves older/fruiting foliage commonly monitored for early blight."
            )
        else:
            provisional_notes.append(
                f"[PROVISIONAL - qualitative only] Stage '{growth_stage}' noted (seedling collar rot can still occur under conducive moisture)."
            )
    else:
        missing.append("Crop growth stage")

    # Document unmeasured established parameters
    established_notes.append(
        f"[ESTABLISHED - unmeasured] Leaf wetness ({est['leaf_wetness_duration']['min_hours']:.0f}–"
        f"{est['leaf_wetness_duration']['max_hours']:.0f} h continuous free moisture) cannot be measured via Open-Meteo."
    )

    if measured_prov_metrics < 2:
        category = RiskCategory.INSUFFICIENT_DATA
        explanation = (
            f"{INSUFFICIENT_EVIDENCE_MSG} Fewer than two measurable weather parameters "
            "were available for Alternaria solani."
        )
    elif prov_favourable == 2:
        # Honest ceiling: without measured leaf wetness duration, we still distinguish provisional evidence
        category = RiskCategory.MODERATE
        explanation = (
            "Measured provisional indicators (temperature and mean relative humidity) appear "
            "favourable for Alternaria solani, but risk is capped at 'Moderate' rather than 'Elevated' "
            "because the ESTABLISHED leaf wetness requirement (3–12 h free moisture) is unmeasured "
            "and no field-calibrated Indian threshold exists. This does NOT confirm infection."
        )
    elif prov_favourable == 1 and prov_unfavourable == 1:
        category = RiskCategory.MODERATE
        explanation = (
            "Mixed provisional weather indicators were observed for Alternaria solani over "
            f"{weather.data_period_label or 'the assessed period'}. Direct leaf wetness duration "
            "is unavailable. This does NOT confirm infection."
        )
    else:
        category = RiskCategory.LOW
        explanation = (
            "Measured provisional weather indicators (temperature and mean relative humidity) "
            "were outside favourable literature ranges for Alternaria solani. Leaf wetness duration "
            "and inoculum remain unmeasured, so localized disease cannot be ruled out."
        )

    return DiseaseRiskResult(
        crop_name="Tomato",
        disease_name="Early blight",
        pathogen_scientific_name=d_rule["pathogen_scientific_name"],
        risk_category=category,
        factors_increasing_risk=increasing,
        factors_reducing_risk=reducing,
        missing_information=missing,
        established_factors=established_notes,
        provisional_factors=provisional_notes,
        unsupported_parameters=unsupported,
        conflicting_evidence_notes=conflicts,
        evidence_classification_summary=ev_summary,
        weather_period_assessed=weather.data_period_label,
        explanation=explanation,
        limitations=_build_limitations(cfg.get("disclaimer", ""), d_rule),
        rules_version=cfg.get("rules_version", "0.2.0-evidence-tiered"),
    )


def assess_tomato_late_blight(
    *,
    growth_stage: str | None,
    weather: WeatherContext,
    rules: dict[str, Any] | None = None,
    evidence: dict[str, Any] | None = None,
) -> DiseaseRiskResult:
    """Assess Tomato Late Blight (Phytophthora infestans) with strict evidence separation."""
    cfg = rules or load_disease_rules()
    ev = evidence or load_disease_evidence()
    d_rule = cfg["supported_crops"]["Tomato"]["diseases"]["Late blight"]
    ev_summary = get_evidence_entries_for_disease("Tomato", "Late blight", ev)
    est = d_rule["established_parameters"]
    prov = d_rule["provisional_parameters"]
    unsupported = list(d_rule.get("unsupported_parameters", []))
    conflicts = list(d_rule.get("conflicting_evidence", []))

    increasing: list[str] = []
    reducing: list[str] = []
    established_notes: list[str] = []
    provisional_notes: list[str] = []
    missing: list[str] = [
        "Leaf wetness duration (ESTABLISHED requirement: 10–12 h continuous free moisture; NOT measured by Open-Meteo)",
        "Viable inoculum presence / nearby infected fields (ESTABLISHED factor; unmeasured)",
    ]

    if weather.data_status not in {"OK", "PARTIAL"}:
        missing.insert(0, f"Weather observations unavailable (status: {weather.data_status})")
        return DiseaseRiskResult(
            crop_name="Tomato",
            disease_name="Late blight",
            pathogen_scientific_name=d_rule["pathogen_scientific_name"],
            risk_category=RiskCategory.INSUFFICIENT_DATA,
            missing_information=missing,
            unsupported_parameters=unsupported,
            conflicting_evidence_notes=conflicts,
            evidence_classification_summary=ev_summary,
            weather_period_assessed=weather.data_period_label,
            explanation=f"{INSUFFICIENT_EVIDENCE_MSG} Weather observations are unavailable for Phytophthora infestans assessment.",
            limitations=_build_limitations(cfg.get("disclaimer", ""), d_rule),
            rules_version=cfg.get("rules_version", "0.2.0-evidence-tiered"),
        )

    temp_cfg = est["temperature_favourable_range"]
    temp_status = "MISSING"
    if weather.temperature_c is not None:
        if temp_cfg["min_c"] <= weather.temperature_c <= temp_cfg["max_c"]:
            msg = (
                f"[ESTABLISHED] Mean temperature ({weather.temperature_c:.1f} °C) is within the "
                f"cool-to-mild optimum ({temp_cfg['min_c']:.0f}–{temp_cfg['max_c']:.0f} °C; "
                "ICAR 15–20 °C, TNAU 18–22 °C)."
            )
            increasing.append(msg)
            established_notes.append(msg)
            temp_status = "OPTIMUM"
        elif weather.temperature_c >= temp_cfg["inhibitory_high_c"]:
            msg = (
                f"[ESTABLISHED] Mean temperature ({weather.temperature_c:.1f} °C) reaches or exceeds "
                f"inhibitory range (≥ {temp_cfg['inhibitory_high_c']:.0f} °C)."
            )
            reducing.append(msg)
            established_notes.append(msg)
            temp_status = "INHIBITORY"
        elif temp_cfg["broader_min_c"] <= weather.temperature_c <= temp_cfg["broader_max_c"]:
            msg = (
                f"[ESTABLISHED] Mean temperature ({weather.temperature_c:.1f} °C) falls inside the "
                f"broader activity envelope ({temp_cfg['broader_min_c']:.0f}–{temp_cfg['broader_max_c']:.0f} °C)."
            )
            increasing.append(msg)
            established_notes.append(msg)
            temp_status = "BROADER"
        else:
            msg = (
                f"[ESTABLISHED] Mean temperature ({weather.temperature_c:.1f} °C) is outside the "
                f"documented infection envelope ({temp_cfg['broader_min_c']:.0f}–{temp_cfg['broader_max_c']:.0f} °C)."
            )
            reducing.append(msg)
            established_notes.append(msg)
            temp_status = "OUTSIDE"
    else:
        missing.append("Mean air temperature (temperature_c)")

    established_notes.append(
        f"[ESTABLISHED - unmeasured] Leaf wetness ({est['leaf_wetness_duration']['min_hours']:.0f}–"
        f"{est['leaf_wetness_duration']['max_hours']:.0f} h continuous free moisture) is NOT measured by Open-Meteo."
    )

    # Provisional proxy: Wallin (1962) consecutive hours RH >= 90% (NOT measured leaf wetness!)
    rh_cfg = prov["relative_humidity_high_duration"]
    rh_consec_status = "MISSING"
    if weather.max_consecutive_hours_rh_gte_90_pct is not None:
        if weather.max_consecutive_hours_rh_gte_90_pct >= rh_cfg["min_consecutive_hours"]:
            msg = (
                f"[PROVISIONAL] Longest consecutive block with RH ≥ {rh_cfg['rh_threshold_pct']:.0f}% "
                f"was {weather.max_consecutive_hours_rh_gte_90_pct} h (≥ {rh_cfg['min_consecutive_hours']} h; "
                "Wallin 1962 potato-origin proxy, NOT measured leaf wetness)."
            )
            increasing.append(msg)
            provisional_notes.append(msg)
            rh_consec_status = "HIGH"
        else:
            msg = (
                f"[PROVISIONAL] Longest consecutive block with RH ≥ {rh_cfg['rh_threshold_pct']:.0f}% "
                f"was {weather.max_consecutive_hours_rh_gte_90_pct} h (< {rh_cfg['min_consecutive_hours']} h)."
            )
            reducing.append(msg)
            provisional_notes.append(msg)
            rh_consec_status = "LOW"
    else:
        missing.append("Hourly consecutive RH ≥ 90% duration (PROVISIONAL Wallin 1962 proxy)")

    if weather.precipitation_mm is not None:
        provisional_notes.append(
            f"[PROVISIONAL - qualitative only] Total precipitation recorded: "
            f"{weather.precipitation_mm:.1f} mm (no verified 14-day mm threshold; NOT leaf wetness)."
        )

    if temp_status == "MISSING" or rh_consec_status == "MISSING":
        category = RiskCategory.INSUFFICIENT_DATA
        explanation = (
            f"{INSUFFICIENT_EVIDENCE_MSG} Both air temperature (ESTABLISHED) and consecutive "
            "high-humidity duration (PROVISIONAL proxy) are required when leaf wetness sensors "
            "are unavailable."
        )
    elif temp_status == "INHIBITORY":
        category = RiskCategory.LOW
        explanation = (
            f"Mean temperature ({weather.temperature_c:.1f} °C) is in the ESTABLISHED inhibitory "
            "range (≥ 30 °C) for Phytophthora infestans. Cool, wet night microclimates may still "
            "differ from daily macro-scale Open-Meteo averages."
        )
    elif temp_status == "OPTIMUM" and rh_consec_status == "HIGH":
        category = RiskCategory.ELEVATED
        explanation = (
            "ESTABLISHED cool-to-mild temperature optimum and PROVISIONAL sustained high-humidity "
            "proxy (≥ 90% RH for ≥ 10 consecutive h, Wallin 1962) were both met. Direct leaf wetness "
            "and local inoculum remain unmeasured, so this does NOT confirm late blight infection."
        )
    elif temp_status in {"OPTIMUM", "BROADER"} and rh_consec_status == "HIGH":
        category = RiskCategory.MODERATE
        explanation = (
            "Temperature fell in the broader Phytophthora infestans activity range alongside "
            "sustained PROVISIONAL high humidity (≥ 90% RH proxy). Actual leaf wetness and inoculum "
            "presence are unmeasured."
        )
    elif temp_status in {"OPTIMUM", "BROADER"} and rh_consec_status == "LOW":
        category = RiskCategory.MODERATE if temp_status == "OPTIMUM" else RiskCategory.LOW
        explanation = (
            "Temperature was compatible with Phytophthora infestans, but consecutive high-humidity "
            "hours did not reach the PROVISIONAL 10 h threshold. Dew formation in canopy microclimates "
            "is not captured by Open-Meteo."
        )
    else:
        category = RiskCategory.LOW
        explanation = (
            "Neither the ESTABLISHED temperature optimum nor sustained PROVISIONAL high-humidity "
            "duration were met during the assessed period."
        )

    return DiseaseRiskResult(
        crop_name="Tomato",
        disease_name="Late blight",
        pathogen_scientific_name=d_rule["pathogen_scientific_name"],
        risk_category=category,
        factors_increasing_risk=increasing,
        factors_reducing_risk=reducing,
        missing_information=missing,
        established_factors=established_notes,
        provisional_factors=provisional_notes,
        unsupported_parameters=unsupported,
        conflicting_evidence_notes=conflicts,
        evidence_classification_summary=ev_summary,
        weather_period_assessed=weather.data_period_label,
        explanation=explanation,
        limitations=_build_limitations(cfg.get("disclaimer", ""), d_rule),
        rules_version=cfg.get("rules_version", "0.2.0-evidence-tiered"),
    )


def assess_soybean_rust(
    *,
    growth_stage: str | None,
    weather: WeatherContext,
    rules: dict[str, Any] | None = None,
    evidence: dict[str, Any] | None = None,
) -> DiseaseRiskResult:
    """Assess Soybean Rust (Phakopsora pachyrhizi) with strict evidence separation."""
    cfg = rules or load_disease_rules()
    ev = evidence or load_disease_evidence()
    d_rule = cfg["supported_crops"]["Soybean"]["diseases"]["Soybean rust"]
    ev_summary = get_evidence_entries_for_disease("Soybean", "Soybean rust", ev)
    est = d_rule["established_parameters"]
    prov = d_rule["provisional_parameters"]
    unsupported = list(d_rule.get("unsupported_parameters", []))
    conflicts = list(d_rule.get("conflicting_evidence", []))

    increasing: list[str] = []
    reducing: list[str] = []
    established_notes: list[str] = []
    provisional_notes: list[str] = []
    missing: list[str] = [
        "Dew / leaf wetness duration (ESTABLISHED requirement: 6–12 h continuous moisture per Marchetti et al., 1976; NOT measured by Open-Meteo)",
        "Airborne urediniospore / inoculum load (ESTABLISHED factor; unmeasured)",
    ]

    if weather.data_status not in {"OK", "PARTIAL"}:
        missing.insert(0, f"Weather observations unavailable (status: {weather.data_status})")
        return DiseaseRiskResult(
            crop_name="Soybean",
            disease_name="Soybean rust",
            pathogen_scientific_name=d_rule["pathogen_scientific_name"],
            risk_category=RiskCategory.INSUFFICIENT_DATA,
            missing_information=missing,
            unsupported_parameters=unsupported,
            conflicting_evidence_notes=conflicts,
            evidence_classification_summary=ev_summary,
            weather_period_assessed=weather.data_period_label,
            explanation=f"{INSUFFICIENT_EVIDENCE_MSG} Weather observations are unavailable for Phakopsora pachyrhizi assessment.",
            limitations=_build_limitations(cfg.get("disclaimer", ""), d_rule),
            rules_version=cfg.get("rules_version", "0.2.0-evidence-tiered"),
        )

    temp_cfg = est["temperature_favourable_range"]
    temp_status = "MISSING"
    if weather.temperature_c is not None:
        if temp_cfg["min_c"] <= weather.temperature_c <= temp_cfg["max_c"]:
            msg = (
                f"[ESTABLISHED] Mean temperature ({weather.temperature_c:.1f} °C) falls inside the "
                f"Marchetti et al. (1976) optimum ({temp_cfg['min_c']:.0f}–{temp_cfg['max_c']:.0f} °C)."
            )
            increasing.append(msg)
            established_notes.append(msg)
            temp_status = "OPTIMUM"
        elif weather.temperature_c >= temp_cfg["inhibitory_high_c"]:
            msg = (
                f"[ESTABLISHED] Mean temperature ({weather.temperature_c:.1f} °C) reaches or exceeds "
                f"inhibitory range (≥ {temp_cfg['inhibitory_high_c']:.0f} °C)."
            )
            reducing.append(msg)
            established_notes.append(msg)
            temp_status = "INHIBITORY"
        elif temp_cfg["max_c"] < weather.temperature_c <= temp_cfg["broader_max_c"]:
            msg = (
                f"[ESTABLISHED] Mean temperature ({weather.temperature_c:.1f} °C) falls in the upper "
                f"broader activity margin ({temp_cfg['max_c']:.0f}–{temp_cfg['broader_max_c']:.0f} °C)."
            )
            increasing.append(msg)
            established_notes.append(msg)
            temp_status = "BROADER"
        else:
            msg = (
                f"[ESTABLISHED] Mean temperature ({weather.temperature_c:.1f} °C) is below the "
                f"primary optimal range ({temp_cfg['min_c']:.0f}–{temp_cfg['max_c']:.0f} °C)."
            )
            reducing.append(msg)
            established_notes.append(msg)
            temp_status = "OUTSIDE"
    else:
        missing.append("Mean air temperature (temperature_c)")

    established_notes.append(
        f"[ESTABLISHED - unmeasured] Dew / leaf wetness ({est['leaf_wetness_duration']['min_hours']:.0f}–"
        f"{est['leaf_wetness_duration']['max_hours']:.0f} h continuous moisture) is NOT measured by Open-Meteo."
    )

    rh_status = "MISSING"
    if weather.relative_humidity_pct is not None:
        rh_min = prov["relative_humidity_high"]["min_pct"]
        if weather.relative_humidity_pct >= rh_min:
            msg = (
                f"[PROVISIONAL] Mean relative humidity ({weather.relative_humidity_pct:.1f}%) ≥ {rh_min:.0f}% "
                "(may slow dew evaporation; NOT a direct measurement of leaf wetness)."
            )
            increasing.append(msg)
            provisional_notes.append(msg)
            rh_status = "HIGH"
        else:
            msg = (
                f"[PROVISIONAL] Mean relative humidity ({weather.relative_humidity_pct:.1f}%) < {rh_min:.0f}%."
            )
            reducing.append(msg)
            provisional_notes.append(msg)
            rh_status = "LOW"
    else:
        missing.append("Mean relative humidity (relative_humidity_pct)")

    # Rainfall and consecutive wet days are UNSUPPORTED -> zero numerical weight!
    if growth_stage and growth_stage.strip():
        if _growth_stage_matches(growth_stage, prov["crop_growth_stage"]["susceptible_keywords"]):
            provisional_notes.append(
                f"[PROVISIONAL - qualitative only] Growth stage '{growth_stage}' has denser canopy that can prolong dew retention."
            )

    if temp_status == "MISSING" or rh_status == "MISSING":
        category = RiskCategory.INSUFFICIENT_DATA
        explanation = (
            f"{INSUFFICIENT_EVIDENCE_MSG} Temperature (ESTABLISHED) and relative humidity "
            "(PROVISIONAL) are both needed when dew sensors are unavailable."
        )
    elif temp_status == "INHIBITORY":
        category = RiskCategory.LOW
        explanation = (
            f"Mean temperature ({weather.temperature_c:.1f} °C) is in the ESTABLISHED inhibitory "
            "range (≥ 30 °C) for Phakopsora pachyrhizi. Actual field infection is not confirmed or ruled out."
        )
    elif temp_status == "OPTIMUM" and rh_status == "HIGH":
        # Honest ceiling: physical dew/leaf wetness duration (6–12 h) is unmeasured
        category = RiskCategory.MODERATE
        explanation = (
            "ESTABLISHED temperature optimum (15–25 °C) and PROVISIONAL high relative humidity "
            "(≥ 80%) were met. Risk is capped at 'Moderate' because the ESTABLISHED dew/leaf wetness "
            "requirement (6–12 h continuous moisture) is NOT measured by Open-Meteo, and rainfall/wet-day "
            "thresholds are UNSUPPORTED (excluded from scoring)."
        )
    elif temp_status in {"OPTIMUM", "BROADER"}:
        category = RiskCategory.LOW
        explanation = (
            "Temperature allows Phakopsora pachyrhizi activity, but mean ambient humidity was "
            "below the PROVISIONAL 80% threshold and physical dew duration is unmeasured."
        )
    else:
        category = RiskCategory.LOW
        explanation = (
            "Mean temperature was outside the documented optimal envelope for Phakopsora pachyrhizi."
        )

    return DiseaseRiskResult(
        crop_name="Soybean",
        disease_name="Soybean rust",
        pathogen_scientific_name=d_rule["pathogen_scientific_name"],
        risk_category=category,
        factors_increasing_risk=increasing,
        factors_reducing_risk=reducing,
        missing_information=missing,
        established_factors=established_notes,
        provisional_factors=provisional_notes,
        unsupported_parameters=unsupported,
        conflicting_evidence_notes=conflicts,
        evidence_classification_summary=ev_summary,
        weather_period_assessed=weather.data_period_label,
        explanation=explanation,
        limitations=_build_limitations(cfg.get("disclaimer", ""), d_rule),
        rules_version=cfg.get("rules_version", "0.2.0-evidence-tiered"),
    )


def assess_soybean_yellow_mosaic(
    *,
    growth_stage: str | None,
    weather: WeatherContext,
    pest_observations: str | None = None,
    whitefly_observed: bool | None = None,
    rules: dict[str, Any] | None = None,
    evidence: dict[str, Any] | None = None,
) -> DiseaseRiskResult:
    """Assess Soybean Yellow Mosaic Disease (MYMIV / MYMV) transmitted by Bemisia tabaci."""
    cfg = rules or load_disease_rules()
    ev = evidence or load_disease_evidence()
    d_rule = cfg["supported_crops"]["Soybean"]["diseases"]["Yellow mosaic virus"]
    ev_summary = get_evidence_entries_for_disease("Soybean", "Yellow mosaic virus", ev)
    est = d_rule["established_parameters"]
    prov = d_rule["provisional_parameters"]
    unsupported = list(d_rule.get("unsupported_parameters", []))
    conflicts = list(d_rule.get("conflicting_evidence", []))
    keywords = est["whitefly_vector_presence"]["vector_keywords"]

    increasing: list[str] = []
    reducing: list[str] = []
    established_notes: list[str] = [
        "[ESTABLISHED] Causal virus dichotomy in India: MYMIV (North/Central/East) vs. MYMV (South/West) — Usharani et al. (2004), Current Science 86(6):845–850."
    ]
    provisional_notes: list[str] = []
    missing: list[str] = [
        "Quantitative whitefly population count per plant (PROVISIONAL regional rule: >12 insects/plant, Madhya Pradesh — not captured by form)",
        "Confirmed viral inoculum in nearby hosts/weeds and diagnostic PCR/ELISA confirmation",
    ]

    # Resolve Bemisia tabaci observation from structured boolean or pest text
    vector_status: bool | None = whitefly_observed
    if vector_status is None and pest_observations:
        text_lower = pest_observations.lower()
        if any(f"no {kw}" in text_lower for kw in keywords) or (
            any(kw in text_lower for kw in keywords) and "absent" in text_lower
        ):
            vector_status = False
        elif any(kw in text_lower for kw in keywords):
            vector_status = True

    if vector_status is True:
        msg = (
            "[ESTABLISHED] Farmer reported whitefly (Bemisia tabaci) presence — the primary "
            "persistent, circulative vector required for transmission."
        )
        increasing.append(msg)
        established_notes.append(msg)
    elif vector_status is False:
        msg = "[ESTABLISHED] Farmer reported no whiteflies (Bemisia tabaci) observed during scouting."
        reducing.append(msg)
        established_notes.append(msg)
    else:
        missing.insert(
            0,
            "Whitefly (Bemisia tabaci) presence/absence observation (ESTABLISHED requirement; weather alone can NEVER establish viral risk)",
        )

    # Secondary PROVISIONAL regional context (Srivastava et al., 2021 — Madhya Pradesh MYMIV)
    tmax_cfg = prov["max_temperature_vector_context"]
    dry_cfg = prov["dry_spell_passive_monsoon"]
    warm_vector_context = False
    dry_spell_context = False

    if weather.data_status in {"OK", "PARTIAL"}:
        if weather.days_tmax_gt_33c is not None:
            if weather.days_tmax_gt_33c > 0:
                warm_vector_context = True
                msg = (
                    f"[PROVISIONAL - MP MYMIV context only] {weather.days_tmax_gt_33c} day(s) exceeded "
                    f"{tmax_cfg['min_c']:.0f} °C daily max temperature (Srivastava et al., 2021)."
                )
                provisional_notes.append(msg)
                if vector_status is True:
                    increasing.append(msg)
            else:
                provisional_notes.append(
                    f"[PROVISIONAL - MP MYMIV context only] No days exceeded {tmax_cfg['min_c']:.0f} °C daily max temperature."
                )
        elif weather.temp_max_c is not None:
            if weather.temp_max_c > tmax_cfg["min_c"]:
                warm_vector_context = True
                msg = (
                    f"[PROVISIONAL - MP MYMIV context only] Peak max temperature ({weather.temp_max_c:.1f} °C) "
                    f"exceeded {tmax_cfg['min_c']:.0f} °C (Srivastava et al., 2021)."
                )
                provisional_notes.append(msg)
                if vector_status is True:
                    increasing.append(msg)
            else:
                provisional_notes.append(
                    f"[PROVISIONAL - MP MYMIV context only] Peak max temperature ({weather.temp_max_c:.1f} °C) did not exceed {tmax_cfg['min_c']:.0f} °C."
                )
        else:
            missing.append("Daily maximum temperature (PROVISIONAL secondary vector context)")

        if weather.max_consecutive_dry_days is not None:
            if weather.max_consecutive_dry_days >= dry_cfg["min_consecutive_dry_days"]:
                dry_spell_context = True
                msg = (
                    f"[PROVISIONAL - MP MYMIV context only] Longest dry spell was "
                    f"{weather.max_consecutive_dry_days} consecutive day(s) (≥ {dry_cfg['min_consecutive_dry_days']} days)."
                )
                provisional_notes.append(msg)
                if vector_status is True:
                    increasing.append(msg)
            else:
                provisional_notes.append(
                    f"[PROVISIONAL - MP MYMIV context only] Longest dry spell was {weather.max_consecutive_dry_days} day(s) (< {dry_cfg['min_consecutive_dry_days']} days)."
                )
        else:
            missing.append("Consecutive dry days / passive monsoon duration (PROVISIONAL vector context)")
    else:
        missing.append(f"Weather context unavailable (status: {weather.data_status})")

    if growth_stage and growth_stage.strip():
        if _growth_stage_matches(growth_stage, prov["crop_growth_stage"]["susceptible_keywords"]):
            provisional_notes.append(
                f"[PROVISIONAL - qualitative only] Early/vegetative stage ('{growth_stage}') is qualitatively vulnerable to greater yield impact if vectors transmit virus."
            )

    # Critical scientific safeguard: weather alone can NEVER establish viral risk
    if vector_status is None:
        category = RiskCategory.INSUFFICIENT_DATA
        explanation = (
            f"{INSUFFICIENT_EVIDENCE_MSG} Soybean Yellow Mosaic Disease (MYMIV/MYMV) is transmitted "
            "by whiteflies (Bemisia tabaci); weather alone cannot establish viral risk. Please inspect "
            "leaf undersides and record whitefly presence/absence."
        )
    elif vector_status is True:
        # Capped at Elevated only when regional weather context aligns; never claims confirmed infection
        if warm_vector_context and dry_spell_context:
            category = RiskCategory.ELEVATED
        else:
            category = RiskCategory.MODERATE
        explanation = (
            f"Whitefly (Bemisia tabaci) presence was reported (ESTABLISHED vector requirement). "
            f"With secondary PROVISIONAL Madhya Pradesh weather context ({'aligned' if (warm_vector_context and dry_spell_context) else 'partial/unaligned'}), "
            f"environmental risk is categorized as '{category.value}'. Quantitative whitefly count (>12/plant) "
            "and viral species confirmation (MYMIV vs. MYMV) remain unverified."
        )
    else:
        category = RiskCategory.LOW
        explanation = (
            "No whiteflies (Bemisia tabaci) were reported during farmer inspection. Because vector "
            "transmission is required for field spread of MYMIV/MYMV, current environmental risk is "
            "categorized as 'Low', subject to continued scouting."
        )

    return DiseaseRiskResult(
        crop_name="Soybean",
        disease_name="Yellow mosaic virus",
        pathogen_scientific_name=d_rule["pathogen_scientific_name"],
        risk_category=category,
        factors_increasing_risk=increasing,
        factors_reducing_risk=reducing,
        missing_information=missing,
        established_factors=established_notes,
        provisional_factors=provisional_notes,
        unsupported_parameters=unsupported,
        conflicting_evidence_notes=conflicts,
        evidence_classification_summary=ev_summary,
        weather_period_assessed=weather.data_period_label,
        explanation=explanation,
        limitations=_build_limitations(cfg.get("disclaimer", ""), d_rule),
        rules_version=cfg.get("rules_version", "0.2.0-evidence-tiered"),
    )


_ASSESSORS = {
    ("Tomato", "Early blight"): lambda **kw: assess_tomato_early_blight(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Tomato", "Late blight"): lambda **kw: assess_tomato_late_blight(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Soybean", "Yellow mosaic virus"): lambda **kw: assess_soybean_yellow_mosaic(
        growth_stage=kw["growth_stage"],
        weather=kw["weather"],
        pest_observations=kw.get("pest_observations"),
        whitefly_observed=kw.get("whitefly_observed"),
        rules=kw["rules"],
        evidence=kw["evidence"],
    ),
    ("Soybean", "Soybean rust"): lambda **kw: assess_soybean_rust(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
}


def assess_crop_disease_risks(
    *,
    crop_name: str,
    growth_stage: str | None,
    weather: WeatherContext,
    pest_observations: str | None = None,
    whitefly_observed: bool | None = None,
    disease_name: str | None = None,
    rules: dict[str, Any] | None = None,
    evidence: dict[str, Any] | None = None,
) -> list[DiseaseRiskResult]:
    """Run disease-specific, evidence-tiered environmental risk assessments."""
    cfg = rules or load_disease_rules()
    ev = evidence or load_disease_evidence()
    canonical_crop = _normalize_crop_name(crop_name, cfg)
    diseases_cfg = cfg["supported_crops"][canonical_crop]["diseases"]

    if disease_name is not None:
        matched = next(
            (name for name in diseases_cfg if name.lower() == disease_name.strip().lower()),
            None,
        )
        if matched is None:
            raise UnsupportedCropError(
                f"Unsupported disease '{disease_name}' for crop '{canonical_crop}'. "
                f"Supported diseases: {', '.join(diseases_cfg.keys())}."
            )
        target_diseases = [matched]
    else:
        target_diseases = list(diseases_cfg.keys())

    results: list[DiseaseRiskResult] = []
    for target in target_diseases:
        assessor = _ASSESSORS.get((canonical_crop, target))
        if assessor is None:
            raise UnsupportedCropError(
                f"No assessment function registered for ({canonical_crop}, {target})."
            )
        results.append(
            assessor(
                growth_stage=growth_stage,
                weather=weather,
                pest_observations=pest_observations,
                whitefly_observed=whitefly_observed,
                rules=cfg,
                evidence=ev,
            )
        )
    return results
