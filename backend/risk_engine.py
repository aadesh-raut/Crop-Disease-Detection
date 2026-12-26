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
SOIL_FERTILIZER_RULES_PATH = CONFIG_DIR / "soil_fertilizer_rules.json"

INSUFFICIENT_EVIDENCE_MSG = (
    "Insufficient scientific evidence for a reliable environmental risk assessment."
)


class UnsupportedCropError(ValueError):
    """Raised when a crop or crop-disease combination has no configured rules."""


@dataclass
class FertilizerEntryContext:
    fertilizer_name: str
    fertilizer_category: str | None = None
    nutrient_composition: str | None = None
    nutrient_n_pct: float | None = None
    nutrient_p_pct: float | None = None
    nutrient_k_pct: float | None = None
    other_nutrients: str | None = None
    quantity: float | None = None
    quantity_unit: str | None = None
    application_date: str | None = None
    application_timing: str | None = None
    application_method: str | None = None


@dataclass
class SoilContext:
    soil_ph: float | None = None
    soil_ph_source: str | None = None
    soil_test_date: str | None = None
    fertilizers: list[FertilizerEntryContext] = field(default_factory=list)


def load_soil_fertilizer_rules(path: Path | None = None) -> dict[str, Any]:
    target = path or SOIL_FERTILIZER_RULES_PATH
    if not target.exists():
        return {}
    with target.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _evaluate_soil_and_fertilizer_context(
    result: "DiseaseRiskResult",
    soil: SoilContext | None,
    sf_rules: dict[str, Any],
) -> None:
    """Attach strictly evidence-tiered soil pH and fertilizer notes without modifying risk category.

    Rules enforced:
    - Missing soil/fertilizer data never alters the existing risk calculation.
    - Crop preferred pH range is kept distinct from direct pathogen pH thresholds.
    - PROVISIONAL and UNSUPPORTED entries NEVER modify the disease risk category.
    - Reporting a fertilizer name (e.g., Urea) without dose/area or soil test NEVER
      proves excess nitrogen or soil nutrient deficiency.
    - Chemical fertilizers are never penalized automatically; organic ones never lower risk automatically.
    """
    if soil is None:
        return
    has_ph = soil.soil_ph is not None
    has_ferts = bool(soil.fertilizers)
    if not has_ph and not has_ferts:
        return

    key = f"{result.crop_name}|{result.disease_name}"
    notes_added: list[str] = []

    if has_ph:
        ph = soil.soil_ph
        src_label = (soil.soil_ph_source or "unspecified source").replace("_", " ").lower()
        ph_rule = (sf_rules.get("soil_ph_rules") or {}).get(key)
        crop_pref = (sf_rules.get("crop_preferred_ph_ranges") or {}).get(result.crop_name)

        if ph_rule:
            tier = ph_rule.get("evidence_tier", "UNSUPPORTED").upper()
            rel = ph_rule.get("relationship", "")
            if tier == "PROVISIONAL" and crop_pref and not (crop_pref["min"] <= ph <= crop_pref["max"]):
                msg = (
                    f"[PROVISIONAL - Soil pH {ph:.1f}, source: {src_label}] Outside crop preferred range "
                    f"({crop_pref['min']}–{crop_pref['max']} for {result.crop_name}). {rel} "
                    "No numerical risk adjustment was made because this is indirect host-vigor context, not a confirmed pathogen pH threshold."
                )
                result.provisional_factors.append(msg)
                notes_added.append(msg)
            elif tier == "PROVISIONAL":
                msg = (
                    f"[PROVISIONAL - Soil pH {ph:.1f}, source: {src_label}] Within crop preferred range "
                    f"({crop_pref['min']}–{crop_pref['max']}). {rel} No numerical risk adjustment applied."
                )
                result.provisional_factors.append(msg)
                notes_added.append(msg)
            else:
                msg = (
                    f"[UNSUPPORTED - Soil pH {ph:.1f}, source: {src_label}] {rel} "
                    "Soil pH did NOT modify the disease risk category."
                )
                result.missing_information.append(
                    f"No verified direct soil-pH risk threshold for {result.crop_name} {result.disease_name} (reported pH {ph:.1f}, source: {src_label})."
                )
                notes_added.append(msg)
        else:
            pref_note = (
                f" (crop preferred range for nutrient availability: {crop_pref['min']}–{crop_pref['max']}, distinct from pathogen thresholds)"
                if crop_pref
                else ""
            )
            msg = (
                f"[UNSUPPORTED - Soil pH {ph:.1f}, source: {src_label}] No established direct soil-pH "
                f"disease-risk relationship exists for {result.crop_name} {result.disease_name}{pref_note}. "
                "No risk adjustment was made."
            )
            notes_added.append(msg)

    if has_ferts:
        fert_rule = (sf_rules.get("fertilizer_rules") or {}).get(key)
        n_keywords = [kw.lower() for kw in sf_rules.get("nitrogen_fertilizer_keywords", [])]
        n_ferts = [
            f for f in soil.fertilizers
            if (f.nutrient_n_pct is not None and f.nutrient_n_pct > 0)
            or any(kw in f.fertilizer_name.lower() for kw in n_keywords)
        ]

        if fert_rule:
            tier = fert_rule.get("evidence_tier", "UNSUPPORTED").upper()
            focus = fert_rule.get("nutrient_focus")
            if focus == "N" and n_ferts:
                names = ", ".join(f.fertilizer_name for f in n_ferts)
                any_qty = any(f.quantity is not None for f in n_ferts)
                qty_note = (
                    "Quantity was reported, but field area and soil-test nitrogen baseline are unavailable, so the system cannot determine whether nitrogen was applied in excess."
                    if any_qty
                    else "Quantity was not provided, so the system cannot determine whether nitrogen was applied in excess."
                )
                msg = (
                    f"[{tier} - Pre-sowing nitrogen context] Nitrogen-containing fertilizer ({names}) was reported. "
                    f"{qty_note} No nitrogen-excess risk adjustment was made. "
                    f"(Scientific note: {fert_rule.get('relationship', '')})"
                )
                if tier == "ESTABLISHED":
                    result.established_factors.append(msg)
                else:
                    result.provisional_factors.append(msg)
                result.missing_information.append(
                    "Soil-test nitrogen baseline, field area, and recommended regional N dose (required to evaluate excess nitrogen)."
                )
                notes_added.append(msg)
            elif focus == "K":
                msg = (
                    f"[{tier} - Pre-sowing fertility context] Fertilizer history was provided, but fertilizer records alone "
                    f"do NOT establish soil potassium deficiency. {fert_rule.get('relationship', '')} "
                    "No automatic risk adjustment was made."
                )
                result.established_factors.append(msg)
                result.missing_information.append(
                    "Soil-test potassium (K) level (fertilizer selection alone cannot prove deficiency or sufficiency)."
                )
                notes_added.append(msg)
        else:
            fert_names = ", ".join(f.fertilizer_name for f in soil.fertilizers)
            msg = (
                f"[UNSUPPORTED - Pre-sowing fertilizer context] Farmer reported pre-sowing fertilizer(s): {fert_names}. "
                f"No established direct fertilizer-to-disease adjustment exists for {result.crop_name} {result.disease_name}; "
                "no risk adjustment was made (chemical vs. organic type alone is never treated as a universal risk factor)."
            )
            notes_added.append(msg)

    if notes_added:
        result.explanation = result.explanation.rstrip() + " " + " ".join(notes_added)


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


def _assess_evidence_tiered_foliar(
    *,
    crop_name: str,
    disease_name: str,
    growth_stage: str | None,
    weather: WeatherContext,
    rules: dict[str, Any] | None = None,
    evidence: dict[str, Any] | None = None,
    insufficient_evidence_only: bool = False,
    extra_missing: list[str] | None = None,
) -> DiseaseRiskResult:
    """Shared evidence-tiered assessor for newly added crops (Potato, Grape, Maize, Rice).

    Strictly separates ESTABLISHED, PROVISIONAL, and UNSUPPORTED parameters.
    - Returns INSUFFICIENT_DATA whenever no verified quantitative weather rules exist
      (e.g., Grape Esca disease complex or Grape Leaf Blight label) or weather is missing.
    - Never fabricates leaf wetness duration, soil nutrients, or probabilities.
    - Caps risk at MODERATE unless an ESTABLISHED temperature optimum is met alongside
      strong provisional moisture proxy evidence.
    """
    cfg = rules or load_disease_rules()
    ev = evidence or load_disease_evidence()
    d_rule = cfg["supported_crops"][crop_name]["diseases"][disease_name]
    ev_summary = get_evidence_entries_for_disease(crop_name, disease_name, ev)
    est = d_rule.get("established_parameters", {})
    prov = d_rule.get("provisional_parameters", {})
    unsupported = list(d_rule.get("unsupported_parameters", []))
    conflicts = list(d_rule.get("conflicting_evidence", []))

    established_notes: list[str] = []
    provisional_notes: list[str] = []
    increasing: list[str] = []
    reducing: list[str] = []
    missing: list[str] = list(extra_missing or [])

    for p_name, p_cfg in est.items():
        if isinstance(p_cfg, dict) and p_cfg.get("note"):
            note_txt = f"[ESTABLISHED] {p_cfg['note']}"
            established_notes.append(note_txt)
            if p_cfg.get("measured_by_open_meteo") is False:
                missing.append(f"{p_name.replace('_', ' ').title()} (not measured by Open-Meteo / weather API)")

    if insufficient_evidence_only:
        return DiseaseRiskResult(
            crop_name=crop_name,
            disease_name=disease_name,
            pathogen_scientific_name=d_rule["pathogen_scientific_name"],
            risk_category=RiskCategory.INSUFFICIENT_DATA,
            factors_increasing_risk=[],
            factors_reducing_risk=[],
            missing_information=missing or [
                "Verified pathogen identification and/or weather-calibrated infection threshold."
            ],
            established_factors=established_notes,
            provisional_factors=[],
            unsupported_parameters=unsupported,
            conflicting_evidence_notes=conflicts,
            evidence_classification_summary=ev_summary,
            weather_period_assessed=weather.data_period_label,
            explanation=(
                f"{INSUFFICIENT_EVIDENCE_MSG} Weather alone cannot reliably assess "
                f"{d_rule['display_name']}."
            ),
            limitations=_build_limitations(cfg.get("disclaimer", ""), d_rule),
            rules_version=cfg.get("rules_version", "0.2.0-evidence-tiered"),
        )

    if weather.data_status not in {"OK", "PARTIAL"} or (
        weather.temperature_c is None and weather.relative_humidity_pct is None
    ):
        missing.append(f"Weather observations unavailable (status: {weather.data_status})")
        return DiseaseRiskResult(
            crop_name=crop_name,
            disease_name=disease_name,
            pathogen_scientific_name=d_rule["pathogen_scientific_name"],
            risk_category=RiskCategory.INSUFFICIENT_DATA,
            factors_increasing_risk=[],
            factors_reducing_risk=[],
            missing_information=missing,
            established_factors=established_notes,
            provisional_factors=[],
            unsupported_parameters=unsupported,
            conflicting_evidence_notes=conflicts,
            evidence_classification_summary=ev_summary,
            weather_period_assessed=weather.data_period_label,
            explanation=(
                f"Insufficient weather observations to evaluate environmental suitability "
                f"for {d_rule['display_name']}."
            ),
            limitations=_build_limitations(cfg.get("disclaimer", ""), d_rule),
            rules_version=cfg.get("rules_version", "0.2.0-evidence-tiered"),
        )

    temp_cfg = est.get("temperature_favourable_range") or prov.get("temperature_favourable_range")
    temp_is_established = "temperature_favourable_range" in est
    temp_favorable = False
    temp_unfavorable = False

    if temp_cfg and weather.temperature_c is not None:
        t_val = weather.temperature_c
        t_min, t_max = temp_cfg["min_c"], temp_cfg["max_c"]
        tier = "ESTABLISHED" if temp_is_established else "PROVISIONAL"
        if t_min <= t_val <= t_max:
            temp_favorable = True
            msg = f"[{tier}] Mean temperature ({t_val:.1f} °C) is within favourable range ({t_min:.0f}–{t_max:.0f} °C)."
            increasing.append(msg)
            (established_notes if temp_is_established else provisional_notes).append(msg)
        else:
            temp_unfavorable = True
            msg = f"[{tier}] Mean temperature ({t_val:.1f} °C) is outside primary favourable range ({t_min:.0f}–{t_max:.0f} °C)."
            reducing.append(msg)
            (established_notes if temp_is_established else provisional_notes).append(msg)
    elif temp_cfg:
        missing.append("Mean air temperature")

    rh_cfg = prov.get("relative_humidity_high") or prov.get("relative_humidity_high_duration")
    rh_favorable = False
    rh_low = False
    if rh_cfg:
        if "min_consecutive_hours" in rh_cfg and weather.max_consecutive_hours_rh_gte_90_pct is not None and rh_cfg.get("rh_threshold_pct", 90) >= 90:
            hrs = weather.max_consecutive_hours_rh_gte_90_pct
            req = rh_cfg["min_consecutive_hours"]
            if hrs >= req:
                rh_favorable = True
                msg = f"[PROVISIONAL proxy] Sustained RH ≥ 90% reached {hrs} consecutive hour(s) (≥ {req} h; NOT measured leaf wetness)."
                increasing.append(msg)
                provisional_notes.append(msg)
            else:
                rh_low = True
                msg = f"[PROVISIONAL proxy] Max consecutive RH ≥ 90% was {hrs} hour(s) (< {req} h)."
                reducing.append(msg)
                provisional_notes.append(msg)
        elif weather.relative_humidity_pct is not None:
            rh_val = weather.relative_humidity_pct
            rh_min = rh_cfg.get("min_pct") or rh_cfg.get("rh_threshold_pct")
            if rh_min is not None:
                if rh_val >= rh_min:
                    rh_favorable = True
                    msg = f"[PROVISIONAL proxy] Mean relative humidity ({rh_val:.1f}%) ≥ {rh_min:.0f}% (2 m ambient RH ≠ physical leaf wetness)."
                    increasing.append(msg)
                    provisional_notes.append(msg)
                else:
                    rh_low = True
                    msg = f"[PROVISIONAL proxy] Mean relative humidity ({rh_val:.1f}%) is below {rh_min:.0f}%."
                    reducing.append(msg)
                    provisional_notes.append(msg)
        else:
            missing.append("Relative humidity observations")

    stage_cfg = prov.get("crop_growth_stage")
    if stage_cfg and growth_stage and growth_stage.strip():
        if _growth_stage_matches(growth_stage, stage_cfg.get("susceptible_keywords", [])):
            provisional_notes.append(
                f"[PROVISIONAL - qualitative only] Reported growth stage ('{growth_stage}') is commonly susceptible."
            )

    if weather.temperature_c is None and weather.relative_humidity_pct is None:
        category = RiskCategory.INSUFFICIENT_DATA
    elif temp_favorable and rh_favorable:
        # Only allow Elevated when the temperature optimum itself is ESTABLISHED
        category = RiskCategory.ELEVATED if temp_is_established else RiskCategory.MODERATE
    elif temp_favorable or rh_favorable:
        category = RiskCategory.MODERATE
    elif temp_unfavorable or rh_low:
        category = RiskCategory.LOW
    else:
        category = RiskCategory.INSUFFICIENT_DATA

    explanation = (
        f"Environmental suitability for {d_rule['display_name']} is categorized as '{category.value}' "
        f"based on available weather data. ESTABLISHED and PROVISIONAL parameters are kept separate; "
        f"unmeasured field factors (such as leaf wetness, soil nutrients, or inoculum presence) prevent confirming infection."
    )

    return DiseaseRiskResult(
        crop_name=crop_name,
        disease_name=disease_name,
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


def assess_potato_early_blight(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(crop_name="Potato", disease_name="Early blight", growth_stage=growth_stage, weather=weather, rules=rules, evidence=evidence)


def assess_potato_late_blight(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(crop_name="Potato", disease_name="Late blight", growth_stage=growth_stage, weather=weather, rules=rules, evidence=evidence)


def assess_grape_black_rot(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(crop_name="Grape", disease_name="Black Rot", growth_stage=growth_stage, weather=weather, rules=rules, evidence=evidence)


def assess_grape_esca(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(
        crop_name="Grape",
        disease_name="Esca",
        growth_stage=growth_stage,
        weather=weather,
        rules=rules,
        evidence=evidence,
        insufficient_evidence_only=True,
        extra_missing=[
            "Vineyard pruning-wound and internal trunk-wood inspection history",
            "Validated weather-only threshold for Esca disease complex (none established)",
        ],
    )


def assess_grape_leaf_blight(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(
        crop_name="Grape",
        disease_name="Leaf Blight",
        growth_stage=growth_stage,
        weather=weather,
        rules=rules,
        evidence=evidence,
        insufficient_evidence_only=True,
        extra_missing=[
            "Confirmed causal organism for original GVLiD label 'Leaf Blight'",
            "Pathogen-specific environmental risk thresholds (UNSUPPORTED)",
        ],
    )


def assess_maize_common_rust(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(crop_name="Maize", disease_name="Common Rust", growth_stage=growth_stage, weather=weather, rules=rules, evidence=evidence)


def assess_maize_gray_leaf_spot(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(crop_name="Maize", disease_name="Gray Leaf Spot", growth_stage=growth_stage, weather=weather, rules=rules, evidence=evidence)


def assess_maize_northern_leaf_blight(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(crop_name="Maize", disease_name="Northern Leaf Blight", growth_stage=growth_stage, weather=weather, rules=rules, evidence=evidence)


def assess_rice_bacterial_leaf_blight(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(
        crop_name="Rice",
        disease_name="Bacterial Leaf Blight",
        growth_stage=growth_stage,
        weather=weather,
        rules=rules,
        evidence=evidence,
        extra_missing=["Nitrogen fertilization level and paddy water depth (not captured by weather API)"],
    )


def assess_rice_brown_spot(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(
        crop_name="Rice",
        disease_name="Brown Spot",
        growth_stage=growth_stage,
        weather=weather,
        rules=rules,
        evidence=evidence,
        extra_missing=["Soil fertility / potassium status (cannot be inferred from GPS or weather)"],
    )


def assess_rice_leaf_blast(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(
        crop_name="Rice",
        disease_name="Leaf Blast",
        growth_stage=growth_stage,
        weather=weather,
        rules=rules,
        evidence=evidence,
        extra_missing=["Nitrogen fertilization regime and cultivar blast resistance status"],
    )


def assess_rice_sheath_blight(*, growth_stage: str | None, weather: WeatherContext, rules=None, evidence=None) -> DiseaseRiskResult:
    return _assess_evidence_tiered_foliar(
        crop_name="Rice",
        disease_name="Sheath Blight",
        growth_stage=growth_stage,
        weather=weather,
        rules=rules,
        evidence=evidence,
        extra_missing=["Plant spacing, nitrogen dosage, and waterline canopy humidity (96–100% microclimate)"],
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
    ("Potato", "Early blight"): lambda **kw: assess_potato_early_blight(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Potato", "Late blight"): lambda **kw: assess_potato_late_blight(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Grape", "Black Rot"): lambda **kw: assess_grape_black_rot(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Grape", "Esca"): lambda **kw: assess_grape_esca(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Grape", "Leaf Blight"): lambda **kw: assess_grape_leaf_blight(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Maize", "Common Rust"): lambda **kw: assess_maize_common_rust(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Maize", "Gray Leaf Spot"): lambda **kw: assess_maize_gray_leaf_spot(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Maize", "Northern Leaf Blight"): lambda **kw: assess_maize_northern_leaf_blight(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Rice", "Bacterial Leaf Blight"): lambda **kw: assess_rice_bacterial_leaf_blight(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Rice", "Brown Spot"): lambda **kw: assess_rice_brown_spot(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Rice", "Leaf Blast"): lambda **kw: assess_rice_leaf_blast(
        growth_stage=kw["growth_stage"], weather=kw["weather"], rules=kw["rules"], evidence=kw["evidence"]
    ),
    ("Rice", "Sheath Blight"): lambda **kw: assess_rice_sheath_blight(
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
    soil: SoilContext | None = None,
    disease_name: str | None = None,
    rules: dict[str, Any] | None = None,
    evidence: dict[str, Any] | None = None,
    soil_fertilizer_rules: dict[str, Any] | None = None,
) -> list[DiseaseRiskResult]:
    """Run disease-specific, evidence-tiered environmental risk assessments."""
    cfg = rules or load_disease_rules()
    ev = evidence or load_disease_evidence()
    sf_rules = soil_fertilizer_rules if soil_fertilizer_rules is not None else load_soil_fertilizer_rules()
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
        res = assessor(
            growth_stage=growth_stage,
            weather=weather,
            pest_observations=pest_observations,
            whitefly_observed=whitefly_observed,
            rules=cfg,
            evidence=ev,
        )
        _evaluate_soil_and_fertilizer_context(res, soil, sf_rules)
        results.append(res)
    return results
