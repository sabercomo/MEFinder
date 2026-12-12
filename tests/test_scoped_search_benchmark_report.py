"""Test report completeness independently of the timed SQLite workload."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import run_scoped_search_benchmark as report


def timing(label, *, lifecycle=False):
    strategies = "old: 14.092/10.688 | current: 3.981/0.493"
    if not lifecycle:
        strategies += " | bounded: 4.000/0.500"
    return f"{label}: {strategies} ms (search/SQL); rows=[10], total=10, exact=True, identical"


def scoped_log():
    # Mirrors the actual CLI format, not a measured performance dataset.
    return "\n".join(line for analyzed in (False, True) for line in (
        f"ANALYZE={analyzed}", *(timing(label) for label in sorted(report.SCOPED_CASES))))


def lifecycle_log():
    # Parser-only timings. Reproduce the stage structure and counts in #37,
    # without claiming that any of the placeholder timings were measured.
    stages = [("initial", 100, False, False), ("replace-1", 100, True, False),
              ("replace-same", 100, True, False), ("replace-2", 100, True, True),
              ("deleted", 0, False, True), ("reinserted", 100, True, True),
              ("fts-rebuilt", 100, True, True)]
    stages.extend((f"sparse-{eligible}-analyze-{analyzed}", eligible, True, False)
                  for analyzed in (0, 1) for eligible in (79, 80, 81, 100))
    stages.append(("replace-after-sparse", 100, True, True))
    lines = [f"SQLite 3.46.1: 47230 paragraphs, seed=20260910 sha256={'a' * 64}"]
    for stage, eligible, fresh, stale in stages:
        cases = [("target-exact", eligible), ("small-pdf", 10)]
        if stage != "deleted":
            cases.extend([("target-all", eligible), ("wrong-format", 0),
                          ("one-member-group", eligible), ("group", eligible + 10),
                          ("empty-group", 0), ("unscoped", 23000)])
        if fresh:
            cases.extend([("target-compact", eligible), ("target-punctuation", eligible),
                          ("compact-exact-miss", 0), ("punct-exact-miss", 0), ("fresh", eligible)])
        if stale:
            cases.append(("stale", 0))
        for case, count in cases:
            label = f"{stage}/{case}"
            unlimited = case == "target-all"
            candidates = count if unlimited else min(count, 81)
            total = count if unlimited else min(count, 80)
            visible = total if unlimited else min(total, 10)
            anchors = 0 if case == "unscoped" else visible
            lines.extend([f"{label}: old: 14.092/10.688 | current: 3.981/0.493 ms (search/SQL); "
                          f"rows=[{candidates}], total={total}, exact={total == count}, identical",
                          f"  verified {label}: matches={count} candidates={candidates} visible={visible} "
                          f"pdf_anchors={anchors} has_more={not unlimited and count > 10}"])
    lines.append("PASS: scoped lifecycle benchmark")
    return "\n".join(lines)


class ScopedSearchBenchmarkReportTests(unittest.TestCase):
    def test_scoped_report_contains_both_analyze_rounds_and_all_strategies(self):
        result = report.parse_report(scoped_log(), lifecycle=False)
        self.assertEqual(len(result["cases"]), 30)
        self.assertEqual(result["cases"]["ANALYZE=True/head-10"]["median_ms"]["current"],
                         {"search": 3.981, "sql": 0.493})

    def test_missing_opencc_case_cannot_pass(self):
        log = "\n".join(line for line in scoped_log().splitlines() if not line.startswith("tail-folded:"))
        with self.assertRaisesRegex(ValueError, "coverage differs"):
            report.parse_report(log, lifecycle=False)

    def test_duplicate_case_cannot_replace_missing_case(self):
        log = scoped_log().replace("tail-1000:", "tail-100:", 1)
        with self.assertRaisesRegex(ValueError, "duplicate timing"):
            report.parse_report(log, lifecycle=False)

    def test_lifecycle_report_requires_all_oracle_checks_and_anchors(self):
        result = report.parse_report(lifecycle_log(), lifecycle=True)
        self.assertEqual(len(result["cases"]), 197)
        self.assertEqual(result["visible_results"], 2560)
        self.assertEqual(result["pdf_anchors"], 2410)
        self.assertEqual(result["fixture"]["paragraphs"], 47230)

    def test_lifecycle_truncation_fails_even_if_timings_exist(self):
        with self.assertRaisesRegex(ValueError, "completion marker missing"):
            report.parse_report(lifecycle_log().replace("PASS: scoped lifecycle benchmark", ""), lifecycle=True)
        log = lifecycle_log().replace("  verified replace-same/target-exact:", "  ignored replace-same/target-exact:")
        with self.assertRaisesRegex(ValueError, "197 paired lifecycle cases"):
            report.parse_report(log, lifecycle=True)

    def test_wrong_anchor_or_candidate_count_fails(self):
        with self.assertRaisesRegex(ValueError, "visible/anchor counts"):
            report.parse_report(lifecycle_log().replace("pdf_anchors=10", "pdf_anchors=9", 1), lifecycle=True)
        with self.assertRaisesRegex(ValueError, "candidate count differs"):
            report.parse_report(lifecycle_log().replace("candidates=10", "candidates=9", 1), lifecycle=True)

    def test_nonzero_child_exit_preserves_log_and_runs_other_suite(self):
        metadata = {"python": "3.12.0", "sqlite": "3.46.1", "platform": "test only",
                    "commit": "head", "baseline": report.BASELINE}
        with TemporaryDirectory() as temp:
            output = Path(temp)

            def fake_run(path, *, lifecycle):
                path.write_text(lifecycle_log() if lifecycle else scoped_log(), encoding="utf-8")
                return 0 if lifecycle else 2

            with patch.object(report, "environment", return_value=metadata), \
                    patch.object(report, "run_benchmark", side_effect=fake_run) as run, \
                    patch.object(report.sys, "argv", ["runner", "--output-dir", temp]), \
                    patch.dict(report.os.environ, {"GITHUB_STEP_SUMMARY": ""}):
                self.assertEqual(report.main(), 1)
            self.assertEqual(run.call_count, 2)
            self.assertTrue((output / "scoped.log").exists())
            self.assertTrue((output / "lifecycle.log").exists())
            summary = (output / "summary.md").read_text(encoding="utf-8")
            self.assertIn("scoped: FAILED", summary)
            self.assertIn("lifecycle: PASS", summary)


if __name__ == "__main__":
    unittest.main()
