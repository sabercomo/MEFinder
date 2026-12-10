"""Keep classification samples stable while scanning all pages for corruption."""

import tempfile
import unittest
from pathlib import Path

import fitz

from src.me_finder.pdf.native import extract_native_pdf_pages, pymupdf_probe
from tests.test_pdf_local_ocr_review import write_multipage_private_use_pdf


class PDFProbeScopeReviewTests(unittest.TestCase):
    def test_full_document_signal_does_not_expand_or_truncate_sample_statistics(self):
        for corrupt_page in (0, 13):
            with self.subTest(corrupt_page=corrupt_page), tempfile.TemporaryDirectory() as directory:
                original, path = Path(directory) / "original.pdf", Path(directory) / "scope.pdf"
                write_multipage_private_use_pdf(original, page_count=14, corrupt_page=corrupt_page)
                with fitz.open(original) as document:
                    # Images and labels exist only outside the default sample;
                    # later text also differs from all earlier sampled pages.
                    last = document[13]
                    last.insert_text((48, 520), "Late document content is deliberately different.")
                    image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 2, 2), False)
                    image.clear_with(255)
                    last.insert_image(fitz.Rect(48, 550, 60, 562), pixmap=image)
                    document.set_page_labels([
                        {"startpage": 0, "style": "", "prefix": ""},
                        {"startpage": 12, "style": "D", "firstpagenum": 201},
                    ])
                    document.save(path)
                pages = extract_native_pdf_pages(path)
                for sample_pages in (-1, 0, 1, 12, 14, 99):
                    with self.subTest(sample_pages=sample_pages):
                        count, texts, images, labels, corrupted = pymupdf_probe(
                            path, fitz, sample_pages, check_all_pages=True,
                        )
                        sample_count = min(14, max(0, sample_pages))
                        self.assertEqual(count, 14)
                        self.assertEqual(texts, [page.raw_text for page in pages[:sample_count]])
                        self.assertEqual(images, int(sample_count == 14))
                        self.assertEqual(labels, sample_count > 12)
                        self.assertTrue(corrupted)


if __name__ == "__main__":
    unittest.main()
