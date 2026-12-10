import tempfile
import unittest
from pathlib import Path

import fitz

from src.me_finder.pdf.native import detect_pdf_type, extract_native_pdf_pages, extract_native_pdf_with_review


class PDFNativeScriptTests(unittest.TestCase):
    @staticmethod
    def _write_pdf_with_private_use(
        path: Path, *, broken_body: bool = False, invisible_body: bool = False,
        include_markers: bool = True, mixed_collision: bool = False,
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
                if include_markers:
                    page.insert_text((48, y + 18), "z", render_mode=3)
                if broken_body:
                    page.insert_text((100, y + 18), "z z z z z z z z and readable text")
            page.insert_text((48, 446), "x A visible bullet")
            page.insert_text((48, 474), "A valid invisible OCR layer", render_mode=3)
            if mixed_collision:
                page.insert_text((48, 500), "A z valid OCR symbol", render_mode=3)
                page.insert_text((48, 530), "A z valid visible symbol")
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

    def test_late_body_noise_sets_local_only_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clean, bad, path = (root / name for name in ("clean.pdf", "bad.pdf", "long.pdf"))
            self._write_pdf_with_private_use(clean)
            self._write_pdf_with_private_use(bad, broken_body=True)
            with fitz.open(clean) as c, fitz.open(bad) as b:
                for bad_page in (12, 13, 24):
                    with self.subTest(bad_page=bad_page), fitz.open() as doc:
                        for i in range(bad_page):
                            doc.insert_pdf(b if i == bad_page - 1 else c)
                        doc.save(path)
                        profile = detect_pdf_type(path)
                        self.assertEqual(profile["detected_pdf_type"], "broken_text" if bad_page == 12 else "native_text")
                        self.assertEqual(bool(profile.get("native_text_needs_local_ocr")), bad_page == 12)
                        pages, has_residual_body_noise = extract_native_pdf_with_review(path)
                        self.assertEqual(pages[-1].pdf_page_index, bad_page - 1)
                        self.assertEqual(pages[-1].raw_text.count("\ue5d2"), 64)
                        self.assertTrue(has_residual_body_noise)
                        path.unlink()

    def test_mixed_invisible_body_preserves_same_private_use_codepoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mixed.pdf"
            self._write_pdf_with_private_use(path, mixed_collision=True)
            page, = extract_native_pdf_pages(path)
            self.assertEqual(detect_pdf_type(path)["detected_pdf_type"], "native_text")
        self.assertEqual(page.raw_text.count("\ue5d2"), 2)
        self.assertIn("A \ue5d2 valid OCR symbol", page.raw_text)
        self.assertIn("A \ue5d2 valid visible symbol", page.raw_text)
        self.assertIn("\uf0b7 A visible bullet", page.raw_text)
        self.assertEqual("".join(block["text"] for block in page.blocks), page.raw_text)
        for block in page.blocks:
            self.assertEqual(page.raw_text[block["page_char_start"]:block["page_char_end"]], block["text"])

    def test_cross_page_text_and_spans_match_clean_control(self):
        from src.me_finder.pdf.paragraphs import make_pdf_paragraphs

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            results = []
            for include_markers in (False, True):
                single = root / f"single-{include_markers}.pdf"
                path = root / f"double-{include_markers}.pdf"
                self._write_pdf_with_private_use(single, include_markers=include_markers)
                with fitz.open(single) as src, fitz.open() as doc:
                    doc.insert_pdf(src)
                    doc.insert_pdf(src)
                    doc[0].insert_text((48, 520), "这里仍须保留", fontname="china-s")
                    doc.set_page_labels([{"startpage": 0, "prefix": "", "style": "D", "firstpagenum": 112}])
                    doc.save(path)
                pages = extract_native_pdf_pages(path)
                self.assertEqual([p.pdf_page_label for p in pages], ["112", "113"])
                records = [
                    {"pdf_page_id": f"page-{p.pdf_page_index}", "pdf_page_index": p.pdf_page_index,
                     "pdf_page_label": p.pdf_page_label, "text_raw": p.raw_text, "blocks": p.blocks,
                     "citation_page": p.pdf_page_label, "page_mapping_method": "test_explicit",
                     "page_mapping_confidence": 1.0}
                    for p in pages
                ]
                paragraphs = make_pdf_paragraphs("source", "doc", "Test", None, "test.pdf", records, None)
                cross, = [p for p in paragraphs if p["is_cross_page"]]
                self.assertIn("这里仍须保留\n原文引句仍然可以检索。", cross["text_raw"])
                self.assertEqual((cross["citation_page_start"], cross["citation_page_end"]), ("112", "113"))
                self.assertEqual((cross["pdf_page_start_index"], cross["pdf_page_end_index"]), (0, 1))
                for span in cross["text_source_spans"]:
                    self.assertEqual(
                        cross["text_raw"][span["paragraph_char_start"]:span["paragraph_char_end"]],
                        pages[span["pdf_page_index"]].raw_text[span["page_char_start"]:span["page_char_end"]],
                    )
                results.append((cross["text_raw"], cross["text_source_spans"]))
            self.assertEqual(*results)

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
