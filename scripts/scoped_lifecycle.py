"""Offline reimport, PDF location and sparse-rowid checks for bench_fts_recall."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from scripts.performance_fixture import create_fixture
from src.me_finder.application.search_service import SearchRequest
from src.me_finder.database import (
    build_database, database_has_fts5_search_index, delete_source_from_database,
    replace_source_in_database,
)
from src.me_finder.normalization import compact_text, normalize_text, punctuationless_text
from src.me_finder.persistence.connection import read_only_index_access
from src.me_finder.search.engine import SearchEngine

TARGET, SMALL, DONOR = "bench-048", "bench-000", "bench-003"
HIGH, COMPACT, PUNCT = "历史条件", "离散锚点", "重建页码"
BUDGET = 80  # Public limit=10. Pin the existing cutoff independently of the implementation.
Measure = Callable[[SearchEngine, str, SearchRequest, bool], tuple[dict, list]]


@contextmanager
def _write_time(stage: str) -> Iterator[None]:
    start = perf_counter()
    yield
    print(f"write={stage} elapsed_ms={(perf_counter()-start)*1000:.3f}", flush=True)


def _generation(base: dict, marker: str) -> dict:
    payload = deepcopy(base)
    pages: dict[int, list[str]] = {}
    for paragraph in payload["paragraphs"]:
        raw = f"📚{marker}。{paragraph['text_raw']}离 散 锚 点。重，建，页，码。"
        paragraph.update(text_raw=raw, normalized_text=normalize_text(raw),
                         compact_text=compact_text(raw), plain_text=punctuationless_text(raw))
        page = paragraph["pdf_page_start_index"]
        texts = pages.setdefault(page, [])
        start = sum(len(t) + 1 for t in texts)
        texts.append(raw)
        paragraph["text_source_spans"] = [{
            "pdf_page_id": f"{TARGET}-PAGE-{page:06d}", "pdf_page_index": page,
            "paragraph_char_start": 0, "paragraph_char_end": len(raw),
            "page_char_start": start, "page_char_end": start + len(raw),
        }]
    for page in payload["pdf_pages"]:
        texts = pages[page["pdf_page_index"]]
        page.update(text_raw="\n".join(texts), blocks=[{"text": t, "type": "text"} for t in texts])
    return payload


def _check_integrity(path: Path) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO paragraphs_fts(paragraphs_fts, rank) VALUES ('integrity-check', 1)")


def _scatter(path: Path, donor: dict) -> None:
    # Move into known free positive IDs with DELETE/INSERT so both FTS triggers fire.
    with closing(sqlite3.connect(path)) as db:
        holes = [r[0] for r in db.execute(
            "SELECT rowid FROM paragraphs WHERE source_file_id=? ORDER BY rowid LIMIT 50", (DONOR,)
        )]
    replace_source_in_database(deepcopy(donor), path, backup_existing=False)
    with closing(sqlite3.connect(path)) as db, db:
        columns = [r[1] for r in db.execute("PRAGMA table_info(paragraphs)")]
        db.row_factory = sqlite3.Row
        odd = db.execute("SELECT * FROM paragraphs WHERE source_file_id=? AND paragraph_index%2=1 "
                         "ORDER BY paragraph_index DESC", (TARGET,)).fetchall()
        assert len(holes) == len(odd) == 50
        marks = ",".join("?" for _ in range(1 + len(columns)))
        insert = f"INSERT INTO paragraphs(rowid,{','.join(columns)}) VALUES ({marks})"
        for rowid, row in zip(holes, odd, strict=True):
            db.execute("DELETE FROM paragraphs WHERE paragraph_id=?", (row["paragraph_id"],))
            db.execute(insert, (rowid, *row))
        first = db.execute("SELECT paragraph_index FROM paragraphs WHERE source_file_id=? ORDER BY rowid LIMIT 1",
                           (TARGET,)).fetchone()[0]
        assert first == 99, first


def _set_eligibility(path: Path, eligible: int) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE paragraphs SET eligible_for_search=(paragraph_index>=?), "
                   "payload_json=json_set(payload_json,'$.eligible_for_search', "
                   "json(CASE WHEN paragraph_index>=? THEN 'true' ELSE 'false' END)) "
                   "WHERE source_file_id=?", (100 - eligible, 100 - eligible, TARGET))


def _oracle(db: sqlite3.Connection, request: SearchRequest) -> list[sqlite3.Row]:
    # Ordinary table scan, no FTS, no rowid bounds, no candidate limit.
    clauses, args = ["eligible_for_search=1"], []
    if request.source_type == "pdf":
        clauses.append("source_type='pdf'")
    elif request.source_type == "word":
        clauses.append("source_type='word' AND coalesce(json_extract(payload_json,'$.source_format'),'word')!='epub'")
    else:
        assert request.source_type == "all"
    if request.source_file_ids is not None:
        if request.source_file_ids:
            marks = ",".join("?" for _ in request.source_file_ids)
            clauses.append(f"source_file_id IN ({marks})")
            args.extend(request.source_file_ids)
        else:
            return []
    elif request.source_file_id:
        clauses.append("source_file_id=?")
        args.append(request.source_file_id)
    if request.mode == "exact":
        clauses.append("(instr(text_raw,?) OR instr(normalized_text,?))")
        args.extend([request.query, normalize_text(request.query)])
    else:
        column, convert = {"compact": ("compact_text", compact_text),
                           "punctuation": ("plain_text", punctuationless_text)}[request.mode]
        clauses.append(f"instr({column},?)")
        args.append(convert(request.query))
    return db.execute("SELECT paragraph_id, source_file_id, paragraph_index, source_type FROM paragraphs WHERE "
                      + " AND ".join(clauses) + " ORDER BY rowid", args).fetchall()


def verify_fixture_hit(db: sqlite3.Connection, hit: dict, row: sqlite3.Row, query: str) -> None:
    """Verify a fixture hit against its own paragraph and physical page, even for repeated quotes."""
    sid, index = row["source_file_id"], row["paragraph_index"]
    assert (hit["source_file_id"], hit["paragraph_index"], hit["source_type"]) == (sid, index, row["source_type"])
    raw = db.execute("SELECT text_raw FROM paragraphs WHERE paragraph_id=?", (row["paragraph_id"],)).fetchone()[0]
    assert hit["paragraph_text"] == raw and hit["match_offset_unit"] == "unicode_codepoint"
    literal = {COMPACT: "离 散 锚 点", PUNCT: "重，建，页，码"}.get(query, query)
    start = raw.index(literal)
    end = start + len(literal)
    assert (hit["match_start"], hit["match_end"], hit["matched_text"], hit["match_quote"]) == (
        start, end, literal, literal[:50])
    if row["source_type"] != "pdf":
        assert not hit["page_match_spans"] and not hit["precise_highlight_available"]
        return
    page_index, line_index = divmod(index, 4)  # Fixture format: four distinct paragraphs per page.
    page = json.loads(db.execute("SELECT payload_json FROM pdf_pages WHERE source_file_id=? AND pdf_page_index=?",
                                 (sid, page_index)).fetchone()[0])
    assert hit["pdf_page_start_index"] == hit["pdf_page_end_index"] == page_index
    assert page["physical_pdf_page"] == page_index + 1
    lines = page["text_raw"].split("\n")
    assert lines[line_index] == raw
    # The same search term occurs four times per page. Identify the paragraph before checking the quote.
    offset = sum(len(line) + 1 for line in lines[:line_index])
    span, = hit["page_match_spans"]
    assert hit["precise_highlight_available"] and span["pdf_page_id"] == page["pdf_page_id"]
    assert span.get("pdf_page_index", page_index) == page_index
    assert (span["page_char_start"], span["page_char_end"]) == (offset + start, offset + end)
    assert span["match_quote"] == literal[:50] and page["text_raw"][offset + start:offset + end] == literal


def _check_case(engine: SearchEngine, measure: Measure, label: str, request: SearchRequest,
                expected_count: int | None) -> None:
    db = engine.db
    matches = _oracle(db, request)
    count = len(matches)
    assert expected_count is None or count == expected_count, (label, count, expected_count)
    response, batches = measure(engine, label, request, not matches)
    rows, = batches
    unlimited = request.limit == "all"
    assert unlimited or request.limit == 10
    expected = matches if unlimited else matches[:BUDGET + 1]
    assert [r["paragraph_id"] for r in rows] == [r["paragraph_id"] for r in expected], label
    usable = matches if unlimited else matches[:BUDGET]
    truncated = len(usable) < count
    assert response["total"] == len(usable) and response["total_is_exact"] == (not truncated), label
    assert response["has_more"] == (not unlimited and count > 10), label
    # One score per query and no cross-page duplicate in this fixture. Document IDs sort by volume.
    ranked = sorted(usable, key=lambda r: (r["source_type"] == "pdf", r["source_file_id"], r["paragraph_index"]))
    visible = ranked if unlimited else ranked[:10]
    assert [h["paragraph_id"] for h in response["results"]] == [r["paragraph_id"] for r in visible], label
    for hit, row in zip(response["results"], visible, strict=True):
        verify_fixture_hit(db, hit, row, request.query)
    print(f"  verified {label}: matches={count} candidates={len(rows)} visible={len(visible)} "
          f"pdf_anchors={sum(r['source_type'] == 'pdf' for r in visible)} has_more={response['has_more']}",
          flush=True)


def _measure_stage(path: Path, measure: Measure, stage: str, *, eligible: int = 100,
                   fresh: str | None = None, stale: str | None = None, sparse: bool = False) -> None:
    with read_only_index_access(), closing(SearchEngine(path)) as engine:
        db = engine.db
        assert db is not None and database_has_fts5_search_index(db)
        db.execute("PRAGMA query_only=ON")
        lo, hi, count = db.execute("SELECT min(rowid),max(rowid),count(*) FROM paragraphs WHERE source_file_id=?",
                                   (TARGET,)).fetchone()
        print(f"stage={stage} min={lo} max={hi} rows={count}", flush=True)
        if stage == "deleted":
            assert count == 0 and lo is None and hi is None
            assert not db.execute("SELECT 1 FROM pdf_pages WHERE source_file_id=?", (TARGET,)).fetchone()
        else:
            assert count == 100
            if sparse:
                assert hi - lo + 1 > 40000
                foreign, = db.execute("SELECT count(*) FROM paragraphs WHERE rowid BETWEEN ? AND ? "
                                      "AND source_file_id!=?", (lo, hi, TARGET)).fetchone()
                assert foreign > 40000
                print(f"  foreign_between_bounds={foreign}", flush=True)
            else:
                assert hi - lo + 1 == count
        cases = [
            ("target-exact", SearchRequest(HIGH, "exact", 10, "pdf", TARGET), eligible),
            ("small-pdf", SearchRequest(HIGH, "exact", 10, "pdf", SMALL), 10),
        ]
        if stage != "deleted":
            cases += [
                ("target-all", SearchRequest(HIGH, "exact", "all", "pdf", TARGET), eligible),
                ("wrong-format", SearchRequest(HIGH, "exact", 10, "word", TARGET), 0),
                ("one-member-group", SearchRequest(HIGH, "exact", 10, "pdf", source_file_ids=(TARGET,)), eligible),
                ("group", SearchRequest(HIGH, "exact", 10, "pdf", source_file_ids=(SMALL, TARGET)), eligible + 10),
                ("empty-group", SearchRequest(HIGH, "exact", source_file_ids=()), 0),
                ("unscoped", SearchRequest(HIGH, "exact"), None),
            ]
        if fresh:
            cases += [
                ("target-compact", SearchRequest(COMPACT, "compact", 10, "pdf", TARGET), eligible),
                ("target-punctuation", SearchRequest(PUNCT, "punctuation", 10, "pdf", TARGET), eligible),
                ("compact-exact-miss", SearchRequest(COMPACT, "exact", 10, "pdf", TARGET), 0),
                ("punct-exact-miss", SearchRequest(PUNCT, "exact", 10, "pdf", TARGET), 0),
                ("fresh", SearchRequest(fresh, "exact", 10, "pdf", TARGET), eligible),
            ]
        if stale:
            cases.append(("stale", SearchRequest(stale, "exact", 10, "pdf", TARGET), 0))
        for name, request, expected_count in cases:
            _check_case(engine, measure, f"{stage}/{name}", request, expected_count)


def run_scoped_lifecycle(measure: Measure) -> None:
    """Build the public fixture and compare both readers after each local index mutation."""
    saved = {}

    def capture(index: dict, database: Path) -> dict:
        for source in (TARGET, SMALL, DONOR):
            saved[source] = {
                key: [deepcopy(row) for row in index[key] if row["source_file_id"] == source]
                for key in ("source_files", "volumes", "paragraphs", "pdf_pages")
            }
        return build_database(index, database)

    with TemporaryDirectory(prefix="mefinder-scoped-lifecycle-") as temp:
        root = Path(temp)
        with patch("scripts.performance_fixture.build_database", side_effect=capture):
            manifest = create_fixture(root, documents=50, paragraphs=1000, alignment_paragraphs=10,
                                      paragraph_counts={0: 10, 48: 100, 49: 100})
        path = root / "data" / "index.sqlite3"
        print(f"SQLite {sqlite3.sqlite_version}: {manifest['paragraphs']} paragraphs, "
              f"seed={manifest['seed']} sha256={manifest['content_sha256']}", flush=True)
        _check_integrity(path)
        _measure_stage(path, measure, "initial")
        previous = None
        for stage, marker in (("replace-1", "版本甲"), ("replace-same", "版本甲"), ("replace-2", "版本乙更新")):
            replacement = _generation(saved[TARGET], marker)
            with _write_time(stage):
                replace_source_in_database(replacement, path, backup_existing=False)
            replace_source_in_database(deepcopy(saved[SMALL]), path, backup_existing=False)
            _check_integrity(path)
            _measure_stage(path, measure, stage, fresh=marker, stale=previous if previous != marker else None)
            previous = marker
        with _write_time("delete"):
            delete_source_from_database(TARGET, path, backup_existing=False)
        _check_integrity(path)
        _measure_stage(path, measure, "deleted", eligible=0, stale=previous)
        marker = "版本丙重建"
        replacement = _generation(saved[TARGET], marker)
        with _write_time("reinsert"):
            replace_source_in_database(replacement, path, backup_existing=False)
        _check_integrity(path)
        _measure_stage(path, measure, "reinserted", fresh=marker, stale=previous)
        with _write_time("fts-rebuild"), closing(sqlite3.connect(path)) as db, db:
            db.execute("INSERT INTO paragraphs_fts(paragraphs_fts) VALUES ('rebuild')")
        _check_integrity(path)
        _measure_stage(path, measure, "fts-rebuilt", fresh=marker, stale=previous)
        _scatter(path, saved[DONOR])
        _check_integrity(path)
        for analyze in (False, True):
            if analyze:
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute("ANALYZE")
            for eligible in (79, 80, 81, 100):
                _set_eligibility(path, eligible)
                _check_integrity(path)
                _measure_stage(path, measure, f"sparse-{eligible}-analyze-{int(analyze)}",
                               eligible=eligible, fresh=marker, sparse=True)
        # Replace the already scattered generation through the normal production entry point.
        # The donor now holds the highest rowids, so this fixture allocates another new block.
        replacement = _generation(saved[TARGET], "版本丁归档")
        with _write_time("replace-after-sparse"):
            replace_source_in_database(replacement, path, backup_existing=False)
        _check_integrity(path)
        _measure_stage(path, measure, "replace-after-sparse", fresh="版本丁归档", stale=marker)
        print("PASS: scoped lifecycle benchmark", flush=True)
