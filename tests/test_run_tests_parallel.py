"""Tests for scripts/run_tests_parallel.py."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import textwrap
import unittest
from unittest import mock

from scripts import run_tests_parallel as runner


class ParallelTestRunnerUnitTests(unittest.TestCase):
    def test_pack_modules_lpt_balances_known_timings(self) -> None:
        timings = {"tests.a": 10.0, "tests.b": 8.0, "tests.c": 6.0, "tests.d": 4.0, "tests.e": 2.0}
        bins = runner.pack_modules(list(timings), workers=2, timings=timings)
        self.assertEqual(len(bins), 2)
        loads = sorted(sum(timings[m] for m in bucket) for bucket in bins)
        self.assertEqual(loads, [14.0, 16.0])

    def test_pack_modules_caps_buckets_to_module_count(self) -> None:
        self.assertEqual(runner.pack_modules([], workers=4), [])
        bins = runner.pack_modules(["tests.only"], workers=8)
        self.assertEqual(bins, [["tests.only"]])

    def test_pack_modules_seed_is_deterministic(self) -> None:
        mods = [f"tests.m{i}" for i in range(12)]
        self.assertEqual(
            runner.pack_modules(mods, workers=3, seed=42),
            runner.pack_modules(mods, workers=3, seed=42),
        )

    def test_timing_cache_round_trip_merges_and_ignores_corrupt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "timings.json"
            cache.write_text("{not json", encoding="utf-8")
            self.assertEqual(runner.load_timing_cache(cache), {})

            runner.save_timing_cache(cache, {"tests.a": 1.25})
            runner.save_timing_cache(cache, {"tests.b": 2.5})
            self.assertEqual(runner.load_timing_cache(cache), {"tests.a": 1.25, "tests.b": 2.5})

    def test_discover_skips_non_package_subdirs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests_dir = root / "tests"
            (tests_dir / "nested_pkg").mkdir(parents=True)
            (tests_dir / "nested_pkg" / "__init__.py").write_text("", encoding="utf-8")
            (tests_dir / "nested_pkg" / "test_sub.py").write_text("", encoding="utf-8")
            (tests_dir / "plain_dir").mkdir()
            (tests_dir / "plain_dir" / "test_ignored.py").write_text("", encoding="utf-8")
            (tests_dir / "test_top.py").write_text("", encoding="utf-8")
            (tests_dir / "helper.py").write_text("", encoding="utf-8")

            mods, paths = runner.discover_test_modules(root)
            self.assertEqual(mods, ["tests.test_top", "tests.nested_pkg.test_sub"])
            self.assertEqual(set(paths), set(mods))


class ParallelTestRunnerIntegrationTests(unittest.TestCase):
    def _write_sample_suite(self, root: Path, *, include_failure: bool = False) -> None:
        tests_dir = root / "tests"
        tests_dir.mkdir(parents=True)
        (tests_dir / "__init__.py").write_text("", encoding="utf-8")
        (tests_dir / "test_ok.py").write_text(
            textwrap.dedent(
                """
                import os
                import tempfile
                import unittest

                class OkTests(unittest.TestCase):
                    def test_pass(self):
                        self.assertEqual(1 + 1, 2)

                    def test_chdir_isolated(self):
                        prev = os.getcwd()
                        with tempfile.TemporaryDirectory() as d:
                            try:
                                os.chdir(d)
                                self.assertEqual(os.path.realpath(os.getcwd()), os.path.realpath(d))
                            finally:
                                os.chdir(prev)

                    @unittest.skip("expected skip")
                    def test_skip(self):
                        self.fail("should skip")
                """
            ),
            encoding="utf-8",
        )
        (tests_dir / "test_mod_skip.py").write_text(
            "import unittest\nraise unittest.SkipTest('module skipped')\n",
            encoding="utf-8",
        )
        if include_failure:
            (tests_dir / "test_fail.py").write_text(
                textwrap.dedent(
                    """
                    import unittest

                    class FailTests(unittest.TestCase):
                        def test_boom(self):
                            self.assertEqual(1, 2)
                    """
                ),
                encoding="utf-8",
            )

    def test_end_to_end_success_counts_and_timing_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            cache = Path(tmp) / "cache.json"
            self._write_sample_suite(root, include_failure=False)
            out, err = io.StringIO(), io.StringIO()
            with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
                rc = runner.main(["-t", str(root), "-s", "tests", "-j", "2", "--timing-cache", str(cache)])
            self.assertEqual(rc, 0, msg=out.getvalue() + err.getvalue())
            self.assertIn("Ran 3 tests across 2 modules", out.getvalue())
            self.assertIn("OK (skipped=2)", out.getvalue())
            saved = json.loads(cache.read_text(encoding="utf-8"))
            self.assertEqual(set(saved), {"tests.test_ok", "tests.test_mod_skip"})

    def test_end_to_end_failure_returns_nonzero_and_prints_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            self._write_sample_suite(root, include_failure=True)
            out, err = io.StringIO(), io.StringIO()
            with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
                rc = runner.main(["-t", str(root), "-s", "tests", "-j", "2", "--no-cache"])
            self.assertEqual(rc, 1)
            self.assertIn("FAILED (failures=1, skipped=2)", out.getvalue())
            self.assertIn("AssertionError: 1 != 2", err.getvalue())


if __name__ == "__main__":
    unittest.main()
