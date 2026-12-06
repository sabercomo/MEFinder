"""Move pre-A2 local credentials into role-bound registry rows at desktop startup."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from .api_registry import private_json, repair_legacy_agent_state, resolve_vision_config_path, stored_registry, write_registry
from .general_model import GENERAL_MODEL_PROVIDER_ID, resolve_general_model_config_path


def migrate_api_bindings(root: Path) -> None:
    """Publish the registry first. A retry after interruption reuses its migration IDs."""
    vision = resolve_vision_config_path(root)
    general = resolve_general_model_config_path(root)
    translation = root / "config/text_translation.local.json"
    updates = []
    data = stored_registry(vision)
    repaired = repair_legacy_agent_state(data)
    rows = data["providers"]
    def add(old: dict, origin: str, name: str, model: str, text: str) -> dict:
        existing = next((r for r in rows if r.get("migration_source") == origin), None)
        if existing:
            return existing
        record = {"id": "provider-" + uuid4().hex[:12], "name": name, "api_base": old["api_base"],
                  "api_key": old.get("api_key", ""), "model": model, "text_model": text,
                  "enabled": True, "use_env_proxy": bool(old.get("use_env_proxy")), "migration_source": origin}
        rows.append(record)
        return record
    g = json.loads(general.read_text(encoding="utf-8")) if general.is_file() else {}
    if not isinstance(g, dict):
        raise ValueError("通用本地模型配置不是对象")
    general_id = g.get("selected_provider_id", "")
    if "selected_provider_id" not in g and g.get("api_base"):
        record = add(g, "general", g.get("name") or "通用本地模型", g.get("model", ""), "")
        record["enabled"] = bool(g.get("enabled"))
        general_id = record["id"]
        updates.append((general, {"enabled": record["enabled"], "selected_provider_id": general_id}))
    tr = json.loads(translation.read_text(encoding="utf-8")) if translation.is_file() else {}
    if not isinstance(tr, dict):
        raise ValueError("文本翻译配置不是对象")
    if tr and tr.get("mode") != "bound":
        target = tr.get("provider_id", "")
        model = tr.get("model", "")
        if tr.get("mode") == "custom" and tr.get("api_base"):
            record = add(tr, "translation", "独立翻译接口", "", model)
            target = record["id"]
        else:
            target = general_id if target == GENERAL_MODEL_PROVIDER_ID else target
            record = next((r for r in rows if r.get("id") == target), None)
            if record is not None and model:
                record["text_model"] = model
        updates.append((translation, {**tr, "mode": "bound", "provider_id": target,
                                      "model": "", "api_base": "", "api_key": ""}))
    if updates or repaired:
        write_registry(vision, data)
        for path, record in updates:
            private_json(path, record)
