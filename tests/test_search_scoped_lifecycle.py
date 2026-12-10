"""Verify sparse source membership, the budget sentinel and PDF offsets on a small fixture."""
import sqlite3
import unittest
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.performance_fixture import create_fixture
from scripts.scoped_lifecycle import verify_fixture_hit
from src.me_finder.database import build_database, database_has_fts5_search_index
from src.me_finder.search.engine import SearchEngine


class SparseSourceSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.target = "bench-000"
        foreign = "bench-006"  # Another PDF with the same high-frequency phrase throughout.

        def interleave(index: dict, destination: Path) -> dict:
            groups = {sid: [p for p in index["paragraphs"] if p["source_file_id"] == sid]
                      for sid in (cls.target, foreign)}
            for p in groups[cls.target]:
                p["eligible_for_search"] = p["paragraph_index"] >= 7
            other = [p for p in index["paragraphs"] if p["source_file_id"] not in groups]
            index["paragraphs"] = [p for pair in zip(groups[foreign], reversed(groups[cls.target]), strict=True)
                                   for p in pair] + other
            return build_database(index, destination)

        with patch("scripts.performance_fixture.build_database", side_effect=interleave):
            create_fixture(root, documents=7, paragraphs=88, alignment_paragraphs=4)
        cls.db_path = root / "data" / "index.sqlite3"

    def setUp(self) -> None:
        self.engine = self.enterContext(closing(SearchEngine(self.db_path)))
        self.db = self.engine.db
        if not database_has_fts5_search_index(self.db):
            self.skipTest("requires SQLite FTS5 trigram")

    def test_only_first_80_eligible_source_rows_are_ranked(self) -> None:
        result = self.engine.search("历史条件", "exact", 10, "pdf", self.target)
        self.assertEqual((result["total"], result["total_is_exact"], result["has_more"]), (80, False, True))
        # Rowids ascend with paragraph indexes 87..7. The 81st row (7) is the sentinel.
        self.assertEqual([hit["paragraph_id"] for hit in result["results"]],
                         [f"{self.target}-p{i:06d}" for i in range(8, 18)])
        for hit in result["results"]:
            row = self.db.execute("SELECT * FROM paragraphs WHERE paragraph_id=?", (hit["paragraph_id"],)).fetchone()
            verify_fixture_hit(self.db, hit, row, "历史条件")

        unlimited = self.engine.search("历史条件", "exact", "all", "pdf", self.target)
        self.assertEqual((unlimited["total"], unlimited["total_is_exact"], unlimited["has_more"]), (81, True, False))
        self.assertEqual([hit["paragraph_index"] for hit in unlimited["results"]], list(range(7, 88)))

    def test_anchor_check_rejects_identical_quote_in_adjacent_paragraph(self) -> None:
        hits = self.engine.search("历史条件", "exact", 10, "pdf", self.target)["results"]
        first, adjacent = hits[:2]
        self.assertEqual(first["pdf_page_start_index"], adjacent["pdf_page_start_index"])
        self.assertEqual(first["match_quote"], adjacent["match_quote"])
        row: sqlite3.Row = self.db.execute("SELECT * FROM paragraphs WHERE paragraph_id=?",
                                           (first["paragraph_id"],)).fetchone()
        verify_fixture_hit(self.db, first, row, "历史条件")
        wrong = deepcopy(first)
        wrong["page_match_spans"] = adjacent["page_match_spans"]
        with self.assertRaises(AssertionError):
            verify_fixture_hit(self.db, wrong, row, "历史条件")
