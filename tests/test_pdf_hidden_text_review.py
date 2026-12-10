"""Synthetic PDF regressions for the 2026-12-09 hidden-text repair review."""

import tempfile
import unittest
from pathlib import Path
from typing import Callable

import fitz

from src.me_finder.pdf.native import detect_pdf_type, extract_native_pdf_pages
from tests import test_pdf_native_scripts as native_fixtures


class PDFHiddenTextReviewTests(unittest.TestCase):
    @staticmethod
    def _variant(path: Path, edit: Callable) -> None:
        # Reuse the real /ToUnicode fixture from the reviewed commit.
        original = path.with_suffix(".base.pdf")
        native_fixtures.PDFNativeScriptTests._write_pdf_with_private_use(original)
        with fitz.open(original) as document:
            edit(document, document[0])
            document.save(path)

    def _assert_page_integrity(self, page) -> None:
        self.assertEqual(page.pdf_page_index, 0)
        self.assertEqual("".join(block["text"] for block in page.blocks), page.raw_text)
        cursor = 0
        for block in page.blocks:
            start, end = block["page_char_start"], block["page_char_end"]
            self.assertEqual(start, cursor)
            self.assertEqual(page.raw_text[start:end], block["text"])
            cursor = end
            x0, y0, x1, y1 = block["bbox"]
            self.assertLess(x0, x1)
            self.assertLess(y0, y1)
            expected = (x0 / page.page_width, y0 / page.page_height,
                        x1 / page.page_width, y1 / page.page_height)
            for actual, value in zip(block["bbox_normalized"], expected):
                self.assertAlmostEqual(actual, value)
        self.assertEqual(cursor, len(page.raw_text))

    @staticmethod
    def _add_dingbat_bullets(document, page, *, hidden: bool) -> None:
        # ZapfDingbats code 0x6c paints a real round bullet. A valid /ToUnicode
        # map stores it in the commonly used U+F0B7 private-use slot.
        symbols = "l l l l l l l l "
        for index in range(5):
            y = 510 + index * 25
            page.insert_text((48, y), symbols, fontname="ZaDb", render_mode=3 if hidden else 0)
            x = 48 + fitz.get_text_length(symbols, fontname="ZaDb", fontsize=11)
            page.insert_text((x, y), "A formula with bullets", render_mode=3 if hidden else 0)
        font = next(font[0] for font in page.get_fonts() if font[4] == "ZaDb")
        cmap = document.get_new_xref()
        document.update_object(cmap, "<<>>")
        document.update_stream(
            cmap,
            b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
            b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            b"/CMapName /Review-UCS def /CMapType 2 def\n"
            b"1 begincodespacerange <00> <FF> endcodespacerange\n"
            b"1 beginbfchar <6C> <F0B7> endbfchar\n"
            b"endcmap CMapName currentdict /CMap defineresource pop end end",
        )
        document.xref_set_key(font, "ToUnicode", f"{cmap} 0 R")

    def test_mixed_invisible_span_is_not_rewritten_from_other_pure_marker_lines(self):
        def add_mixed(document, page):
            for index in range(3):
                page.insert_text((48, 510 + index * 25), "Before z after", render_mode=3)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mixed.pdf"
            self._variant(path, add_mixed)
            with fitz.open(path) as document:
                original = document[0].get_text()
                mixed_boxes = [block["bbox"] for block in document[0].get_text("dict")["blocks"]
                               if block["bbox"][1] > 490]
            page, = extract_native_pdf_pages(path)
            profile = detect_pdf_type(path)
        self.assertEqual(original.count("Before \ue5d2 after"), 3)
        self.assertEqual(page.raw_text.count("Before \ue5d2 after"), 3)
        # The eight standalone known markers are still removed.
        self.assertEqual(page.raw_text.count("\ue5d2"), 3)
        self.assertFalse(profile.get("native_text_needs_local_ocr", False))
        self.assertEqual([tuple(block["bbox"]) for block in page.blocks if block["bbox"][1] > 490], mixed_boxes)
        self._assert_page_integrity(page)

    def test_mixed_only_hidden_noise_routes_without_discarding_readable_ocr_text(self):
        def add_mixed(document, page):
            # Remove only the fixture's eight standalone hidden markers, so
            # the corruption signal must come from the mixed spans themselves.
            for stream in page.get_contents():
                content = document.xref_stream(stream)
                if b"3 Tr" in content and b"[<7a>]TJ" in content:
                    document.update_stream(stream, b"")
            for index in range(4):
                page.insert_text((48, 510 + index * 25), "z z z z z z z z readable OCR body", render_mode=3)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mixed-only.pdf"
            self._variant(path, add_mixed)
            profile = detect_pdf_type(path)
            page, = extract_native_pdf_pages(path)
        self.assertTrue(profile.get("native_text_needs_local_ocr"))
        self.assertEqual(profile["detected_pdf_type"], "broken_text")
        self.assertEqual(page.raw_text.count("readable OCR body"), 4)
        self.assertEqual(page.raw_text.count("\ue5d2"), 32)
        self._assert_page_integrity(page)

    def test_visible_same_codepoint_survives_hidden_marker_cleanup(self):
        def add_visible(document, page):
            for index in range(3):
                page.insert_text((48, 510 + index * 25), "Visible z notation")

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "visible.pdf"
            self._variant(path, add_visible)
            page, = extract_native_pdf_pages(path)
        self.assertEqual(page.raw_text.count("Visible \ue5d2 notation"), 3)
        self.assertEqual(page.raw_text.count("\ue5d2"), 3)
        self._assert_page_integrity(page)

    def test_removed_hidden_prefix_and_suffix_do_not_expand_body_boxes(self):
        def add_affixes(document, page):
            for index in range(3):
                y = 510 + index * 25
                page.insert_text((48, y), "z", render_mode=3)
                page.insert_text((58, y), "Body survives")
                x = 58 + fitz.get_text_length("Body survives", fontsize=11) + 4
                page.insert_text((x, y), "z", render_mode=3)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prefix-suffix.pdf"
            self._variant(path, add_affixes)
            with fitz.open(path) as document:
                body_boxes = [span["bbox"] for block in document[0].get_text("dict")["blocks"]
                              for line in block["lines"] for span in line["spans"]
                              if span["text"] == "Body survives"]
            page, = extract_native_pdf_pages(path)
        cleaned = [block for block in page.blocks if "Body survives" in block["text"]]
        self.assertEqual(len(cleaned), 3)
        self.assertEqual([tuple(block["bbox"]) for block in cleaned], body_boxes)
        self.assertTrue(all(block["text"] == " Body survives  \n" for block in cleaned))
        self.assertNotIn("\ue5d2", page.raw_text)
        self._assert_page_integrity(page)

    def test_dense_valid_visible_dingbat_pua_does_not_force_ocr(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "visible-bullets.pdf"
            self._variant(path, lambda document, page: self._add_dingbat_bullets(document, page, hidden=False))
            with fitz.open(path) as document:
                spans = [span for block in document[0].get_text("dict")["blocks"]
                         for line in block["lines"] for span in line["spans"]
                         if span["font"] == "ZapfDingbats"]
                self.assertEqual(len(spans), 5)
                self.assertTrue(all(span["alpha"] == 255 and span["char_flags"] & 24 for span in spans))
                self.assertEqual(sum(span["text"].count("\uf0b7") for span in spans), 40)
            page, = extract_native_pdf_pages(path)
            profile = detect_pdf_type(path)
        self.assertEqual(page.raw_text.count("\uf0b7"), 41)
        self._assert_page_integrity(page)
        self.assertFalse(profile.get("native_text_needs_local_ocr", False), profile)
        self.assertEqual(profile["detected_pdf_type"], "native_text")

    def test_valid_hidden_dingbat_pua_is_not_deleted_as_repeated_noise(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "hidden-bullets.pdf"
            self._variant(path, lambda document, page: self._add_dingbat_bullets(document, page, hidden=True))
            with fitz.open(path) as document:
                original = document[0].get_text()
            page, = extract_native_pdf_pages(path)
        self.assertEqual(original.count("\uf0b7"), 41)
        self.assertEqual(page.raw_text.count("\uf0b7"), 41)
        self.assertNotIn("\ue5d2", page.raw_text)
        self.assertEqual(page.raw_text.count("A formula with bullets"), 5)
        self._assert_page_integrity(page)


if __name__ == "__main__":
    unittest.main()
