"""Compare current and baseline trigram recall on a read-only SQLite library."""

from __future__ import annotations

import argparse
from pathlib import Path
import sqlite3
import subprocess
import sys
from time import perf_counter
from types import ModuleType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.me_finder.application.script_search import execute_with_script_folding  # noqa: E402
from src.me_finder.application.search_service import SearchRequest  # noqa: E402
from src.me_finder.database import database_has_fts5_search_index  # noqa: E402
from src.me_finder.persistence.connection import read_only_index_access  # noqa: E402
from src.me_finder.search import recall  # noqa: E402
from src.me_finder.search.engine import SearchEngine  # noqa: E402


def main() -> None:
    """Report paired timings and require complete public response equality."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("database", type=Path)
    cli.add_argument("--baseline", default="74f118a")
    cli.add_argument("--repeats", type=int, default=2)
    args = cli.parse_args()
    if args.repeats < 1:
        cli.error("--repeats must be positive")
    file = "src/me_finder/persistence/passage_reads.py"
    old = ModuleType("src.me_finder.persistence._benchmark_baseline")
    source = subprocess.check_output(["git", "show", f"{args.baseline}:{file}"], cwd=ROOT)
    exec(compile(source, file, "exec"), vars(old))
    print(f"SQLite {sqlite3.sqlite_version} · {args.database.stat().st_size} bytes", flush=True)
    cases = (
        ("马克思", "pdf", "exact", True),
        ("黑格尔法哲学批判", "pdf", "exact", True),
        ("物象化", "pdf", "exact", False),
        ("流通是交换关系的总和", "pdf", "compact", False),
        ("马克思", "all", "exact", False),
        ("kapitalistischen Lebensbedingungen", "epub", "exact", False),
    )
    with read_only_index_access():
        engine = SearchEngine(args.database)
        try:
            if engine.db is None or not database_has_fts5_search_index(engine.db):
                cli.error("benchmark requires a ready trigram FTS index")
            engine.db.execute("PRAGMA query_only=ON")
            for query, kind, mode, folding in cases:
                request = SearchRequest(query=query, source_type=kind, mode=mode)
                before, after = [], []

                def measure(samples: list[float]) -> dict[str, object]:
                    start = perf_counter()
                    response = execute_with_script_folding(engine, request, enabled=folding)
                    samples.append(round((perf_counter() - start) * 1000, 1))
                    return response

                for _ in range(args.repeats):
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


if __name__ == "__main__":
    main()
