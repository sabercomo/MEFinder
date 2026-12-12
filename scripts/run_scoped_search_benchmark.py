"""Run #37's two offline benchmarks, preserve logs, and validate report coverage."""

from __future__ import annotations

import argparse
from contextlib import closing
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "ff203c873ff418c48db5c70108bdb4527206cca9"
REPEATS = 6
SCOPED_CASES = {
    "head-10", "tail-10", "tail-100", "tail-1000", "tail-compact",
    "tail-punctuation", "tail-folded", "tail-no-hit", "group-contiguous",
    "group-dispersed", "group-pdf-only", "group-empty", "source-missing",
    "unscoped-high", "unscoped-low",
}
LIFECYCLE_FOCUS = (
    "replace-same/target-exact", "reinserted/target-exact",
    "sparse-100-analyze-0/target-exact", "sparse-100-analyze-1/target-exact",
    "replace-after-sparse/target-exact",
)
TIMING = re.compile(
    r"^(?P<case>[^:]+): (?P<times>.+) ms \(search/SQL\); "
    r"rows=(?P<rows>\[\d+(?:, \d+)*\]), total=(?P<total>\d+), "
    r"exact=(?P<exact>True|False), identical$"
)
STRATEGY = re.compile(r"(old|current|bounded): (\d+\.\d+)/(\d+\.\d+)")
VERIFIED = re.compile(
    r"^\s*verified (\S+): matches=(\d+) candidates=(\d+) visible=(\d+) "
    r"pdf_anchors=(\d+) has_more=(True|False)$"
)
FIXTURE = re.compile(r"^SQLite (\S+): (\d+) paragraphs, seed=(\d+) sha256=([0-9a-f]{64})$")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def parse_report(log: str, *, lifecycle: bool) -> dict:
    cases = {}
    verified = {}
    analyzed = None
    fixture = None
    completed = False
    expected_strategies = {"old", "current"} if lifecycle else {"old", "current", "bounded"}
    for line in log.splitlines():
        if line in ("ANALYZE=False", "ANALYZE=True"):
            analyzed = line.endswith("True")
        if match := FIXTURE.fullmatch(line):
            fixture = {"sqlite": match[1], "paragraphs": int(match[2]),
                       "seed": int(match[3]), "content_sha256": match[4]}
        if line == "PASS: scoped lifecycle benchmark":
            completed = True
        if match := VERIFIED.fullmatch(line):
            label = match[1]
            require(label not in verified, f"duplicate verified case: {label}")
            verified[label] = dict(zip(("matches", "candidates", "visible", "pdf_anchors"),
                                       map(int, match.groups()[1:5]), strict=True))
            verified[label]["has_more"] = match[6] == "True"
        if match := TIMING.fullmatch(line):
            label = match["case"]
            if not lifecycle:
                require(analyzed is not None, f"missing ANALYZE header: {label}")
            key = label if lifecycle else f"ANALYZE={analyzed}/{label}"
            require(key not in cases, f"duplicate timing case: {key}")
            times = {}
            for entry in match["times"].split(" | "):
                strategy = STRATEGY.fullmatch(entry)
                require(strategy is not None, f"malformed timing: {key}")
                name, search, sql = strategy.groups()
                require(name not in times, f"duplicate strategy: {key}/{name}")
                times[name] = {"search": float(search), "sql": float(sql)}
            require(set(times) == expected_strategies, f"missing strategy: {key}")
            cases[key] = {"median_ms": times, "candidate_rows": json.loads(match["rows"]),
                          "total": int(match["total"]), "total_is_exact": match["exact"] == "True"}
    if lifecycle:
        require(completed, "lifecycle completion marker missing")
        require(len(cases) == 197 and set(cases) == set(verified),
                f"expected 197 paired lifecycle cases, got {len(cases)} timings/{len(verified)} checks")
        require(all(key in cases for key in LIFECYCLE_FOCUS), "missing lifecycle focus case")
        visible = sum(item["visible"] for item in verified.values())
        anchors = sum(item["pdf_anchors"] for item in verified.values())
        require((visible, anchors) == (2560, 2410), f"unexpected visible/anchor counts: {visible}/{anchors}")
        require(fixture is not None and fixture["paragraphs"] == 47230,
                "missing or unexpected lifecycle fixture")
        for key, check in verified.items():
            require(cases[key]["candidate_rows"] == [check["candidates"]],
                    f"candidate count differs from oracle: {key}")
            require(0 <= check["pdf_anchors"] <= check["visible"] <= check["candidates"] <= check["matches"],
                    f"invalid oracle counts: {key}")
            cases[key]["oracle"] = check
        return {"cases": cases, "visible_results": visible, "pdf_anchors": anchors, "fixture": fixture}
    expected = {f"ANALYZE={analyzed}/{label}" for analyzed in (False, True) for label in SCOPED_CASES}
    require(set(cases) == expected,
            f"scoped coverage differs: missing={sorted(expected - set(cases))}; extra={sorted(set(cases) - expected)}")
    return {"cases": cases}


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True, encoding="utf-8").strip()


def environment() -> dict:
    with closing(sqlite3.connect(":memory:")) as db:
        source_id = db.execute("SELECT sqlite_source_id()").fetchone()[0]
        options = [row[0] for row in db.execute("PRAGMA compile_options")]
    return {
        "commit": git("rev-parse", "HEAD"), "baseline": git("rev-parse", "--verify", BASELINE + "^{commit}"),
        "platform": platform.platform(), "machine": platform.machine(), "python": sys.version,
        "sqlite": sqlite3.sqlite_version, "sqlite_source_id": source_id, "sqlite_compile_options": options,
        "cpu_count": os.cpu_count(), "runner_image": os.environ.get("ImageOS"),
        "runner_image_version": os.environ.get("ImageVersion"), "run_id": os.environ.get("GITHUB_RUN_ID"),
        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"), "repeats": REPEATS,
        "dependencies": {name: version(name) for name in
                         ("numpy", "PyMuPDF", "mcp", "opencc-python-reimplemented", "rapidfuzz")},
    }


def run_benchmark(output: Path, *, lifecycle: bool) -> int:
    args = [sys.executable, "scripts/bench_fts_recall.py", "--scoped", "--repeats", str(REPEATS),
            "--plans", "--baseline", BASELINE]
    if lifecycle:
        args.append("--lifecycle")
    with output.open("w", encoding="utf-8", newline="\n") as log:
        print(f"Running: {args}", flush=True)
        with subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding="utf-8", bufsize=1) as child:
            if child.stdout is None:
                raise RuntimeError("benchmark stdout pipe unavailable")
            for line in child.stdout:
                log.write(line)
                log.flush()
                print(line, end="", flush=True)
            return child.wait()


def render_summary(metadata: dict, results: dict, errors: dict) -> str:
    lines = ["## Scoped search benchmark", "",
             f"Python `{metadata['python'].split()[0]}` · SQLite `{metadata['sqlite']}` · "
             f"{metadata['platform']}", "",
             f"Head `{metadata['commit']}` · reader baseline `{metadata['baseline']}` · "
             f"{REPEATS} measured rotations after warm-up", "",
             "Timing values are within-run paired medians (ms), not a cross-run performance gate.", ""]
    for name in ("scoped", "lifecycle"):
        if name in errors:
            lines.append(f"- {name}: FAILED — {errors[name]}")
        else:
            lines.append(f"- {name}: PASS — {len(results[name]['cases'])} identical paired cases")
    if "lifecycle" in results:
        lifecycle = results["lifecycle"]
        lines.extend([f"- {lifecycle['visible_results']} visible results; {lifecycle['pdf_anchors']} PDF anchors verified.",
                      "", "| High-frequency exact scenario | Old search / SQL | Current search / SQL | Search / SQL speedup |",
                      "| --- | ---: | ---: | ---: |"])
        for key in LIFECYCLE_FOCUS:
            times = lifecycle["cases"][key]["median_ms"]
            old, current = times["old"], times["current"]
            ratio = f"{old['search'] / current['search']:.2f}x" if current["search"] else "n/a"
            sql_ratio = f"{old['sql'] / current['sql']:.2f}x" if current["sql"] else "n/a"
            lines.append(f"| {key} | {old['search']:.3f} / {old['sql']:.3f} | "
                         f"{current['search']:.3f} / {current['sql']:.3f} | {ratio} / {sql_ratio} |")
    lines.extend(["", "Full logs, query plans, per-case medians and environment metadata are in the artifact.", ""])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("benchmark requires assertions; do not use -O")
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    metadata = environment()
    (output / "environment.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    results, errors = {}, {}
    for name in ("scoped", "lifecycle"):
        log = output / f"{name}.log"
        try:
            code = run_benchmark(log, lifecycle=name == "lifecycle")
            require(code == 0, f"benchmark exited with code {code}")
            results[name] = parse_report(log.read_text(encoding="utf-8"), lifecycle=name == "lifecycle")
        except (OSError, ValueError) as exc:
            errors[name] = str(exc)
            print(f"{name}: {exc}", file=sys.stderr, flush=True)
    report = {"results": results, "errors": errors}
    (output / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    summary = render_summary(metadata, results, errors)
    (output / "summary.md").write_text(summary, encoding="utf-8")
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(summary)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
