"""Guard confirmed cross-source references in targeted replacement."""
from __future__ import annotations

import sqlite3
from typing import Dict

from .index_build import dict_rows


# A blank or absent owner is a legacy unknown, not proof of another owner.
def validate_explicit_owners(extracted: Dict[str, object], source_id: str) -> None:
    for table in ("volumes", "paragraphs", "page_anchors", "pdf_pages",
                  "pdf_page_mappings", "pdf_import_runs", "audit_issues", "works", "toc_entries"):
        for item in dict_rows(extracted, table):
            owner = item.get("source_file_id")
            if owner not in (None, "") and str(owner) != source_id:
                raise ValueError(f"{table}: source_file_id {owner!r} does not match {source_id!r}")


def validate_foreign_references(connection: sqlite3.Connection,
                                extracted: Dict[str, object], source_id: str) -> None:
    """Reject known foreign targets; do not reinterpret legacy unresolved IDs.

    Call inside BEGIN IMMEDIATE, before purge. Incoming IDs can legitimately
    refer to one another; primary-key collisions still fail on INSERT.
    """
    relations = {
        "volumes": ("volume_id", (
            ("works", "volume_id"), ("toc_entries", "volume_id"),
            ("paragraphs", "volume_id"), ("page_anchors", "volume_id"),
        ), "SELECT v.volume_id, v.source_file_id FROM volumes v WHERE v.volume_id IN ({})"),
        "works": ("work_id", (
            ("works", "parent_work_id"), ("toc_entries", "work_id"),
            ("paragraphs", "work_id"), ("page_anchors", "work_id"),
        ), (
            # A legacy volume may have no typed owner while its work declares one.
            "SELECT w.work_id, COALESCE(NULLIF(v.source_file_id, ''), "
            "CASE WHEN json_valid(w.payload_json) THEN json_extract(w.payload_json, '$.source_file_id') END) "
            "FROM works w LEFT JOIN volumes v ON v.volume_id=w.volume_id WHERE w.work_id IN ({})"
        )),
        "paragraphs": ("paragraph_id", (
            ("page_anchors", "start_paragraph_id"), ("page_anchors", "end_paragraph_id"),
            ("page_anchors", "paragraph_id"),
        ), "SELECT p.paragraph_id, p.source_file_id FROM paragraphs p WHERE p.paragraph_id IN ({})"),
    }
    for target, (key, fields, query) in relations.items():
        incoming = {str(row[key]) for row in dict_rows(extracted, target) if row.get(key) not in (None, "")}
        refs = {}
        for table, field in fields:
            for row in dict_rows(extracted, table):
                value = row.get(field)
                if value not in (None, "") and str(value) not in incoming:
                    refs.setdefault(str(value), (table, field))
        ids = sorted(refs)
        # Keep below older SQLite builds' parameter limits.
        for offset in range(0, len(ids), 500):
            batch = ids[offset:offset + 500]
            for ref, owner in connection.execute(query.format(",".join("?" for _ in batch)), batch):
                if owner not in (None, "") and str(owner) != source_id:
                    table, field = refs[str(ref)]
                    raise ValueError(f"{table}: {field} {ref!r} belongs to {owner!r}, not {source_id!r}")
