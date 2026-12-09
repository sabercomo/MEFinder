"""Synthetic PDF cleanup must preserve cross-page citation and source anchors.

These are correctness checks over a temporary thirteen-page document and a
temporary SQLite index, not a large-library or FTS performance benchmark.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import fitz

from src.me_finder.database import build_database
from src.me_finder.pdf.extractors import extract_pdf_source
from src.me_finder.pdf.native import extract_native_pdf_pages
from src.me_finder.pdf.paragraphs import pdf_page_text_hash
from src.me_finder.search.engine import SearchEngine
from tests import test_pdf_native_scripts as native_fixtures


LEFT_QUOTE = "清理不会改变跨页引文的前半句"
RIGHT_QUOTE = "以及后一页开头的完整定位信息。"
SOURCE_ID = "pdf-cleanup-review"


class PDFQuoteFidelityReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def write_document(self, *, invisible_body: bool = False) -> Path:
        template = self.root / "template.pdf"
        native_fixtures.PDFNativeScriptTests._write_pdf_with_private_use(
            template, invisible_body=invisible_body,
        )
        path = self.root / "thirteen-pages.pdf"
        with fitz.open(template) as original, fitz.open() as document:
            for _ in range(13):
                document.insert_pdf(original)
            mode = 3 if invisible_body else 0
            document[11].insert_text(
                (48, 520), LEFT_QUOTE, fontname="china-s", render_mode=mode,
            )
            # Prepend this content stream as well as placing it at the top.
            document[12].insert_text(
                (48, 24), RIGHT_QUOTE, fontname="china-s", render_mode=mode,
                overlay=False,
            )
            document.set_page_labels([{"startpage": 0, "prefix": "", "style": "D", "firstpagenum": 101}])
            document.save(path)
        return path

    def extract_document(self, path: Path) -> dict:
        return extract_pdf_source(path, self.root, {
            "source_file_id": SOURCE_ID,
            "document_id": SOURCE_ID,
            "title": "Synthetic cleanup and citation review",
            "page_mapping": {"segments": [{
                "pdf_page_start": 0,
                "pdf_page_end": 12,
                "citation_page_start": 101,
                "method": "manual_segment",
                "confidence": 1.0,
            }]},
        })

    def test_cleanup_on_all_thirteen_pages_preserves_raw_text_and_block_geometry(self) -> None:
        for invisible_body in (False, True):
            with self.subTest(invisible_body=invisible_body):
                path = self.write_document(invisible_body=invisible_body)
                pages = extract_native_pdf_pages(path)
                self.assertEqual(len(pages), 13)
                with fitz.open(path) as original:
                    for index, page in enumerate(pages):
                        original_text = original[index].get_text("text", flags=fitz.TEXTFLAGS_TEXT)
                        self.assertEqual(original_text.count("\ue5d2"), 8)
                        self.assertEqual(page.raw_text, original_text.replace("\ue5d2\n", ""))
                        self.assertEqual(page.pdf_page_index, index)
                        self.assertEqual(page.pdf_page_label, str(101 + index))
                        self.assertIn("\uf0b7 A visible bullet", page.raw_text)
                        self.assertIn("A valid invisible OCR layer", page.raw_text)
                        self.assertEqual("".join(block["text"] for block in page.blocks), page.raw_text)
                        previous_end = 0
                        for block in page.blocks:
                            start, end = block["page_char_start"], block["page_char_end"]
                            self.assertGreaterEqual(start, previous_end)
                            self.assertEqual(page.raw_text[start:end], block["text"])
                            self.assertEqual(block["offset_unit"], "unicode_codepoint")
                            previous_end = end
                            x0, y0, x1, y1 = block["bbox"]
                            self.assertTrue(0 <= x0 < x1 <= page.page_width)
                            self.assertTrue(0 <= y0 < y1 <= page.page_height)
                            for actual, expected in zip(block["bbox_normalized"], (
                                x0 / page.page_width, y0 / page.page_height,
                                x1 / page.page_width, y1 / page.page_height,
                            )):
                                self.assertAlmostEqual(actual, expected)
                    for page_index, quote in ((11, LEFT_QUOTE), (12, RIGHT_QUOTE)):
                        quote_block, = [block for block in pages[page_index].blocks if quote in block["text"]]
                        source_rect, = original[page_index].search_for(quote)
                        for actual, expected in zip(quote_block["bbox"], source_rect):
                            self.assertAlmostEqual(actual, expected, places=4)

    def test_cleaned_cross_page_paragraph_offsets_are_exact_original_page_slices(self) -> None:
        path = self.write_document()
        extracted = self.extract_document(path)
        pages = {page["pdf_page_id"]: page for page in extracted["pdf_pages"]}
        self.assertEqual(len(pages), 13)
        self.assertEqual(extracted["source_files"][0]["pdf_profile"]["detected_pdf_type"], "native_text")
        cross_id = f"{SOURCE_ID}-CROSS-000011-000012"
        cross, = [paragraph for paragraph in extracted["paragraphs"] if paragraph["paragraph_id"] == cross_id]
        self.assertIn(LEFT_QUOTE + "\n" + RIGHT_QUOTE, cross["text_raw"])
        self.assertEqual((cross["pdf_page_start_index"], cross["pdf_page_end_index"]), (11, 12))
        self.assertEqual((str(cross["citation_page_start"]), str(cross["citation_page_end"])), ("112", "113"))
        self.assertEqual(len(cross["text_source_spans"]), 2)
        left_span, right_span = cross["text_source_spans"]
        self.assertEqual(right_span["paragraph_char_start"], left_span["paragraph_char_end"] + 1)
        self.assertEqual(cross["text_raw"][left_span["paragraph_char_end"]], "\n")
        for paragraph in extracted["paragraphs"]:
            for span in paragraph["text_source_spans"]:
                page = pages[span["pdf_page_id"]]
                page_slice = page["text_raw"][span["page_char_start"]:span["page_char_end"]]
                paragraph_slice = paragraph["text_raw"][span["paragraph_char_start"]:span["paragraph_char_end"]]
                self.assertEqual(paragraph_slice, page_slice)
                self.assertEqual(span["page_text_hash"], pdf_page_text_hash(page["text_raw"]))
                self.assertEqual(span["offset_unit"], "unicode_codepoint")

    def test_sqlite_search_retains_two_page_quotes_offsets_and_citation_pages(self) -> None:
        for invisible_body in (False, True):
            with self.subTest(invisible_body=invisible_body):
                path = self.write_document(invisible_body=invisible_body)
                extracted = self.extract_document(path)
                index = {"metadata": {"anchor_spec_version": 1}, **extracted}
                database_path = self.root / f"review-{int(invisible_body)}.sqlite3"
                build_database(index, database_path)
                engine = SearchEngine(database_path)
                try:
                    for original_page in extracted["pdf_pages"]:
                        stored_page = engine.pdf_page_record(SOURCE_ID, original_page["pdf_page_index"])
                        self.assertIsNotNone(stored_page)
                        self.assertEqual(stored_page["text_raw"], original_page["text_raw"])
                        self.assertEqual(stored_page["page_text_hash"], original_page["page_text_hash"])
                        self.assertEqual(stored_page["blocks"], original_page["blocks"])
                    query = LEFT_QUOTE + "\n" + RIGHT_QUOTE
                    results = engine.search(query, mode="exact", source_type="pdf")["results"]
                    self.assertEqual(len(results), 1)
                    hit = results[0]
                    self.assertEqual(hit["match_quote"], query)
                    self.assertTrue(hit["precise_highlight_available"])
                    self.assertEqual(hit["match_offset_unit"], "unicode_codepoint")
                    self.assertEqual((hit["pdf_page_start_index"], hit["pdf_page_end_index"]), (11, 12))
                    self.assertEqual((str(hit["citation_page_start"]), str(hit["citation_page_end"])), ("112", "113"))
                    self.assertEqual([span["match_quote"] for span in hit["page_match_spans"]], [LEFT_QUOTE, RIGHT_QUOTE])
                    self.assertEqual([span["pdf_page_id"] for span in hit["page_match_spans"]], [
                        f"{SOURCE_ID}-PAGE-000011", f"{SOURCE_ID}-PAGE-000012",
                    ])
                    pages = {page["pdf_page_id"]: page for page in extracted["pdf_pages"]}
                    for span in hit["page_match_spans"]:
                        page = pages[span["pdf_page_id"]]
                        start, end = span["page_char_start"], span["page_char_end"]
                        self.assertEqual(page["text_raw"][start:end], span["match_quote"])
                        self.assertEqual(start, page["text_raw"].index(span["match_quote"]))
                        self.assertEqual(span["page_text_hash"], page["page_text_hash"])
                    for quote, physical_index, citation in ((LEFT_QUOTE, 11, "112"), (RIGHT_QUOTE, 12, "113")):
                        single_results = engine.search(quote, mode="exact", source_type="pdf")["results"]
                        self.assertTrue(single_results)
                        for single in single_results:
                            self.assertEqual(single["match_quote"], quote)
                            self.assertEqual(str(single["citation_page_start"]), citation)
                            self.assertEqual(str(single["citation_page_end"]), citation)
                            self.assertEqual([span["pdf_page_id"] for span in single["page_match_spans"]], [
                                f"{SOURCE_ID}-PAGE-{physical_index:06d}",
                            ])
                finally:
                    engine.close()


if __name__ == "__main__":
    unittest.main()
