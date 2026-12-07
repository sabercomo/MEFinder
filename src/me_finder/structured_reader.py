"""Read-only, windowed access to structured document text.

Works directly from SQLite: PDF documents render from ``pdf_pages`` (never from
synthetic PDF paragraphs), while Word/EPUB documents render in paragraph order.
Page wording is delegated to :mod:`me_finder.page_display` so search results and
reader views share one page-number contract.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import re
import sqlite3
from typing import Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from .database import open_database
from .export.normalize import (
    ExportOptions, build_page_artifact_profile, iter_decoration_spans, resolve_page_marker,
)
from .page_display import (
    CitationPageResolution, PageDisplayResult, build_page_display, resolve_citation_page,
)
from .pdf.auto_page_mapping import normalize_page_candidate
from .pdf.extractors import pdf_page_text_hash
from .persistence import structured_reader_reads as reads
from .search.citations import build_citation_formats

DEFAULT_WINDOW_COUNT = 20
MAX_WINDOW_COUNT = 100
MAX_CITATION_RANGE_ITEMS = 1000
_SOURCE_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
_ANCHOR_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,255}\Z")
_NONNEGATIVE_INTEGER_PATTERN = re.compile(r"(?:0|[1-9][0-9]{0,9})\Z")
_PDF_PAGE_SUFFIX_RE = re.compile(r"-PAGE-([0-9]{1,10})\Z")
_TEXT_PAGE_BREAK_SOURCES = frozenset({"section_break_inferred", "epub_page_list", "epub_pagebreak"})
_MARX_ENGELS_TITLE_KEYS = (
    "collection_title", "document_title", "display_title", "title", "file_name", "original_file_name",
)
_CITATION_METADATA_FIELDS = (
    "document_type", "citation_type", "publication_type", "type",
    "title", "document_title", "display_title", "book_title", "monograph_title",
    "article_title", "chapter_title", "work_title",
    "author", "authors", "author_label", "creator", "country", "nationality",
    "translator", "translators", "translated_by",
    "publisher", "press", "publish_place", "publication_place", "place", "city", "publisher_place",
    "publish_year", "publication_year", "year", "date_label", "published_year",
    "journal_name", "journal_title", "journal", "periodical",
    "volume", "journal_volume", "issue", "issue_number", "journal_issue",
    "page_range", "pages", "article_pages",
    "collection_title", "container_title", "editor", "editors", "chief_editor",
    "file_name", "original_file_name", "volume_number", "volume_id",
)
_CITATION_METADATA_FIELD_SET = frozenset(_CITATION_METADATA_FIELDS)
_CITATION_FORMAT_FIELDS = (
    "chinese", "gb", "chinese_status", "gb_status", "chinese_missing_fields", "gb_missing_fields",
)


class StructuredReaderError(RuntimeError):
    """Base error raised by the structured-reader data layer."""


class InvalidSourceId(StructuredReaderError, ValueError):
    """The supplied source ID is not one of the persisted ID shapes."""


class InvalidPagination(StructuredReaderError, ValueError):
    """The requested window is outside the supported pagination contract."""


class SourceNotFound(StructuredReaderError, LookupError):
    """No source metadata exists for the requested ID."""


class UnsupportedSourceType(StructuredReaderError, ValueError):
    """The source exists, but the reader has no safe rendering model for it."""


class InvalidCitationRange(StructuredReaderError, ValueError):
    """A requested citation range is reversed, incomplete, or too large."""


class CitationPositionNotFound(StructuredReaderError, LookupError):
    """One or both natural positions do not exist in the requested source."""


@contextmanager
def _open_source(
    db_path: Path, source_id: str,
) -> Iterator[Tuple[sqlite3.Connection, Dict[str, object], Dict[str, object]]]:
    database_path = Path(db_path)
    if not database_path.is_file():
        raise StructuredReaderError(f"索引数据库不存在：{database_path}")
    connection = open_database(database_path)
    try:
        source_row = reads.read_source_row(connection, source_id)
        if source_row is None:
            raise SourceNotFound(f"未找到文献：{source_id}")
        yield connection, _source_metadata(connection, source_row), _citation_catalog(connection, source_row)
    finally:
        connection.close()


def _normalize_anchor_span(
    start_pos: int, end_pos: int, start_anchor: str, end_anchor: str,
) -> Tuple[int, int, str, str, bool]:
    if end_pos < start_pos:
        return end_pos, start_pos, end_anchor, start_anchor, True
    return start_pos, end_pos, start_anchor, end_anchor, False


def get_document_window(
    db_path: Path, source_id: str, *, start: object = 0, count: object = DEFAULT_WINDOW_COUNT,
) -> Dict[str, object]:
    """Return one zero-based, read-only content window keyed by natural position."""
    validated_source_id = validate_source_id(source_id)
    validated_start = _parse_pagination_value("start", start, minimum=0)
    validated_count = _parse_pagination_value("count", count, minimum=1, maximum=MAX_WINDOW_COUNT)

    with _open_source(db_path, validated_source_id) as (connection, source, citation_catalog):
        source_type = str(source["source_type"]).lower()
        if source_type == "pdf":
            loader = _pdf_window
        elif source_type == "word":
            loader = _word_window
        else:
            raise UnsupportedSourceType(f"暂不支持结构化阅读的文献类型：{source_type or 'unknown'}")
        total, items, has_more, previous_start, last_position = loader(
            connection, validated_source_id, validated_start, validated_count, citation_catalog,
        )

    return {
        "source": source, "start": validated_start, "count": validated_count,
        "total": total, "last_position": last_position, "has_more": has_more,
        "previous_start": previous_start, "next_start": _next_start(items), "items": items,
    }


def get_document_citation(
    db_path: Path, source_id: str, *, start_anchor_id: object, end_anchor_id: object,
) -> Dict[str, object]:
    """Build a safe citation for a natural PDF-page or Word-paragraph range."""
    validated_source_id = validate_source_id(source_id)
    start_anchor = _validate_anchor_id("start_anchor_id", start_anchor_id)
    end_anchor = _validate_anchor_id("end_anchor_id", end_anchor_id)

    with _open_source(db_path, validated_source_id) as (connection, source, citation_catalog):
        source_type = str(source["source_type"]).strip().lower()
        if source_type == "pdf":
            pos_fn, rec_fn = _pdf_anchor_position, _pdf_citation_records
        elif source_type == "word":
            pos_fn, rec_fn = _word_anchor_position, _word_citation_records
        else:
            raise UnsupportedSourceType(f"暂不支持结构化阅读的文献类型：{source_type or 'unknown'}")

        validated_start, validated_end, resolved_start, resolved_end, reversed_sel = _normalize_anchor_span(
            pos_fn(connection, validated_source_id, start_anchor),
            pos_fn(connection, validated_source_id, end_anchor),
            start_anchor, end_anchor,
        )
        if source_type == "pdf" and validated_end - validated_start + 1 > MAX_CITATION_RANGE_ITEMS:
            raise InvalidCitationRange(f"一次最多引用 {MAX_CITATION_RANGE_ITEMS} 个阅读单元")
        page_records = rec_fn(connection, validated_source_id, validated_start, validated_end)

        if len(page_records) > MAX_CITATION_RANGE_ITEMS:
            raise InvalidCitationRange(f"一次最多引用 {MAX_CITATION_RANGE_ITEMS} 个阅读单元")
        if not page_records or page_records[0][0] != validated_start or page_records[-1][0] != validated_end:
            raise CitationPositionNotFound("所选引文的起止位置不存在。")

        payloads = [record[1] for record in page_records]
        _validate_citation_range_continuity(
            page_records, payloads, source_type=source_type, start_index=validated_start, end_index=validated_end,
        )
        if source_type == "word":
            # Every paragraph in a multi-paragraph range must carry a single authoritative work_id.
            resolved_work_ids = [_optional_text(p.get("work_id")) for p in payloads]
            if len(payloads) > 1 and any(wid is None for wid in resolved_work_ids):
                raise InvalidCitationRange("所选范围缺少可靠的文献条目归属，不能生成跨段引文。")
            if len({wid for wid in resolved_work_ids if wid is not None}) > 1:
                raise InvalidCitationRange("不能跨越不同文献条目生成同一条引文。")
        page_state = _citation_range_state(payloads, source_type)
        citation_metadata = _citation_metadata_for_item(citation_catalog, payloads[0], source_type=source_type)
        citation_formats = _safe_citation_formats(citation_metadata, page_state["hit_page"])

    return {
        "source": source, "source_id": validated_source_id, "source_type": source_type,
        "start_anchor_id": resolved_start, "end_anchor_id": resolved_end,
        "start_index": validated_start, "end_index": validated_end,
        "selection_reversed": reversed_sel, "selected_item_count": len(page_records),
        "page_range": {
            "verified": page_state["verified"],
            "citation_page_start": page_state["citation_page_start"],
            "citation_page_end": page_state["citation_page_end"],
            "status": "verified" if page_state["verified"] else "page_unverified",
            "note": page_state["note"],
        },
        "citation_formats": citation_formats,
    }


def _payload_map(rows: Sequence[sqlite3.Row], key_col: str) -> Dict[str, Dict[str, object]]:
    return {str(r[key_col]): _json_object(r["payload_json"]) for r in rows if r[key_col] not in (None, "")}


def _citation_catalog(connection: sqlite3.Connection, source_row: sqlite3.Row) -> Dict[str, object]:
    source_id = source_row["source_file_id"]
    source_payload = _json_object(source_row["payload_json"])
    for key in ("source_file_id", "source_type", "file_name", "volume_number"):
        source_payload.setdefault(key, source_row[key])
    return {
        "source": source_payload,
        "volumes": _payload_map(reads.read_volume_payloads(connection, source_id), "volume_id"),
        "works": _payload_map(reads.read_work_payloads(connection, source_id), "work_id"),
    }


def _citation_metadata_for_item(
    catalog: Mapping[str, object], item: Mapping[str, object], *, source_type: str,
) -> Dict[str, object]:
    source_payload = dict(catalog["source"]) if isinstance(catalog.get("source"), Mapping) else {}
    volume_map = dict(catalog["volumes"]) if isinstance(catalog.get("volumes"), Mapping) else {}
    work_map = dict(catalog["works"]) if isinstance(catalog.get("works"), Mapping) else {}

    volume_id = _optional_text(item.get("volume_id"))
    volume_payload = volume_map.get(volume_id) if volume_id is not None else next(iter(volume_map.values()), {})
    work_id = _optional_text(item.get("work_id"))
    work_payload = work_map.get(work_id, {}) if work_id is not None else {}

    metadata: Dict[str, object] = {}
    for record in (source_payload, volume_payload, work_payload, item, source_payload.get("bibliographic_metadata")):
        if not isinstance(record, Mapping):
            continue
        for field in _CITATION_METADATA_FIELDS:
            clean = _citation_metadata_value(record.get(field))
            if clean not in (None, "", []):
                metadata[field] = clean

    doc_title = item.get("document_title") or source_payload.get("document_title") or source_payload.get("display_title")
    metadata.setdefault("author", item.get("author_label"))
    metadata.setdefault("title", item.get("work_title") or doc_title)
    metadata.setdefault("document_title", doc_title)
    if source_type == "word" and _is_marx_engels_metadata(metadata):
        metadata.setdefault("document_type", "marx_engels_collection")
        metadata.setdefault("collection_title", _marx_engels_collection_title(metadata))
        if metadata.get("collection_title") == "马克思恩格斯文集":
            metadata.setdefault("publication_place", "北京")
            metadata.setdefault("publisher", "人民出版社")
            metadata.setdefault("publication_year", "2009")
    else:
        metadata.setdefault("document_type", "book")
    return {k: v for k, v in metadata.items() if k in _CITATION_METADATA_FIELD_SET and v not in (None, "", [])}


def _citation_metadata_value(value: object) -> object:
    if value is None or isinstance(value, (dict, set)):
        return None
    if isinstance(value, (list, tuple)):
        return [str(item).strip()[:500] for item in value[:50] if item is not None and str(item).strip()]
    if isinstance(value, (str, int, float)):
        return str(value).strip()[:500]
    return None


def _marx_engels_text(metadata: Mapping[str, object]) -> str:
    return "".join(str(metadata.get(key) or "") for key in _MARX_ENGELS_TITLE_KEYS)


def _is_marx_engels_metadata(metadata: Mapping[str, object]) -> bool:
    if metadata.get("volume_number") is not None and str(metadata.get("volume_id") or "").upper().startswith("MEWJ-"):
        return True
    text = _marx_engels_text(metadata)
    return any(marker in text for marker in ("马克思恩格斯文集", "马克思恩格斯全集", "马克思恩格斯选集"))


def _marx_engels_collection_title(metadata: Mapping[str, object]) -> str:
    text = _marx_engels_text(metadata)
    if "全集" in text:
        return "马克思恩格斯全集"
    if "选集" in text:
        return "马克思恩格斯选集"
    return "马克思恩格斯文集"


def _hit_page_from_resolution(resolved: CitationPageResolution, display: PageDisplayResult) -> Dict[str, object]:
    if resolved.verified and resolved.start:
        return {"start": resolved.start, "end": resolved.end}
    return {"display": display.display or "页码未验证", "uncalibrated": True}


def _safe_citation_formats(metadata: Mapping[str, object], hit_page: Mapping[str, object]) -> Dict[str, object]:
    formats = build_citation_formats(metadata, hit_page)
    result: Dict[str, object] = {}
    for field in _CITATION_FORMAT_FIELDS:
        value = formats.get(field)
        if field.endswith("_missing_fields"):
            result[field] = [str(item)[:64] for item in (value if isinstance(value, list) else []) if isinstance(item, str)]
        else:
            result[field] = str(value or "")[:4000]
    page_verified = not bool(hit_page.get("uncalibrated")) and bool(hit_page.get("start") or hit_page.get("page"))
    result["page_verified"] = page_verified
    result["can_copy"] = page_verified and any(result.get(f) == "complete" for f in ("chinese_status", "gb_status"))
    return result


def _citation_range_state(payloads: Sequence[Mapping[str, object]], source_type: str) -> Dict[str, object]:
    states: List[Tuple[CitationPageResolution, PageDisplayResult]] = []
    for payload in payloads:
        fields = {**payload, "source_type": source_type}
        states.append((resolve_citation_page(fields), build_page_display(fields)))
    fully_verified = bool(states) and all(res.verified and res.start for res, _ in states)
    if fully_verified:
        start = str(states[0][0].start)
        end = str(states[-1][0].end or states[-1][0].start)
        return {
            "verified": True, "citation_page_start": start, "citation_page_end": end,
            "hit_page": {"start": start, "end": end},
            "note": "；".join(sorted({disp.note for _, disp in states if disp.note})),
        }
    return {
        "verified": False, "citation_page_start": None, "citation_page_end": None,
        "hit_page": {"display": "页码未验证", "uncalibrated": True},
        "note": "所选范围包含尚未验证的页码，不能生成带页码引文。",
    }


def _matching_pdf_indices(rows: Sequence[sqlite3.Row], anchor_id: str) -> List[int]:
    return [int(r["pdf_page_index"]) for r in rows if _json_object(r["payload_json"]).get("pdf_page_id") == anchor_id]


def _pdf_anchor_position(connection: sqlite3.Connection, source_id: str, anchor_id: str) -> int:
    # Numeric suffix is only a query hint; payload pdf_page_id remains authoritative.
    if suffix_match := _PDF_PAGE_SUFFIX_RE.search(anchor_id):
        hinted = _matching_pdf_indices(reads.read_pdf_pages_at(connection, source_id, int(suffix_match.group(1))), anchor_id)
        if len(hinted) == 1:
            return hinted[0]
        if len(hinted) > 1:
            raise CitationPositionNotFound("所选 PDF 页锚点不存在或不唯一。")
    matches = _matching_pdf_indices(reads.read_all_pdf_page_payloads(connection, source_id), anchor_id)
    if len(matches) != 1:
        raise CitationPositionNotFound("所选 PDF 页锚点不存在或不唯一。")
    return matches[0]


def _word_anchor_position(connection: sqlite3.Connection, source_id: str, anchor_id: str) -> int:
    rows = reads.read_paragraph_positions(connection, source_id, anchor_id)
    if len(rows) != 1:
        raise CitationPositionNotFound("所选 Word 段落锚点不存在或不唯一。")
    return int(rows[0]["paragraph_index"])


def _validate_citation_range_continuity(
    page_records: Sequence[Tuple[int, Mapping[str, object]]],
    payloads: Sequence[Mapping[str, object]],
    *, source_type: str, start_index: int, end_index: int,
) -> None:
    if source_type == "pdf" and [pos for pos, _ in page_records] != list(range(start_index, end_index + 1)):
        raise InvalidCitationRange("所选 PDF 范围存在缺页，不能生成连续页码引文。")
    resolutions = [resolve_citation_page(payload) for payload in payloads]
    if len({r.page_source_type for r in resolutions}) > 1:
        raise InvalidCitationRange("所选范围的页码映射来源不一致。")
    if len(resolutions) <= 1 or not all(r.verified for r in resolutions):
        return
    if source_type == "pdf":
        segment_ids = [_optional_text(p.get("segment_id")) for p in payloads]
        if any(sid is None for sid in segment_ids):
            raise InvalidCitationRange("旧索引缺少页码分段标识，重新导入后才能生成跨页引文。")
        if len(set(segment_ids)) > 1:
            raise InvalidCitationRange("所选范围跨越不同页码映射分段。")
    normalized_pages: List[Tuple[str, int]] = []
    for res in resolutions:
        candidate = normalize_page_candidate(res.start)
        if candidate is None:
            raise InvalidCitationRange("所选范围的引用页码序列无法安全验证。")
        style, number, _ = candidate
        normalized_pages.append(("roman" if style.startswith("roman") else "arabic", number))
    if len({family for family, _ in normalized_pages}) > 1:
        raise InvalidCitationRange("所选范围跨越不同引用页码体系。")
    for (_, prev), (_, cur) in zip(normalized_pages, normalized_pages[1:]):
        if cur not in {prev, prev + 1}:
            raise InvalidCitationRange("所选范围的引用页码映射不连续。")


def _pdf_citation_records(
    connection: sqlite3.Connection, source_id: str, start_index: int, end_index: int,
) -> List[Tuple[int, Dict[str, object]]]:
    rows = reads.read_pdf_page_range(connection, source_id, start_index, end_index, MAX_CITATION_RANGE_ITEMS + 1)
    return [
        (pos := int(r["pdf_page_index"]), {**_json_object(r["payload_json"]), "source_type": "pdf", "pdf_page_index": pos})
        for r in rows
    ]


def _word_citation_records(
    connection: sqlite3.Connection, source_id: str, start_index: int, end_index: int,
) -> List[Tuple[int, Dict[str, object]]]:
    rows = reads.read_paragraph_range(connection, source_id, start_index, end_index, MAX_CITATION_RANGE_ITEMS + 1)
    return [(int(r["paragraph_index"]), _merged_word_payload(r)) for r in rows]


def validate_source_id(source_id: object) -> str:
    if not isinstance(source_id, str) or not _SOURCE_ID_PATTERN.fullmatch(source_id):
        raise InvalidSourceId("source_id 只能包含 ASCII 字母、数字、点、下划线和连字符，且长度不超过 128")
    return source_id


def _validate_anchor_id(name: str, value: object) -> str:
    if not isinstance(value, str) or not _ANCHOR_ID_PATTERN.fullmatch(value):
        raise InvalidCitationRange(f"{name} 必须是长度不超过 256 的持久化文献锚点")
    return value


def _parse_pagination_value(name: str, value: object, *, minimum: int, maximum: Optional[int] = None) -> int:
    if isinstance(value, bool):
        raise InvalidPagination(f"{name} 必须是整数")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and _NONNEGATIVE_INTEGER_PATTERN.fullmatch(value):
        parsed = int(value)
    else:
        raise InvalidPagination(f"{name} 必须是非负十进制整数")
    if parsed < minimum:
        raise InvalidPagination(f"{name} 不能小于 {minimum}")
    if maximum is not None and parsed > maximum:
        raise InvalidPagination(f"{name} 不能大于 {maximum}")
    return parsed


def _source_metadata(connection: sqlite3.Connection, source_row: sqlite3.Row) -> Dict[str, object]:
    payload = _json_object(source_row["payload_json"])
    profile = payload.get("pdf_profile") or {}
    volume_row = reads.read_first_volume(connection, source_row["source_file_id"])
    vol_payload = _json_object(volume_row["payload_json"]) if volume_row is not None else {}

    file_name = _first_nonempty(source_row["file_name"], payload.get("file_name"))
    document_title = _first_nonempty(
        payload.get("document_title"), payload.get("title"),
        vol_payload.get("document_title"), vol_payload.get("title"),
    )
    display_title = _first_nonempty(
        payload.get("display_title"),
        volume_row["display_title"] if volume_row is not None else None,
        vol_payload.get("display_title"), document_title, file_name,
    )
    return {
        "source_file_id": str(source_row["source_file_id"]),
        "source_type": str(source_row["source_type"] or "unknown"),
        "file_name": file_name,
        "original_file_name": _first_nonempty(payload.get("original_file_name"), file_name),
        "display_title": display_title,
        "document_title": document_title,
        "parser_label": (
            "原生文本" if profile.get("detected_pdf_type") == "native_text"
            else _first_nonempty(profile.get("parser_label"), profile.get("provider_name"))
        ),
        "volume_number": source_row["volume_number"] if source_row["volume_number"] is not None else payload.get("volume_number"),
        "file_format": _first_nonempty(
            payload.get("file_format"),
            Path(str(file_name)).suffix.lstrip(".").lower() if file_name else None,
        ),
    }


def _page_marker_payload(marker: object) -> Optional[Dict[str, object]]:
    """Serialize a :class:`PageMarker` as the reader's EPUB-style page anchor."""
    if marker is None:
        return None
    printed, physical = getattr(marker, "printed_page", None), getattr(marker, "physical_page", None)
    return None if printed is None and physical is None else {"printed_page": printed, "physical_page": physical}


def _read_window_slice(
    connection: sqlite3.Connection, kind: str, source_id: str, start: int, count: int, pos_col: str,
) -> Tuple[int, List[sqlite3.Row], bool, Optional[int], Optional[int]]:
    summary = reads.read_position_summary(connection, kind, source_id)
    total = int(summary["total"])
    last_position = int(summary["last_position"]) if summary["last_position"] is not None else None
    read_fn = reads.read_pdf_window_rows if kind == "pdf" else reads.read_word_window_rows
    raw_rows = read_fn(connection, source_id, start, count + 1)
    has_more = len(raw_rows) > count
    rows = raw_rows[:count]
    before = int(rows[0][pos_col]) if rows else start
    prev_rows = reads.read_positions_before(connection, kind, source_id, before, count)
    previous_start = int(prev_rows[-1][0]) if prev_rows else None
    return total, rows, has_more, previous_start, last_position


def _shared_item_fields(
    payload: Mapping[str, object], display: PageDisplayResult, resolution: CitationPageResolution,
    citation_catalog: Mapping[str, object], source_type: str, mapping_method: str,
) -> Dict[str, object]:
    return {
        "page_source_type": display.page_source_type,
        "page_display": display.display,
        "page_note": display.note,
        "page_verified": resolution.verified,
        "citation_page_start": resolution.start,
        "citation_page_end": resolution.end,
        "page_mapping_method": mapping_method,
        "page_mapping_confidence": payload.get("page_mapping_confidence"),
        "mapping_confidence_level": _optional_text(payload.get("mapping_confidence_level")),
        "citation_formats": _safe_citation_formats(
            _citation_metadata_for_item(citation_catalog, payload, source_type=source_type),
            _hit_page_from_resolution(resolution, display),
        ),
    }


def _pdf_window(
    connection: sqlite3.Connection, source_id: str, start: int, count: int,
    citation_catalog: Mapping[str, object],
) -> Tuple[int, List[Dict[str, object]], bool, Optional[int], Optional[int]]:
    total, rows, has_more, previous_start, last_position = _read_window_slice(
        connection, "pdf", source_id, start, count, "pdf_page_index",
    )
    decoded = [(row, _json_object(row["payload_json"])) for row in rows]
    export_options = ExportOptions()
    # Profile the whole window at once so running headers/footers are flagged without shifting text_raw offsets.
    decoration_profile = build_page_artifact_profile([p for _, p in decoded], export_options)
    items: List[Dict[str, object]] = []
    for row, payload in decoded:
        page_index = _integer_or_default(row["pdf_page_index"], payload.get("pdf_page_index"), default=0)
        text_raw = str(payload.get("text_raw") or "")
        display_fields = {**payload, "source_type": "pdf", "pdf_page_index": page_index}
        display = build_page_display(display_fields)
        resolution = resolve_citation_page(display_fields)
        pdf_page_id = _optional_text(payload.get("pdf_page_id"))
        method = _optional_text(payload.get("page_mapping_method")) or display.page_source_type
        items.append({
            "item_type": "pdf_page",
            "anchor_id": pdf_page_id,
            "pdf_page_id": pdf_page_id,
            "pdf_page_index": page_index,
            "pdf_page_number_1based": _integer_or_default(payload.get("pdf_page_number_1based"), page_index + 1, default=page_index + 1),
            "pdf_page_label": _optional_text(payload.get("pdf_page_label")),
            "text_raw": text_raw,
            "page_text_hash": _optional_text(payload.get("page_text_hash")) or pdf_page_text_hash(text_raw),
            "is_empty": not bool(text_raw.strip()),
            "decoration_spans": [
                {"start": s, "end": e, "kind": k}
                for s, e, k in iter_decoration_spans(payload, profile=decoration_profile, options=export_options)
            ],
            "page_marker": _page_marker_payload(resolve_page_marker(payload, export_options)),
            **_shared_item_fields(payload, display, resolution, citation_catalog, "pdf", method),
        })
    return total, items, has_more, previous_start, last_position


def _word_window(
    connection: sqlite3.Connection, source_id: str, start: int, count: int,
    citation_catalog: Mapping[str, object],
) -> Tuple[int, List[Dict[str, object]], bool, Optional[int], Optional[int]]:
    total, rows, has_more, previous_start, last_position = _read_window_slice(
        connection, "word", source_id, start, count, "paragraph_index",
    )
    previous_page_key: Optional[Tuple[str, str]] = None
    if rows:
        prev_row = reads.read_paragraph_before(connection, source_id, int(rows[0]["paragraph_index"]))
        if prev_row is not None:
            previous_page_key = _word_page_key(_merged_word_payload(prev_row))

    items: List[Dict[str, object]] = []
    for row in rows:
        payload = _merged_word_payload(row)
        text_raw = str(row["text_raw"] or "")
        display = build_page_display(payload)
        resolution = resolve_citation_page(payload)
        current_page_key = _word_page_key(payload)
        paragraph_id = str(row["paragraph_id"])
        is_page_start = (
            display.page_source_type in _TEXT_PAGE_BREAK_SOURCES
            and current_page_key is not None
            and current_page_key != previous_page_key
        )
        items.append({
            "item_type": "word_paragraph",
            "anchor_id": paragraph_id if is_page_start else None,
            "paragraph_id": paragraph_id,
            "paragraph_index": int(row["paragraph_index"]),
            "text_raw": text_raw,
            "page_text_hash": pdf_page_text_hash(text_raw),
            "document_page_range": display.display if display.page_source_type == "toc_range_bound" else None,
            **_shared_item_fields(payload, display, resolution, citation_catalog, "word", display.page_source_type),
        })
        previous_page_key = current_page_key
    return total, items, has_more, previous_start, last_position


def _next_start(items: List[Dict[str, object]]) -> Optional[int]:
    if not items:
        return None
    last = items[-1]
    pos = last.get("pdf_page_index") if last.get("item_type") == "pdf_page" else last.get("paragraph_index")
    return int(pos) + 1 if pos is not None else None


def _merged_word_payload(row: sqlite3.Row) -> Dict[str, object]:
    payload = _json_object(row["payload_json"])
    payload.update({
        "source_type": "word", "paragraph_id": row["paragraph_id"],
        "volume_id": row["volume_id"], "work_id": row["work_id"],
        "paragraph_index": row["paragraph_index"], "text_raw": row["text_raw"],
        "page_display": row["page_display"], "page_source_type": row["page_source_type"],
    })
    return payload


def _word_page_key(fields: Mapping[str, object]) -> Optional[Tuple[str, str]]:
    label = _first_nonempty(fields.get("original_page_start"), fields.get("page_display"))
    return (str(fields.get("page_source_type") or "unknown"), str(label)) if label else None


def _json_object(value: object) -> Dict[str, object]:
    if not isinstance(value, str):
        return {}
    try:
        decoded = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return dict(decoded) if isinstance(decoded, dict) else {}


def _integer_or_default(*values: object, default: int) -> int:
    for value in values:
        if value is None or isinstance(value, bool):
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return default


def _first_nonempty(*values: object) -> Optional[object]:
    for value in values:
        if value is None:
            continue
        if isinstance(value, str):
            if stripped := value.strip():
                return stripped
            continue
        return value
    return None


def _optional_text(value: object) -> Optional[str]:
    return (str(value).strip() or None) if value is not None else None
