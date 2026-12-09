"""PyMuPDF page text and geometry extraction for native PDF imports."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path

from ..normalization import NUMERIC_SUPERSCRIPTS
from .extraction_types import PDFTextPage
from .paragraphs import attach_page_block_offsets


_PAINT_FLAGS = (1 << 3) | (1 << 4)  # MuPDF char_flags: filled or stroked.


def _is_private_use(char: str) -> bool:
    return ord(char) >= 0xE000 and unicodedata.category(char) == "Co"


def _layout_text(lines: list) -> str:
    return "".join("".join(span["text"] for span in line["spans"]) + "\n" for line in lines)


def _strip_unpainted_repetitions(raw: str, layout: dict[int, list]) -> dict[int, list]:
    hidden_lines: Counter[str] = Counter()
    has_body_text = False
    for lines in layout.values():
        for line in lines:
            hidden: set[str] = set()
            for span in line["spans"]:
                text = span["text"].strip()
                has_body_text = has_body_text or any(char.isalnum() for char in text)
                if _is_unpainted(span):
                    markers = {char for char in text if not char.isspace()}
                    if all(map(_is_private_use, markers)):
                        hidden.update(markers)
            hidden_lines.update(hidden)
    repeated = {char for char, lines in hidden_lines.items() if lines >= 3}
    if not repeated or not has_body_text or "".join(map(_layout_text, layout.values())) != raw:
        return {}

    changed = {}
    translation = {ord(char): " " for char in repeated}
    for number, lines in layout.items():
        cleaned_lines = []
        for line in lines:
            spans = [
                {**span, "text": span["text"].translate(translation)}
                if _is_unpainted(span)
                and all(_is_private_use(char) for char in span["text"] if not char.isspace())
                else span
                for span in line["spans"]
            ]
            if spans == line["spans"] or any(span["text"].strip() for span in spans):
                cleaned_lines.append({**line, "spans": spans})
        if cleaned_lines != lines:
            changed[number] = cleaned_lines
    return changed


def _is_unpainted(span: dict) -> bool:
    # Missing visibility metadata is not evidence. Keep normal invisible OCR text.
    return span.get("alpha") == 0 and "char_flags" in span and not span["char_flags"] & _PAINT_FLAGS


def _has_residual_body_noise(text: str) -> bool:
    occurrences: Counter[str] = Counter()
    affected_lines: Counter[str] = Counter()
    body_chars = 0
    for line in text.splitlines():
        if not any(char.isalnum() for char in line):
            continue
        chars = [char for char in line if not char.isspace()]
        body_chars += len(chars)
        markers = [char for char in chars if char == "\ufffd" or _is_private_use(char)]
        occurrences.update(markers)
        # A single symbol per line (e.g. a bullet) is not body corruption.
        affected_lines.update(char for char, count in Counter(markers).items() if count > 1)
    # Require a strong local signal (>= 5% of body characters), not a lone icon
    # or a global low alphanumeric ratio in a multilingual/technical page.
    return any(
        count >= 8 and count * 20 >= body_chars and affected_lines[char] >= 3
        for char, count in occurrences.items()
    )


def probe_pymupdf_page(page, fitz) -> tuple[str, bool]:
    """Return representative native text and an independent page-body corruption signal."""
    text_page = page.get_textpage(flags=fitz.TEXTFLAGS_TEXT)
    raw = text_page.extractText()
    has_private_use = any(map(_is_private_use, raw))
    if has_private_use:
        layout = {block["number"]: block["lines"] for block in text_page.extractDICT()["blocks"]}
        if changes := _strip_unpainted_repetitions(raw, layout):
            layout.update(changes)
            raw = "".join(map(_layout_text, layout.values()))
    return raw, (has_private_use or "\ufffd" in raw) and _has_residual_body_noise(raw)


def _text_with_numeric_powers(lines: list, superscript_flag: int) -> str:
    pieces = []
    for line in lines:
        spans = line["spans"]
        for index, span in enumerate(spans):
            text = span["text"]
            if (
                index
                and line["dir"] == (1.0, 0.0)
                and span["flags"] & superscript_flag
                and re.fullmatch(r"[+−-]?[0-9]+", text)
            ):
                base = spans[index - 1]
                last = base["text"][-1:]
                # MuPDF can also flag a raised fraction numerator or a
                # baseline glyph after a subscript. Require an attached base.
                if (last.isalnum() or last in (")", "]", "|")) and span["origin"][1] < base["origin"][1]:
                    text = text.translate(NUMERIC_SUPERSCRIPTS)
            pieces.append(text)
        pieces.append("\n")
    return "".join(pieces)


def extract_pages_with_pymupdf(path: Path, fitz) -> list[PDFTextPage]:
    """Extract text and source rectangles together, preserving numeric superscripts."""

    doc = fitz.open(str(path))
    pages: list[PDFTextPage] = []
    try:
        for index in range(len(doc)):
            page = doc.load_page(index)
            page_rect = page.rect
            label = page.get_label() if getattr(page, "get_label", None) else None
            text_page = page.get_textpage(flags=fitz.TEXTFLAGS_TEXT)
            raw_text = text_page.extractText()
            layout = {block["number"]: block["lines"] for block in text_page.extractDICT()["blocks"]}
            changes = _strip_unpainted_repetitions(raw_text, layout) if any(map(_is_private_use, raw_text)) else {}
            if changes:
                layout.update(changes)
                raw_text = "".join(map(_layout_text, layout.values()))
            block_records = []
            for x0, y0, x1, y1, text, number, _ in text_page.extractBLOCKS():
                if number in changes:
                    lines = changes[number]
                    if not lines:
                        continue
                    text = _layout_text(lines)
                    bbox = fitz.Rect()
                    for line in lines:
                        for span in line["spans"]:
                            if span["text"].strip():
                                bbox |= fitz.Rect(span["bbox"])
                    if not bbox.is_empty:
                        x0, y0, x1, y1 = bbox
                block_records.append(
                    {
                        "block_index": number,
                        "bbox": [x0, y0, x1, y1],
                        "text": text,
                        "bbox_normalized": [
                            x0 / max(float(page_rect.width), 1.0),
                            y0 / max(float(page_rect.height), 1.0),
                            x1 / max(float(page_rect.width), 1.0),
                            y1 / max(float(page_rect.height), 1.0),
                        ],
                    }
                )
            attach_page_block_offsets(raw_text, block_records)
            for block in block_records:
                if "page_char_start" not in block:
                    continue
                start, end = int(block["page_char_start"]), int(block["page_char_end"])
                source_chars = raw_text[start:end]
                lines = layout[block["block_index"]]
                original = _layout_text(lines)
                # Only use matching glyph evidence; extraction modes can
                # disagree on malformed text. Substitution is one codepoint
                # for one, so source offsets and boxes remain valid.
                if source_chars != original:
                    continue
                text = _text_with_numeric_powers(lines, fitz.TEXT_FONT_SUPERSCRIPT)
                if text != original:
                    raw_text = raw_text[:start] + text + raw_text[end:]
                    block["text"] = text
            pages.append(
                PDFTextPage(
                    pdf_page_index=index,
                    pdf_page_label=str(label) if label else None,
                    raw_text=raw_text,
                    blocks=block_records,
                    parser="pymupdf",
                    parser_version=str(getattr(fitz, "VersionBind", "")),
                    page_width=float(page_rect.width),
                    page_height=float(page_rect.height),
                )
            )
    finally:
        doc.close()
    return pages
