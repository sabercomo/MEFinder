"""Work manifest, checkpoint normalization, and progress helpers for vision PDF parsing."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Dict, Mapping, Optional, Sequence

from ..import_resume import (
    load_json_object,
    refresh_manifest_progress,
    resume_summary,
    utc_now_iso,
)
from .openai_compatible import VisionProviderConfig


VISION_PARSER_VERSION = "openai-compatible-vision-v2"
VISION_PROMPT_VERSION = "literal-transcription-v1"
VISION_RENDER_LONGEST_EDGE = 1800
VISION_RENDER_MIN_SCALE = 1.0
VISION_RENDER_MAX_SCALE = 2.0


def atomic_write_json_list(path: Path, payload: Sequence[Mapping[str, object]]) -> Path:
    """Atomically publish the list format consumed by ``pdf_extractors``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            encoder = json.JSONEncoder(
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            handle.write("[")
            for index, item in enumerate(payload):
                if index:
                    handle.write(",")
                for chunk in encoder.iterencode(item):
                    handle.write(chunk)
            handle.write("]\n")
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()
    return path


def relative_to_root(path: Path, root: Path) -> str:
    """Return path relative to repository/runtime root, or resolved fallback."""
    try:
        return str(Path(path).resolve().relative_to(Path(root).resolve()))
    except ValueError:
        return str(Path(path).resolve())


def vision_parse_options(provider: VisionProviderConfig) -> Dict[str, object]:
    """Options whose changes make old page checkpoints unsafe to reuse."""
    return {
        "provider_id": provider.provider_id,
        "api_base": provider.api_base,
        "model": provider.model,
        "parser_version": VISION_PARSER_VERSION,
        "prompt_version": VISION_PROMPT_VERSION,
        "render_longest_edge": VISION_RENDER_LONGEST_EDGE,
        "render_min_scale": VISION_RENDER_MIN_SCALE,
        "render_max_scale": VISION_RENDER_MAX_SCALE,
    }


def new_vision_work_manifest(
    *,
    root: Path,
    pdf_path: Path,
    source_file_id: str,
    provider: VisionProviderConfig,
    file_hash: str,
    total_pages: int,
    parse_options: Mapping[str, object],
    parse_options_fingerprint: str,
    task_id: str,
    result_dir: Path,
) -> Dict[str, object]:
    """Create the initial page-resumable work manifest for vision PDF parsing."""
    pages: list[Dict[str, object]] = [
        {
            "page_number": page_idx + 1,
            "page_idx": page_idx,
            "status": "pending",
            "attempts": 0,
            "checkpoint": relative_to_root(
                result_dir / "pages" / f"page-{page_idx + 1:06d}.json",
                root,
            ),
        }
        for page_idx in range(total_pages)
    ]
    manifest: Dict[str, object] = {
        "api": "openai_compatible_vision",
        "parser": "openai_compatible",
        "parser_version": VISION_PARSER_VERSION,
        "pdf_path": str(pdf_path),
        "file_name": pdf_path.name,
        "file_hash": file_hash,
        "data_id_prefix": source_file_id,
        "total_pages": total_pages,
        "provider_id": provider.provider_id,
        "provider_name": provider.name,
        "model": provider.model,
        "parse_options": dict(parse_options),
        "parse_options_fingerprint": parse_options_fingerprint,
        "task_id": task_id,
        "result_dir": relative_to_root(result_dir, root),
        "created_at": utc_now_iso(),
        "resume_count": 0,
        "pages": pages,
    }
    return refresh_manifest_progress(manifest, units=pages)


def normalize_vision_work_pages(
    manifest: Dict[str, object],
    *,
    root: Path,
    result_dir: Path,
    total_pages: int,
) -> list[Dict[str, object]]:
    """Normalize persisted work-manifest page entries and convert stale running to interrupted."""
    existing = {
        int(item.get("page_idx")): dict(item)
        for item in manifest.get("pages", [])
        if isinstance(item, dict)
        and isinstance(item.get("page_idx"), int)
        and 0 <= int(item["page_idx"]) < total_pages
    }
    pages: list[Dict[str, object]] = []
    for page_idx in range(total_pages):
        item = existing.get(page_idx, {})
        status = str(item.get("status") or "pending").lower()
        if status == "running":
            status = "interrupted"
        try:
            attempts = max(0, int(item.get("attempts") or 0))
        except (TypeError, ValueError):
            attempts = 0
        pages.append(
            {
                **item,
                "page_number": page_idx + 1,
                "page_idx": page_idx,
                "status": status,
                "attempts": attempts,
                "checkpoint": relative_to_root(
                    result_dir / "pages" / f"page-{page_idx + 1:06d}.json",
                    root,
                ),
            }
        )
    manifest["pages"] = pages
    return pages


def load_valid_vision_page_checkpoint(
    path: Path,
    *,
    page_idx: int,
    file_hash: str,
    provider: VisionProviderConfig,
    parse_options_fingerprint: str,
) -> Optional[Dict[str, object]]:
    """Load and validate an existing per-page vision transcription checkpoint."""
    try:
        checkpoint = load_json_object(path)
    except Exception:
        return None
    if checkpoint is None:
        return None
    if not (
        checkpoint.get("type") == "text"
        and isinstance(checkpoint.get("text"), str)
        and checkpoint.get("parser") == "openai_compatible"
        and checkpoint.get("page_idx") == page_idx
        and checkpoint.get("file_hash") == file_hash
        and checkpoint.get("provider_id") == provider.provider_id
        and checkpoint.get("model") == provider.model
        and checkpoint.get("parse_options_fingerprint") == parse_options_fingerprint
    ):
        return None
    return checkpoint


def vision_progress_payload(
    manifest: Mapping[str, object],
    *,
    provider: VisionProviderConfig,
    page: Optional[int] = None,
    page_status: Optional[str] = None,
) -> Dict[str, object]:
    """Build progress callback payload for vision PDF parsing."""
    summary = resume_summary(manifest)
    payload: Dict[str, object] = {
        "phase": "vision_processing",
        "completed": summary["completed_page_count"],
        "total": summary["total_pages"],
        "provider_id": provider.provider_id,
        "provider_name": provider.name,
        "resume": summary,
    }
    if page is not None:
        payload["page"] = page
    if page_status:
        payload["page_status"] = page_status
    return payload
