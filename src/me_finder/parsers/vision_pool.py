"""Model-pool normalization and fallback binding for vision providers.

The 0.6.9 settings redesign lets one provider expose a pool of enabled
models instead of a single model per role.  These helpers normalize the
pool fields stored next to the provider registry and resolve the fallback
target; they never touch the filesystem.
"""

from __future__ import annotations

import re
from typing import Dict, Mapping, Sequence

from .api_registry import role_available

MAX_CATALOG_MODEL_COUNT = 200


def provider_summary(provider: Mapping[str, object]) -> Dict[str, object]:
    api_key = str(provider.get("api_key") or "").strip()
    managed = provider.get("managed") == "magpie"
    model = str(provider.get("model") or "")
    text_model = str(provider.get("text_model") or "")
    enabled_models = effective_enabled_models(provider, managed=managed)
    model_mode = normalize_model_mode(provider.get("model_mode"))
    catalog_models = (
        sorted((provider.get("available_models") or {}).keys())
        if managed
        else normalize_custom_models(
            provider.get("catalog_models"),
            *enabled_models,
            *(normalize_custom_models(provider.get("custom_models"), model, text_model)
              if "enabled_models" not in provider else []),
            limit=MAX_CATALOG_MODEL_COUNT,
        )
    )
    candidates = normalize_custom_models(
        catalog_models if model_mode == "all" else enabled_models,
        *enabled_models, limit=MAX_CATALOG_MODEL_COUNT,
    )
    return {
        "id": str(provider.get("id") or ""),
        "name": str(provider.get("name") or "未命名接口"),
        "api_type": "openai_compatible",
        "api_base": str(provider.get("api_base") or ""),
        "model": model,
        "enabled": bool(provider.get("enabled", True)),
        "managed": managed,
        "text_model": text_model,
        "text_configured": role_available(provider, translation=True),
        "configured": role_available(provider),
        "has_api_key": bool(api_key),
        "custom_models": [] if managed else normalize_custom_models(
            provider.get("custom_models"), model, text_model
        ),
        "preset_id": normalize_short_id(provider.get("preset_id")),
        "region_id": normalize_short_id(provider.get("region_id")),
        "model_mode": model_mode,
        "enabled_models": enabled_models,
        "saved_enabled_models": normalize_custom_models(provider.get("enabled_models"))
            if isinstance(provider.get("enabled_models"), list) else enabled_models,
        "pool_explicit": "enabled_models" in provider or model_mode == "all",
        "pool_models": [m for m in candidates if role_available(provider, translation=True, model_override=m)],
        "vision_pool_models": [m for m in candidates if role_available(provider, model_override=m)],
        "catalog_models": catalog_models,
        "model_names": normalize_model_names(provider.get("model_names")),
        "pool_configured": any(role_available(provider, translation=True, model_override=m) for m in candidates),
    }


def eligible_provider_ids(providers: object) -> list[str]:
    if not isinstance(providers, list):
        return []
    return [
        str(item.get("id")).strip()
        for item in providers
        if isinstance(item, dict)
        and str(item.get("id") or "").strip()
        and item.get("enabled", True)
        and role_available(item)
    ]


def normalize_short_id(value: object, max_len: int = 64) -> str:
    raw = str(value or "").strip()
    if not raw or len(raw) > max_len or not re.fullmatch(r"[A-Za-z0-9._-]+", raw):
        return ""
    return raw


def normalize_model_mode(value: object) -> str:
    return "all" if str(value or "").strip().lower() == "all" else "picked"


def normalize_model_names(raw: object) -> Dict[str, str]:
    if not isinstance(raw, Mapping):
        return {}
    cleaned: Dict[str, str] = {}
    for key, val in raw.items():
        if not isinstance(key, str) or not isinstance(val, str):
            continue
        model_id = key.strip()
        alias = val.strip()
        if not model_id or not alias or len(model_id) > 160 or len(alias) > 120:
            continue
        if not model_id.isprintable() or not alias.isprintable():
            continue
        cleaned[model_id] = alias
        if len(cleaned) >= MAX_CATALOG_MODEL_COUNT:
            break
    return cleaned


def normalize_custom_models(
    raw_models: object, *extra_models: object, limit: int = 100
) -> list[str]:
    """Return unique printable custom model IDs in insertion order."""
    candidates: list[object] = list(raw_models) if isinstance(raw_models, list) else []
    candidates.extend(extra_models)
    seen: set[str] = set()
    normalized: list[str] = []
    for item in candidates:
        if not isinstance(item, str):
            continue
        model_id = item.strip()
        if not model_id or len(model_id) > 160 or not model_id.isprintable() or model_id in seen:
            continue
        seen.add(model_id)
        normalized.append(model_id)
        if len(normalized) >= limit:
            break
    return normalized


def effective_enabled_models(
    provider: Mapping[str, object], *, managed: bool
) -> list[str]:
    model = str(provider.get("model") or "").strip()
    text_model = str(provider.get("text_model") or "").strip()
    if "enabled_models" in provider and isinstance(provider.get("enabled_models"), list):
        items = normalize_custom_models(provider.get("enabled_models"))
        if managed and isinstance(provider.get("available_models"), Mapping):
            avail = provider["available_models"]
            items = [m for m in items if m in avail]
        return items
    extras = () if managed else (provider.get("custom_models") or [])
    return normalize_custom_models([], model, text_model, *extras)


def fallback_target(
    providers: Sequence[Mapping[str, object]],
    raw_provider_id: object,
    raw_model: object,
    fallback_default_id: str,
) -> tuple[str, str]:
    pid = str(raw_provider_id or "").strip()
    model = str(raw_model or "").strip()
    if pid:
        row = next((r for r in providers if str(r.get("id") or "") == pid), None)
        if row is not None and row.get("enabled", True):
            chosen_model = model or str(row.get("model") or "").strip()
            if role_available(row, model_override=chosen_model or None):
                return pid, chosen_model
        # An explicit pin is not permission to send the document elsewhere.
        return "", ""
    if fallback_default_id:
        row = next(
            (r for r in providers if str(r.get("id") or "") == fallback_default_id),
            None,
        )
        if row is not None and row.get("enabled", True) and role_available(row):
            return fallback_default_id, str(row.get("model") or "").strip()
    return "", ""
