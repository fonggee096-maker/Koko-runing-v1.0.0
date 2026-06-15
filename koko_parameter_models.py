from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
P0_STATIC_MODELS_PATH = HERE.parent / "p0-implementation" / "static_parameter_models.json"


def load_static_parameter_models(path: Path = P0_STATIC_MODELS_PATH) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    models = payload.get("models")
    if not isinstance(models, list) or not models:
        raise ValueError("static parameter model registry requires non-empty models")
    return payload


def list_parameter_models(path: Path = P0_STATIC_MODELS_PATH) -> list[dict[str, Any]]:
    payload = load_static_parameter_models(path)
    return [
        {
            "model_id": model.get("model_id"),
            "model_name": model.get("model_name"),
            "description": model.get("description"),
            "migration_status": model.get("migration_status"),
            "source": model.get("source"),
        }
        for model in payload.get("models") or []
    ]


def resolve_parameter_model(model_ref: str | None, path: Path = P0_STATIC_MODELS_PATH) -> dict[str, Any] | None:
    if not model_ref:
        return None
    payload = load_static_parameter_models(path)
    wanted = str(model_ref).strip().lower().replace("-", "_")
    for model in payload.get("models") or []:
        aliases = {
            str(model.get("model_id") or "").lower().replace("-", "_"),
            str(model.get("model_name") or "").lower(),
        }
        if wanted in aliases:
            selected = deepcopy(model)
            selected["registry_schema_version"] = payload.get("schema_version")
            selected["registry_source_reference"] = "legacy_static_parameter_model_inventory"
            selected["adapter_support_status"] = payload.get("adapter_support_status")
            selected["unsupported_filters_policy"] = payload.get("unsupported_filters_policy")
            selected["confirmed_sorftime_supported_filters"] = payload.get("confirmed_sorftime_supported_filters") or []
            return selected
    return None


def parameter_model_contract(model_ref: str | None, path: Path = P0_STATIC_MODELS_PATH) -> dict[str, Any]:
    model = resolve_parameter_model(model_ref, path)
    if not model:
        return {
            "status": "missing",
            "model_ref": model_ref,
            "reason": "parameter model was not found in static model registry",
        }
    unsupported_filters = list(model.get("unsupported_filters") or [])
    filters = dict(model.get("filters") or {})
    return {
        "status": "loaded",
        "model_id": model.get("model_id"),
        "model_name": model.get("model_name"),
        "model_type": "static",
        "description": model.get("description"),
        "source": model.get("source"),
        "migration_status": model.get("migration_status"),
        "filters": filters,
        "unsupported_filters": unsupported_filters,
        "unsupported_filter_count": len(unsupported_filters),
        "confirmed_sorftime_supported_filters": model.get("confirmed_sorftime_supported_filters") or [],
        "adapter_support_status": model.get("adapter_support_status"),
        "unsupported_filters_policy": model.get("unsupported_filters_policy"),
        "registry_source_reference": model.get("registry_source_reference"),
    }
