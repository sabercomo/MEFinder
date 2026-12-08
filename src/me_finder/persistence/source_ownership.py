"""Guard confirmed cross-source references in targeted replacement."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Dict, Iterable, Mapping, Optional, Sequence, Tuple

from .connection import open_readonly_snapshot
from .index_build import dict_rows

_BATCH_SIZE = 500
_DIRECT_OWNER_TABLES = (
    "source_files",
    "volumes",
    "paragraphs",
    "page_anchors",
    "pdf_pages",
    "pdf_page_mappings",
    "pdf_import_runs",
    "audit_issues",
    "works",
    "toc_entries",
)
_REFERENCE_RELATIONS: Tuple[Tuple[str, str, Tuple[Tuple[str, str], ...]], ...] = (
    (
        "volumes",
        "volume_id",
        (
            ("works", "volume_id"),
            ("toc_entries", "volume_id"),
            ("paragraphs", "volume_id"),
            ("page_anchors", "volume_id"),
        ),
    ),
    (
        "works",
        "work_id",
        (
            ("works", "parent_work_id"),
            ("toc_entries", "work_id"),
            ("paragraphs", "work_id"),
            ("page_anchors", "work_id"),
        ),
    ),
    (
        "paragraphs",
        "paragraph_id",
        (
            ("page_anchors", "start_paragraph_id"),
            ("page_anchors", "end_paragraph_id"),
            ("page_anchors", "paragraph_id"),
        ),
    ),
)

RefMap = Dict[str, Tuple[str, str]]


def _normalize_incoming_id(value: object, table: str, field: str) -> Optional[str]:
    """Validate an incoming owner/reference field against SQLite TEXT binding.

    ``None`` and ``""`` remain legacy unknowns. ``bool`` and ``float`` are
    rejected because Python ``str()`` diverges from SQLite ``TEXT`` affinity
    (e.g. ``True`` binds as ``'1'``, ``1e20`` binds as ``'1.0e+20'``).
    """
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError(f"{table}: {field} must be a string identifier, got {value!r}")
    return value if isinstance(value, str) else str(int(value))


def _require_source_id(source_id: object) -> str:
    normalized = _normalize_incoming_id(source_id, "source_files", "source_file_id")
    if normalized is None:
        raise ValueError("source_files: source_file_id is required")
    return normalized


def _stored_id(value: object) -> Optional[str]:
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return str(int(value))
    return None


def _payload_dict(raw: object) -> Dict[str, object]:
    if not isinstance(raw, str) or not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _first_foreign_owner(candidates: Sequence[object], source_id: str) -> Optional[str]:
    for candidate in candidates:
        owner = _stored_id(candidate)
        if owner is not None and owner != source_id:
            return owner
    return None


def _batched(ids: Iterable[str]) -> Iterable[list[str]]:
    ordered = sorted(set(ids))
    # Keep below older SQLite builds' parameter limits.
    for offset in range(0, len(ordered), _BATCH_SIZE):
        yield ordered[offset : offset + _BATCH_SIZE]


def _check_owner_row(item: Mapping[str, object], table: str, expected_source_id: str) -> None:
    raw_owner = item.get("source_file_id")
    owner = _normalize_incoming_id(raw_owner, table, "source_file_id")
    if owner is not None and owner != expected_source_id:
        raise ValueError(
            f"{table}: source_file_id {raw_owner!r} does not match {expected_source_id!r}"
        )


# A blank or absent owner is a legacy unknown, not proof of another owner.
def validate_explicit_owners(
    extracted: Dict[str, object],
    source_id: str,
    *,
    source: Optional[Mapping[str, object]] = None,
) -> None:
    """Reject explicit foreign or non-identifier ``source_file_id`` values."""
    expected_source_id = _require_source_id(source_id)
    if source is not None:
        _check_owner_row(source, "source_files", expected_source_id)
    for table in _DIRECT_OWNER_TABLES:
        for item in dict_rows(extracted, table):
            _check_owner_row(item, table, expected_source_id)


def _collect_external_refs(extracted: Dict[str, object]) -> Dict[str, RefMap]:
    external: Dict[str, RefMap] = {}
    for target, key, fields in _REFERENCE_RELATIONS:
        incoming: set[str] = set()
        for row in dict_rows(extracted, target):
            raw_key = row.get(key)
            normalized_key = _normalize_incoming_id(raw_key, target, key)
            # Match index_build's ``if item.get(key)`` filter so falsy IDs like
            # int 0 cannot shadow existing rows without failing PK INSERT.
            if normalized_key is not None and raw_key:
                incoming.add(normalized_key)
        refs: RefMap = {}
        for table, field in fields:
            for row in dict_rows(extracted, table):
                normalized_value = _normalize_incoming_id(row.get(field), table, field)
                if normalized_value is not None and normalized_value not in incoming:
                    refs.setdefault(normalized_value, (table, field))
        external[target] = refs
    return external


def _foreign_volume_owners(
    connection: sqlite3.Connection,
    volume_ids: Iterable[str],
    source_id: str,
) -> Dict[str, str]:
    foreign: Dict[str, str] = {}
    for batch in _batched(volume_ids):
        marks = ",".join("?" for _ in batch)
        for volume_id, typed_owner, raw_payload in connection.execute(
            "SELECT volume_id, source_file_id, payload_json "
            f"FROM volumes WHERE volume_id IN ({marks})",
            batch,
        ):
            payload = _payload_dict(raw_payload)
            owner = _first_foreign_owner((typed_owner, payload.get("source_file_id")), source_id)
            if owner is not None:
                foreign[str(volume_id)] = owner
    return foreign


def _foreign_work_owners(
    connection: sqlite3.Connection,
    work_ids: Iterable[str],
    source_id: str,
) -> Dict[str, str]:
    work_rows: Dict[str, Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]] = {}
    frontier = set(work_ids)
    referenced_volumes: set[str] = set()
    while frontier:
        pending = sorted(frontier - work_rows.keys())
        frontier.clear()
        for batch in _batched(pending):
            marks = ",".join("?" for _ in batch)
            for work_id, typed_volume, raw_payload in connection.execute(
                f"SELECT work_id, volume_id, payload_json FROM works WHERE work_id IN ({marks})",
                batch,
            ):
                payload = _payload_dict(raw_payload)
                typed_vid = _stored_id(typed_volume)
                payload_vid = _stored_id(payload.get("volume_id"))
                payload_owner = _stored_id(payload.get("source_file_id"))
                parent_id = _stored_id(payload.get("parent_work_id"))
                work_rows[str(work_id)] = (typed_vid, payload_vid, payload_owner, parent_id)
                if typed_vid is not None:
                    referenced_volumes.add(typed_vid)
                if payload_vid is not None:
                    referenced_volumes.add(payload_vid)
                if parent_id is not None and parent_id not in work_rows:
                    frontier.add(parent_id)

    volume_foreign = _foreign_volume_owners(connection, referenced_volumes, source_id)
    foreign: Dict[str, str] = {}
    for root_id in sorted(set(work_ids)):
        seen: set[str] = set()
        current: Optional[str] = root_id
        while current is not None and current not in seen:
            seen.add(current)
            entry = work_rows.get(current)
            if entry is None:
                break
            typed_vid, payload_vid, payload_owner, parent_id = entry
            owner = (
                (volume_foreign.get(typed_vid) if typed_vid is not None else None)
                or (volume_foreign.get(payload_vid) if payload_vid is not None else None)
                or (payload_owner if payload_owner not in (None, source_id) else None)
            )
            if owner is not None:
                foreign[root_id] = owner
                break
            current = parent_id
    return foreign


def _raise_for_foreign(refs: RefMap, foreign_owners: Mapping[str, str], source_id: str) -> None:
    for ref in sorted(refs):
        owner = foreign_owners.get(ref)
        if owner is not None:
            table, field = refs[ref]
            raise ValueError(f"{table}: {field} {ref!r} belongs to {owner!r}, not {source_id!r}")


def _validate_external_refs(
    connection: sqlite3.Connection,
    external: Mapping[str, RefMap],
    source_id: str,
) -> None:
    volume_refs = external["volumes"]
    if volume_refs:
        _raise_for_foreign(
            volume_refs,
            _foreign_volume_owners(connection, volume_refs, source_id),
            source_id,
        )

    work_refs = external["works"]
    if work_refs:
        _raise_for_foreign(
            work_refs,
            _foreign_work_owners(connection, work_refs, source_id),
            source_id,
        )

    paragraph_refs = external["paragraphs"]
    if not paragraph_refs:
        return

    para_foreign: Dict[str, str] = {}
    para_links: Dict[str, Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]] = {}
    linked_volumes: set[str] = set()
    linked_works: set[str] = set()
    for batch in _batched(paragraph_refs):
        marks = ",".join("?" for _ in batch)
        for pid, typed_owner, typed_volume, typed_work, raw_payload in connection.execute(
            "SELECT paragraph_id, source_file_id, volume_id, work_id, payload_json "
            f"FROM paragraphs WHERE paragraph_id IN ({marks})",
            batch,
        ):
            key = str(pid)
            payload = _payload_dict(raw_payload)
            owner = _first_foreign_owner((typed_owner, payload.get("source_file_id")), source_id)
            if owner is not None:
                para_foreign[key] = owner
                continue
            typed_vid = _stored_id(typed_volume)
            payload_vid = _stored_id(payload.get("volume_id"))
            typed_wid = _stored_id(typed_work)
            payload_wid = _stored_id(payload.get("work_id"))
            para_links[key] = (typed_vid, payload_vid, typed_wid, payload_wid)
            for vid in (typed_vid, payload_vid):
                if vid is not None:
                    linked_volumes.add(vid)
            for wid in (typed_wid, payload_wid):
                if wid is not None:
                    linked_works.add(wid)

    _raise_for_foreign(paragraph_refs, para_foreign, source_id)
    if not para_links:
        return

    volume_foreign = _foreign_volume_owners(connection, linked_volumes, source_id)
    work_foreign = _foreign_work_owners(connection, linked_works, source_id)
    indirect_foreign: Dict[str, str] = {}
    for pid, (typed_vid, payload_vid, typed_wid, payload_wid) in para_links.items():
        owner = (
            (volume_foreign.get(typed_vid) if typed_vid is not None else None)
            or (volume_foreign.get(payload_vid) if payload_vid is not None else None)
            or (work_foreign.get(typed_wid) if typed_wid is not None else None)
            or (work_foreign.get(payload_wid) if payload_wid is not None else None)
        )
        if owner is not None:
            indirect_foreign[pid] = owner
    _raise_for_foreign(paragraph_refs, indirect_foreign, source_id)


def validate_foreign_references(
    connection: sqlite3.Connection,
    extracted: Dict[str, object],
    source_id: str,
) -> None:
    """Reject known foreign targets; do not reinterpret legacy unresolved IDs.

    Call inside ``BEGIN IMMEDIATE``, before purge. Incoming IDs that will
    actually be inserted can legitimately refer to one another; primary-key
    collisions still fail on ``INSERT``.
    """
    expected_source_id = _require_source_id(source_id)
    external = _collect_external_refs(extracted)
    if any(external.values()):
        _validate_external_refs(connection, external, expected_source_id)


def validate_replacement_before_backup(
    extracted: Dict[str, object],
    db_path: Path,
    source: Mapping[str, object],
    source_id: str,
) -> None:
    """Reject invalid ownership before creating or pruning multi-GB backups."""
    expected_source_id = _require_source_id(source_id)
    validate_explicit_owners(extracted, expected_source_id, source=source)
    external = _collect_external_refs(extracted)
    if not any(external.values()) or not db_path.is_file():
        return
    try:
        with open_readonly_snapshot(db_path, row_factory=None) as connection:
            _validate_external_refs(connection, external, expected_source_id)
    except sqlite3.OperationalError:
        # Defer missing-table or uninitialized-DB errors to the write transaction.
        return
