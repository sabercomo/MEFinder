from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from src.me_finder.application.import_parser_executor import ImportParserExecutor
from tests.test_import_parser_executor import _FakeJobs

from src.me_finder.database import build_database, replace_source_in_database
from src.me_finder.large_document.job_ledger import JobLedger
from src.me_finder.large_document.merge import write_normalized_result
from src.me_finder.large_document.mineru_accounts import MinerUAccountService
from src.me_finder.large_document.slicing import SliceDescriptor
from src.me_finder.parsers.provider import (
    NormalizedBlock,
    NormalizedPage,
    NormalizedParseResult,
)
from src.me_finder.pdf.import_service import (
    load_import_config,
    parse_pdf_with_mineru,
)
from src.me_finder.pdf.parser_adapters import publish_mineru_engine_results
from src.me_finder.parsers.local_ocr_settings import LocalOCRError
from src.me_finder.pdf.extractors import extract_pdf_source


class MinerUEngineImportBridgeTests(unittest.TestCase):
    def test_expired_token_reaches_import_message_without_resume_promise(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "book.pdf"
            source.write_bytes(b"synthetic PDF")
            service = MinerUAccountService(
                ledger=JobLedger(root / "data" / "parser_jobs.sqlite3"),
                config_path=root / "config" / "mineru_accounts.local.json",
            )
            service.save_account(
                account_id="expired-account", display_name="账号 2", token="private-token"
            )
            jobs = _FakeJobs()
            provider = Mock()
            executor = ImportParserExecutor(
                root, parse_with_mineru=parse_pdf_with_mineru, parse_with_provider=provider
            )
            auth_error = HTTPError(
                "https://mineru.net/api/v4/file-urls/batch", 401, "Unauthorized", None,
                BytesIO(b'{"msgCode":"A0211","msg":"Token expired","traceId":"private-trace"}'),
            )
            with (
                patch("fitz.open") as open_pdf,
                patch("urllib.request.OpenerDirector.open", side_effect=auth_error),
                patch("src.me_finder.application.import_parser_executor.vision_config_summary", return_value={"providers": []}),
            ):
                open_pdf.return_value.__len__.return_value = 2
                succeeded = executor.execute(
                    "import-one", source, "pdf-one", {"detected_pdf_type": "scanned"},
                    True, force_mineru=True, jobs=jobs,
                )

            self.assertFalse(succeeded)
            self.assertIn("HTTP 401", jobs.job["message"])
            self.assertIn("Token 无效或已过期", jobs.job["message"])
            self.assertIn("设置 → 解析接口 → MinerU 云解析", jobs.job["message"])
            self.assertIn("1–2", jobs.job["message"])
            self.assertNotIn("暂时中断", jobs.job["message"])
            self.assertNotIn("复用断点", jobs.job["message"])
            self.assertIn("Token 无效或已过期", jobs.job["original_error"])
            self.assertNotIn("private-trace", jobs.job["message"])
            self.assertNotIn("private-token", jobs.job["message"])
            self.assertTrue(jobs.job["mineru_failed"])
            self.assertFalse(jobs.job["mineru_interrupted"])
            self.assertFalse(jobs.job["can_resume"])
            provider.assert_not_called()

    def test_validated_slices_are_published_into_existing_indexer_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_id = "pdf-import-bridge"
            source = root / "corpus" / "raw_pdf" / "bridge.pdf"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"synthetic source")
            config_path = root / "config" / "pdf_imports.json"
            config_path.parent.mkdir(parents=True)
            config_path.write_text(
                json.dumps(
                    {
                        "documents": [
                            {
                                "source_file_id": source_id,
                                "document_id": "PDF_IMPORT_BRIDGE",
                                "file_name": "bridge.pdf",
                                "enabled": True,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            ledger = JobLedger(root / "data" / "parser_jobs.sqlite3")
            job = ledger.create_document_job(
                source_file_id=source_id,
                document_id="PDF_IMPORT_BRIDGE",
                source_path=source,
                source_sha256="source-sha",
                provider_id="mineru-cloud",
                parser_model="vlm",
                options_fingerprint="options",
                total_pages=4,
            )
            descriptors = (
                SliceDescriptor(1, 2, 0, source, "slice-1", 16, False),
                SliceDescriptor(3, 4, 2, source, "slice-2", 16, False),
            )
            slices = ledger.add_slices(job.id, descriptors, "mineru-cloud")
            for slice_job, account_id in zip(slices, ("account-1", "account-2")):
                result_path = root / "normalized" / f"{slice_job.id}.ndjson"
                pages = tuple(
                    NormalizedPage(
                        physical_pdf_page=page_number,
                        text=f"page {page_number}",
                        blocks=(
                            NormalizedBlock(
                                text=f"block {page_number}",
                                block_type="text",
                                reading_order=0,
                                text_level=(
                                    1
                                    if page_number == 1
                                    else 2
                                    if page_number == 2
                                    else 3
                                ),
                            ),
                            NormalizedBlock(
                                text=f"header {page_number}",
                                block_type="header",
                                reading_order=1,
                            ),
                        ),
                    )
                    for page_number in range(
                        slice_job.page_start, slice_job.page_end + 1
                    )
                )
                digest = write_normalized_result(
                    result_path,
                    NormalizedParseResult(
                        provider_id="mineru-cloud", model="vlm", pages=pages
                    ),
                )
                ledger.update_slice(
                    slice_job.id,
                    status="completed",
                    credential_id=account_id,
                    result_path=str(result_path),
                    result_sha256=digest,
                )
            ledger.refresh_progress(job.id)
            ledger.update_document(job.id, status="validated")

            result = publish_mineru_engine_results(
                root,
                source_id,
                ledger=ledger,
                document_job_id=job.id,
            )

            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["segments"], 2)
            manifest_path = Path(result["manifest_path"])
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["total_pages"], 4)
            self.assertEqual(manifest["provider_id"], "mineru-cloud")
            self.assertEqual(
                [item["page_ranges"] for item in manifest["segments"]],
                ["1-2", "3-4"],
            )
            self.assertEqual(
                [item["credential_id"] for item in manifest["segments"]],
                ["account-1", "account-2"],
            )
            self.assertEqual(
                [item["page_index_offset"] for item in manifest["segments"]],
                [0, 2],
            )
            for segment in manifest["segments"]:
                content = json.loads(
                    (
                        Path(segment["result_dir"]) / "content_list.json"
                    ).read_text(encoding="utf-8")
                )
                self.assertEqual(
                    [item["page_idx"] for item in content], [0, 0, 1, 1]
                )

                def block_level(page_number: int) -> int:
                    if page_number == 1:
                        return 1
                    if page_number == 2:
                        return 2
                    return 3

                self.assertEqual(
                    [item["text_level"] for item in content],
                    [
                        block_level(page) if block_index == 0 else None
                        for page in range(
                            segment["page_start"], segment["page_end"] + 1
                        )
                        for block_index in (0, 1)
                    ],
                )

            imported = load_import_config(config_path)
            attachment = imported["documents"][0]["mineru"]
            self.assertEqual(attachment["resume"]["completed_page_count"], 4)
            self.assertFalse(Path(str(attachment["manifest"])).is_absolute())

            local_result = publish_mineru_engine_results(
                root,
                source_id,
                ledger=ledger,
                document_job_id=job.id,
                provider_id="mineru-local",
                provider_name="本地 MinerU",
            )
            local_manifest = json.loads(
                Path(local_result["manifest_path"]).read_text(encoding="utf-8")
            )
            self.assertEqual(local_manifest["provider_id"], "mineru-local")
            self.assertEqual(local_manifest["provider_name"], "本地 MinerU")

            ocr_result = publish_mineru_engine_results(
                root,
                source_id,
                ledger=ledger,
                document_job_id=job.id,
                provider_id="ndlocr-lite",
                provider_name="NDL 日文 OCR",
                parser_id="ndlocr-lite",
            )
            ocr_manifest = json.loads(
                Path(ocr_result["manifest_path"]).read_text(encoding="utf-8")
            )
            self.assertEqual(ocr_manifest["parser"], "ndlocr-lite")
            self.assertIn("local_ocr", ocr_result["manifest_path"])
            parser_results = load_import_config(config_path)["documents"][0][
                "parser_results"
            ]
            self.assertEqual(parser_results["parser"], "ndlocr-lite")
            self.assertEqual(parser_results["provider_id"], "ndlocr-lite")
            self.assertFalse(Path(parser_results["manifest"]).is_absolute())

            document = load_import_config(config_path)["documents"][0]
            with (
                patch(
                    "src.me_finder.pdf.native.load_pymupdf",
                    return_value=None,
                ),
                patch(
                    "src.me_finder.pdf.extractors.PageMappingService.infer",
                    return_value={
                        "method": "uncalibrated",
                        "selected_segments": [],
                        "applied_segments": [],
                        "failure_reasons": [],
                    },
                ),
            ):
                extracted = extract_pdf_source(source, root, document)
            index_path = root / "data" / "index.sqlite3"
            build_database({"metadata": {}}, index_path)
            replace_source_in_database(
                extracted,
                index_path,
                backup_existing=False,
            )
            with closing(sqlite3.connect(index_path)) as connection:
                self.assertEqual(
                    connection.execute(
                        "SELECT COUNT(*) FROM pdf_pages WHERE source_file_id = ?",
                        (source_id,),
                    ).fetchone()[0],
                    4,
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT COUNT(*) FROM paragraphs WHERE source_file_id = ?",
                        (source_id,),
                    ).fetchone()[0],
                    4,
                )
                stored_blocks = [
                    json.loads(row[0])["blocks"]
                    for row in connection.execute(
                        "SELECT payload_json FROM pdf_pages "
                        "WHERE source_file_id = ? ORDER BY pdf_page_index",
                        (source_id,),
                    )
                ]
                self.assertEqual(
                    [block["text_level"] for page in stored_blocks for block in page],
                    [1, None, 2, None, 3, None, 3, None],
                )
                self.assertEqual(
                    [block["mineru_type"] for page in stored_blocks for block in page],
                    ["text", "header", "text", "header", "text", "header", "text", "header"],
                )

    def test_local_ocr_all_empty_document_is_not_attached(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_id = "pdf-empty-ocr"
            source = root / "book.pdf"
            source.write_bytes(b"source")
            config_path = root / "config" / "pdf_imports.json"
            config_path.parent.mkdir(parents=True)
            config_path.write_text(
                json.dumps(
                    {
                        "documents": [
                            {
                                "source_file_id": source_id,
                                "document_id": "PDF_EMPTY_OCR",
                                "file_name": "book.pdf",
                                "enabled": True,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            ledger = JobLedger(root / "data" / "parser_jobs.sqlite3")
            job = ledger.create_document_job(
                source_file_id=source_id,
                document_id="PDF_EMPTY_OCR",
                source_path=source,
                source_sha256="source-sha",
                provider_id="ndlocr-lite",
                parser_model="1.2.3",
                options_fingerprint="options",
                total_pages=1,
            )
            descriptor = SliceDescriptor(1, 1, 0, source, "slice", 16, False)
            slice_job = ledger.add_slices(job.id, (descriptor,), "ndlocr-lite")[0]
            result_path = root / "empty.ndjson"
            digest = write_normalized_result(
                result_path,
                NormalizedParseResult(
                    provider_id="ndlocr-lite",
                    model="1.2.3",
                    pages=(NormalizedPage(1, "", warnings=("blank_page",)),),
                ),
            )
            ledger.update_slice(
                slice_job.id,
                status="completed",
                result_path=str(result_path),
                result_sha256=digest,
            )
            ledger.refresh_progress(job.id)
            ledger.update_document(job.id, status="validated")

            with self.assertRaisesRegex(LocalOCRError, "整本文档"):
                publish_mineru_engine_results(
                    root,
                    source_id,
                    ledger=ledger,
                    document_job_id=job.id,
                    provider_id="ndlocr-lite",
                    provider_name="NDL 日文 OCR",
                    parser_id="ndlocr-lite",
                )

            document = load_import_config(config_path)["documents"][0]
            self.assertNotIn("parser_results", document)

    def test_multi_account_config_switches_existing_import_to_engine(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "book.pdf"
            source.write_bytes(b"synthetic PDF")
            ledger = JobLedger(root / "data" / "parser_jobs.sqlite3")
            service = MinerUAccountService(
                ledger=ledger,
                config_path=root / "config" / "mineru_accounts.local.json",
            )
            service.save_account(
                account_id="account-1",
                display_name="Account 1",
                token="private-token",
            )
            expected = {"status": "completed", "document_job_id": "job-1"}

            with patch(
                "src.me_finder.pdf.parser_adapters._parse_pdf_with_mineru_accounts",
                return_value=expected,
            ) as engine_import:
                result = parse_pdf_with_mineru(
                    root,
                    source,
                    "source-1",
                    poll_seconds=3,
                    timeout_minutes=9,
                )

            self.assertEqual(result, expected)
            self.assertEqual(engine_import.call_args.kwargs["poll_seconds"], 3)
            self.assertEqual(engine_import.call_args.kwargs["timeout_minutes"], 9)
            self.assertEqual(
                engine_import.call_args.kwargs["account_service"].list_accounts()[
                    0
                ].account_id,
                "account-1",
            )


if __name__ == "__main__":
    unittest.main()
