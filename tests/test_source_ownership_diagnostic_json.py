"""Diagnostic contract assertions; upstream is expected to fail gap cases.

Set MEFINDER_REVIEW_SQL to a candidate SQL path to test the proposed repair.
Only temporary synthetic databases are used; the Python guard is unchanged.
"""

import json
import unittest

from tests import source_ownership_diagnostic_fixtures as harness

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

    def test_full_script_reports_typed_payload_reference_conflicts(self) -> None:
        for table, field in (("works","volume_id"), ("paragraphs","volume_id"), ("paragraphs","work_id"), ("toc_entries","volume_id"), ("toc_entries","work_id")):
            with self.subTest(table=table, field=field):
                suffix = "-V" if field == "volume_id" else "-W"
                r = harness.mismatched_reference_scenario("mismatch", table, field, "A"+suffix, "B"+suffix)
                self.assertIn("typed_payload_reference_conflict", {row[0] for row in r["findings"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
