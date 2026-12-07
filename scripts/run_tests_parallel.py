"""Optional multi-process parallel unittest runner for local development.

CI and release gates keep running stock ``python -m unittest discover -t . -s tests``.
This helper shards discovered ``test_*.py`` modules across isolated worker
subprocesses (required because several tests call ``os.chdir``) and balances
buckets with Longest-Processing-Time-first (LPT) scheduling using a per-repo
timing cache stored in the OS temp directory (no files written into the repo).

Usage:
    python scripts/run_tests_parallel.py
    python scripts/run_tests_parallel.py -j 8
    python scripts/run_tests_parallel.py --seed 42
    python scripts/run_tests_parallel.py tests.test_a tests.test_b
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fnmatch
import hashlib
import io
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from typing import Dict, List, Mapping, Optional, Sequence, Tuple
import unittest


DEFAULT_MAX_AUTO_WORKERS = 12


def default_worker_count(module_count: int) -> int:
    """Choose a balanced default subprocess count capped for desktop RAM."""
    if module_count <= 1:
        return 1
    return max(1, min(os.cpu_count() or 4, DEFAULT_MAX_AUTO_WORKERS, module_count))


def default_timing_cache_path(top_level_dir: Path) -> Path:
    """Return a temp-dir cache file isolated by repo path and browser-test mode."""
    digest = hashlib.sha256(str(top_level_dir.resolve()).encode("utf-8")).hexdigest()[:12]
    suffix = "-browser" if os.environ.get("MEFINDER_BROWSER_TESTS") == "1" else ""
    return Path(tempfile.gettempdir()) / f"mefinder-unittest-timings-{digest}{suffix}.json"


def discover_test_modules(
    top_level_dir: Path,
    start_dir: str = "tests",
    pattern: str = "test_*.py",
) -> Tuple[List[str], Dict[str, Path]]:
    """Discover dotted unittest module names without importing them in the parent."""
    root = top_level_dir.resolve()
    start = (root / start_dir).resolve()
    if not start.is_dir():
        raise FileNotFoundError(f"Test start directory not found: {start}")
    modules: List[str] = []
    paths: Dict[str, Path] = {}
    for dirpath, dirnames, filenames in os.walk(start):
        current = Path(dirpath)
        # Skip non-package subdirectories (same rule as unittest discover).
        dirnames[:] = sorted(
            name
            for name in dirnames
            if not name.startswith((".", "__")) and (current / name / "__init__.py").is_file()
        )
        for filename in sorted(filenames):
            if not filename.endswith(".py") or not fnmatch.fnmatch(filename, pattern):
                continue
            file_path = current / filename
            rel = file_path.relative_to(root).with_suffix("")
            mod_name = ".".join(rel.parts)
            modules.append(mod_name)
            paths[mod_name] = file_path
    return modules, paths


def load_timing_cache(path: Path) -> Dict[str, float]:
    """Read cached module durations, returning empty dict if missing or corrupt."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    timings: Dict[str, float] = {}
    for key, value in raw.items():
        if isinstance(key, str) and isinstance(value, (int, float)) and value >= 0:
            timings[key] = float(value)
    return timings


def save_timing_cache(path: Path, updates: Mapping[str, float]) -> None:
    """Merge new per-module timings into cache file atomically."""
    merged = load_timing_cache(path)
    for key, value in updates.items():
        if value >= 0:
            merged[key] = round(float(value), 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(merged, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def pack_modules(
    modules: Sequence[str],
    workers: int,
    *,
    timings: Mapping[str, float] = (),  # type: ignore[assignment]
    module_paths: Optional[Mapping[str, Path]] = None,
    seed: Optional[int] = None,
) -> List[List[str]]:
    """Assign modules to worker bins via LPT (or deterministic shuffle when seeded)."""
    if not modules:
        return []
    bucket_count = max(1, min(workers, len(modules)))
    if seed is not None:
        shuffled = list(modules)
        random.Random(seed).shuffle(shuffled)
        return [shuffled[idx::bucket_count] for idx in range(bucket_count) if shuffled[idx::bucket_count]]

    timing_map = dict(timings) if timings else {}

    def estimate(mod: str) -> float:
        if mod in timing_map:
            return timing_map[mod]
        if module_paths and mod in module_paths:
            try:
                return max(0.05, module_paths[mod].stat().st_size / 20_000.0)
            except OSError:
                return 0.5
        return 0.5

    ordered = sorted(modules, key=lambda m: (-estimate(m), m))
    bins: List[List[str]] = [[] for _ in range(bucket_count)]
    loads = [0.0] * bucket_count
    for mod in ordered:
        target = min(range(bucket_count), key=lambda idx: loads[idx])
        bins[target].append(mod)
        loads[target] += estimate(mod)
    return [bucket for bucket in bins if bucket]


def run_worker_modules(
    modules: Sequence[str],
    top_level_dir: Path,
    report_path: Path,
    *,
    failfast: bool = False,
) -> int:
    """Execute assigned unittest modules in-process and emit a JSON report."""
    root = top_level_dir.resolve()
    root_str = str(root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)

    orig_cwd = os.getcwd()
    loader = unittest.TestLoader()
    timings: Dict[str, float] = {}
    failure_blocks: List[str] = []
    totals = {
        "tests_run": 0,
        "failures": 0,
        "errors": 0,
        "skipped": 0,
        "expected_failures": 0,
        "unexpected_successes": 0,
    }
    stopped_early = False

    # Match stock `python -m unittest mod1 mod2`: load all assigned modules before
    # executing any test so runtime sys.modules patches cannot disrupt later imports.
    loaded: List[Tuple[str, unittest.TestSuite]] = []
    for mod in modules:
        started = time.perf_counter()
        try:
            suite = loader.loadTestsFromName(mod)
        except unittest.SkipTest:
            totals["skipped"] += 1
            timings[mod] = time.perf_counter() - started
            continue
        except Exception:
            totals["errors"] += 1
            timings[mod] = time.perf_counter() - started
            failure_blocks.append(f"ERROR: {mod} (import failure)\n{traceback.format_exc()}")
            if failfast:
                stopped_early = True
                break
            continue
        timings[mod] = time.perf_counter() - started
        loaded.append((mod, suite))

    for mod, suite in loaded:
        if stopped_early:
            break
        started = time.perf_counter()
        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=0, failfast=failfast)
        result = runner.run(suite)
        timings[mod] = timings.get(mod, 0.0) + (time.perf_counter() - started)

        totals["tests_run"] += result.testsRun
        totals["failures"] += len(result.failures)
        totals["errors"] += len(result.errors)
        totals["skipped"] += len(result.skipped)
        totals["expected_failures"] += len(result.expectedFailures)
        totals["unexpected_successes"] += len(result.unexpectedSuccesses)

        if not result.wasSuccessful():
            failure_blocks.append(stream.getvalue().strip())
            if failfast:
                stopped_early = True
                break

        if os.getcwd() != orig_cwd:
            os.chdir(orig_cwd)

    os.chdir(orig_cwd)
    ok = (
        totals["failures"] == 0
        and totals["errors"] == 0
        and totals["unexpected_successes"] == 0
    )
    payload = {
        "ok": ok,
        "stopped_early": stopped_early,
        "modules": len(modules),
        "totals": totals,
        "timings": timings,
        "failure_blocks": failure_blocks,
    }
    report_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return 0 if ok else 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run unittest modules in parallel worker subprocesses."
    )
    parser.add_argument("modules", nargs="*", help="Optional dotted test modules to run.")
    parser.add_argument("-j", "--workers", type=int, default=0, help="Worker subprocess count (default: auto).")
    parser.add_argument("-s", "--start-dir", default="tests", help="Discovery start directory (default: tests).")
    parser.add_argument("-t", "--top-level-dir", default=".", help="Top-level project directory (default: .).")
    parser.add_argument("-p", "--pattern", default="test_*.py", help="Test file glob pattern (default: test_*.py).")
    parser.add_argument("-f", "--failfast", action="store_true", help="Stop each worker on its first failure.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Print worker stdout/stderr even on success.")
    parser.add_argument("--seed", type=int, default=None, help="Shuffle modules with integer seed instead of LPT.")
    parser.add_argument("--timing-cache", type=Path, default=None, help="Override path to JSON timing cache.")
    parser.add_argument("--no-cache", action="store_true", help="Ignore and skip updating the timing cache.")
    parser.add_argument("--python", default=sys.executable, help="Python executable for worker subprocesses.")
    # Internal worker mode
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--report", type=Path, default=None, help=argparse.SUPPRESS)
    return parser


def _format_status(totals: Mapping[str, int], crashed: int) -> str:
    failed = totals["failures"] or totals["errors"] or totals["unexpected_successes"] or crashed
    details: List[str] = []
    if totals["failures"]:
        details.append(f"failures={totals['failures']}")
    if totals["errors"]:
        details.append(f"errors={totals['errors']}")
    if crashed:
        details.append(f"worker_crashes={crashed}")
    if totals["skipped"]:
        details.append(f"skipped={totals['skipped']}")
    if totals["expected_failures"]:
        details.append(f"expected failures={totals['expected_failures']}")
    if totals["unexpected_successes"]:
        details.append(f"unexpected successes={totals['unexpected_successes']}")
    label = "FAILED" if failed else "OK"
    return f"{label} ({', '.join(details)})" if details else label


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    top_dir = Path(args.top_level_dir).resolve()

    if args.worker:
        if args.report is None:
            raise SystemExit("--worker requires --report")
        return run_worker_modules(args.modules, top_dir, args.report.resolve(), failfast=args.failfast)

    if args.modules:
        modules = list(args.modules)
        module_paths: Dict[str, Path] = {}
    else:
        modules, module_paths = discover_test_modules(top_dir, args.start_dir, args.pattern)

    if not modules:
        print("No test modules discovered.", file=sys.stderr)
        return 1

    workers = args.workers if args.workers > 0 else default_worker_count(len(modules))
    cache_path = args.timing_cache or default_timing_cache_path(top_dir)
    cached_timings = {} if args.no_cache else load_timing_cache(cache_path)
    bins = pack_modules(
        modules,
        workers,
        timings=cached_timings,
        module_paths=module_paths,
        seed=args.seed,
    )
    mode = f"seed={args.seed}" if args.seed is not None else ("LPT-cached" if cached_timings else "LPT-size-est")
    print(f"Running {len(modules)} modules across {len(bins)} workers ({mode})...")

    script_path = str(Path(__file__).resolve())
    active_lock = threading.Lock()
    active_procs: List[subprocess.Popen[str]] = []

    def run_bin(idx: int, mod_list: List[str], report_dir: Path) -> Tuple[int, float, int, Optional[dict], str, str]:
        report_file = report_dir / f"worker-{idx}.json"
        cmd = [
            args.python,
            script_path,
            "--worker",
            "--top-level-dir",
            str(top_dir),
            "--report",
            str(report_file),
        ]
        if args.failfast:
            cmd.append("--failfast")
        cmd.extend(mod_list)

        started = time.perf_counter()
        proc = subprocess.Popen(
            cmd,
            cwd=str(top_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        with active_lock:
            active_procs.append(proc)
        try:
            stdout, stderr = proc.communicate()
        finally:
            with active_lock:
                if proc in active_procs:
                    active_procs.remove(proc)
        elapsed = time.perf_counter() - started

        report: Optional[dict] = None
        if report_file.is_file():
            try:
                report = json.loads(report_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                report = None
        return idx, elapsed, proc.returncode, report, stdout, stderr

    wall_start = time.perf_counter()
    results: List[Tuple[int, float, int, Optional[dict], str, str]] = []
    try:
        with tempfile.TemporaryDirectory(prefix="mefinder-parallel-tests-") as tmp_dir:
            report_dir = Path(tmp_dir)
            with ThreadPoolExecutor(max_workers=len(bins)) as executor:
                futures = [executor.submit(run_bin, idx, bucket, report_dir) for idx, bucket in enumerate(bins)]
                for future in as_completed(futures):
                    results.append(future.result())
    except KeyboardInterrupt:
        with active_lock:
            for proc in list(active_procs):
                proc.terminate()
            for proc in list(active_procs):
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
        print("\nInterrupted; terminated worker processes.", file=sys.stderr)
        return 130

    wall = time.perf_counter() - wall_start
    results.sort(key=lambda item: item[0])

    totals = {
        "tests_run": 0,
        "failures": 0,
        "errors": 0,
        "skipped": 0,
        "expected_failures": 0,
        "unexpected_successes": 0,
    }
    new_timings: Dict[str, float] = {}
    crashed = 0
    worker_sum = 0.0

    for idx, elapsed, rc, report, stdout, stderr in results:
        worker_sum += elapsed
        if report is None:
            crashed += 1
            print(f"  worker {idx:2d}: {elapsed:5.2f}s  CRASHED (rc={rc})")
            if stdout.strip():
                print(stdout.rstrip(), file=sys.stderr)
            if stderr.strip():
                print(stderr.rstrip(), file=sys.stderr)
            continue

        wt = report["totals"]
        for key in totals:
            totals[key] += int(wt.get(key, 0))
        new_timings.update(report.get("timings", {}))
        status = _format_status(wt, 0 if (rc == 0 or not report.get("ok")) else 1)
        print(f"  worker {idx:2d}: {elapsed:5.2f}s  {wt['tests_run']:4d} tests  ({report['modules']:2d} mods)  {status}")
        if rc != 0 and report.get("ok"):
            crashed += 1
        for block in report.get("failure_blocks", []):
            if block:
                print(block, file=sys.stderr)
        if args.verbose or (rc != 0 and report.get("ok")):
            if stdout.strip():
                print(stdout.rstrip())
            if stderr.strip():
                print(stderr.rstrip(), file=sys.stderr)

    if not args.no_cache and new_timings and not args.failfast:
        try:
            save_timing_cache(cache_path, new_timings)
        except OSError:
            pass

    speedup = worker_sum / wall if wall > 0 else 1.0
    print("-" * 70)
    print(
        f"Ran {totals['tests_run']} tests across {len(modules)} modules "
        f"in {wall:.3f}s ({len(bins)} workers, cpu_wall={worker_sum:.1f}s, {speedup:.2f}x)"
    )
    summary = _format_status(totals, crashed)
    print(summary)
    return 0 if summary.startswith("OK") else 1


if __name__ == "__main__":
    raise SystemExit(main())
