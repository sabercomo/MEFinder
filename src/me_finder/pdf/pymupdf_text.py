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


def _font_name(name: str) -> str:
    return re.sub(r"^[A-Z]{6}\+", "", name)


def _font_evidence(document, fitz, record: tuple, cache: dict) -> tuple:
    xref = record[0]
    if xref not in cache:
        names = {_font_name(record[3])}
        private_glyphs, symbol_glyphs = {}, set()
        try:
            owners = [xref]
            kind, descendants = document.xref_get_key(xref, "DescendantFonts")
            if kind == "array":
                owners.extend(int(item) for item in re.findall(r"(\d+)\s+\d+\s+R", descendants))
            for owner in owners:
                for key in ("BaseFont", "FontDescriptor/FontName"):
                    kind, value = document.xref_get_key(owner, key)
                    if kind == "name":
                        names.add(_font_name(value.lstrip("/")))
            data = document.extract_font(xref)[3]
            if data:
                font = fitz.Font(fontbuffer=data)
            elif record[2] == "Type1" and record[3] in fitz.Base14_fontnames:
                # Type3 fonts can reuse a Base14 name with custom glyphs.
                font = fitz.Font(fontname=record[3])
            else:
                font = None
            if font is not None:
                names.add(_font_name(font.name))
                for code in font.valid_codepoints():
                    category = unicodedata.category(chr(code))
                    if category == "Co" or category[0] in {"P", "S"}:
                        glyph = font.has_glyph(code, fallback=False)
                        if glyph:
                            if category == "Co":
                                private_glyphs[code] = glyph
                            else:
                                symbol_glyphs.add(glyph)
        except Exception:
            # Unreadable fonts are not positive evidence of valid symbols.
            private_glyphs, symbol_glyphs = {}, set()
        cache[xref] = names, private_glyphs, symbol_glyphs
    return cache[xref]


def _protected_private_use(page, fitz, layout: dict[int, list], cache: dict) -> set[tuple[str, str]]:
    expected = Counter(
        (_font_name(span["font"]), char)
        for lines in layout.values() for line in lines for span in line["spans"]
        for char in span["text"] if _is_private_use(char)
    )
    fonts: dict[str, dict] = {}
    try:
        for record in page.get_fonts(full=True):
            names, private_glyphs, symbol_glyphs = _font_evidence(page.parent, fitz, record, cache)
            for name in names:
                fonts.setdefault(name, {})[record[0]] = private_glyphs, symbol_glyphs
        counts: Counter[tuple[str, str]] = Counter()
        invalid: set[tuple[str, str]] = set()
        for trace in page.get_texttrace():
            name = _font_name(trace["font"])
            sources = fonts.get(name, {})
            if len(sources) != 1:
                continue
            private_glyphs, symbol_glyphs = next(iter(sources.values()))
            for code, glyph, *_ in trace["chars"]:
                key = name, chr(code)
                if key not in expected:
                    continue
                counts[key] += 1
                if not glyph or (private_glyphs.get(code) != glyph and glyph not in symbol_glyphs):
                    invalid.add(key)
        # A font name or a single matching occurrence cannot vouch for an
        # unobserved occurrence. Ambiguous font bindings receive no exemption.
        return {key for key, count in expected.items() if counts[key] >= count and key not in invalid}
    except Exception:
        return set()


def _pure_unpainted_markers(span: dict, protected: set[tuple[str, str]]) -> set[str]:
    if not _is_unpainted(span):
        return set()
    chars = {char for char in span["text"] if not char.isspace()}
    if not chars or not all(map(_is_private_use, chars)):
        return set()
    name = _font_name(span["font"])
    return {char for char in chars if (name, char) not in protected}


def _strip_unpainted_repetitions(
    raw: str, layout: dict[int, list], protected: set[tuple[str, str]],
) -> dict[int, list]:
    hidden_lines: Counter[str] = Counter()
    has_body_text = False
    for lines in layout.values():
        for line in lines:
            hidden: set[str] = set()
            for span in line["spans"]:
                text = span["text"].strip()
                has_body_text = has_body_text or any(char.isalnum() for char in text)
                hidden.update(_pure_unpainted_markers(span, protected))
            hidden_lines.update(hidden)
    repeated = {char for char, lines in hidden_lines.items() if lines >= 3}
    if not repeated or not has_body_text or "".join(map(_layout_text, layout.values())) != raw:
        return {}

    changed = {}
    for number, lines in layout.items():
        cleaned_lines = []
        for line in lines:
            spans = []
            for span in line["spans"]:
                markers = _pure_unpainted_markers(span, protected) & repeated
                translation = {ord(char): " " for char in markers}
                spans.append({**span, "text": span["text"].translate(translation)} if markers else span)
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


def _review_page_text(
    page, fitz, text_page, raw: str, layout: dict[int, list] | None, font_cache: dict,
) -> tuple[str, str, dict[int, list], bool]:
    has_private_use = any(map(_is_private_use, raw))
    scoring_text = raw
    changes = {}
    if has_private_use:
        if layout is None:
            layout = {block["number"]: block["lines"] for block in text_page.extractDICT()["blocks"]}
        protected = _protected_private_use(page, fitz, layout, font_cache)
        if changes := _strip_unpainted_repetitions(raw, layout, protected):
            layout.update(changes)
            raw = "".join(map(_layout_text, layout.values()))
            scoring_text = raw
        if protected and "".join(map(_layout_text, layout.values())) == raw:
            # Only the scoring view substitutes proven symbols with neutral
            # punctuation. Extracted source text and its offsets stay intact.
            translations: dict[str, dict[int, str]] = {}
            for name, char in protected:
                translations.setdefault(name, {})[ord(char)] = "."
            scoring_text = "".join(
                "".join(
                    span["text"].translate(translations.get(_font_name(span["font"]), {}))
                    for span in line["spans"]
                ) + "\n"
                for lines in layout.values() for line in lines
            )
    corrupt = (has_private_use or "\ufffd" in raw) and _has_residual_body_noise(scoring_text)
    return raw, scoring_text, changes, corrupt


def probe_pymupdf_page(page, fitz, font_cache: dict | None = None) -> tuple[str, bool]:
    """Return representative native text and an independent page-body corruption signal."""
    text_page = page.get_textpage(flags=fitz.TEXTFLAGS_TEXT)
    _, scoring_text, _, corrupt = _review_page_text(
        page, fitz, text_page, text_page.extractText(), None, {} if font_cache is None else font_cache,
    )
    return scoring_text, corrupt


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
    """Extract native page text and source rectangles."""
    pages, _ = read_pymupdf_pages(path, fitz)
    return pages


def read_pymupdf_pages(path: Path, fitz) -> tuple[list[PDFTextPage], bool]:
    """Extract text and rectangles and check for residual corruption in the same pass."""
    doc = fitz.open(str(path))
    pages: list[PDFTextPage] = []
    has_residual_body_noise = False
    font_cache: dict = {}
    try:
        for index in range(len(doc)):
            page = doc.load_page(index)
            page_rect = page.rect
            label = page.get_label() if getattr(page, "get_label", None) else None
            text_page = page.get_textpage(flags=fitz.TEXTFLAGS_TEXT)
            raw_text = text_page.extractText()
            layout = {block["number"]: block["lines"] for block in text_page.extractDICT()["blocks"]}
            raw_text, _, changes, corrupt = _review_page_text(page, fitz, text_page, raw_text, layout, font_cache)
            has_residual_body_noise |= corrupt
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
    return pages, has_residual_body_noise
