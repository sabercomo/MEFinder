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
        config = json.loads(path.read_text(encoding="utf-8"))
        base = validated_url(config["base_url"])
        key, models = config.get("api_key"), config.get("models")
        if not credential_ready(base, "") or not isinstance(key, str) or not key or not isinstance(models, list):
            return {}
        catalog = {m["id"]: m.get("images") is True for m in models
                   if isinstance(m, dict) and isinstance(m.get("id"), str) and m["id"]}
        return {"api_base": base, "api_key": key, "available_models": catalog}
    except (KeyError, OSError, TypeError, ValueError, VisionAPIError):
        return {}


def role_available(row: Mapping, *, translation: bool = False) -> bool:
    """A revoked managed model keeps its binding but cannot be invoked."""
    model = row.get("text_model" if translation else "model")
    if not model or not row.get("api_base") or not credential_ready(row.get("api_base"), row.get("api_key")):
        return False
    if row.get("managed") != "magpie":
        return True
    catalog = row.get("available_models", {})
    return model in catalog and (translation or catalog[model])


def registry_data(path: Path) -> dict:
    """Read the registry with an optional Magpie-managed connection overlaid."""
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
    bridge = magpie_connection()
    managed = next((r for r in rows if isinstance(r, dict) and r.get("managed") == "magpie"), None)
    if bridge and not managed and not data.get("magpie_hidden") and not any(
        isinstance(r, dict) and r.get("id") == MAGPIE_ID for r in rows
    ):
        managed = {"id": MAGPIE_ID, "name": "Magpie", "managed": "magpie", "enabled": True}
        rows.append(managed)
    if managed:
        managed.update({"api_base": "", "api_key": "", **bridge})
    return data


def write_registry(path: Path, data: dict) -> None:
    """Save bindings, never copying the Agent's connection into the user's ledger."""
    rows = [{k: v for k, v in r.items() if k not in ("api_key", "api_base", "available_models")}
            if r.get("managed") == "magpie" else r for r in data["providers"]]
    private_json(path, {**data, "providers": rows})


def bound_provider(path: Path, provider_id: str, *, translation: bool = False) -> VisionProviderConfig:
    """Resolve a single enabled role. Never fall back to another role or endpoint."""
    row = next((r for r in registry_data(path)["providers"] if r.get("id") == provider_id), None)
    if row is None or not row.get("enabled", True):
        raise VisionAPIError("所选接口已停用或已删除。")
    model = row.get("text_model" if translation else "model")
    base = row.get("api_base")
    if not role_available(row, translation=translation):
        raise VisionAPIError("所选接口尚未配置此用途。")
    return VisionProviderConfig(provider_id, str(row.get("name") or provider_id), validated_url(base),
                                str(row.get("api_key") or ""), str(model),
                                use_env_proxy=bool(row.get("use_env_proxy")))
