import tempfile
import unittest
from pathlib import Path

import fitz

from src.me_finder.pdf.native import detect_pdf_type, extract_native_pdf_pages


class PDFNativeScriptTests(unittest.TestCase):
    @staticmethod
    def _write_pdf_with_private_use(
        path: Path, *, broken_body: bool = False, invisible_body: bool = False,
    ) -> None:
        with fitz.open() as document:
            page = document.new_page()
            mode = 3 if invisible_body else 0
            page.insert_text((48, 50), "原文引句仍然可以检索。", fontname="china-s", render_mode=mode)
            for index in range(8):
                y = 78 + index * 44
                page.insert_text(
                    (48, y), "这是可以正常显示的文字，需要保留原有定位。", fontname="china-s", render_mode=mode,
                )
                page.insert_text((48, y + 18), "z", render_mode=3)
                if broken_body:
                    page.insert_text((100, y + 18), "z z z z z z z z and readable text")
            page.insert_text((48, 446), "x A visible bullet")
            page.insert_text((48, 474), "A valid invisible OCR layer", render_mode=3)
            font = next(font[0] for font in page.get_fonts() if font[4] == "helv")
            cmap = document.get_new_xref()
            document.update_object(cmap, "<<>>")
            document.update_stream(
                cmap,
                b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
                b"/CMapName /Test-UCS def /CMapType 2 def\n"
                b"1 begincodespacerange <00> <FF> endcodespacerange\n"
                b"2 beginbfchar <7A> <E5D2> <78> <F0B7> endbfchar\n"
                b"endcmap CMapName currentdict /CMap defineresource pop end end",
            )
            document.xref_set_key(font, "ToUnicode", f"{cmap} 0 R")
            document.save(path)

    def test_nonpainting_repeated_private_use_noise_is_removed_before_anchoring(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "overlay.pdf"
            self._write_pdf_with_private_use(path)
            with fitz.open(path) as document:
                self.assertEqual(document[0].get_text().count("\ue5d2"), 8)
            self.assertEqual(detect_pdf_type(path)["detected_pdf_type"], "native_text")
            page, = extract_native_pdf_pages(path)
        self.assertNotIn("\ue5d2", page.raw_text)
        self.assertNotIn("\n\n", page.raw_text)
        self.assertIn("\uf0b7 A visible bullet", page.raw_text)
        self.assertIn("A valid invisible OCR layer", page.raw_text)
        self.assertEqual("".join(block["text"] for block in page.blocks), page.raw_text)
        for block in page.blocks:
            start, end = block["page_char_start"], block["page_char_end"]
            self.assertEqual(page.raw_text[start:end], block["text"])
        self.assertIn("原文引句仍然可以检索。", page.raw_text)

    def test_invisible_ocr_body_is_preserved_when_its_repeat_markers_are_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invisible-body.pdf"
            self._write_pdf_with_private_use(path, invisible_body=True)
            page, = extract_native_pdf_pages(path)
        self.assertIn("原文引句仍然可以检索。", page.raw_text)
        self.assertIn("A valid invisible OCR layer", page.raw_text)
        self.assertNotIn("\ue5d2", page.raw_text)

    def test_remaining_private_use_in_body_routes_even_below_document_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad-mapping.pdf"
            self._write_pdf_with_private_use(path, broken_body=True)
            profile = detect_pdf_type(path)
        self.assertLess(profile["garbled_text_ratio"], 0.22)
        self.assertEqual(profile["detected_pdf_type"], "broken_text")
        self.assertTrue(profile["native_text_needs_local_ocr"])

    def test_numeric_superscripts_are_preserved_in_native_text_and_anchors(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "native.pdf"
            with fitz.open() as pdf:
                page = pdf.new_page()
                samples = [
                    ("Density 2329 kg/m", "3", ", tested at nominal conditions."),
                    ("Frequency 9.68 x 10", "-3", " Hz in the second test."),
                    ("Fraction q/", "2", " retains its denominator."),
                ]
                for i, (before, power, after) in enumerate(samples):
                    x, y = 48, 60 + i * 28
                    at_power = x + fitz.get_text_length(before, fontsize=12)
                    page.insert_text((x, y), before, fontsize=12)
                    page.insert_text((at_power, y - 5), power, fontsize=8)
                    at_after = at_power + fitz.get_text_length(power, fontsize=8)
                    page.insert_text((at_after, y), after, fontsize=12)
                pdf.save(path)

            page, = extract_native_pdf_pages(path)

        self.assertEqual(
            page.raw_text,
            "Density 2329 kg/m³, tested at nominal conditions.\n"
            "Frequency 9.68 x 10⁻³ Hz in the second test.\n"
            # A raised numeral without a preceding base is not a power.
            "Fraction q/2 retains its denominator.\n",
        )
        self.assertEqual(page.pdf_page_index, 0)
        self.assertEqual(len(page.blocks), 3)
        for block in page.blocks:
            self.assertEqual(
                page.raw_text[block["page_char_start"]:block["page_char_end"]],
                block["text"],
            )

    def test_image_only_pdf_still_has_no_native_text(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scan.pdf"
            with fitz.open() as original, fitz.open() as scanned:
                page = original.new_page()
                page.insert_text((48, 60), "Density 2329 kg/m3")
                scanned.new_page().insert_image(page.rect, pixmap=page.get_pixmap())
                scanned.save(path)

            self.assertEqual(detect_pdf_type(path)["detected_pdf_type"], "scanned")
            page, = extract_native_pdf_pages(path)
        self.assertEqual(page.raw_text, "")
        self.assertEqual(page.blocks, [])
