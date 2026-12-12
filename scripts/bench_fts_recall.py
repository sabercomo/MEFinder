"""Compare current and baseline trigram recall on a read-only SQLite library."""

from __future__ import annotations

import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from types import ModuleType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.performance_fixture import create_fixture  # noqa: E402
from scripts.scoped_lifecycle import run_scoped_lifecycle  # noqa: E402
from src.me_finder import script_conversion  # noqa: E402
from src.me_finder.application.script_search import execute_with_script_folding  # noqa: E402
from src.me_finder.application.search_service import SearchRequest  # noqa: E402
from src.me_finder.database import database_has_fts5_search_index  # noqa: E402
from src.me_finder.persistence.connection import read_only_index_access  # noqa: E402
from src.me_finder.persistence import passage_reads  # noqa: E402
from src.me_finder.search import recall  # noqa: E402
from src.me_finder.search.engine import SearchEngine  # noqa: E402


def _baseline_reader(revision: str) -> ModuleType:
    file = "src/me_finder/persistence/passage_reads.py"
    old = ModuleType("src.me_finder.persistence._benchmark_baseline")
    source = subprocess.check_output(["git", "show", f"{revision}:{file}"], cwd=ROOT)
    exec(compile(source, file, "exec"), vars(old))
    return old


def _library_benchmark(database: Path, old: ModuleType, repeats: int) -> None:
    print(f"SQLite {sqlite3.sqlite_version} · {database.stat().st_size} bytes", flush=True)
    cases = (
        ("马克思", "pdf", "exact", True),
        ("黑格尔法哲学批判", "pdf", "exact", True),
        ("物象化", "pdf", "exact", False),
        ("流通是交换关系的总和", "pdf", "compact", False),
        ("马克思", "all", "exact", False),
        ("kapitalistischen Lebensbedingungen", "epub", "exact", False),
    )
    with read_only_index_access():
        engine = SearchEngine(database)
        try:
            if engine.db is None or not database_has_fts5_search_index(engine.db):
                raise SystemExit("benchmark requires a ready trigram FTS index")
            engine.db.execute("PRAGMA query_only=ON")
            for query, kind, mode, folding in cases:
                request = SearchRequest(query=query, source_type=kind, mode=mode)
                before, after = [], []

                def measure(samples: list[float]) -> dict[str, object]:
                    start = perf_counter()
                    response = execute_with_script_folding(engine, request, enabled=folding)
                    samples.append(round((perf_counter() - start) * 1000, 1))
                    return response

                for _ in range(repeats):
                    with patch.multiple(
                        recall,
                        read_exact_candidate_rows=old.read_exact_candidate_rows,
                        read_substring_candidate_rows=old.read_substring_candidate_rows,
                    ):
                        expected = measure(before)
                    actual = measure(after)
                    if actual != expected:
                        raise AssertionError(f"response changed for {kind}/{mode}/{query}")
                print(f"{kind}/{mode}/{folding} {query}: {before} -> {after} ms,"
                      f" total={actual['total']}, identical", flush=True)
        finally:
            engine.close()


class _CandidateQueries:
    """Record and optionally bound only the benchmark's candidate statements."""

    def __init__(self, db: sqlite3.Connection, bound_sources: tuple[str, ...]) -> None:
        self.db = db
        self.bound_sources = bound_sources
        self.statements: list[tuple[str, tuple[object, ...]]] = []

    def execute(self, sql: str, args: list[object]) -> sqlite3.Cursor:
        if self.bound_sources:
            marker = "WHERE paragraphs_fts MATCH ?"
            if marker not in sql:
                raise AssertionError("expected current trigram candidate SQL")
            placeholders = ", ".join("?" for _ in self.bound_sources)
            bounds = (
                " AND paragraphs_fts.rowid BETWEEN "
                f"(SELECT min(rowid) FROM paragraphs WHERE source_file_id IN ({placeholders})) "
                f"AND (SELECT max(rowid) FROM paragraphs WHERE source_file_id IN ({placeholders}))"
            )
            sql = sql.replace(marker, marker + bounds, 1)
            args = [args[0], *self.bound_sources, *self.bound_sources, *args[1:]]
        self.statements.append((sql, tuple(args)))
        return self.db.execute(sql, args)


def _scoped_requests() -> dict[str, SearchRequest]:
    high, rare = "历史条件", "青铜指南针记录了这次独特的观察"
    tail, near, head, medium = "bench-050", "bench-048", "bench-000", "bench-046"
    return {
        "head-10": SearchRequest(high, "exact", 1, "pdf", source_file_id=head),
        "tail-10": SearchRequest(high, "exact", source_file_id=tail),
        "tail-100": SearchRequest(high, "exact", 200, "pdf", source_file_id=near),
        "tail-1000": SearchRequest(high, "exact", source_file_id=medium),
        "tail-compact": SearchRequest("socialrelations", "compact", source_file_id="bench-051"),
        "tail-punctuation": SearchRequest("制度并在实践经验", "punctuation", source_file_id=tail),
        "tail-folded": SearchRequest("歷史條件", "exact", source_file_id=tail),
        "tail-no-hit": SearchRequest(rare, "exact", source_file_id=tail),
        "group-contiguous": SearchRequest(high, "exact", "all", source_file_ids=(near, "bench-049", tail)),
        "group-dispersed": SearchRequest(high, "exact", source_file_ids=(head, tail)),
        "group-pdf-only": SearchRequest(high, "exact", source_type="pdf", source_file_ids=(head, tail)),
        "group-empty": SearchRequest(high, "exact", source_file_ids=()),
        "source-missing": SearchRequest(high, "exact", source_file_id="missing"),
        "unscoped-high": SearchRequest(high, "exact", source_type="pdf"),
        "unscoped-low": SearchRequest(rare, "exact"),
    }


def _scoped_case(engine: SearchEngine, old: ModuleType, experimental_base: ModuleType | None, label: str,
                 request: SearchRequest, repeats: int, *, plans: bool,
                 expected_empty: bool | None = None) -> tuple[dict, list]:
    db = engine.db
    assert db is not None
    sources = (request.source_file_id,) if request.source_file_id else request.source_file_ids or ()
    strategies = ("old", "current", "bounded") if experimental_base is not None else ("old", "current")
    baseline_statements = None
    search_samples = {name: [] for name in strategies}
    sql_samples = {name: [] for name in strategies}
    expected = None
    for turn in range(repeats + 1):
        # Discard the first rotation, then alternate order on one warmed index.
        offset = turn % len(strategies)
        for name in strategies[offset:] + strategies[:offset]:
            readers = {"old": old, "current": passage_reads, "bounded": experimental_base}[name]
            queries = _CandidateQueries(db, sources if name == "bounded" else ())

            def exact(_db, *args):
                return readers.read_exact_candidate_rows(queries, *args)

            def substring(_db, *args):
                return readers.read_substring_candidate_rows(queries, *args)

            with patch.multiple(recall, read_exact_candidate_rows=exact,
                                read_substring_candidate_rows=substring):
                start = perf_counter()
                response = execute_with_script_folding(engine, request, enabled=label == "tail-folded")
                search_ms = (perf_counter() - start) * 1000
            if not queries.statements or not all("paragraphs_fts MATCH" in sql for sql, _ in queries.statements):
                raise AssertionError(f"{label}: trigram candidate query not exercised")
            if turn == 0 and experimental_base is None:
                if name == "old":
                    baseline_statements = queries.statements
                elif (request.source_file_id and request.source_file_ids is None
                      or 2 <= len(request.source_file_ids or ()) <= 3):
                    assert all("paragraphs_fts.rowid BETWEEN" in sql for sql, _ in queries.statements), label
                    for sql, args in queries.statements:
                        plan = [r[-1] for r in db.execute("EXPLAIN QUERY PLAN " + sql, args)]
                        assert any("paragraphs_fts VIRTUAL TABLE" in step and "><" in step for step in plan), plan
                else:
                    assert queries.statements == baseline_statements, (label, "unscoped/group SQL or bindings changed")
            start = perf_counter()
            rows = [db.execute(sql, args).fetchall() for sql, args in queries.statements]
            candidate_ms = (perf_counter() - start) * 1000
            if expected is None:
                expected = response, rows
                empty = (label in {"tail-no-hit", "group-empty", "source-missing"}
                         if expected_empty is None else expected_empty)
                if bool(response["results"]) == empty:
                    raise AssertionError(f"{label}: unexpected fixture hit/no-hit")
                if label == "tail-1000" and response["total_is_exact"]:
                    raise AssertionError(f"{label}: candidate sentinel not exercised")
            if (response, rows) != expected:
                raise AssertionError(f"{label}: response or ordered candidates differ for {name}")
            if turn:
                search_samples[name].append(search_ms)
                sql_samples[name].append(candidate_ms)
            elif plans:
                details = {tuple(row[-1] for row in db.execute("EXPLAIN QUERY PLAN " + sql, args))
                           for sql, args in queries.statements}
                print(f"  {label}/{name}: {sorted(details)}", flush=True)
    response, rows = expected
    timings = " | ".join(f"{name}: {median(search_samples[name]):.3f}/{median(sql_samples[name]):.3f}"
                         for name in strategies)
    print(f"{label}: {timings} ms (search/SQL); rows={[len(batch) for batch in rows]},"
          f" total={response['total']}, exact={response['total_is_exact']}, identical", flush=True)
    return response, rows


def _scoped_benchmark(old: ModuleType, repeats: int, *, plans: bool) -> None:
    experimental_base = _baseline_reader("ff203c8")
    with TemporaryDirectory(prefix="mefinder-scoped-recall-") as temp:
        root = Path(temp)
        manifest = create_fixture(root, documents=50, paragraphs=1000, alignment_paragraphs=10,
                                  paragraph_counts={0: 10, 48: 100, 49: 100})
        database = root / "data" / "index.sqlite3"
        print(f"SQLite {sqlite3.sqlite_version} · {manifest['paragraphs']} synthetic paragraphs", flush=True)
        cases = _scoped_requests()
        if not script_conversion.is_available():
            print("OpenCC unavailable: skipping tail-folded", flush=True)
            del cases["tail-folded"]
        for analyzed in (False, True):
            if analyzed:
                with closing(sqlite3.connect(database)) as writer:
                    writer.execute("ANALYZE")
                    writer.commit()
            print(f"ANALYZE={analyzed}", flush=True)
            with read_only_index_access(), closing(SearchEngine(database)) as engine:
                if engine.db is None or not database_has_fts5_search_index(engine.db):
                    raise SystemExit("benchmark requires a ready trigram FTS index")
                engine.db.execute("PRAGMA query_only=ON")
                for label, request in cases.items():
                    _scoped_case(engine, old, experimental_base, label, request, repeats, plans=plans)


def main() -> None:
    """Report paired timings and require complete public response equality."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("database", nargs="?", type=Path)
    cli.add_argument("--scoped", action="store_true", help="benchmark a disposable synthetic library")
    cli.add_argument("--lifecycle", action="store_true", help="test reimports, sparse rowids and cutoff on the scoped fixture")
    cli.add_argument("--plans", action="store_true", help="show candidate query plans in --scoped mode")
    cli.add_argument("--baseline", help="git baseline (default: ff203c8 for --scoped, 74f118a otherwise)")
    cli.add_argument("--repeats", type=int, default=2)
    args = cli.parse_args()
    if args.repeats < 1 or args.scoped == (args.database is not None) or ((args.plans or args.lifecycle) and not args.scoped):
        cli.error("use a database or --scoped [--plans] [--lifecycle], with positive --repeats")
    old = _baseline_reader(args.baseline or ("ff203c8" if args.scoped else "74f118a"))
    if args.lifecycle:
        if not __debug__:
            cli.error("--lifecycle requires Python assertions (omit -O)")
        def measure(engine: SearchEngine, label: str, request: SearchRequest, empty: bool) -> tuple[dict, list]:
            return _scoped_case(engine, old, None, label, request, args.repeats,
                                plans=args.plans, expected_empty=empty)
        run_scoped_lifecycle(measure)
    elif args.scoped:
        _scoped_benchmark(old, args.repeats, plans=args.plans)
    else:
        _library_benchmark(args.database, old, args.repeats)


if __name__ == "__main__":
    main()
