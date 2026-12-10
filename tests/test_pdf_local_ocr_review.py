"""Synthetic PDF review: late corruption and local-only parser protection.

Every PDF, job journal and configuration lives in a TemporaryDirectory. Remote
parsers are mocks; the tests never contact a service or open a real library.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fitz

from src.me_finder.app_context import AppPaths
from src.me_finder.application.document_import_coordinator import DocumentImportCoordinator
from src.me_finder.application.import_job_store import ImportJobCancelled
from src.me_finder.application.import_orchestrator import ImportOrchestrator
from src.me_finder.application.import_parser_executor import ImportParserExecutor
from src.me_finder.import_job_journal import ImportJobJournal
from src.me_finder.lifecycle import DurableOperationGate
from src.me_finder.parsers.local_ocr_settings import (
    LocalOCRCancelled, LocalOCRError, save_local_ocr_config,
)
from src.me_finder.parsers.paddleocr_local import PADDLE_PROVIDER_ID
from src.me_finder.pdf.native import detect_pdf_type, extract_native_pdf_pages
from src.me_finder.pdf.extractors import extract_pdf_source
from src.me_finder.pdf.import_service import detect_imported_pdf
from src.me_finder.pdf.parser_adapters import parse_pdf_with_local_ocr

from tests import test_document_import_coordinator as coordinator_fixtures
from tests import test_import_orchestrator as orchestrator_fixtures
from tests import test_import_parser_executor as parser_fixtures
from tests import test_pdf_native_scripts as pdf_fixtures


def write_multipage_private_use_pdf(
    path: Path, *, page_count: int, corrupt_page: int | None = None,
) -> None:
    """Reuse the original CMap fixture, preserving real PDF glyph metadata."""
    with tempfile.TemporaryDirectory() as directory:
        normal_path = Path(directory) / "normal.pdf"
        broken_path = Path(directory) / "broken.pdf"
        pdf_fixtures.PDFNativeScriptTests._write_pdf_with_private_use(normal_path)
        pdf_fixtures.PDFNativeScriptTests._write_pdf_with_private_use(
            broken_path, broken_body=True,
        )
        with fitz.open(normal_path) as normal, fitz.open(broken_path) as broken:
            with fitz.open() as result:
                for index in range(page_count):
                    result.insert_pdf(broken if index == corrupt_page else normal)
                result.set_page_labels([
                    {"startpage": 0, "style": "D", "prefix": "", "firstpagenum": 101},
                ])
                result.save(path)


class PDFLateCorruptionReviewTests(unittest.TestCase):
    def test_corrupt_page_after_sample_window_requires_local_ocr(self) -> None:
        for last_index in (12, 28):
            with self.subTest(physical_page=last_index + 1):
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "later-corruption.pdf"
                    write_multipage_private_use_pdf(
                        path, page_count=last_index + 1, corrupt_page=last_index,
                    )
                    # Establish that this exact page really has the residual
                    # body signal, independently of the default sample window.
                    full = detect_pdf_type(path, sample_pages=last_index + 1)
                    self.assertTrue(full.get("native_text_needs_local_ocr"))
                    profile = detect_pdf_type(path)
                    self.assertEqual(profile["pdf_page_count"], last_index + 1)
                    self.assertFalse(profile.get("native_text_needs_local_ocr"))
                    self.assertEqual(profile["detected_pdf_type"], "native_text")
                    extracted = extract_pdf_source(path, path.parent, {})
                    actual = extracted["source_files"][0]["pdf_profile"]
                    self.assertTrue(actual.get("native_text_needs_local_ocr"))
                    self.assertEqual(extracted["pdf_pages"], [])

    def test_later_hidden_noise_preserves_page_text_offsets_and_labels(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "later-hidden-noise.pdf"
            write_multipage_private_use_pdf(path, page_count=14)
            profile = detect_pdf_type(path)
            pages = extract_native_pdf_pages(path)
        self.assertEqual(profile["detected_pdf_type"], "native_text")
        self.assertFalse(profile.get("native_text_needs_local_ocr"))
        self.assertEqual(len(pages), 14)
        for index, page in enumerate(pages):
            self.assertEqual(page.pdf_page_index, index)
            self.assertEqual(page.pdf_page_label, str(101 + index))
            self.assertNotIn("\ue5d2", page.raw_text)
            self.assertIn("原文引句仍然可以检索。", page.raw_text)
            self.assertIn("A valid invisible OCR layer", page.raw_text)
            self.assertIn("\uf0b7 A visible bullet", page.raw_text)
            self.assertEqual("".join(block["text"] for block in page.blocks), page.raw_text)
            for block in page.blocks:
                self.assertEqual(
                    page.raw_text[block["page_char_start"]:block["page_char_end"]],
                    block["text"],
                )

    def test_both_import_entry_routes_defer_late_corruption_to_the_worker(self) -> None:
        for entry in ("stream", "local"):
            with self.subTest(entry=entry), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                path = root / "input.pdf"
                write_multipage_private_use_pdf(path, page_count=13, corrupt_page=12)
                jobs = coordinator_fixtures.FakeImportJobs()
                coordinator = DocumentImportCoordinator(
                    AppPaths.create(root / "runtime"), jobs, detect_pdf=detect_pdf_type,
                )
                try:
                    with mock.patch(
                        "src.me_finder.application.document_import_coordinator.local_ocr_available",
                        return_value=False,
                    ):
                        if entry == "stream":
                            data = path.read_bytes()
                            result = coordinator.import_stream("input.pdf", len(data), io.BytesIO(data))
                            self.assertEqual(result["parse_route"], "native")
                            imported_profile = jobs.import_calls[0]["profile"]
                        else:
                            coordinator.import_local([str(path)], [root])
                            self.assertFalse(any(jobs.remote_batches))
                            queued, = [batch for batch in jobs.native_batches if batch]
                            item, = queued
                            self.assertEqual(item["parse_route"], "native")
                            imported_profile = item["profile"]
                    self.assertFalse(imported_profile.get("native_text_needs_local_ocr"))
                finally:
                    coordinator.close()

    def test_non_native_import_checks_late_corruption_before_automatic_remote_routing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bare, path = (Path(directory) / name for name in ("bad.pdf", "non-native.pdf"))
            write_multipage_private_use_pdf(bare, page_count=1, corrupt_page=0)
            with fitz.open(bare) as bad, fitz.open() as result:
                for _ in range(12):
                    result.new_page()
                result.insert_pdf(bad)
                result.save(path)
            sampled = detect_pdf_type(path)
            self.assertEqual(sampled["detected_pdf_type"], "broken_text")
            self.assertFalse(sampled.get("native_text_needs_local_ocr"))
            self.assertTrue(detect_imported_pdf(path).get("native_text_needs_local_ocr"))


class LocalOnlyOCRProtectionReviewTests(unittest.TestCase):
    profile = {"detected_pdf_type": "broken_text", "native_text_needs_local_ocr": True}

    def test_failures_and_unavailable_parser_never_call_remote(self) -> None:
        cases = (
            (False, True, None),
            (True, False, None),
            (True, True, LocalOCRError("invalid JSON")),
            (True, True, RuntimeError("worker crashed")),
            (True, True, OSError("model file missing")),
        )
        for available, configured, error in cases:
            with self.subTest(available=available, configured=configured, error=error):
                local = mock.Mock(side_effect=error)
                remote, provider = mock.Mock(), mock.Mock()
                jobs = parser_fixtures._FakeJobs()
                executor = ImportParserExecutor(
                    Path("/unused-review-runtime"),
                    parse_with_mineru=remote, parse_with_provider=provider,
                    parse_with_local_ocr=local if configured else None,
                    local_ocr_is_available=lambda _root: available,
                )
                self.assertFalse(executor.execute(
                    "import-one", Path("/unused-review.pdf"), "pdf-review",
                    self.profile, True, jobs=jobs,
                ))
                self.assertEqual(jobs.job["status"], "failed")
                remote.assert_not_called()
                provider.assert_not_called()
                self.assertFalse(jobs.job.get("fallback_used"))
                self.assertEqual(jobs.switches, [])
                self.assertEqual(local.call_count, int(available and configured))

    def test_cancellation_is_not_downgraded_to_failure_or_remote_retry(self) -> None:
        remote, provider = mock.Mock(), mock.Mock()
        jobs = parser_fixtures._FakeJobs()
        executor = ImportParserExecutor(
            Path("/unused-review-runtime"),
            parse_with_mineru=remote, parse_with_provider=provider,
            parse_with_local_ocr=mock.Mock(side_effect=LocalOCRCancelled("cancelled")),
            local_ocr_is_available=lambda _root: True,
        )
        with self.assertRaises(ImportJobCancelled):
            executor.execute(
                "import-one", Path("/unused-review.pdf"), "pdf-review",
                self.profile, True, jobs=jobs,
            )
        remote.assert_not_called()
        provider.assert_not_called()
        self.assertNotEqual(jobs.job.get("status"), "failed")
        self.assertFalse(jobs.job.get("fallback_used"))

    def test_explicit_parser_selection_remains_explicit(self) -> None:
        for force_mineru, provider_id in (
            (True, None), (False, "explicit-provider"), (False, PADDLE_PROVIDER_ID),
        ):
            with self.subTest(force_mineru=force_mineru, provider_id=provider_id):
                remote, provider, local = mock.Mock(), mock.Mock(), mock.Mock()
                jobs = parser_fixtures._FakeJobs()
                executor = ImportParserExecutor(
                    Path("/unused-review-runtime"),
                    parse_with_mineru=remote, parse_with_provider=provider,
                    parse_with_local_ocr=local,
                    local_ocr_is_available=lambda _root: True,
                )
                self.assertTrue(executor.execute(
                    "import-one", Path("/unused-review.pdf"), "pdf-review",
                    self.profile, True, force_mineru=force_mineru,
                    vision_provider_id=provider_id, jobs=jobs,
                ))
                self.assertEqual(remote.call_count, int(force_mineru))
                self.assertEqual(provider.call_count, int(provider_id is not None))
                local.assert_not_called()

    def test_orchestrator_does_not_publish_after_local_failure_or_cancel(self) -> None:
        for available, error, expected_status in (
            (False, None, "failed"),
            (True, LocalOCRError("invalid JSON"), "failed"),
            (True, RuntimeError("worker crashed"), "failed"),
            (True, LocalOCRCancelled("cancelled"), "cancelled"),
        ):
            with self.subTest(available=available, error=error):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    target = root / "bad.pdf"
                    pdf_fixtures.PDFNativeScriptTests._write_pdf_with_private_use(
                        target, broken_body=True,
                    )
                    profile = detect_pdf_type(target)
                    self.assertTrue(profile.get("native_text_needs_local_ocr"))
                    paths = AppPaths.create(root)
                    runtime = orchestrator_fixtures._FakeIndexRuntime()
                    queue = orchestrator_fixtures._FakeQueue()
                    remote, provider = mock.Mock(), mock.Mock()
                    local = mock.Mock(side_effect=error)
                    extraction, metadata, persistence = mock.Mock(), mock.Mock(), mock.Mock()
                    orchestrator = ImportOrchestrator(
                        paths, runtime, DurableOperationGate(), queue,
                        ImportJobJournal(root / "jobs"),
                        parse_with_mineru=remote, parse_with_provider=provider,
                        parse_with_local_ocr=local, extract_pdf=extraction,
                        detect_metadata=metadata, persist_metadata=persistence,
                    )
                    with mock.patch.object(
                        orchestrator._parser_executor, "_local_ocr_is_available", return_value=available,
                    ):
                        job_id = orchestrator.start_import_job(target, profile, "pdf-review", True)
                        self.assertEqual(orchestrator.job_status(job_id)["parse_route"], "local_ocr")
                        queue.run_next()
                    if expected_status == "cancelled":
                        # Completed cancellation removes the job and journal;
                        # it does not leave a failed or resumable import.
                        self.assertIsNone(orchestrator.job_status(job_id))
                    else:
                        self.assertEqual(orchestrator.job_status(job_id)["status"], expected_status)
                    remote.assert_not_called()
                    provider.assert_not_called()
                    extraction.assert_not_called()
                    metadata.assert_not_called()
                    persistence.assert_not_called()
                    self.assertEqual(runtime.replace_calls, [])
                    self.assertEqual(runtime.rebuild_calls, [])
                    self.assertTrue(target.is_file())

    def test_actual_workers_only_publish_after_local_ocr_for_late_corruption(self) -> None:
        for batch, succeeds in ((False, False), (True, False), (True, True)):
            with self.subTest(batch=batch, succeeds=succeeds), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / "corpus" / "raw_pdf" / "late.pdf"
                target.parent.mkdir(parents=True)
                write_multipage_private_use_pdf(target, page_count=14, corrupt_page=13)
                profile = detect_pdf_type(target)
                self.assertEqual(profile["detected_pdf_type"], "native_text")
                runtime = orchestrator_fixtures._FakeIndexRuntime()
                queue = orchestrator_fixtures._FakeQueue()
                remote, provider = mock.Mock(), mock.Mock()
                local = mock.Mock(side_effect=None if succeeds else LocalOCRError("OCR intentionally failed"))

                def extract_pdf(path, runtime_root, config, **kwargs):
                    if succeeds and local.called:
                        return {"source_files": [{"source_file_id": config["source_file_id"], "pdf_profile": {
                            "detected_pdf_type": "scanned", "parser": "local_ocr",
                        }}]}
                    return extract_pdf_source(path, runtime_root, config, **kwargs)

                orchestrator = ImportOrchestrator(
                    AppPaths.create(root), runtime, DurableOperationGate(), queue,
                    ImportJobJournal(root / "jobs"),
                    parse_with_mineru=remote, parse_with_provider=provider,
                    parse_with_local_ocr=local, extract_pdf=extract_pdf,
                    detect_metadata=mock.Mock(), persist_metadata=mock.Mock(),
                )
                _, source_id, _ = orchestrator.register_pdf_for_import(target)
                with mock.patch.object(orchestrator._parser_executor, "_local_ocr_is_available", return_value=True):
                    if batch:
                        job_id, = orchestrator.start_native_import_batch([{
                            "target": target, "profile": profile, "source_file_id": source_id,
                            "is_pdf": True, "source_reserved": True,
                        }])
                    else:
                        job_id = orchestrator.start_import_job(
                            target, profile, source_id, True, consume_reservation=True,
                        )
                    queue.run_next()
                status = orchestrator.job_status(job_id)
                self.assertEqual(status["status"], "completed" if succeeds else "failed")
                self.assertEqual(status["parse_route"], "local_ocr")
                self.assertEqual(status["detected_pdf_type"], "broken_text")
                local.assert_called_once()
                remote.assert_not_called()
                provider.assert_not_called()
                self.assertEqual(len(runtime.replace_calls), int(succeeds))

    def test_real_local_runner_bad_json_and_empty_output_fail_without_attachment(self) -> None:
        # The OCR model is a deterministic protocol fixture, but PDF rendering,
        # the local subprocess, provider validation and failure handling are real.
        for mode in ("bad_probe_json", "empty_parsed_page"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / "bad.pdf"
                pdf_fixtures.PDFNativeScriptTests._write_pdf_with_private_use(
                    target, broken_body=True,
                )
                runner = root / "ocr.py"
                runner.write_text(
                    "import argparse, json\n"
                    "from pathlib import Path\n"
                    "parser = argparse.ArgumentParser()\n"
                    "parser.add_argument('--sourceimg', required=True)\n"
                    "parser.add_argument('--output', required=True)\n"
                    "parser.add_argument('--json-only', action='store_true')\n"
                    "args = parser.parse_args()\n"
                    "image = Path(args.sourceimg)\n"
                    "assert image.read_bytes()[:8] == bytes.fromhex('89504e470d0a1a0a')\n"
                    "trace = Path(__file__).with_suffix('.trace')\n"
                    "with trace.open('a') as stream:\n"
                    "    stream.write('probe\\n' if 'probes' in image.parts else 'page\\n')\n"
                    f"mode = {mode!r}\n"
                    "content = {'contents': [[{'text': 'これは識別本文です',\n"
                    "    'boundingBox': [[20, 30], [20, 80], [100, 80], [100, 30]],\n"
                    "    'confidence': 0.9}]]}\n"
                    "payload = '{' if mode == 'bad_probe_json' else json.dumps(\n"
                    "    content if 'probes' in image.parts else {'contents': []})\n"
                    "(Path(args.output) / (image.stem + '.json')).write_text(payload, encoding='utf-8')\n",
                    encoding="utf-8",
                )
                config_path = root / "config" / "pdf_imports.json"
                config_path.parent.mkdir()
                config_path.write_text(json.dumps({"documents": [{
                    "source_file_id": "pdf-review", "document_id": "PDF_REVIEW",
                    "file_name": "bad.pdf", "enabled": True,
                }]}), encoding="utf-8")
                original_config = config_path.read_bytes()
                save_local_ocr_config({
                    "render_dpi": 96,
                    "probe_pages": 1,
                    "engines": {
                        "ndlocr-lite": {
                            "enabled": True, "python_path": sys.executable,
                            "script_path": str(runner),
                        },
                        "ndlkotenocr-lite": {
                            "enabled": False, "python_path": "", "script_path": "",
                        },
                    },
                }, root / "config" / "local_ocr.json")
                remote, provider = mock.Mock(), mock.Mock()
                jobs = parser_fixtures._FakeJobs()
                executor = ImportParserExecutor(
                    root, parse_with_mineru=remote, parse_with_provider=provider,
                    parse_with_local_ocr=parse_pdf_with_local_ocr,
                )
                self.assertFalse(executor.execute(
                    "import-one", target, "pdf-review", detect_pdf_type(target),
                    True, jobs=jobs,
                ))
                self.assertEqual(jobs.job["status"], "failed")
                self.assertTrue(jobs.job["local_ocr_failed"])
                self.assertIn("本地 OCR", jobs.job["message"])
                remote.assert_not_called()
                provider.assert_not_called()
                trace = runner.with_suffix(".trace").read_text(encoding="utf-8")
                self.assertIn("probe\n", trace)
                if mode == "empty_parsed_page":
                    self.assertIn("page\n", trace)
                    self.assertIn("未在整本文档中识别出文字", jobs.job["message"])
                self.assertEqual(config_path.read_bytes(), original_config)
                self.assertEqual(list((root / "corpus/processed/local_ocr/manifests").glob("*.json")), [])


if __name__ == "__main__":
    unittest.main()
