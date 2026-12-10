"""Keep PDF directory previews cheap and check late import pages without a second pass."""

import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import fitz

from src.me_finder.pdf.extractors import extract_pdf_source
from src.me_finder.pdf.import_service import scan_directories_for_documents
from tests.test_pdf_local_ocr_review import write_multipage_private_use_pdf


class PDFImportProbeBudgetTests(unittest.TestCase):
    def test_directory_preview_does_not_read_beyond_the_sample(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "document.pdf"
            write_multipage_private_use_pdf(path, page_count=14, corrupt_page=13)
            seen = []
            extract_textpage = fitz.Page.get_textpage

            def record(page, *args, **kwargs):
                seen.append(page.number)
                return extract_textpage(page, *args, **kwargs)

            with patch.object(fitz.Page, "get_textpage", record):
                scan = scan_directories_for_documents([str(root)], {})

            self.assertEqual(seen, list(range(12)))
            self.assertEqual(scan["entries"][0]["detected_pdf_type"], "native_text")

    def test_native_extraction_reads_each_late_text_layer_only_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "document.pdf"
            write_multipage_private_use_pdf(path, page_count=14, corrupt_page=None)
            seen = Counter()
            extract_textpage = fitz.Page.get_textpage

            def record(page, *args, **kwargs):
                seen[page.number] += 1
                return extract_textpage(page, *args, **kwargs)

            config = {"source_file_id": "pdf-test", "page_mapping": {
                "segments": [{"pdf_page_start": 1, "pdf_page_end": 14, "printed_page_start": 1}],
            }}
            with patch.object(fitz.Page, "get_textpage", record), patch(
                "src.me_finder.pdf.extractors.PageMappingService.infer", return_value={},
            ):
                extracted = extract_pdf_source(path, root, config)

            self.assertEqual(len(extracted["pdf_pages"]), 14)
            self.assertEqual({i: seen[i] for i in (12, 13)}, {12: 1, 13: 1})
