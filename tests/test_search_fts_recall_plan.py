"""Keep trigram candidate reads on the FTS posting list, not a corpus scan."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.me_finder.database import build_database, database_has_fts5_search_index
from src.me_finder.normalization import compact_text, normalize_text, punctuationless_text
from src.me_finder.persistence.passage_reads import (
    read_exact_candidate_rows,
    read_substring_candidate_rows,
)
from src.me_finder.persistence.paragraph_scope import Scope


class FtsRecallPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.path = Path(temp.name) / "index.sqlite3"
        entries = [
            ("pdf-a", "pdf", True, "这里有罕见术语"),
            ("epub-a", "epub", True, "电子书也有罕见术语"),
            ("pdf-b", "pdf", True, "另一篇有罕见术语"),
            ("pdf-a", "pdf", False, "不可检索的罕见术语"),
            ("pdf-a", "pdf", True, "换行的罕见 术语"),
            ("pdf-b", "pdf", True, "有标点的罕见、术语"),
            ("word-a", "word", True, "Word 原件有罕见术语"),
            ("pdf-a", "pdf", True, "末尾的罕见术语"),
        ]
        paragraphs = [
            {
                "paragraph_id": f"P-{i}",
                "paragraph_index": i,
                "source_file_id": source_id,
                "source_type": "word" if kind == "epub" else kind,
                "source_format": kind,
                "eligible_for_search": eligible,
                "text_raw": raw,
                "normalized_text": normalize_text(raw),
                "compact_text": compact_text(raw),
                "plain_text": punctuationless_text(raw),
            }
            for i, (source_id, kind, eligible, raw) in enumerate(entries)
        ]
        sources = {
            p["source_file_id"]: {k: p[k] for k in ("source_file_id", "source_type", "source_format")}
            for p in paragraphs
        }
        build_database(
            {"metadata": {}, "source_files": list(sources.values()), "paragraphs": paragraphs},
            cls.path,
        )

    def setUp(self) -> None:
        self.db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        if not database_has_fts5_search_index(self.db):
            self.skipTest("trigram FTS unavailable")
        self.recorder = Mock(wraps=self.db)

    def read(
        self, column: str | None = None, source_type: str = "pdf", *,
        source_id: str | None = None, scope: Scope = None, budget: int | None = None,
    ) -> list[str]:
        term = "罕见术语"
        fts = '"罕见术" AND "见术语"'
        args = fts, source_type, source_id, scope, budget, False
        if column is None:
            rows = read_exact_candidate_rows(self.recorder, term, term, *args)
        else:
            rows = read_substring_candidate_rows(self.recorder, term, column, *args)
        return [row["paragraph_id"] for row in rows]

    def test_pdf_trigram_recall_drives_from_fts_without_sorting(self) -> None:
        for column in (None, "compact_text", "plain_text"):
            with self.subTest(column=column):
                self.read(column, budget=12)
                sql, args = self.recorder.execute.call_args.args
                plan = [row[-1] for row in self.db.execute("EXPLAIN QUERY PLAN " + sql, args)]
                self.assertIn("SCAN paragraphs_fts VIRTUAL TABLE", plan[0], plan)
                self.assertTrue(any("INTEGER PRIMARY KEY" in line for line in plan), plan)
                self.assertFalse(any("TEMP B-TREE" in line.upper() for line in plan), plan)

    def test_single_source_bounds_fts_without_widening_membership_or_changing_cutoff(self) -> None:
        for column, ids in ((None, ["P-0", "P-7"]), ("compact_text", ["P-0", "P-4", "P-7"]),
                            ("plain_text", ["P-0", "P-4", "P-7"])):
            with self.subTest(column=column):
                self.assertEqual(self.read(column, source_id="pdf-a"), ids)
                sql, args = self.recorder.execute.call_args.args
                plan = [row[-1] for row in self.db.execute("EXPLAIN QUERY PLAN " + sql, args)]
                fts = next(line for line in plan if "SCAN paragraphs_fts VIRTUAL TABLE" in line)
                self.assertIn("><", fts, plan)
                self.assertFalse(any("TEMP B-TREE" in line.upper() for line in plan), plan)
                self.assertEqual(self.read(column, source_id="pdf-a", budget=1), ids[:2])
                self.assertEqual(self.read(column, source_id="missing"), [])
                self.assertEqual(self.read(column, source_type="epub", source_id="pdf-a"), [])
                self.assertEqual(self.read(column, source_id="pdf-a", scope=frozenset({"pdf-b"})),
                                 ["P-2", "P-5"] if column == "plain_text" else ["P-2"])
                sql, args = self.recorder.execute.call_args.args
                group_plan = [row[-1] for row in self.db.execute("EXPLAIN QUERY PLAN " + sql, args)]
                group_fts = next(line for line in group_plan if "SCAN paragraphs_fts VIRTUAL TABLE" in line)
                self.assertNotIn("><", group_fts, group_plan)

    def test_small_group_bounds_each_source_before_the_global_sentinel(self) -> None:
        scope = frozenset({"pdf-a", "pdf-b"})
        for column, ids in (
            (None, ["P-0", "P-2", "P-7"]),
            ("compact_text", ["P-0", "P-2", "P-4", "P-7"]),
            ("plain_text", ["P-0", "P-2", "P-4", "P-5", "P-7"]),
        ):
            with self.subTest(column=column):
                self.assertEqual(self.read(column, scope=scope), ids)
                self.assertEqual(self.read(column, scope=scope, budget=1), ids[:2])
                self.assertEqual(self.read(column, scope=scope, budget=2), ids[:3])
                sql, args = self.recorder.execute.call_args.args
                plan = [row[-1] for row in self.db.execute("EXPLAIN QUERY PLAN " + sql, args)]
                fts = [line for line in plan if "SCAN paragraphs_fts VIRTUAL TABLE" in line]
                self.assertEqual(sum("><" in line for line in fts), 2, plan)
                self.assertEqual(len(fts), 3, plan)  # The overlapping ranges use one fallback scan.
        self.assertEqual(self.read(source_type="epub", scope=scope | {"epub-a"}), ["P-1"])
        self.assertEqual(self.read(scope=scope | {"missing"}, source_id="word-a"), ["P-0", "P-2", "P-7"])

    def test_large_groups_do_not_multiply_trigram_scans(self) -> None:
        scope = frozenset({"pdf-a", "pdf-b", "epub-a", "word-a"})
        self.assertEqual(self.read(scope=scope), ["P-0", "P-2", "P-7"])
        sql, args = self.recorder.execute.call_args.args
        plan = [row[-1] for row in self.db.execute("EXPLAIN QUERY PLAN " + sql, args)]
        fts = [line for line in plan if "SCAN paragraphs_fts VIRTUAL TABLE" in line]
        self.assertEqual(len(fts), 1, plan)
        self.assertNotIn("><", fts[0], plan)

    def test_trigram_filters_normalization_order_and_sentinel_are_unchanged(self) -> None:
        self.assertEqual(self.read(), ["P-0", "P-2", "P-7"])
        self.assertEqual(self.read("compact_text"), ["P-0", "P-2", "P-4", "P-7"])
        self.assertEqual(self.read("plain_text"), ["P-0", "P-2", "P-4", "P-5", "P-7"])
        self.assertEqual(self.read(budget=1), ["P-0", "P-2"])
        self.assertEqual(self.read(source_type="epub"), ["P-1"])
        self.assertEqual(self.read(source_type="word"), ["P-6"])
        self.assertEqual(self.read(source_type="all"), ["P-0", "P-1", "P-2", "P-6", "P-7"])
        self.assertEqual(self.read(source_id="pdf-b"), ["P-2"])
        self.assertEqual(self.read(scope=frozenset({"pdf-a", "word-a"})), ["P-0", "P-7"])
        self.assertEqual(self.read(scope=frozenset()), [])
