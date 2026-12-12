"""Shared on-disk OpenAI-compatible endpoints and their independent role bindings."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Mapping
from urllib.parse import urlparse

from .openai_compatible import VisionAPIError, VisionProviderConfig, validated_url

VISION_STORE = Path("config/vision_api.local.json")
MAGPIE_ID = "magpie-agent"
_DISCOVERED_MAGPIE = {"id": MAGPIE_ID, "name": "Magpie", "managed": "magpie", "enabled": True}


def resolve_vision_config_path(root: Path | None = None) -> Path:
    """Locate the existing store; an upgrade must not orphan saved credentials."""
    override = os.environ.get("ME_FINDER_VISION_CONFIG", "").strip()
    return Path(override) if override else (root or Path()) / VISION_STORE


def private_json(path: Path, record: Mapping) -> None:
    """Replace a local configuration atomically, with owner-only permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            with handle:
                json.dump(record, handle, indent=2, ensure_ascii=False)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def credential_ready(base: object, key: object) -> bool:
    """Loopback model servers need not require authentication."""
    try:
        host = urlparse(str(base or "")).hostname
    except ValueError:
        return False
    return bool(key) or host in {"localhost", "127.0.0.1", "::1"}


def magpie_connection() -> dict:
    """Read the one local Agent plugin connection; never forward it to a nonlocal host."""
    path = Path(os.environ.get("ME_FINDER_MAGPIE_CONNECTION") or Path.home() / ".config/mefinder/magpie-agent.json")
    try:
        with path.open(encoding="utf-8") as stream:
            config = json.load(stream)
            stat = os.fstat(stream.fileno())
        base = validated_url(config["base_url"])
        key, models = config.get("api_key"), config.get("models")
        if not credential_ready(base, "") or not isinstance(key, str) or not key or not isinstance(models, list):
            return {}
        catalog = {m["id"]: m.get("images") is True for m in models
                   if isinstance(m, dict) and isinstance(m.get("id"), str) and m["id"]}
        # Scope a local dismissal to this bridge publication, not to a key or URL.
        return {"api_base": base, "api_key": key, "available_models": catalog,
                "_bridge_revision": f"{stat.st_dev}:{stat.st_ino}:{stat.st_mtime_ns}"}
    except (KeyError, OSError, TypeError, ValueError, VisionAPIError):
        return {}


def model_in_pool(row: Mapping, model: str) -> bool:
    """Legacy rows have no explicit pool; an explicit empty list grants nothing."""
    picked = row.get("enabled_models")
    if not isinstance(picked, list) and "enabled_models" not in row:
        # Pre-pool configurations allowed explicit manual model bindings.
        if row.get("model_mode") != "all":
            return True
    if not isinstance(picked, list):
        picked = []
    if row.get("model_mode") == "all":
        catalog = row.get("available_models", {}) if row.get("managed") == "magpie" else row.get("catalog_models", [])
        if isinstance(catalog, (list, Mapping)) and model in catalog:
            return True
    return model in picked


def role_available(row: Mapping, *, translation: bool = False, model_override: str | None = None) -> bool:
    """A revoked or locally disabled model keeps its binding but cannot be invoked."""
    model = model_override if model_override is not None else row.get("text_model" if translation else "model")
    if not isinstance(model, str) or not model or not row.get("api_base") or not credential_ready(row.get("api_base"), row.get("api_key")):
        return False
    if not model_in_pool(row, model):
        return False
    if row.get("managed") != "magpie":
        return True
    catalog = row.get("available_models", {})
    return isinstance(catalog, Mapping) and model in catalog and (translation or catalog[model])


def stored_registry(path: Path) -> dict:
    """Read local preferences only, without adopting a discovered connection."""
    empty = {"providers": [], "auto_fallback_from_mineru": False, "default_provider_id": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = empty
    except (OSError, ValueError) as exc:
        raise VisionAPIError("自定义 API 配置无法读取。") from exc
    if not isinstance(data, dict) or not isinstance(data.get("providers", []), list):
        raise VisionAPIError("自定义 API 配置格式无效。")
    rows = data.setdefault("providers", [])
    if any(not isinstance(row, dict) for row in rows):
        raise VisionAPIError("自定义 API 列表含无效记录。")
    return data


def repair_legacy_agent_state(data: dict) -> bool:
    """Remove only the untouched A2 discovery stub and its unscoped dismissal."""
    rows = data["providers"]
    repaired = _DISCOVERED_MAGPIE in rows
    if repaired:
        data["providers"] = [r for r in rows if r != _DISCOVERED_MAGPIE]
    if isinstance(data.get("magpie_hidden"), bool):
        del data["magpie_hidden"]
        repaired = True
    return repaired


def registry_data(path: Path) -> dict:
    """Overlay live connection data for use, keeping it separate from preferences."""
    data = stored_registry(path)
    repair_legacy_agent_state(data)
    rows = data["providers"]
    bridge = magpie_connection()
    managed = next((r for r in rows if r.get("managed") == "magpie"), None)
    if (bridge and not managed and data.get("magpie_hidden") != bridge["_bridge_revision"]
            and not any(r.get("id") == MAGPIE_ID for r in rows)):
        managed = {**_DISCOVERED_MAGPIE, "_discovered": True}
        rows.append(managed)
    if managed:
        managed.update({"api_base": "", "api_key": "", **bridge})
    return data


def write_registry(path: Path, data: dict) -> None:
    """Save bindings, never copying the Agent's connection into the user's ledger."""
    rows = [{k: v for k, v in r.items() if k not in ("api_key", "api_base", "available_models", "_bridge_revision")}
            if r.get("managed") == "magpie" else r for r in data["providers"] if not r.get("_discovered")]
    private_json(path, {**data, "providers": rows})


def bound_provider(
    path: Path,
    provider_id: str,
    *,
    translation: bool = False,
    model_override: str | None = None,
) -> VisionProviderConfig:
    """Resolve a single enabled role. Never fall back to another role or endpoint."""
    row = next((r for r in registry_data(path)["providers"] if r.get("id") == provider_id), None)
    if row is None or not row.get("enabled", True):
        raise VisionAPIError("所选接口已停用或已删除。")
    model = model_override if model_override is not None else row.get("text_model" if translation else "model")
    base = row.get("api_base")
    if not role_available(row, translation=translation, model_override=model_override):
        raise VisionAPIError("所选接口尚未配置此用途。")
    return VisionProviderConfig(provider_id, str(row.get("name") or provider_id), validated_url(base),
                                str(row.get("api_key") or ""), str(model),
                                use_env_proxy=bool(row.get("use_env_proxy")))
