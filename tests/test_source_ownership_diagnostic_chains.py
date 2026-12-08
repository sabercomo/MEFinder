"""Contracts for Python/SQL ownership parity; only synthetic temporary SQLite files.

Run from any directory with unittest discovery or execute this file directly.
MEFINDER_REVIEW_ROOT optionally selects the source root for standalone review.
MEFINDER_REVIEW_SQL optionally selects a candidate full diagnostic SQL script.
The original script intentionally fails seven of the fifteen data scenarios.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


ROOT = Path(os.environ.get(
    "MEFINDER_REVIEW_ROOT", str(Path(__file__).resolve().parents[1])
)).resolve()
SQL = Path(os.environ.get(
    "MEFINDER_REVIEW_SQL", str(ROOT / "docs/issues/source-replace-ownership-readonly.sql")
)).resolve()

from src.me_finder.persistence.index_schema import SCHEMA
from src.me_finder.persistence.source_ownership import validate_foreign_references


class ChainOwnershipContractTests(unittest.TestCase):
    """Seven methods exercise fifteen distinct database scenarios."""

    def exercise(
        self,
        works: list[tuple[str, str | None, dict]],
        *,
        foreign: bool,
        paragraph_volume: str | None = None,
        incoming_anchor: bool = False,
    ) -> list[tuple]:
        """Compare real Python validation with every result of the complete SQL."""
        with tempfile.TemporaryDirectory(prefix="mefinder-chain-contract-") as temporary:
            db = Path(temporary) / "synthetic.sqlite3"
            target = works[0][0] if works else None
            with closing(sqlite3.connect(db)) as connection:
                connection.executescript(SCHEMA)
                connection.executemany(
                    "INSERT INTO source_files(source_file_id,source_type,payload_json) "
                    "VALUES (?, 'pdf', ?)",
                    [(sid, json.dumps({"source_file_id": sid})) for sid in ("A", "B")],
                )
                connection.executemany(
                    "INSERT INTO volumes(volume_id,source_file_id,source_type,payload_json) "
                    "VALUES (?, ?, 'pdf', ?)",
                    [
                        (sid + "-V", sid, json.dumps({"source_file_id": sid, "volume_id": sid + "-V"}))
                        for sid in ("A", "B")
                    ],
                )
                connection.executemany(
                    "INSERT INTO works(work_id,volume_id,source_type,payload_json) "
                    "VALUES (?, ?, 'pdf', ?)",
                    [(wid, vid, json.dumps(payload)) for wid, vid, payload in works],
                )
                paragraph = {"paragraph_id": "P", "source_file_id": "A"}
                if target is not None:
                    paragraph["work_id"] = target
                if paragraph_volume is not None:
                    paragraph["volume_id"] = paragraph_volume
                connection.execute(
                    "INSERT INTO paragraphs(paragraph_id,volume_id,work_id,source_file_id,"
                    "source_type,paragraph_index,eligible_for_search,text_raw,normalized_text,"
                    "compact_text,plain_text,payload_json) "
                    "VALUES ('P', ?, ?, 'A', 'pdf', 0, 0, 'x', 'x', 'x', 'x', ?)",
                    (paragraph_volume, target, json.dumps(paragraph)),
                )
                toc = {"source_file_id": "A"}
                anchor = {"source_file_id": "A", "start_paragraph_id": "P", "end_paragraph_id": "P"}
                if target is not None:
                    toc["work_id"] = target
                    anchor["work_id"] = target
                connection.execute(
                    "INSERT INTO toc_entries(volume_id,work_id,title,payload_json) "
                    "VALUES (NULL, ?, 'probe', ?)", (target, json.dumps(toc)),
                )
                connection.execute(
                    "INSERT INTO page_anchors(paragraph_id,payload_json) VALUES ('P', ?)",
                    (json.dumps(anchor),),
                )
                connection.commit()
                if incoming_anchor:
                    incoming = {"page_anchors": [{"source_file_id": "A", "start_paragraph_id": "P", "end_paragraph_id": "P"}]}
                else:
                    incoming = {"paragraphs": [{"paragraph_id": "NEW", "source_file_id": "A", "work_id": target}]}
                if foreign:
                    with self.assertRaisesRegex(ValueError, "belongs to 'B'"):
                        validate_foreign_references(connection, incoming, "A")
                else:
                    validate_foreign_references(connection, incoming, "A")

            before = hashlib.sha256(db.read_bytes()).digest()
            findings: list[tuple] = []
            with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as connection:
                pending = ""
                result_sets = 0
                for line in SQL.read_text(encoding="utf-8").splitlines(keepends=True):
                    pending += line
                    if sqlite3.complete_statement(pending):
                        cursor = connection.execute(pending)
                        if cursor.description is not None:
                            result_sets += 1
                            findings.extend(cursor.fetchall())
                        pending = ""
                self.assertFalse(pending.strip(), "SQL script contains an incomplete statement")
                self.assertGreaterEqual(result_sets, 1, "No diagnostic result set was executed")
                self.assertEqual(connection.execute("PRAGMA query_only").fetchone(), (1,))
            self.assertEqual(hashlib.sha256(db.read_bytes()).digest(), before)
            return findings

    def assert_consumers_report_foreign_work(self, rows: list[tuple]) -> None:
        """Each independent consumer must expose the inherited foreign owner."""
        actual = {(row[0], str(row[1])) for row in rows}
        expected = {
            ("paragraph_foreign_work", "P"),
            ("toc_payload_work_owner_conflict", "1"),
            ("anchor_foreign_work", "1"),
        }
        self.assertTrue(expected <= actual, f"Missing {expected - actual}; complete findings: {rows!r}")

    def test_ancestor_depth_boundaries(self) -> None:
        for depth in (0, 1, 255, 256, 257, 1001, 1024):
            with self.subTest(depth=depth):
                works = [
                    (f"W{number}", None, {"parent_work_id": f"W{number + 1}"})
                    for number in range(depth)
                ] + [(f"W{depth}", "B-V", {"volume_id": "B-V"})]
                self.assert_consumers_report_foreign_work(self.exercise(works, foreign=True))

    def test_foreign_owner_continues_through_known_same_owner(self) -> None:
        rows = self.exercise([
            ("W0", "A-V", {"volume_id": "A-V", "parent_work_id": "W1"}),
            ("W1", "B-V", {"volume_id": "B-V"}),
        ], foreign=True)
        self.assertTrue(any(row[0] == "work_foreign_parent" and row[1] == "W0" for row in rows))
        self.assert_consumers_report_foreign_work(rows)

    def test_unowned_and_same_owner_cycles_remain_compatible(self) -> None:
        for volume in (None, "A-V"):
            with self.subTest(volume=volume):
                works = [
                    ("W0", volume, {"parent_work_id": "W1", "volume_id": volume}),
                    ("W1", volume, {"parent_work_id": "W0", "volume_id": volume}),
                ]
                self.assertEqual(self.exercise(works, foreign=False), [])

    def test_cycle_with_foreign_owner_terminates_and_is_reported(self) -> None:
        rows = self.exercise([
            ("W0", None, {"parent_work_id": "W1"}),
            ("W1", "B-V", {"parent_work_id": "W0", "volume_id": "B-V"}),
        ], foreign=True)
        self.assert_consumers_report_foreign_work(rows)

    def test_identifiers_containing_path_separator_and_prefix(self) -> None:
        for root_id in ("a\x1fb", "ab"):
            with self.subTest(root_id=repr(root_id)):
                rows = self.exercise([
                    (root_id, None, {"parent_work_id": "a"}),
                    ("a", "B-V", {"volume_id": "B-V"}),
                ], foreign=True)
                self.assert_consumers_report_foreign_work(rows)

    def test_typed_payload_volume_conflict_propagates_to_all_consumers(self) -> None:
        rows = self.exercise([
            ("W0", "A-V", {"work_id": "W0", "volume_id": "B-V"}),
        ], foreign=True)
        self.assertTrue(any(
            row[0] == "typed_payload_reference_conflict"
            and row[1:4] == ("works", "W0", "volume_id")
            for row in rows
        ), f"Root reference conflict was lost: {rows!r}")
        self.assert_consumers_report_foreign_work(rows)

    def test_anchor_checks_foreign_volume_behind_same_owner_paragraph(self) -> None:
        rows = self.exercise([], foreign=True, paragraph_volume="B-V", incoming_anchor=True)
        actual = {(row[0], str(row[1])) for row in rows}
        self.assertIn(("paragraph_foreign_volume", "P"), actual)
        self.assertIn(("anchor_foreign_start", "1"), actual)
        self.assertIn(("anchor_foreign_end", "1"), actual)


if __name__ == "__main__":
    unittest.main(verbosity=2)
