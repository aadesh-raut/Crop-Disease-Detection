"""Central crop and disease registry loader (single source of truth)."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

REGISTRY_PATH = Path(__file__).resolve().parent / "config" / "crop_registry.json"


@lru_cache(maxsize=1)
def load_crop_registry(registry_path: Path | None = None) -> dict[str, Any]:
    path = registry_path or REGISTRY_PATH
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def get_supported_crop_names() -> list[str]:
    return list(load_crop_registry().get("crops", {}).keys())


def canonicalize_crop_name(raw_name: str | None) -> str | None:
    if not raw_name or not raw_name.strip():
        return None
    lowered = raw_name.strip().lower()
    for name in get_supported_crop_names():
        if name.lower() == lowered:
            return name
    return None


def get_crop_entry(crop_name: str) -> dict[str, Any] | None:
    canonical = canonicalize_crop_name(crop_name)
    if canonical is None:
        return None
    return load_crop_registry()["crops"][canonical]


def get_supported_conditions_map() -> dict[str, list[str]]:
    """Map canonical crop name -> list of allowed condition names (includes Healthy)."""
    crops = load_crop_registry().get("crops", {})
    return {
        crop_name: [cond["name"] for cond in entry.get("conditions", [])]
        for crop_name, entry in crops.items()
    }


def get_allowed_conditions_for_crop(crop_name: str) -> list[str]:
    entry = get_crop_entry(crop_name)
    if entry is None:
        return []
    return [cond["name"] for cond in entry.get("conditions", [])]


def is_disease_valid_for_crop(crop_name: str, disease_name: str) -> bool:
    if not disease_name or not disease_name.strip():
        return False
    lowered = disease_name.strip().lower()
    entry = get_crop_entry(crop_name)
    if entry is None:
        return False
    for cond in entry.get("conditions", []):
        candidates = {
            cond["name"].lower(),
            cond["display_name"].lower(),
            (cond.get("original_dataset_label") or "").lower(),
            (cond.get("risk_engine_disease_key") or "").lower(),
        }
        if lowered in candidates:
            return True
    return False


def get_risk_disease_keys_for_crop(crop_name: str) -> list[str]:
    entry = get_crop_entry(crop_name)
    if entry is None:
        return []
    return [
        cond["risk_engine_disease_key"]
        for cond in entry.get("conditions", [])
        if cond.get("risk_engine_disease_key")
    ]


def build_public_crop_list() -> list[dict[str, Any]]:
    """Serialize registry safely for frontend dropdowns and crop-specific hints."""
    crops = load_crop_registry().get("crops", {})
    result: list[dict[str, Any]] = []
    for name, entry in crops.items():
        result.append(
            {
                "name": name,
                "display_name": entry["display_name"],
                "scientific_name": entry.get("scientific_name"),
                "supports_whitefly_prompt": bool(entry.get("supports_whitefly_prompt", False)),
                "dataset_reference": entry.get("dataset_reference"),
                "conditions": [
                    {
                        "name": c["name"],
                        "display_name": c["display_name"],
                        "is_healthy": bool(c["is_healthy"]),
                        "scientific_name": c.get("scientific_name"),
                        "pathogen_type": c.get("pathogen_type"),
                        "original_dataset_label": c.get("original_dataset_label"),
                        "notes": c.get("notes"),
                    }
                    for c in entry.get("conditions", [])
                ],
                "pest_exclusions": entry.get("pest_exclusions", []),
            }
        )
    return result
