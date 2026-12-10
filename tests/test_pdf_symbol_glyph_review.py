"""A PUA symbol requires glyph evidence, not a document-wide character waiver."""

import tempfile
import unittest
from pathlib import Path

import fitz

from src.me_finder.pdf.native import detect_pdf_type, extract_native_pdf_pages
from tests import test_pdf_native_scripts as native_fixtures


PRIVATE_SYMBOL = "\uf8e5"


class PDFSymbolGlyphReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def write_document(
        self, *, hidden: bool = False, corrupt_other_font: bool = False,
        wrong_symbol_glyph: bool = False,
    ) -> Path:
        template = self.root / "template.pdf"
        native_fixtures.PDFNativeScriptTests._write_pdf_with_private_use(
            template, broken_body=corrupt_other_font,
        )
        path = self.root / "embedded-symbol.pdf"
        font = fitz.Font("symbol")
        with fitz.open(template) as document:
            page = document[0]
            if corrupt_other_font:
                helvetica_xref = next(row[0] for row in page.get_fonts() if row[4] == "helv")
                cmap = int(document.xref_get_key(helvetica_xref, "ToUnicode")[1].split()[0])
                document.update_stream(cmap, document.xref_stream(cmap).replace(b"<E5D2>", b"<F8E5>"))
            font_xref = page.insert_font(fontname="ReviewSymbol", fontbuffer=font.buffer)
            symbols = ("\u0391" if wrong_symbol_glyph else PRIVATE_SYMBOL) * 8
            following_x = 48 + font.text_length(symbols, fontsize=11)
            for index in range(5):
                y = 510 + index * 25
                page.insert_text((48, y), symbols, fontname="ReviewSymbol", render_mode=3 if hidden else 0)
                page.insert_text((following_x, y), "A formula with symbols", render_mode=3 if hidden else 0)
            if wrong_symbol_glyph:
                # A font containing a valid PUA glyph is insufficient evidence
                # if /ToUnicode assigns that PUA to a different (letter) glyph.
                alpha_gid = font.has_glyph(ord("\u0391"), fallback=False)
                cmap = int(document.xref_get_key(font_xref, "ToUnicode")[1].split()[0])
                override = f"1 beginbfchar\n<{alpha_gid:04x}> <F8E5>\nendbfchar\n".encode()
                document.update_stream(cmap, document.xref_stream(cmap).replace(b"endcmap", override + b"endcmap"))
            document.save(path)
        return path

    def assert_glyph_evidence(self, path: Path, *, wrong_symbol_glyph: bool = False) -> None:
        with fitz.open(path) as document:
            font_xref = next(row[0] for row in document[0].get_fonts() if row[4] == "ReviewSymbol")
            font_data = document.extract_font(font_xref)[3]
            self.assertTrue(font_data)
            embedded = fitz.Font(fontbuffer=font_data)
            pua_gid = embedded.has_glyph(ord(PRIVATE_SYMBOL), fallback=False)
            self.assertGreater(pua_gid, 0)
            expected_gid = embedded.has_glyph(ord("\u0391"), fallback=False) if wrong_symbol_glyph else pua_gid
            symbol_chars = [char for span in document[0].get_texttrace()
                            if span["font"] == "StandardSymbolsPS"
                            for char in span["chars"] if char[0] == ord(PRIVATE_SYMBOL)]
            self.assertEqual(len(symbol_chars), 40)
            self.assertEqual({char[1] for char in symbol_chars}, {expected_gid})
            if wrong_symbol_glyph:
                self.assertNotEqual(expected_gid, pua_gid)

    def assert_offsets(self, page) -> None:
        self.assertEqual("".join(block["text"] for block in page.blocks), page.raw_text)
        for block in page.blocks:
            self.assertEqual(page.raw_text[block["page_char_start"]:block["page_char_end"]], block["text"])

    def test_dense_real_embedded_private_use_symbols_do_not_force_ocr(self) -> None:
        path = self.write_document()
        self.assert_glyph_evidence(path)
        page, = extract_native_pdf_pages(path)
        profile = detect_pdf_type(path)
        self.assertEqual(page.raw_text.count(PRIVATE_SYMBOL), 40)
        self.assertEqual(page.raw_text.count("A formula with symbols"), 5)
        self.assertNotIn("\ue5d2", page.raw_text)
        self.assert_offsets(page)
        self.assertLess(profile["garbled_text_ratio"], 0.22)
        self.assertFalse(profile.get("native_text_needs_local_ocr", False), profile)
        self.assertEqual(profile["detected_pdf_type"], "native_text")

    def test_real_embedded_private_use_symbols_in_hidden_ocr_are_preserved(self) -> None:
        path = self.write_document(hidden=True)
        self.assert_glyph_evidence(path)
        page, = extract_native_pdf_pages(path)
        self.assertEqual(page.raw_text.count(PRIVATE_SYMBOL), 40)
        self.assertEqual(page.raw_text.count("A formula with symbols"), 5)
        self.assertNotIn("\ue5d2", page.raw_text)
        self.assert_offsets(page)
        self.assertFalse(detect_pdf_type(path).get("native_text_needs_local_ocr", False))

    def test_a_valid_pua_in_one_font_does_not_waive_bad_mapping_in_another(self) -> None:
        path = self.write_document(corrupt_other_font=True)
        self.assert_glyph_evidence(path)
        profile = detect_pdf_type(path)
        page, = extract_native_pdf_pages(path)
        self.assertEqual(page.raw_text.count(PRIVATE_SYMBOL), 40 + 64)
        self.assertEqual(page.raw_text.count("A formula with symbols"), 5)
        self.assertTrue(profile.get("native_text_needs_local_ocr"), profile)
        self.assertEqual(profile["detected_pdf_type"], "broken_text")
        self.assert_offsets(page)

    def test_existing_pua_cmap_does_not_waive_the_wrong_glyph(self) -> None:
        path = self.write_document(wrong_symbol_glyph=True)
        self.assert_glyph_evidence(path, wrong_symbol_glyph=True)
        profile = detect_pdf_type(path)
        page, = extract_native_pdf_pages(path)
        self.assertEqual(page.raw_text.count(PRIVATE_SYMBOL), 40)
        self.assertTrue(profile.get("native_text_needs_local_ocr"), profile)
        self.assertEqual(profile["detected_pdf_type"], "broken_text")
        self.assert_offsets(page)

    def test_type3_font_named_symbol_cannot_borrow_base14_glyph_evidence(self) -> None:
        template = self.root / "type3-base.pdf"
        native_fixtures.PDFNativeScriptTests._write_pdf_with_private_use(template)
        path = self.root / "type3-symbol.pdf"
        with fitz.open(template) as document:
            page = document[0]
            charproc = document.get_new_xref()
            document.update_object(charproc, "<<>>")
            # The custom font draws a letter A, unrelated to Base14 Symbol's
            # glyph 2 (an exclamation mark), despite sharing the font name.
            document.update_stream(charproc, (
                b"600 0 0 0 600 800 d1 "
                b"20 0 m 300 800 l 580 0 l S 130 300 m 470 300 l S"
            ))
            cmap = document.get_new_xref()
            document.update_object(cmap, "<<>>")
            document.update_stream(cmap, (
                b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
                b"/CMapName /Type3-UCS def /CMapType 2 def\n"
                b"1 begincodespacerange <00> <FF> endcodespacerange\n"
                b"2 beginbfchar <02> <F8E5> <03> <0041> endbfchar\n"
                b"endcmap CMapName currentdict /CMap defineresource pop end end"
            ))
            font_xref = document.get_new_xref()
            document.update_object(font_xref, (
                "<< /Type /Font /Subtype /Type3 /Name /Symbol /BaseFont /Symbol "
                "/FontBBox [0 0 600 800] /FontMatrix [.001 0 0 .001 0 0] "
                f"/CharProcs << /A {charproc} 0 R /B {charproc} 0 R >> "
                "/Encoding << /Type /Encoding /Differences [2 /A /B] >> "
                "/FirstChar 2 /LastChar 3 /Widths [600 600] /Resources << >> "
                f"/ToUnicode {cmap} 0 R >>"
            ))
            resources = int(document.xref_get_key(page.xref, "Resources")[1].split()[0])
            document.xref_set_key(resources, "Font/ReviewType3", f"{font_xref} 0 R")
            for index in range(5):
                y = 510 + index * 25
                stream = document.get_new_xref()
                document.update_object(stream, "<<>>")
                document.update_stream(stream, (
                    f"q BT /ReviewType3 11 Tf 1 0 0 1 48 {page.rect.height - y} Tm "
                    "<020202020202020203> Tj ET Q"
                ).encode())
                references = page.get_contents() + [stream]
                document.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{ref} 0 R" for ref in references) + "]")
                page.insert_text((107.4, y), "A formula with symbols")
            document.save(path)
        with fitz.open(path) as document:
            self.assertEqual(document.extract_font(font_xref)[3], b"")
            spans = [span for block in document[0].get_text("dict")["blocks"]
                     for line in block["lines"] for span in line["spans"]
                     if span["font"] == "Symbol"]
            self.assertEqual([span["text"] for span in spans], [PRIVATE_SYMBOL * 8 + "A"] * 5)
        page, = extract_native_pdf_pages(path)
        self.assertEqual(page.raw_text.count(PRIVATE_SYMBOL), 40)
        self.assert_offsets(page)
        profile = detect_pdf_type(path)
        self.assertTrue(profile.get("native_text_needs_local_ocr"), profile)
        self.assertEqual(profile["detected_pdf_type"], "broken_text")


if __name__ == "__main__":
    unittest.main()
