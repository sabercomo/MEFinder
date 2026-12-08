"""A targeted replacement cannot publish payloads owned by another source."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from src.me_finder.database import (
    build_database,
    delete_source_from_database,
    replace_source_in_database,
)
from src.me_finder.document_groups import combine_into_group


DIRECT_TABLES = ("volumes", "pdf_pages", "pdf_page_mappings", "pdf_import_runs", "audit_issues")


def source_rows(sid: str, text: str = "original text") -> dict:
    pid, vid, wid = f"{sid}-P", f"{sid}-V", f"{sid}-W"
    return {
        "source_files": [{"source_file_id": sid, "source_type": "pdf"}],
        "volumes": [{"source_file_id": sid, "volume_id": vid}],
        "works": [{"work_id": wid, "volume_id": vid}],
        "toc_entries": [{"work_id": wid, "volume_id": vid, "title": text}],
        "paragraphs": [{
            "source_file_id": sid, "paragraph_id": pid, "volume_id": vid, "work_id": wid,
            "source_type": "pdf", "eligible_for_search": True, "text_raw": text, "plain_text": text,
        }],
        "page_anchors": [{"source_file_id": sid, "start_paragraph_id": pid, "end_paragraph_id": pid}],
        "pdf_pages": [{"source_file_id": sid, "pdf_page_index": 0, "text_raw": text}],
        "pdf_page_mappings": [{"source_file_id": sid, "pdf_page_index": 0}],
        "pdf_import_runs": [{"source_file_id": sid, "status": "completed"}],
        "audit_issues": [{"source_file_id": sid, "issue_type": "fixture"}],
    }


class SourceReplaceOwnershipTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "index.sqlite3"
        a, b = source_rows("A"), source_rows("B")
        build_database({key: [*rows, *b[key]] for key, rows in a.items()}, self.db)
        group = combine_into_group("fixture", ["A", "B"], self.db, base_source_file_id="B")
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.executemany(
                "INSERT INTO segment_sets VALUES (?, ?, 'hash', 'sentence', '1', 'en', 'time')",
                [("set-A", "A"), ("set-B", "B")],
            )
            connection.execute(
                "INSERT INTO alignment_runs VALUES ('run-AB', ?, 'A', 'B', 'set-A', 'set-B', "
                "'fixture', '1', '{}', 'completed', 'time', 'time')",
                (group["document_group_id"],),
            )

    def replace(self, data: dict) -> None:
        replace_source_in_database(data, self.db, backup_existing=False)

    def snapshot(self, db: Path) -> tuple:
        # Include every logical row, the FTS shadow tables and schema version.
        with closing(sqlite3.connect(db)) as connection:
            return connection.execute("PRAGMA user_version").fetchone(), tuple(connection.iterdump())

    def test_each_explicit_foreign_owner_is_rejected_without_changing_the_index(self) -> None:
        for table in (*DIRECT_TABLES, "paragraphs", "page_anchors"):
            with self.subTest(table=table):
                db = self.db.with_name(f"{table}.sqlite3")
                with closing(sqlite3.connect(self.db)) as original, closing(sqlite3.connect(db)) as copy:
                    original.backup(copy)
                before = self.snapshot(db)
                replacement = source_rows("A", "replacement text")
                replacement[table][0]["source_file_id"] = "B"
                with self.assertRaisesRegex(ValueError, rf"{table}.*source_file_id.*'B'.*'A'"):
                    replace_source_in_database(replacement, db, backup_existing=False)
                self.assertEqual(self.snapshot(db), before)

    def test_rejected_volume_and_page_owners_cannot_make_deleting_b_remove_a(self) -> None:
        replacement = source_rows("A", "replacement text")
        for table in ("volumes", "pdf_pages"):
            replacement[table][0]["source_file_id"] = "B"
        with self.assertRaises(ValueError):
            self.replace(replacement)

        delete_source_from_database("B", self.db, backup_existing=False)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute("SELECT source_file_id FROM source_files").fetchall(), [("A",)])
            self.assertEqual(connection.execute("SELECT volume_id, source_file_id FROM volumes").fetchall(), [("A-V", "A")])
            self.assertEqual(connection.execute("SELECT work_id, volume_id FROM works").fetchall(), [("A-W", "A-V")])
            self.assertEqual(connection.execute("SELECT paragraph_id, volume_id, work_id FROM paragraphs").fetchall(), [("A-P", "A-V", "A-W")])
            self.assertEqual(connection.execute("SELECT source_file_id FROM pdf_pages").fetchall(), [("A",)])
            self.assertEqual(connection.execute("SELECT source_file_id FROM document_group_members").fetchall(), [("A",)])
            self.assertEqual(connection.execute("SELECT base_source_file_id FROM document_groups").fetchall(), [(None,)])
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_valid_replace_preserves_members_and_duplicate_work_rolls_back(self) -> None:
        replacement = source_rows("A", "replacement text")
        conflict = source_rows("A", "must never be published")
        conflict["works"][0]["work_id"] = "B-W"
        before = self.snapshot(self.db)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "works.work_id"):
            self.replace(conflict)
        self.assertEqual(self.snapshot(self.db), before)

        self.replace(replacement)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute("SELECT source_file_id FROM document_group_members ORDER BY 1").fetchall(), [("A",), ("B",)])
            self.assertEqual(connection.execute("SELECT base_source_file_id FROM document_groups").fetchall(), [("B",)])
            self.assertEqual(connection.execute("SELECT text_raw FROM paragraphs ORDER BY source_file_id").fetchall(), [("replacement text",), ("original text",)])
            self.assertEqual(connection.execute("SELECT value_json FROM metadata WHERE key='eligible_paragraph_count'").fetchone(), ("2",))

    def test_legacy_empty_or_missing_owner_keeps_previous_storage_contract(self) -> None:
        for sid, owner in (("missing", None), ("empty", "")):
            with self.subTest(owner=owner):
                data = source_rows(sid)
                for table in (*DIRECT_TABLES, "paragraphs", "page_anchors"):
                    row = data[table][0]
                    if owner is None:
                        del row["source_file_id"]
                    else:
                        row["source_file_id"] = owner
                self.replace(data)
                with closing(sqlite3.connect(self.db)) as connection:
                    row = connection.execute("SELECT source_file_id FROM volumes WHERE volume_id=?", (f"{sid}-V",)).fetchone()
                    self.assertEqual(row, (owner,))
                    typed, payload = connection.execute(
                        "SELECT source_file_id, payload_json FROM paragraphs WHERE paragraph_id=?", (f"{sid}-P",)
                    ).fetchone()
                    self.assertEqual(typed, sid)
                    self.assertEqual(json.loads(payload).get("source_file_id"), owner)
                    anchor = connection.execute("SELECT payload_json FROM page_anchors WHERE paragraph_id=?", (f"{sid}-P",)).fetchone()
                    self.assertEqual(json.loads(anchor[0]).get("source_file_id"), owner)

    def test_confirmed_foreign_reference_is_rejected_atomically(self) -> None:
        cases = (
            ("works", "volume_id", "B-V"),
            ("works", "parent_work_id", "B-W"),
            ("paragraphs", "volume_id", "B-V"),
            ("paragraphs", "work_id", "B-W"),
            ("toc_entries", "volume_id", "B-V"),
            ("toc_entries", "work_id", "B-W"),
            ("page_anchors", "start_paragraph_id", "B-P"),
            ("page_anchors", "end_paragraph_id", "B-P"),
            ("page_anchors", "paragraph_id", "B-P"),
            ("works", "source_file_id", "B"),
            ("toc_entries", "source_file_id", "B"),
        )
        before = self.snapshot(self.db)
        for table, field, value in cases:
            with self.subTest(table=table, field=field):
                replacement = source_rows("A", "must never be published")
                replacement[table][0][field] = value
                if table == "page_anchors" and field == "paragraph_id":
                    # The historical typed-column spelling is a supported fallback.
                    del replacement[table][0]["start_paragraph_id"]
                with self.assertRaisesRegex(ValueError, rf"{table}.*{field}"):
                    self.replace(replacement)
                self.assertEqual(self.snapshot(self.db), before)

        delete_source_from_database("B", self.db, backup_existing=False)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute(
                "SELECT work_id, volume_id FROM works"
            ).fetchall(), [("A-W", "A-V")])
            self.assertEqual(connection.execute(
                "SELECT paragraph_id, volume_id, work_id FROM paragraphs"
            ).fetchall(), [("A-P", "A-V", "A-W")])
            self.assertEqual(connection.execute(
                "SELECT paragraph_id FROM page_anchors"
            ).fetchall(), [("A-P",)])
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_legacy_explicit_null_owner_is_accepted(self) -> None:
        data = source_rows("legacy-null")
        for table in (*DIRECT_TABLES, "paragraphs", "page_anchors", "works", "toc_entries"):
            data[table][0]["source_file_id"] = None
        self.replace(data)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute(
                "SELECT source_file_id FROM volumes WHERE volume_id='legacy-null-V'"
            ).fetchone(), (None,))
            typed, payload = connection.execute(
                "SELECT source_file_id,payload_json FROM paragraphs WHERE paragraph_id='legacy-null-P'"
            ).fetchone()
            self.assertEqual(typed, "legacy-null")
            self.assertIsNone(json.loads(payload)["source_file_id"])


    def test_foreign_work_payload_owner_is_used_if_legacy_volume_owner_is_unknown(self) -> None:
        for owner in (None, ""):
            with self.subTest(volume_owner=owner):
                legacy = source_rows(f"legacy-{owner!r}")
                legacy["volumes"][0]["source_file_id"] = owner
                legacy["works"][0]["source_file_id"] = legacy["source_files"][0]["source_file_id"]
                self.replace(legacy)
                replacement = source_rows("A", "must never be published")
                replacement["paragraphs"][0]["work_id"] = legacy["works"][0]["work_id"]
                before = self.snapshot(self.db)
                with self.assertRaisesRegex(ValueError, r"paragraphs.*work_id.*belongs to"):
                    self.replace(replacement)
                self.assertEqual(self.snapshot(self.db), before)

    def test_work_with_no_declared_legacy_owner_is_not_reclassified(self) -> None:
        legacy = source_rows("legacy")
        del legacy["volumes"][0]["source_file_id"]
        self.replace(legacy)
        replacement = source_rows("A", "legacy work is allowed")
        replacement["paragraphs"][0]["work_id"] = "legacy-W"
        self.replace(replacement)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute(
                "SELECT work_id FROM paragraphs WHERE paragraph_id='A-P'"
            ).fetchone(), ("legacy-W",))

    def diagnostic_findings(self) -> set[tuple[str, str]]:
        """Execute the shipped SQL script against the same schema as the app."""
        script = Path(__file__).resolve().parents[1] / "docs/issues/source-replace-ownership-readonly.sql"
        with self.db.open("rb") as stream:
            before = hashlib.file_digest(stream, "sha256").hexdigest()
        pending = ""
        findings = set()
        with closing(sqlite3.connect(f"{self.db.as_uri()}?mode=ro", uri=True)) as connection:
            for line in script.read_text(encoding="utf-8").splitlines(keepends=True):
                pending += line
                if sqlite3.complete_statement(pending):
                    findings.update((row[0], str(row[1])) for row in connection.execute(pending))
                    pending = ""
            self.assertEqual(connection.execute("PRAGMA query_only").fetchone(), (1,))
        with self.db.open("rb") as stream:
            self.assertEqual(hashlib.file_digest(stream, "sha256").hexdigest(), before)
        self.assertFalse(pending.strip())
        return findings

    def test_readonly_diagnostics_accept_a_healthy_index_and_legacy_anchor_alias(self) -> None:
        self.assertFalse(self.diagnostic_findings())
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute(
                "UPDATE page_anchors SET paragraph_id=NULL, payload_json=? WHERE paragraph_id='A-P'",
                (json.dumps({"source_file_id": "A", "paragraph_id": "A-P", "end_paragraph_id": "A-P"}),),
            )
        self.assertFalse(self.diagnostic_findings())

    def test_readonly_diagnostics_find_legacy_work_owner_and_cross_source_anchor(self) -> None:
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute("UPDATE volumes SET source_file_id=NULL, payload_json='{}' WHERE volume_id='B-V'")
            connection.execute(
                "UPDATE works SET payload_json=? WHERE work_id='B-W'",
                (json.dumps({"source_file_id": "B", "volume_id": "B-V"}),),
            )
            connection.execute(
                "UPDATE paragraphs SET work_id='B-W', payload_json=? WHERE paragraph_id='A-P'",
                (json.dumps({"source_file_id": "A", "volume_id": "A-V", "work_id": "B-W"}),),
            )
            connection.execute(
                "UPDATE page_anchors SET payload_json=? WHERE paragraph_id='A-P'",
                (json.dumps({"source_file_id": "A", "start_paragraph_id": "A-P", "end_paragraph_id": "B-P"}),),
            )
            anchor_id = str(connection.execute(
                "SELECT row_id FROM page_anchors WHERE paragraph_id='A-P'"
            ).fetchone()[0])
        self.assertTrue({
            ("unknown_direct_owner", "volumes"),
            ("paragraph_foreign_work", "A-P"),
            ("anchor_foreign_end", anchor_id),
        } <= self.diagnostic_findings())
