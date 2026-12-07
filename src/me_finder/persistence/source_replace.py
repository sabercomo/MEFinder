"""Replace or remove source-owned index rows on one SQLite transaction."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from .connection import connect_index
from .index_build import (
    compact_json,
    dict_rows,
    insert_remaining_index_rows,
    insert_source_files,
)
from .index_schema import ANCHOR_SPEC_VERSION


def delete_page_anchors_for_source(
    connection: sqlite3.Connection,
    source_file_id: str,
) -> int:
    """Delete current and legacy-v2 anchors owned by one source.

    Older writers left ``page_anchors.paragraph_id`` NULL because of the
    field-name mismatch.  Their canonical ownership data is still present in
    payload_json, so source deletion must consult source/start/end there as
    well as the repaired typed start-paragraph alias.
    """

    # Keep current typed rows entirely inside SQLite.  Expanding every
    # paragraph id into an ``IN (?, ...)`` list crosses SQLite's variable
    # limit for large books (32,766 on the Windows build).
    typed_anchor_filter = (
        "paragraph_id IN ("
        "SELECT paragraph_id FROM paragraphs WHERE source_file_id = ?"
        ")"
    )
    deleted_count = int(
        connection.execute(
            f"SELECT COUNT(*) FROM page_anchors WHERE {typed_anchor_filter}",
            (source_file_id,),
        ).fetchone()[0]
    )
    connection.execute(
        f"DELETE FROM page_anchors WHERE {typed_anchor_filter}",
        (source_file_id,),
    )

    # Legacy NULL-typed rows still need payload inspection.  Materializing the
    # ids for Python membership tests is safe here because they are no longer
    # rebound as one SQL statement's parameters.
    paragraph_ids = {
        str(row[0])
        for row in connection.execute(
            "SELECT paragraph_id FROM paragraphs WHERE source_file_id = ?",
            (source_file_id,),
        )
    }

    # Only old buggy v2 rows require payload inspection.  Correctly written
    # anchors are handled by the typed-column delete above, avoiding a
    # full JSON scan for every source in ordinary batch removals.
    owned_row_ids: List[int] = []
    for row_id, raw_payload in connection.execute(
        "SELECT row_id, payload_json FROM page_anchors WHERE paragraph_id IS NULL"
    ):
        belongs_to_source = False
        try:
            payload = json.loads(raw_payload) if raw_payload else {}
        except (TypeError, ValueError, json.JSONDecodeError):
            payload = {}
        if isinstance(payload, dict):
            payload_source_id = str(payload.get("source_file_id") or "")
            start_paragraph_id = str(payload.get("start_paragraph_id") or "")
            end_paragraph_id = str(payload.get("end_paragraph_id") or "")
            belongs_to_source = belongs_to_source or (
                payload_source_id == source_file_id
                or start_paragraph_id in paragraph_ids
                or end_paragraph_id in paragraph_ids
            )
        if belongs_to_source:
            owned_row_ids.append(int(row_id))
    if owned_row_ids:
        connection.executemany(
            "DELETE FROM page_anchors WHERE row_id = ?",
            [(row_id,) for row_id in owned_row_ids],
        )
    return deleted_count + len(owned_row_ids)


# 每份快照都是整个索引的完整副本。真实语料下单份就有 3.5GB，不设上限时
# 一次批量删除就能在数据目录里堆出几百 GB。


def _purge_source_rows(
    connection: sqlite3.Connection,
    source_file_id: str,
    *,
    clear_group_membership: bool = False,
) -> int:
    """Remove one source's rows on an open transaction and return deleted anchor count."""

    volume_ids = [
        str(row[0])
        for row in connection.execute(
            "SELECT volume_id FROM volumes WHERE source_file_id = ?", (source_file_id,)
        ).fetchall()
    ]
    work_ids: List[str] = []
    if volume_ids:
        placeholders = ",".join("?" for _ in volume_ids)
        work_ids = [
            str(row[0])
            for row in connection.execute(
                f"SELECT work_id FROM works WHERE volume_id IN ({placeholders})", volume_ids
            ).fetchall()
        ]
    anchor_count = delete_page_anchors_for_source(connection, source_file_id)
    if volume_ids:
        placeholders = ",".join("?" for _ in volume_ids)
        connection.execute(
            f"DELETE FROM toc_entries WHERE volume_id IN ({placeholders})", volume_ids
        )
    if work_ids:
        placeholders = ",".join("?" for _ in work_ids)
        connection.execute(
            f"DELETE FROM toc_entries WHERE work_id IN ({placeholders})", work_ids
        )
        connection.execute(f"DELETE FROM works WHERE work_id IN ({placeholders})", work_ids)
    if clear_group_membership:
        timestamp = datetime.now(timezone.utc).isoformat()
        connection.execute(
            "UPDATE document_groups SET base_source_file_id = NULL, updated_at = ? "
            "WHERE base_source_file_id = ?",
            (timestamp, source_file_id),
        )
        connection.execute(
            "DELETE FROM document_group_members WHERE source_file_id = ?",
            (source_file_id,),
        )
    connection.execute("DELETE FROM paragraphs WHERE source_file_id = ?", (source_file_id,))
    for table in ("pdf_pages", "pdf_page_mappings", "pdf_import_runs", "audit_issues"):
        connection.execute(f"DELETE FROM {table} WHERE source_file_id = ?", (source_file_id,))
    connection.execute("DELETE FROM volumes WHERE source_file_id = ?", (source_file_id,))
    connection.execute("DELETE FROM source_files WHERE source_file_id = ?", (source_file_id,))
    return anchor_count


def _refresh_metadata_totals(
    connection: sqlite3.Connection,
    *,
    include_anchor_spec: bool = False,
) -> Dict[str, int]:
    """Recompute and persist index-wide source and paragraph counters."""

    totals: Dict[str, int] = {
        "source_count": connection.execute("SELECT COUNT(*) FROM source_files").fetchone()[0],
        "paragraph_count": connection.execute("SELECT COUNT(*) FROM paragraphs").fetchone()[0],
        "eligible_paragraph_count": connection.execute(
            "SELECT COUNT(*) FROM paragraphs WHERE eligible_for_search = 1"
        ).fetchone()[0],
    }
    if include_anchor_spec:
        totals["anchor_spec_version"] = ANCHOR_SPEC_VERSION
    connection.executemany(
        "INSERT OR REPLACE INTO metadata(key, value_json) VALUES (?, ?)",
        [(key, compact_json(value)) for key, value in totals.items()],
    )
    return totals


def replace_source_rows(
    extracted: Dict[str, object],
    db_path: Path,
    source: Dict[str, object],
    source_id: str,
    backup_path: Path | None,
) -> Dict[str, object]:
    """Reject conflicting ownership and replace one source atomically."""

    # Do not rewrite explicit IDs; legacy rows may omit them or leave them blank.
    for table in ("volumes", "paragraphs", "page_anchors", "pdf_pages",
                  "pdf_page_mappings", "pdf_import_runs", "audit_issues"):
        for item in dict_rows(extracted, table):
            owner = item.get("source_file_id")
            if owner not in (None, "") and str(owner) != source_id:
                raise ValueError(f"{table}: source_file_id {owner!r} does not match {source_id!r}")

    connection = connect_index(db_path, write=True, row_factory=None)
    try:
        connection.execute("BEGIN IMMEDIATE")
        _purge_source_rows(connection, source_id)
        insert_source_files(connection, [source], source_id_override=source_id)
        paragraphs = dict_rows(extracted, "paragraphs")
        insert_remaining_index_rows(
            connection,
            extracted,
            dict_rows(extracted, "volumes"),
            dict_rows(extracted, "works"),
            paragraphs,
            dict_rows(extracted, "page_anchors"),
            dict_rows(extracted, "pdf_pages"),
            dict_rows(extracted, "pdf_page_mappings"),
            source_id_override=source_id,
            replace_works=False,
        )
        totals = _refresh_metadata_totals(connection, include_anchor_spec=True)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return {
        "source_file_id": source_id,
        "paragraph_count": len(paragraphs),
        "eligible_paragraph_count": sum(
            1 for item in paragraphs if item.get("eligible_for_search")
        ),
        "backup_path": str(backup_path) if backup_path else None,
        **totals,
    }


def _delete_one_source(connection: sqlite3.Connection, source_file_id: str) -> Dict[str, int]:
    """Delete one source's rows on an open transaction and report the counts."""

    source = connection.execute(
        "SELECT source_type FROM source_files WHERE source_file_id = ?", (source_file_id,)
    ).fetchone()
    if source is None:
        raise ValueError("文献不存在。")
    if str(source[0]) not in {"pdf", "word"}:
        raise ValueError("当前移除服务仅允许处理 PDF 或 Word 文献。")
    counts: Dict[str, int] = {
        "paragraphs": connection.execute(
            "SELECT COUNT(*) FROM paragraphs WHERE source_file_id = ?", (source_file_id,)
        ).fetchone()[0],
        "pdf_pages": connection.execute(
            "SELECT COUNT(*) FROM pdf_pages WHERE source_file_id = ?", (source_file_id,)
        ).fetchone()[0],
    }
    counts["page_anchors"] = _purge_source_rows(
        connection, source_file_id, clear_group_membership=True
    )
    return counts


def delete_source_rows(
    ids: List[str], db_path: Path, backup_path: Path | None
) -> Dict[str, object]:
    """Delete validated sources in one transaction after one optional backup."""

    connection = connect_index(db_path, write=True, row_factory=None)
    deleted: Dict[str, Dict[str, int]] = {}
    try:
        connection.execute("BEGIN IMMEDIATE")
        for source_file_id in ids:
            deleted[source_file_id] = _delete_one_source(connection, source_file_id)
        totals = _refresh_metadata_totals(connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return {
        "source_file_ids": ids,
        "deleted": deleted,
        "backup_path": str(backup_path) if backup_path else None,
        **totals,
    }
