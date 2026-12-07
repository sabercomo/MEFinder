from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.me_finder.database import (
    SCHEMA,
    build_database,
    delete_source_from_database,
    replace_source_in_database,
)
from src.me_finder.normalization import (
    compact_text,
    normalize_text,
    punctuationless_text,
)
from src.me_finder.search.engine import SearchEngine


def _paragraph(
    number: int,
    text: str,
    *,
    source_id: str = "pdf-a",
    source_type: str = "pdf",
) -> dict[str, object]:
    volume_id = f"{source_id}-volume"
    work_id = f"{source_id}-work"
    return {
        "paragraph_id": f"{source_id}-p-{number}",
        "volume_id": volume_id,
        "volume_number": None,
        "work_id": work_id,
        "source_file_id": source_id,
        "source_type": source_type,
        "paragraph_index": number,
        "eligible_for_search": True,
        "text_raw": text,
        "normalized_text": normalize_text(text),
        "compact_text": compact_text(text),
        "plain_text": punctuationless_text(text),
        "document_title": "测试文献",
        "work_title": "测试文献",
        "volume_display": "测试文献",
        "page_display": "引用页码尚未校准",
        "page_source_type": "uncalibrated" if source_type == "pdf" else "unknown",
        "pdf_page_start_index": number if source_type == "pdf" else None,
        "pdf_page_end_index": number if source_type == "pdf" else None,
        "original_file_name": f"{source_id}.pdf",
        "sentences": [text],
    }


def _source_index(source_id: str, paragraphs: list[dict[str, object]]) -> dict[str, object]:
    return {
        "metadata": {},
        "source_files": [
            {
                "source_file_id": source_id,
                "source_type": "pdf",
                "file_name": f"{source_id}.pdf",
            }
        ],
        "volumes": [
            {
                "volume_id": f"{source_id}-volume",
                "source_file_id": source_id,
                "source_type": "pdf",
                "display_title": "测试文献",
            }
        ],
        "works": [
            {
                "work_id": f"{source_id}-work",
                "volume_id": f"{source_id}-volume",
                "source_type": "pdf",
                "title": "测试文献",
            }
        ],
        "paragraphs": paragraphs,
    }


class FTS5SearchScalabilityTests(unittest.TestCase):
    def test_build_uses_sparse_payload_and_formats_only_visible_results(self) -> None:
        paragraphs = [
            _paragraph(index, f"共同检索词，第 {index} 条不同文本。")
            for index in range(205)
        ]
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "index.sqlite3"
            summary = build_database(_source_index("pdf-a", paragraphs), database)
            connection = sqlite3.connect(str(database))
            try:
                payload = json.loads(
                    connection.execute(
                        "SELECT payload_json FROM paragraphs LIMIT 1"
                    ).fetchone()[0]
                )
                fts_hits = connection.execute(
                    "SELECT COUNT(*) FROM paragraphs_fts "
                    "WHERE paragraphs_fts MATCH ?",
                    ('"共同检" AND "同检索" AND "检索词"',),
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO paragraphs_fts(paragraphs_fts, rank) "
                    "VALUES ('integrity-check', 1)"
                )
            finally:
                connection.close()

            engine = SearchEngine(database)
            try:
                with mock.patch.object(
                    engine, "_format_result", wraps=engine._format_result
                ) as formatter:
                    result = engine.search(
                        "共同检索词", source_type="pdf", limit=10
                    )
                all_result = engine.search(
                    "共同检索词", source_type="pdf", limit="all"
                )
            finally:
                engine.close()

        self.assertTrue(summary["fts5_search_index"])
        self.assertEqual(fts_hits, 205)
        self.assertTrue(
            {"text_raw", "normalized_text", "compact_text", "plain_text", "sentences"}.isdisjoint(payload)
        )
        self.assertEqual(formatter.call_count, 10)
        self.assertEqual(len(result["results"]), 10)
        self.assertTrue(result["has_more"])
        self.assertFalse(result["total_is_exact"])
        self.assertEqual(all_result["total"], 205)
        self.assertTrue(all_result["total_is_exact"])

    def test_fts_prefilter_preserves_modes_filters_and_short_query_fallback(self) -> None:
        first = _paragraph(1, "Alpha  Beta，马克思！", source_id="pdf-a")
        second = _paragraph(2, "另一份马克思材料。", source_id="pdf-b")
        index_a = _source_index("pdf-a", [first])
        index_b = _source_index("pdf-b", [second])
        combined = {
            "metadata": {},
            "source_files": index_a["source_files"] + index_b["source_files"],
            "volumes": index_a["volumes"] + index_b["volumes"],
            "works": index_a["works"] + index_b["works"],
            "paragraphs": [first, second],
        }
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "index.sqlite3"
            build_database(combined, database)
            engine = SearchEngine(database)
            try:
                compact = engine.search(
                    "AlphaBeta，马克思", mode="compact", source_file_id="pdf-a"
                )
                punctuation = engine.search(
                    "Alpha Beta 马克思", mode="punctuation", source_file_id="pdf-a"
                )
                short = engine.search("马", mode="exact", source_file_id="pdf-b")
            finally:
                engine.close()

        self.assertEqual(compact["results"][0]["source_file_id"], "pdf-a")
        self.assertEqual(punctuation["results"][0]["source_file_id"], "pdf-a")
        self.assertEqual(short["results"][0]["source_file_id"], "pdf-b")

    def test_legacy_database_is_streamed_to_sparse_v2_on_first_search(self) -> None:
        paragraph = _paragraph(1, "旧库中的马克思原句。", source_type="word")
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "index.sqlite3"
            connection = sqlite3.connect(str(database))
            connection.executescript(SCHEMA)
            connection.execute(
                "INSERT INTO source_files(source_file_id, source_type, payload_json) "
                "VALUES (?, ?, ?)",
                ("pdf-a", "word", json.dumps({"source_file_id": "pdf-a", "source_type": "word"})),
            )
            connection.execute(
                """
                INSERT INTO paragraphs(
                    paragraph_id, volume_id, work_id, source_file_id, source_type,
                    paragraph_index, eligible_for_search, text_raw, normalized_text,
                    compact_text, plain_text, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    paragraph["paragraph_id"],
                    paragraph["volume_id"],
                    paragraph["work_id"],
                    paragraph["source_file_id"],
                    paragraph["source_type"],
                    paragraph["paragraph_index"],
                    1,
                    paragraph["text_raw"],
                    paragraph["normalized_text"],
                    paragraph["compact_text"],
                    paragraph["plain_text"],
                    json.dumps(paragraph, ensure_ascii=False),
                ),
            )
            connection.commit()
            connection.close()

            engine = SearchEngine(database)
            try:
                self.assertFalse(engine._fts_ready)
                result = engine.search("马克思", mode="exact")
                self.assertTrue(engine._fts_ready)
            finally:
                engine.close()

            connection = sqlite3.connect(str(database))
            try:
                payload = json.loads(
                    connection.execute(
                        "SELECT payload_json FROM paragraphs"
                    ).fetchone()[0]
                )
                storage = json.loads(
                    connection.execute(
                        "SELECT value_json FROM metadata "
                        "WHERE key = 'paragraph_payload_storage'"
                    ).fetchone()[0]
                )
                fts_hits = connection.execute(
                    "SELECT COUNT(*) FROM paragraphs_fts "
                    "WHERE paragraphs_fts MATCH ?",
                    ('"马克思"',),
                ).fetchone()[0]
            finally:
                connection.close()

            backups = list((Path(directory) / "backups").glob("*.sqlite3"))

        self.assertEqual(result["total"], 1)
        self.assertEqual(storage, "sparse_text_v1")
        self.assertNotIn("text_raw", payload)
        self.assertEqual(fts_hits, 1)
        self.assertEqual(len(backups), 1)

    def test_replace_and_delete_keep_external_content_index_consistent(self) -> None:
        old = _paragraph(1, "旧文马克思。")
        replacement = _paragraph(1, "新文恩格斯。")
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "index.sqlite3"
            build_database(_source_index("pdf-a", [old]), database)
            replace_source_in_database(
                _source_index("pdf-a", [replacement]),
                database,
                backup_existing=False,
            )
            connection = sqlite3.connect(str(database))
            try:
                marx = connection.execute(
                    "SELECT COUNT(*) FROM paragraphs_fts "
                    "WHERE paragraphs_fts MATCH ?",
                    ('"马克思"',),
                ).fetchone()[0]
                engels = connection.execute(
                    "SELECT COUNT(*) FROM paragraphs_fts "
                    "WHERE paragraphs_fts MATCH ?",
                    ('"恩格斯"',),
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO paragraphs_fts(paragraphs_fts, rank) "
                    "VALUES ('integrity-check', 1)"
                )
            finally:
                connection.close()
            delete_source_from_database(
                "pdf-a", database, backup_existing=False
            )
            connection = sqlite3.connect(str(database))
            try:
                after_delete = connection.execute(
                    "SELECT COUNT(*) FROM paragraphs_fts "
                    "WHERE paragraphs_fts MATCH ?",
                    ('"恩格斯"',),
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO paragraphs_fts(paragraphs_fts, rank) "
                    "VALUES ('integrity-check', 1)"
                )
            finally:
                connection.close()

        self.assertEqual(marx, 0)
        self.assertEqual(engels, 1)
        self.assertEqual(after_delete, 0)

    def test_missing_fts_runtime_falls_back_to_legacy_scan(self) -> None:
        paragraph = _paragraph(1, "降级路径仍能找到马克思。")
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "index.sqlite3"
            build_database(_source_index("pdf-a", [paragraph]), database)
            connection = sqlite3.connect(str(database))
            connection.executescript(
                """
                DROP TRIGGER paragraphs_fts_ai;
                DROP TRIGGER paragraphs_fts_ad;
                DROP TRIGGER paragraphs_fts_au;
                DROP TABLE paragraphs_fts;
                DELETE FROM metadata WHERE key = 'paragraph_fts_version';
                """
            )
            connection.commit()
            connection.close()
            engine = SearchEngine(database)
            try:
                with mock.patch(
                    "src.me_finder.search.engine.ensure_database_search_index",
                    return_value=False,
                ):
                    result = engine.search("马克思", mode="exact")
            finally:
                engine.close()

        self.assertEqual(result["total"], 1)
        self.assertFalse(engine._fts_ready)

    def test_v13_legacy_fts_upgrades_to_full_columnsize_idempotently(self) -> None:
        from src.me_finder.persistence.index_schema import (
            DATABASE_SCHEMA_VERSION,
            PARAGRAPH_FTS_VERSION,
        )
        from src.me_finder.persistence.migrations import migrate_index_database

        paragraphs = [
            _paragraph(1, "黑格尔法哲学批判导言讨论了国家与市民社会。"),
            _paragraph(2, "商品拜物教掩盖了人与人之间的社会关系。"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "index.sqlite3"
            build_database(_source_index("pdf-a", paragraphs), database)
            connection = sqlite3.connect(str(database))
            connection.executescript(
                """
                DROP TRIGGER paragraphs_fts_ai;
                DROP TRIGGER paragraphs_fts_ad;
                DROP TRIGGER paragraphs_fts_au;
                DROP TABLE paragraphs_fts;
                CREATE VIRTUAL TABLE paragraphs_fts USING fts5(
                    plain_text, content='paragraphs', content_rowid='rowid',
                    tokenize='trigram', detail='none', columnsize=0
                );
                CREATE TRIGGER paragraphs_fts_ai AFTER INSERT ON paragraphs BEGIN
                    INSERT INTO paragraphs_fts(rowid, plain_text) VALUES (new.rowid, new.plain_text);
                END;
                CREATE TRIGGER paragraphs_fts_ad AFTER DELETE ON paragraphs BEGIN
                    INSERT INTO paragraphs_fts(paragraphs_fts, rowid, plain_text)
                    VALUES ('delete', old.rowid, old.plain_text);
                END;
                CREATE TRIGGER paragraphs_fts_au AFTER UPDATE OF plain_text ON paragraphs BEGIN
                    INSERT INTO paragraphs_fts(paragraphs_fts, rowid, plain_text)
                    VALUES ('delete', old.rowid, old.plain_text);
                    INSERT INTO paragraphs_fts(rowid, plain_text) VALUES (new.rowid, new.plain_text);
                END;
                INSERT INTO paragraphs_fts(paragraphs_fts) VALUES ('rebuild');
                UPDATE metadata SET value_json = '1' WHERE key = 'paragraph_fts_version';
                PRAGMA user_version = 13;
                """
            )
            connection.commit()
            connection.close()

            self.assertTrue(migrate_index_database(database))
            self.assertFalse(migrate_index_database(database))

            connection = sqlite3.connect(str(database))
            try:
                ddl = connection.execute(
                    "SELECT sql FROM sqlite_master WHERE name = 'paragraphs_fts'"
                ).fetchone()[0]
                fts_ver = int(
                    connection.execute(
                        "SELECT value_json FROM metadata WHERE key = 'paragraph_fts_version'"
                    ).fetchone()[0]
                )
                user_ver = int(connection.execute("PRAGMA user_version").fetchone()[0])
            finally:
                connection.close()
            self.assertIn("detail='full'", ddl)
            self.assertIn("columnsize=1", ddl)
            self.assertEqual(fts_ver, PARAGRAPH_FTS_VERSION)
            self.assertEqual(user_ver, DATABASE_SCHEMA_VERSION)

            engine = SearchEngine(database)
            try:
                hit = engine.search("黑格尔法哲学批判", mode="auto")
            finally:
                engine.close()
            self.assertEqual(hit["total"], 1)

    def test_unscoped_bm25_topk_matches_direct_join_with_ineligible_and_ties(self) -> None:
        from src.me_finder.persistence.passage_reads import RANK_COLUMNS, read_bm25_passage_rows

        paragraphs = []
        for idx in range(1, 90):
            # Identical text induces exact BM25 ties across the probe cutoff.
            text = "马克思讨论商品拜物教与价值形式。" if idx <= 75 else f"马克思哲学补充段落{idx}号。"
            paragraphs.append(_paragraph(idx, text))
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "index.sqlite3"
            build_database(_source_index("pdf-a", paragraphs), database)
            connection = sqlite3.connect(str(database))
            connection.row_factory = sqlite3.Row
            try:
                connection.execute(
                    "UPDATE paragraphs SET eligible_for_search = 0 WHERE paragraph_index % 3 = 0"
                )
                connection.commit()
                for limit in (5, 20, 40, 100):
                    got = read_bm25_passage_rows(
                        connection, '"马克思"', "all", None, None, limit, RANK_COLUMNS
                    )
                    expected = connection.execute(
                        f"SELECT {RANK_COLUMNS}, bm25(paragraphs_fts) AS bm25_score "
                        "FROM paragraphs_fts JOIN paragraphs p ON p.rowid = paragraphs_fts.rowid "
                        "WHERE paragraphs_fts MATCH ? AND p.eligible_for_search = 1 "
                        "ORDER BY bm25(paragraphs_fts), p.rowid LIMIT ?",
                        ('"马克思"', limit),
                    ).fetchall()
                    self.assertEqual(
                        [(r["paragraph_id"], round(float(r["bm25_score"]), 9)) for r in got],
                        [(r["paragraph_id"], round(float(r["bm25_score"]), 9)) for r in expected],
                    )
            finally:
                connection.close()

    def test_sha256_file_dedup_and_passthrough(self) -> None:
        from src.me_finder.import_resume import sha256_file
        from src.me_finder.large_document.slicing import original_file_descriptor
        from src.me_finder.pdf.import_service import register_pdf

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf = root / "sample.pdf"
            pdf.write_bytes(b"%PDF-1.4\nhello world\n")
            digest = sha256_file(pdf)
            with self.assertRaises(ValueError):
                sha256_file(pdf, chunk_size=0)
            with mock.patch("src.me_finder.large_document.slicing.sha256_file") as slice_hash:
                desc = original_file_descriptor(pdf, total_pages=3, sha256=digest)
                self.assertEqual(desc.sha256, digest)
                slice_hash.assert_not_called()
            with mock.patch("src.me_finder.pdf.import_service.sha256_file") as reg_hash:
                doc = register_pdf(root, pdf, content_sha256=digest)
                self.assertEqual(doc["source_file_id"], f"pdf-import-{digest[:16]}")
                reg_hash.assert_not_called()


if __name__ == "__main__":
    unittest.main()
