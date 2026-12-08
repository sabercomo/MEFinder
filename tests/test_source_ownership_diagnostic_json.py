"""Diagnostic contract assertions; upstream is expected to fail gap cases.

Set MEFINDER_REVIEW_SQL to a candidate SQL path to test the proposed repair.
Only temporary synthetic databases are used; the Python guard is unchanged.
"""

from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from tests import source_ownership_diagnostic_fixtures as harness

SQLITE_CLI = shutil.which("sqlite3")


class JsonIdentifierContract(unittest.TestCase):
    def test_legacy_missing_null_empty_stay_unknown(self) -> None:
        for payload in ({}, {"source_file_id": None}, {"source_file_id": ""}):
            with self.subTest(payload=payload):
                r = harness.work_payload_scenario("legacy", json.dumps(payload))
                self.assertTrue(r["python"]["accepted"])
                self.assertEqual(r["findings"], [])

    def test_string_integer_whitespace_resolve_exactly(self) -> None:
        for value, normalized in (("B", "B"), (1, "1"), (" ", " ")):
            with self.subTest(value=value):
                r = harness.work_payload_scenario("valid", json.dumps({"source_file_id": value}), extra_source=normalized)
                self.assertFalse(r["python"]["accepted"])
                foreign = [row for row in r["findings"] if row[0] == "paragraph_foreign_work"]
                self.assertTrue(foreign)
                self.assertTrue(any(normalized in row for row in foreign))

    def test_bad_identifier_types_are_classified_without_fake_ownership(self) -> None:
        for value, cast_value in ((True, "1"), (1.0, "1.0"), (["B"], '["B"]'), ({"id": "B"}, '{"id":"B"}')):
            with self.subTest(value=value):
                r = harness.work_payload_scenario("invalid", json.dumps({"source_file_id": value}), extra_source=cast_value)
                self.assertTrue(r["python"]["accepted"])
                names = {row[0] for row in r["findings"]}
                self.assertIn("invalid_json_identifier", names)
                self.assertNotIn("paragraph_foreign_work", names)

    def test_bad_identifier_equal_to_typed_value_is_not_silent(self) -> None:
        for value, cast_value in ((True,"1"), (False,"0"), (1.0,"1.0"), (["B"],'["B"]'), ({"id":"B"},'{"id":"B"}')):
            with self.subTest(value=value):
                r = harness.direct_invalid_scenario(value, cast_value)
                self.assertFalse(r["python_incoming"]["accepted"])
                self.assertIn("invalid_json_identifier", {row[0] for row in r["findings"]})

    def test_duplicate_identifier_is_explicitly_ambiguous(self) -> None:
        for raw in (
            '{"source_file_id":"A","source_file_id":"B"}',
            '{"source_file_id":"B","source_file_id":"A"}',
            '{"source_file_id":"A","source_file_id":"A"}',
            '{"source_file_id":"A","source_\\u0066ile_id":"B"}',
        ):
            with self.subTest(raw=raw):
                r = harness.work_payload_scenario("duplicate", raw)
                names = {row[0] for row in r["findings"]}
                self.assertIn("duplicate_json_identifier", names)

    def test_large_integer_reference_does_not_lose_precision(self) -> None:
        for token in ("0", "-0", str(2**63-1), str(-2**63), str(2**63), str(-2**63-1), str(10**30)):
            with self.subTest(token=token):
                normalized = str(int(token))
                r = harness.work_payload_scenario("integer_ref", '{"volume_id":' + token + '}', extra_volume=(normalized, "B"))
                self.assertFalse(r["python"]["accepted"])
                names = {row[0] for row in r["findings"]}
                self.assertIn("paragraph_foreign_work", names)
                self.assertNotIn("work_missing_volume", names)

    def test_large_integer_source_does_not_invent_missing_source(self) -> None:
        r = harness.work_payload_scenario("large_owner", '{"source_file_id":9223372036854775808}', extra_source="9223372036854775808")
        self.assertFalse(r["python"]["accepted"])
        names = {row[0] for row in r["findings"]}
        self.assertIn("paragraph_foreign_work", names)
        self.assertNotIn("work_missing_source", names)
        self.assertTrue(any("9223372036854775808" in row for row in r["findings"]))

    @unittest.skipUnless(SQLITE_CLI, "requires the system sqlite3 CLI")
    def test_system_sqlite_resolves_integer_at_an_escaped_key(self) -> None:
        row = harness.work_payload_scenario(
            "escaped_key", r'{"volume_i\u0064":9223372036854775808}',
            extra_volume=("9223372036854775808", "B"), sqlite_cli=SQLITE_CLI,
        )
        self.assertFalse(row["python"]["accepted"])
        expected = ["paragraph_foreign_work", "A-P", "A", "W", "B", None]
        self.assertIn(expected, row["findings"])
        self.assertIn(expected, row["cli_findings"])
        self.assertNotIn("work_missing_volume", {item[0] for item in row["cli_findings"]})

    @unittest.skipUnless(SQLITE_CLI, "requires the system sqlite3 CLI")
    def test_system_sqlite_preserves_nul_id_and_literal_escape(self) -> None:
        for owner in ("A\0B", "\0", "A\0B\0C", r"A\u0000B", "A\\\0B"):
            with self.subTest(owner=owner):
                row = harness.work_payload_scenario(
                    "nul_owner", json.dumps({"source_file_id": owner}),
                    extra_source=owner, sqlite_cli=SQLITE_CLI,
                )
                self.assertFalse(row["python"]["accepted"])
                expected = ["paragraph_foreign_work", "A-P", "A", "W", owner, None]
                self.assertIn(expected, row["findings"])
                self.assertNotIn("work_missing_source", {item[0] for item in row["cli_findings"]})
                # Older CLI output itself truncates at NUL. The kind proves
                # the engine did not ignore the ID or confuse it with "A".
                self.assertIn("paragraph_foreign_work", {item[0] for item in row["cli_findings"]})

    def test_identical_payload_keeps_evidence_for_a_missing_typed_owner(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "diagnostic.sqlite3"
            with closing(sqlite3.connect(db)) as connection, connection:
                connection.executescript(harness.SCHEMA)
                harness.volume(connection, "V", "missing")
            self.assertIn(
                ["missing_source", "volumes", "V", "missing", "missing", None],
                harness.run_sql(db),
            )

    def test_invalid_typed_blob_does_not_hide_valid_payload_reference(self) -> None:
        row = harness.work_payload_scenario(
            "typed_blob", '{"volume_id":"B-V"}',
            typed_volume=b"B-V", extra_volume=("B-V", "B"),
        )
        self.assertFalse(row["python"]["accepted"])
        self.assertIn(["paragraph_foreign_work", "A-P", "A", "W", "B", None], row["findings"])

    def test_full_script_reports_typed_payload_reference_conflicts(self) -> None:
        for table, field in (("works","volume_id"), ("paragraphs","volume_id"), ("paragraphs","work_id"), ("toc_entries","volume_id"), ("toc_entries","work_id")):
            with self.subTest(table=table, field=field):
                suffix = "-V" if field == "volume_id" else "-W"
                r = harness.mismatched_reference_scenario("mismatch", table, field, "A"+suffix, "B"+suffix)
                self.assertIn("typed_payload_reference_conflict", {row[0] for row in r["findings"]})

    def test_standalone_typed_blob_reference_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "blob.sqlite3"
            with closing(sqlite3.connect(db)) as connection, connection:
                connection.executescript(harness.SCHEMA)
                harness.source(connection, "A")
                connection.execute(
                    "INSERT INTO works(work_id, volume_id, source_type, payload_json) VALUES ('W', ?, 'pdf', '{}')",
                    (b"B-V",),
                )
            findings = harness.run_sql(db)
            self.assertIn(["invalid_typed_identifier", "W", "volume_id", "blob", None, "works"], findings)

    def test_unowned_paragraph_reports_cross_source_volume_and_work(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "cross.sqlite3"
            with closing(sqlite3.connect(db)) as connection, connection:
                connection.executescript(harness.SCHEMA)
                harness.source(connection, "A")
                harness.source(connection, "B")
                harness.volume(connection, "A-V", "A")
                connection.execute(
                    "INSERT INTO works(work_id, volume_id, source_type, payload_json) "
                    "VALUES ('B-W', NULL, 'pdf', '{\"source_file_id\":\"B\"}')"
                )
                connection.execute(
                    "INSERT INTO paragraphs(paragraph_id, volume_id, work_id, source_file_id, "
                    "source_type, paragraph_index, eligible_for_search, text_raw, normalized_text, "
                    "compact_text, plain_text, payload_json) "
                    "VALUES ('P', 'A-V', 'B-W', '', 'pdf', 0, 0, '', '', '', '', '{}')"
                )
            findings = harness.run_sql(db)
            self.assertIn(["paragraph_volume_work_owner_conflict", "P", "B-W", "A", "B", None], findings)


if __name__ == "__main__":
    unittest.main(verbosity=2)
