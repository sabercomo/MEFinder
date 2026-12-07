"""Deterministic bibliographic metadata extraction from PDF front matter."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .collection_metadata import infer_collection_metadata
from .journal import (
    JOURNAL_MAX_FALLBACK_PAGES, extract_journal_article, extract_journal_name,
    has_book_only_markers, looks_like_journal_article as looks_like_journal_article,
    normalize_doi as normalize_doi, normalize_issn as normalize_issn,
)
from .marx_engels import (
    marx_engels_collection_metadata as marx_engels_collection_metadata,
    marx_engels_first_edition_metadata as marx_engels_first_edition_metadata,
    marx_engels_second_edition_metadata as marx_engels_second_edition_metadata,
)
from .thesis import extract_thesis_metadata, looks_like_thesis, strip_thesis_author_prefix
from .values import (
    CHINESE_NAME_CHARS, CHINESE_PUBLISHER_SUFFIX, DOCUMENT_TYPES as DOCUMENT_TYPES,
    ENGLISH_NAME_CHARS, INVALID_PLACEHOLDERS as INVALID_PLACEHOLDERS,
    INVALID_PUBLICATION_PLACES, KNOWN_PUBLISHERS,
    MANUAL_LANGUAGE_CODES as MANUAL_LANGUAGE_CODES, METADATA_FIELDS as METADATA_FIELDS,
    MIN_AUTO_CONFIDENCE as MIN_AUTO_CONFIDENCE, MetadataCandidate, PUBLISHER_ALIASES,
    PUBLISHER_PLACES, RESPONSIBILITY_STATUSES as RESPONSIBILITY_STATUSES,
    add_candidate, candidate_group_score, candidate_values_are_compatible,
    canonical_metadata as canonical_metadata, canonicalize_metadata, clean_people,
    clean_publisher, compact_json, compact_value_key, has_suspicious_person_punctuation,
    is_plausible_person_name, is_valid_bibliographic_value as is_valid_bibliographic_value,
    repair_english_title_casing,
)
from ..persistence.bibliographic_metadata_store import (
    metadata_write_transaction, paragraph_payload_rows, source_payload_json,
    volume_payload_rows, work_payload_rows, write_paragraph_payload,
    write_source_payload, write_volume_payload, write_work_payload,
)
from ..persistence.paragraph_payload import paragraph_payload_for_storage

_THESIS_EXCLUDED_FIELDS = (
    "country", "translator", "publish_place", "isbn",
    "journal_name", "volume", "issue", "page_range", "doi", "issn",
)
_ALLOWED_EVIDENCE_SOURCES = frozenset({
    "cnki_lookup", "cnki_search_result", "cnki_citation",
    "google_books", "crossref", "k10plus", "mcp_agent",
})
_ALLOWED_RECORD_URL_PREFIXES = (
    "https://oversea.cnki.net/", "https://books.google.com/",
    "https://play.google.com/", "https://doi.org/",
)
_FIELD_NORMALIZERS = (
    ("doi", normalize_doi, "DOI 格式无效。"),
    ("issn", normalize_issn, "ISSN 格式或校验位无效。"),
)
_OCR_ISBN_TRANS = str.maketrans({"I": "1", "l": "1", "O": "0", "o": "0"})
_ENGLISH_PUBLISHER_CORE = (
    r"(?:The\s+)?[A-Z][A-Za-z0-9&'’.\- ]{1,110}"
    r"(?:University Press|Publishers?|Publishing(?: Group)?|Press|Verlag|International(?:\s*,?\s*Ltd\.?)?)"
)
_EN_TITLE_PUBLISHER_RE = re.compile(rf"^(?P<publisher>{_ENGLISH_PUBLISHER_CORE})$")
_EN_TITLE_NEARBY_RULES = (
    ("publish_place", re.compile(r"^[A-Z][A-Za-z .\-]{1,40}(?:,\s*[A-Z][A-Za-z .\-]{1,40})$"), "english_title_page_place"),
    ("publish_year", re.compile(r"^(?:19|20)\d{2}$"), "english_title_page_year"),
)
_STRONG_BIB_MARKERS = tuple(m.casefold() for m in (
    "ISBN", "图书在版编目", "CIP 数据", "出版发行", "出版者:", "出版者：",
    "版次:", "版次：", "著者:", "著者：", "译者:", "译者：",
    "Copyright", "All rights reserved", "Published by", "Library of Congress",
    "Cataloging-in-Publication", "Cataloguing in Publication", "Identifiers:", "Description:",
))
_NON_BIB_MARKERS = tuple(m.casefold() for m in (
    "Titles in the Series", "Contents", "Acknowledgements", "Acknowledgments",
    "Bibliography", "目录", "总序", "代译序", "中译本序", "前言", "导言",
))
_CHINESE_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_INVALID_EMBEDDED_VALUES = frozenset({"ssreader print.", "hp", "untitled"})
_ISBN_RE = re.compile(
    r"(?:ISBN\s*[:：]?\s*(?:HB|PB|HC|SC|EBOOK|ELECTRONIC)?\s*)?"
    r"(?<!\d)(97[89][0-9XxIlOo\- ]{9,34}|[0-9][0-9XxIlOo\- ]{8,18}[0-9XxIlOo])(?!\d)",
    flags=re.IGNORECASE,
)
_CN_COUNTRY_OPT = r"(?:[\[［【(（〔](?P<country>[^\]］】)）〕]{1,8})[\]］】)）〕]\s*)?"
_CN_COUNTRY_REQ = r"[\[［【(（〔](?P<country>[^\]］】)）〕]{1,8})[\]］】)）〕]\s*"
_CN_AUTHOR_RULES = (
    (re.compile(rf"(?:著者|作者)\s*[:：]\s*{_CN_COUNTRY_OPT}(?P<name>[{CHINESE_NAME_CHARS}][{CHINESE_NAME_CHARS}\s,，、]{{1,48}}?)(?=$|[;；])", re.I), "labelled_chinese_author", 0.98),
    (re.compile(rf"{_CN_COUNTRY_OPT}(?P<name>[{CHINESE_NAME_CHARS}][{CHINESE_NAME_CHARS}\s,，、]{{1,48}}?)\s*(?:[/／]\s*)?著(?=$|[\s,，;；.。/／])", re.I), "chinese_author_role", 0.96),
    (re.compile(rf"^{_CN_COUNTRY_REQ}(?P<name>[{CHINESE_NAME_CHARS}][{CHINESE_NAME_CHARS}\s,，、]{{1,14}}?)\s*撰(?=$|[\s,，;；.。/／])", re.I), "classical_chinese_author_role", 0.98),
    (re.compile(
        rf"(?:^|[,，;；。：《》])"
        rf"(?P<country>先秦|秦|西漢|东汉|東漢|漢|汉|魏|晉|晋|隨|隋|唐|五代|宋|遼|辽|金|元|明|清|民國|民国)"
        rf"(?P<name>[{CHINESE_NAME_CHARS}]{{2,10}}?)(?:[（(][^)）]{{1,32}}[)）])?\s*撰(?=$|[\s,，;；.。])"
    ), "classical_chinese_authorship_prose", 0.95),
)
_CN_TRANSLATOR_RULES = (
    (re.compile(rf"(?:译者|翻译|译校)\s*[:：]\s*(?P<name>[{CHINESE_NAME_CHARS}\s,，、]{{2,50}}?)(?=$|[;；])", re.I), "labelled_chinese_translator", 0.99),
    (re.compile(rf"(?:著|author)\s*[,，;；、/／\s]*(?P<name>[{CHINESE_NAME_CHARS}\s,，、]{{2,50}}?)\s*(?:[/／]\s*)?(?:译校|译)(?=$|[\s,，;；.。])", re.I), "chinese_translator_after_author", 0.98),
    (re.compile(rf"^(?P<name>[{CHINESE_NAME_CHARS}\s,，、]{{2,50}}?)\s*(?:[/／]\s*)?(?:译校|译)(?=$|[\s,，;；.。])", re.I), "chinese_translator_role", 0.96),
)


def _collapse_ws(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _compact_name(value: str) -> str:
    return re.sub(r"[^A-Za-z\u3400-\u9fff·]", "", value)


def _reject(source: str, value: object, reason: str) -> Dict[str, object]:
    return {"source": source, "evidence_text": value, "reason": reason}


def _record_rule(
    result: Dict[str, object], evidence: Dict[str, object], confidence: Dict[str, object],
    field: str, value: object, source: str, evidence_text: object, rule: str, score: float,
) -> None:
    result[field] = value
    evidence[field] = {
        "source": source, "source_page": None, "evidence_text": evidence_text,
        "rule": rule, "confidence": score,
    }
    confidence[field] = score


def _filename_result(
    raw_values: Mapping[str, str], scores: Mapping[str, float], evidence_text: str, rule: str,
) -> Tuple[Dict[str, str], Dict[str, object], Dict[str, float]]:
    values = {f: v for f, v in raw_values.items() if is_valid_bibliographic_value(v)}
    evidence = {
        f: {"source": "file_name", "source_page": None, "evidence_text": evidence_text, "rule": rule, "confidence": scores[f]}
        for f in values
    }
    return values, evidence, {f: scores[f] for f in values}


def invalid_metadata_fields(metadata: Mapping[str, object]) -> List[str]:
    return [
        field for field in METADATA_FIELDS
        if metadata.get(field) not in (None, "") and (
            not is_valid_bibliographic_value(metadata.get(field))
            or (field in {"author", "translator"} and has_suspicious_person_punctuation(metadata.get(field)))
        )
    ]


def _looks_like_pdf_file_label(value: object) -> bool:
    """Return true for an embedded PDF title that is only a file name (e.g. ``K93.pdf``)."""
    text = str(value or "").strip()
    return bool(text and Path(text).name == text and Path(text).suffix.casefold() == ".pdf")


def detect_pdf_bibliographic_metadata(
    path: Path, pages: Sequence[Mapping[str, object]], existing: Optional[Mapping[str, object]] = None,
    *, force: bool = False, scan_pages: int = 20, tail_pages: int = 8,
) -> Dict[str, object]:
    """Detect front-matter metadata while preserving user-maintained values."""
    path = Path(path)
    existing = dict(existing or {})
    if existing.get("metadata_source") == "manual" and not force:
        return canonicalize_metadata(existing)
    result = canonicalize_metadata(existing)
    evidence: Dict[str, object] = dict(existing.get("metadata_evidence") or {})
    confidence: Dict[str, object] = {}
    rejected: Dict[str, object] = {}

    # 仅在旧标题与实际文件名完全相同时去除 Windows 追加的 (1)(1) 副本后缀。
    file_stem = path.stem.strip()
    repaired_file_title = re.sub(r"(?:\s*\(\d+\))+\s*$", "", file_stem).strip()
    if (
        result.get("title") and str(result["title"]).strip() == file_stem
        and repaired_file_title != file_stem and is_valid_bibliographic_value(repaired_file_title)
    ):
        _record_rule(result, evidence, confidence, "title", repaired_file_title, "file_name_repair", path.name, "windows_duplicate_suffix", 0.99)

    collection_defaults, collection_rule = marx_engels_collection_metadata(path.name)
    for field, value in collection_defaults.items():
        if field == "document_type":
            result[field] = value
        else:
            _record_rule(result, evidence, confidence, field, value, "collection_rule", path.name, collection_rule, 1.0)

    if _looks_like_pdf_file_label(result.get("title")):
        rejected["title"] = _reject("existing_metadata", result.get("title"), "pdf_file_name_is_not_a_title")
        if is_valid_bibliographic_value(repaired_file_title):
            _record_rule(result, evidence, confidence, "title", repaired_file_title, "file_name", path.name, "reject_embedded_pdf_file_name", 0.99)
        else:
            result["title"] = None

    # 丢弃导入配置或旧自动识别里的损坏人名（如 "乔纳森?克拉里"），避免挡住干净候选。
    for field in ("author", "translator"):
        val = result.get(field)
        if val and (has_suspicious_person_punctuation(val) or not is_plausible_person_name(str(val))):
            reason = "suspicious_person_punctuation" if has_suspicious_person_punctuation(val) else "artifact_person_name"
            rejected[field] = _reject("existing_metadata", val, reason)
            result[field] = None

    embedded = _embedded_pdf_metadata(path)
    for field in ("title", "author"):
        val = embedded.get(field)
        if field == "title" and _looks_like_pdf_file_label(val):
            rejected[field] = _reject("pdf_metadata", val, "pdf_file_name_is_not_a_title")
            continue
        if field == "author" and has_suspicious_person_punctuation(val):
            rejected[field] = _reject("pdf_metadata", val, "suspicious_person_punctuation")
            continue
        if field == "author" and val and not is_plausible_person_name(str(val)):
            rejected[field] = _reject("pdf_metadata", val, "artifact_author_name")
            continue
        replace_filename_title = (
            field == "title" and val and result.get(field) and path.exists()
            and str(result.get(field)).strip() == file_stem
        )
        if val and (not result.get(field) or replace_filename_title):
            result[field] = val
            evidence[field] = {"source": "pdf_metadata", "source_page": None, "evidence_text": val}
            confidence[field] = 0.72

    indexed_pages: List[Tuple[int, Mapping[str, object]]] = []
    for page in pages:
        try:
            indexed_pages.append((int(page.get("pdf_page_index") or 0), page))
        except (TypeError, ValueError):
            continue
    total_pages = max((idx for idx, _ in indexed_pages), default=-1) + 1
    # 中文书版权页常在书末，除前置页外同时扫描末尾 tail_pages 页。
    tail_start = max(scan_pages, total_pages - tail_pages)
    texts = [
        (idx, text) for idx, page in indexed_pages
        if not (scan_pages <= idx < tail_start) and (text := str(page.get("text_raw") or "").strip())
    ]

    # 学位论文 / 带明确 GB/T 标记的期刊 / 专著前置页三条抽取链路互斥。
    is_thesis = looks_like_thesis(texts)
    has_book_markers = has_book_only_markers(texts)
    is_journal_by_marker = any(idx < 2 and looks_like_journal_article(t) for idx, t in texts)
    conflicts: List[Dict[str, object]] = []
    if is_thesis:
        detected, detected_ev, detected_conf = extract_thesis_metadata(texts)
    elif is_journal_by_marker:
        detected, detected_ev, detected_conf = extract_journal_article(texts, path.stem)
    else:
        detected, detected_ev, detected_conf, conflicts = _extract_from_front_matter(texts)

    # 文件名里的作者/标题/年份对期刊和专著同样有效。
    fn_vals, fn_ev, fn_conf = _extract_explicit_filename_metadata(path.stem)
    for field, value in fn_vals.items():
        if not detected.get(field) or fn_conf[field] > detected_conf.get(field, 0.0):
            detected[field], detected_ev[field], detected_conf[field] = value, fn_ev[field], fn_conf[field]
    fn_translators = _translator_parts_from_filename(path.stem)
    if detected.get("translator") and fn_translators:
        reconciled = _reconcile_fused_people(str(detected["translator"]), fn_translators)
        if reconciled:
            detected["translator"] = reconciled
            detected_ev["translator"] = {
                **dict(detected_ev.get("translator") or {}),
                "rule": "front_matter_with_filename_name_boundaries",
                "filename_boundary_evidence": "，".join(fn_translators),
            }
            detected_conf["translator"] = min(0.99, max(0.96, float(detected_conf.get("translator") or 0.0)))

    for field, value in detected.items():
        cur_ev = evidence.get(field) if isinstance(evidence.get(field), Mapping) else {}
        cur_src = str(cur_ev.get("source") or "")
        cur_val = result.get(field)
        cur_valid = is_valid_bibliographic_value(cur_val)
        # 仅大小写/标点差异视为同一值：保留既有写法，只补证据。
        same_modulo_case = cur_valid and compact_value_key(str(cur_val)) == compact_value_key(str(value))
        if (value == cur_val or same_modulo_case) and not cur_ev:
            evidence[field], confidence[field] = detected_ev[field], detected_conf[field]
            continue
        if same_modulo_case:
            continue
        should_replace = (
            (force and cur_src != "collection_rule")
            or not cur_valid
            or cur_src == "pdf_metadata"
            or (field in {"author", "translator"} and has_suspicious_person_punctuation(cur_val))
            or (cur_src not in {"file_name", "file_name_repair", "collection_rule"} and detected_conf.get(field, 0.0) >= 0.95)
        )
        if is_valid_bibliographic_value(value) and should_replace:
            result[field] = value
            field_ev = dict(detected_ev[field])
            if field in rejected:
                field_ev["rejected_evidence"] = rejected[field]
            evidence[field], confidence[field] = field_ev, detected_conf[field]

    if not result.get("publish_place") and result.get("publisher") in PUBLISHER_PLACES:
        publisher = str(result["publisher"])
        pub_ev = evidence.get("publisher")
        result["publish_place"] = PUBLISHER_PLACES[publisher]
        evidence["publish_place"] = {
            "source": "inferred_from_publisher",
            "source_page": pub_ev.get("source_page") if isinstance(pub_ev, dict) else None,
            "evidence_text": publisher,
            "confidence": "inferred_from_publisher",
        }
        confidence["publish_place"] = 0.62

    # 兜底：无专著版权/CIP 标记且页数不超过阈值的短文归为期刊论文（不改提取路径）。
    is_journal_by_size = not has_book_markers and 0 < total_pages <= JOURNAL_MAX_FALLBACK_PAGES
    if is_thesis:
        result["document_type"] = "thesis"
        for field in _THESIS_EXCLUDED_FIELDS:
            result[field] = None
            evidence.pop(field, None)
        strip_thesis_author_prefix(result, evidence)
    elif is_journal_by_marker or is_journal_by_size:
        result["document_type"] = "journal_article"
    elif result.get("translator"):
        result["document_type"] = "translated_book"
    else:
        result.setdefault("document_type", "book")

    if result.get("document_type") == "journal_article" and not is_thesis and not is_valid_bibliographic_value(result.get("journal_name")):
        journal_name, journal_ev, journal_rule = extract_journal_name(texts)
        if journal_name:
            result["journal_name"] = journal_name
            evidence["journal_name"] = {"source": "masthead", "source_page": 1, "evidence_text": journal_ev, "rule": journal_rule}
            confidence["journal_name"] = 0.82 if journal_rule == "masthead_suffix_line" else 0.9

    if result.get("document_type") in {"book", "translated_book"} and not is_valid_bibliographic_value(result.get("author")):
        collection = infer_collection_metadata(result.get("title"), path.stem)
        if collection.get("author"):
            result["responsibility_status"] = "present"
            _record_rule(result, evidence, confidence, "author", collection["author"], "collection_title_rule", result.get("title") or path.name, "personal_collection_creator", 0.93)

    missing = metadata_missing_fields(result)
    invalid = invalid_metadata_fields(result)
    if invalid:
        status = "recognition_failed"
        conflicts.extend({"field": field, "reason": "invalid_value"} for field in invalid)
    elif conflicts:
        status = "needs_review"
    elif missing:
        status = "partial" if any(result.get(field) for field in METADATA_FIELDS) else "missing"
    else:
        status = "complete"
    result.update({
        "metadata_status": status,
        "metadata_source": "automatic_recognition",
        "metadata_confidence": round(sum(confidence.values()) / len(confidence), 4) if confidence else 0.0,
        "metadata_evidence": evidence,
        "metadata_conflicts": conflicts,
        "metadata_missing_fields": missing,
    })
    return result


def metadata_missing_fields(metadata: Mapping[str, object]) -> List[str]:
    doc_type = str(metadata.get("document_type") or "")
    if doc_type == "thesis":
        required = ["author", "title", "publisher", "publish_year"]
    elif doc_type == "journal_article":
        required = ["author", "title", "journal_name", "publish_year", "issue"]
    else:
        required = ["author", "title", "publisher", "publish_place", "publish_year"]
        if doc_type == "translated_book":
            required.insert(2, "translator")
    return [
        field for field in required
        if not (field == "author" and responsibility_is_absent_or_unknown(metadata))
        and not is_valid_bibliographic_value(metadata.get(field))
    ]


def responsibility_is_absent_or_unknown(metadata: Mapping[str, object]) -> bool:
    return str(metadata.get("responsibility_status") or "").strip().lower() in {"none", "unknown"}


def manual_metadata(payload: Mapping[str, object], previous: Optional[Mapping[str, object]] = None) -> Dict[str, object]:
    previous_metadata = canonicalize_metadata(previous or {})
    result = dict(previous_metadata)
    invalid = invalid_metadata_fields(payload)
    if invalid:
        raise ValueError("以下书目字段包含无效问号或不可用文本：" + "、".join(invalid))
    normalizers = {field: (fn, msg) for field, fn, msg in _FIELD_NORMALIZERS}
    for field in METADATA_FIELDS:
        value = str(payload.get(field) or "").strip()
        if value and field in normalizers:
            fn, error_msg = normalizers[field]
            normalized = fn(value)
            if not normalized:
                raise ValueError(error_msg)
            value = normalized
        result[field] = value or None
    requested_type = str(payload.get("document_type") or "").strip()
    if requested_type in DOCUMENT_TYPES:
        result["document_type"] = requested_type
    elif requested_type:
        raise ValueError(f"未知文献类型：{requested_type}")
    else:
        result["document_type"] = "translated_book" if result.get("translator") else "book"
    if "language" in payload:
        requested_language = str(payload.get("language") or "").strip()
        if requested_language:
            if requested_language not in MANUAL_LANGUAGE_CODES:
                raise ValueError(f"未知语言代码：{requested_language}")
            result["language_code_manual"] = requested_language
        else:
            result.pop("language_code_manual", None)
    requested_resp = str(payload.get("responsibility_status") or "").strip().lower()
    if requested_resp:
        if requested_resp not in RESPONSIBILITY_STATUSES:
            raise ValueError("未知责任者状态")
        result["responsibility_status"] = requested_resp
    elif result.get("author"):
        result["responsibility_status"] = "present"
    if result["document_type"] == "thesis":
        for field in _THESIS_EXCLUDED_FIELDS:
            result[field] = None
    missing = metadata_missing_fields(result)
    result.update({
        "metadata_status": "complete" if not missing else "partial",
        "metadata_source": "manual",
        "metadata_confidence": 1.0,
        "metadata_missing_fields": missing,
    })
    # 人工改动的字段清除过期自动证据；允许用户确认的受信任外部候选附带同值证据。
    evidence = dict(previous_metadata.get("metadata_evidence") or {})
    for field in METADATA_FIELDS:
        if result.get(field) != previous_metadata.get(field):
            evidence.pop(field, None)
    supplied = payload.get("metadata_evidence")
    if isinstance(supplied, Mapping):
        for field, raw_item in supplied.items():
            if field not in METADATA_FIELDS or not isinstance(raw_item, Mapping):
                continue
            source = str(raw_item.get("source") or "")
            value = str(raw_item.get("value") or "").strip()
            if source not in _ALLOWED_EVIDENCE_SOURCES or not value or value != str(result.get(field) or "").strip():
                continue
            source_page = raw_item.get("source_page") if source == "mcp_agent" else None
            item: Dict[str, object] = {
                "source": source,
                "source_page": str(source_page)[:40] if source_page else None,
                "evidence_text": str(raw_item.get("evidence_text") or value)[:500],
                "value": value,
            }
            record_url = str(raw_item.get("record_url") or "").strip()
            if record_url.startswith(_ALLOWED_RECORD_URL_PREFIXES):
                item["record_url"] = record_url[:4096]
            evidence[field] = item
    result["metadata_evidence"] = evidence
    return result


def update_metadata_in_database(database_path: Path, source_file_id: str, metadata: Mapping[str, object]) -> Dict[str, int]:
    """Update one document's catalog/search metadata without rebuilding text indexes."""
    canonical = canonicalize_metadata(metadata)
    counts = {"sources": 0, "volumes": 0, "works": 0, "paragraphs": 0}
    with metadata_write_transaction(database_path) as connection:
        source_json = source_payload_json(connection, source_file_id)
        if source_json is None:
            raise ValueError("文献不存在。")
        source = json.loads(source_json)
        source["bibliographic_metadata"] = canonical
        for key, value in canonical.items():
            if value not in (None, ""):
                source[key] = value
            elif key in METADATA_FIELDS:
                source.pop(key, None)
        write_source_payload(connection, source_file_id, compact_json(source))
        counts["sources"] = 1

        title = str(canonical.get("title") or source.get("display_title") or "")
        author, year = canonical.get("author"), canonical.get("publish_year")
        for row_id, payload_json in volume_payload_rows(connection, source_file_id):
            volume = json.loads(payload_json)
            if title:
                volume["display_title"] = title
            write_volume_payload(connection, row_id, title or volume.get("display_title"), compact_json(volume))
            counts["volumes"] += 1
        for row_id, payload_json in work_payload_rows(connection, source_file_id):
            work = json.loads(payload_json)
            if title:
                work["title"] = work["document_title"] = title
            work["author_label"], work["date_label"] = author, year
            write_work_payload(connection, row_id, title or work.get("title"), compact_json(work))
            counts["works"] += 1
        for paragraph_id, payload_json in paragraph_payload_rows(connection, source_file_id):
            paragraph = json.loads(payload_json)
            if title:
                paragraph["document_title"] = paragraph["work_title"] = paragraph["volume_display"] = title
            paragraph["author_label"] = author
            write_paragraph_payload(connection, paragraph_id, compact_json(paragraph_payload_for_storage(paragraph)))
            counts["paragraphs"] += 1
    return counts


def _extract_explicit_filename_metadata(
    file_stem: str,
) -> Tuple[Dict[str, str], Dict[str, object], Dict[str, float]]:
    """Read explicit Chinese author/translator roles from a descriptive filename."""
    normalized = unicodedata.normalize("NFKC", str(file_stem or ""))

    # Zotero/CNKI 导出命名："作者 - 年份 - 标题"
    zotero = re.fullmatch(r"\s*(?P<author>[^-]{1,40}?)\s*-\s*(?P<year>(?:19|20)\d{2})\s*-\s*(?P<title>.{4,})\s*", normalized)
    if zotero and is_plausible_person_name(zotero.group("author")):
        return _filename_result(
            {"author": clean_people(zotero.group("author")), "publish_year": zotero.group("year"), "title": zotero.group("title").strip().replace(":", "：")},
            {"author": 0.97, "publish_year": 0.96, "title": 0.97},
            normalized, "zotero_filename_pattern",
        )

    match = re.search(
        rf"\(\s*(?:\((?P<country>[^()]{{1,8}})\)\s*)?"
        rf"(?P<author>[{CHINESE_NAME_CHARS}\s]{{2,30}}?)\s*著\s*"
        rf"(?P<translator>[{CHINESE_NAME_CHARS}\s,，、;；]{{2,60}}?)\s*译\s*\)",
        normalized,
    )
    if not match:
        # 知网导出命名："篇名_作者"（仅当末段像人名时采用，置信度高于期刊报头噪声）。
        cnki = re.fullmatch(r"\s*(?P<title>.+?)\s*_\s*(?P<author>[^_]{2,20})\s*", normalized)
        if cnki and is_plausible_person_name(cnki.group("author")):
            return _filename_result(
                {"title": cnki.group("title").strip().replace("_", "").replace(":", "："), "author": clean_people(cnki.group("author"))},
                {"title": 0.95, "author": 0.95},
                normalized, "cnki_underscore_filename",
            )
        return {}, {}, {}

    title = re.sub(r"^\s*\[[^\]]{1,30}\]\s*", "", normalized[: match.start()].strip())
    title = re.sub(r"\s*第\s*\d+\s*版(?:\s*第\s*\d+\s*次印刷)?\s*$", "", title).strip().replace(":", "：")
    title = re.sub(r"\(([\u3400-\u9fff]{2,})\)", r"（\1）", title)
    values = {"title": title, "author": clean_people(match.group("author")), "translator": clean_people(match.group("translator"))}
    if match.group("country"):
        values["country"] = match.group("country").strip()
    return _filename_result(values, {"title": 0.94, "author": 0.98, "country": 0.99, "translator": 0.98}, match.group(0), "explicit_filename_responsibility")


def _extract_chinese_cip_statement(text: str, page_idx: int, candidates: Dict[str, List[MetadataCandidate]]) -> None:
    """Extract one Chinese CIP responsibility and publication statement as a unit."""
    flat = _collapse_ws(text)
    marker = re.search(r"图书在版编目\s*[（(]?\s*CIP\s*[)）]?\s*数据", flat, flags=re.IGNORECASE)
    if not marker:
        return
    # 分隔斜杠后不接数字，避免误切《24/7》这类题名。
    statement = re.search(
        rf"(?P<title>.{{2,130}}?)\s*[/／](?!\d)\s*(?P<responsibility>.{{2,110}}?)\s*"
        rf"(?:[.。．]\s*)?(?:[—–―一\-]{{1,2}}\s*)?"
        rf"(?P<place>[\u3400-\u9fff]{{2,8}})\s*[:：]\s*"
        rf"(?P<publisher>[\u3400-\u9fff·\s]{{2,45}}?{CHINESE_PUBLISHER_SUFFIX})"
        rf"\s*[,，]\s*(?P<year>(?:19|20)\d{{2}})",
        flat[marker.end() : marker.end() + 520],
    )
    if not statement:
        return
    ev = statement.group(0).strip()
    add_candidate(candidates, "title", _clean_cip_title(statement.group("title")), page_idx, ev, 0.995, "chinese_cip_statement")
    responsibility = statement.group("responsibility").strip()
    if not any(responsibility in line for line in text.splitlines()):
        _extract_chinese_people(responsibility, page_idx, candidates)
    add_candidate(candidates, "publish_place", statement.group("place"), page_idx, ev, 0.995, "chinese_cip_statement")
    add_candidate(candidates, "publisher", re.sub(r"\s+", "", clean_publisher(statement.group("publisher"))), page_idx, ev, 0.995, "chinese_cip_statement")
    add_candidate(candidates, "publish_year", statement.group("year"), page_idx, ev, 0.995, "chinese_cip_statement")


def _extract_latest_chinese_edition(text: str, page_idx: int, candidates: Dict[str, List[MetadataCandidate]]) -> None:
    editions = [
        (edition, int(m.group("year")), m.group(0))
        for m in re.finditer(r"(?P<year>(?:19|20)\d{2})\s*年[^。\n]{0,36}?第\s*(?P<edition>\d+|[一二三四五六七八九十]+)\s*版", text)
        if (edition := _small_chinese_number(m.group("edition"))) is not None
    ]
    if editions:
        _, year, ev = max(editions, key=lambda item: (item[0], item[1]))
        add_candidate(candidates, "publish_year", str(year), page_idx, ev, 0.995, "latest_chinese_edition_statement")


def _small_chinese_number(value: str) -> Optional[int]:
    if value.isdigit():
        return int(value)
    if value == "十":
        return 10
    if "十" in value:
        left, right = value.split("十", 1)
        return _CHINESE_DIGITS.get(left, 1) * 10 + _CHINESE_DIGITS.get(right, 0)
    return _CHINESE_DIGITS.get(value)


def _clean_cip_title(value: str) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip(" ,，.。．:：")
    text = re.sub(r"[.．]\s*(?=第\s*\d+\s*卷)", " ", text)
    text = re.sub(r"(第\s*\d+\s*卷)\s*[,，]\s*", r"\1：", text, count=1)
    text = re.sub(r"第\s*(\d+)\s*卷", r"第\1卷", text)
    if re.search(r"[\u3400-\u9fff]", text):
        text = text.replace(":", "：")
    return _collapse_ws(text)


def _extract_from_front_matter(
    texts: Sequence[Tuple[int, str]],
) -> Tuple[Dict[str, str], Dict[str, object], Dict[str, float], List[Dict[str, object]]]:
    candidates: Dict[str, List[MetadataCandidate]] = {field: [] for field in METADATA_FIELDS}
    for page_idx, text in texts:
        normalized = unicodedata.normalize("NFKC", text).replace("•", "·").replace("・", "·").replace("‧", "·")
        if not _is_bibliographic_page(page_idx, normalized):
            continue
        _extract_chinese_cip_statement(normalized, page_idx, candidates)
        _extract_latest_chinese_edition(normalized, page_idx, candidates)
        lines = [cleaned for raw in normalized.splitlines() if (cleaned := _collapse_ws(raw))]
        role_conf = 0.84 if re.search(r"[\u3400-\u9fff]", normalized) else 0.98
        for i, line in enumerate(lines):
            # 含书名号或“年版”的行属于引文/脚注；仅保留古籍出版说明里的“撰”责任句。
            if "《" in line or "》" in line or "年版" in line:
                if "撰" in line:
                    _extract_chinese_people(line, page_idx, candidates)
                continue
            cjk_line = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", line)
            cjk_lower = cjk_line.casefold()
            windows = [line, f"{line} {lines[i + 1]}"] if i + 1 < len(lines) else [line]

            for publisher in KNOWN_PUBLISHERS:
                if publisher in cjk_line:
                    add_candidate(candidates, "publisher", publisher, page_idx, cjk_line, 0.9, "known_publisher")
            for alias, publisher in PUBLISHER_ALIASES.items():
                if alias.casefold() in cjk_lower:
                    add_candidate(candidates, "publisher", publisher, page_idx, line, 0.99, "publisher_alias")

            # 双行窗口兼容跨行 ISBN 标签与被 OCR 打散的 978 号码。
            for isbn_text in windows:
                label_pos = isbn_text.casefold().find("isbn")
                if label_pos < 0:
                    continue
                for isbn in _ISBN_RE.finditer(isbn_text):
                    if isbn.start(1) < label_pos:
                        continue
                    raw_isbn = isbn.group(1).translate(_OCR_ISBN_TRANS)
                    if len(re.sub(r"[^0-9Xx]", "", raw_isbn)) not in {10, 13}:
                        continue
                    lead = isbn_text[max(0, isbn.start() - 14) : isbn.start()]
                    trail = isbn_text[isbn.end() : min(len(isbn_text), isbn.end() + 30)]
                    if re.search(r"ebook|electronic|电子", trail, re.I):
                        isbn_conf, isbn_rule = 0.78, "isbn_electronic"
                    elif re.search(r"\b(?:HB|HC)\b", lead, re.I) or re.search(r"\b(?:cloth|print)\b|精装", trail, re.I):
                        isbn_conf, isbn_rule = 0.99, "isbn_print_edition"
                    else:
                        isbn_conf, isbn_rule = 0.96, "isbn_label"
                    add_candidate(candidates, "isbn", re.sub(r"\s+", "", raw_isbn).rstrip("-"), page_idx, isbn_text, isbn_conf, isbn_rule)

            _extract_chinese_people(line, page_idx, candidates)
            for window in windows:
                _extract_english_people(window, page_idx, candidates, role_confidence=role_conf)

            if explicit_place := re.search(r"(?:出版地|出版地点)\s*[:：]\s*([\u4e00-\u9fff]{2,8})", cjk_line):
                add_candidate(candidates, "publish_place", explicit_place.group(1), page_idx, cjk_line, 0.97, "explicit_publication_place")

            city_pub = re.search(rf"(?P<place>[\u3400-\u9fff]{{2,10}})\s*[:：]\s*(?P<publisher>[\u3400-\u9fff·]{{2,40}}?{CHINESE_PUBLISHER_SUFFIX})", cjk_line)
            if city_pub and city_pub.group("place") not in INVALID_PUBLICATION_PLACES:
                add_candidate(candidates, "publish_place", city_pub.group("place"), page_idx, cjk_line, 0.99, "chinese_catalog_statement")
                add_candidate(candidates, "publisher", clean_publisher(city_pub.group("publisher")), page_idx, cjk_line, 0.99, "chinese_catalog_statement")
            if labelled_pub := re.search(rf"(?:出版发行|出版者|出版社)(?:\s*[:：]\s*|\s+)(?P<publisher>[\u3400-\u9fff·]{{2,40}}?{CHINESE_PUBLISHER_SUFFIX})", cjk_line):
                add_candidate(candidates, "publisher", clean_publisher(labelled_pub.group("publisher")), page_idx, cjk_line, 0.97, "labelled_chinese_publisher")
            if standalone_pub := re.fullmatch(rf"(?P<publisher>[\u3400-\u9fff·]{{2,40}}?{CHINESE_PUBLISHER_SUFFIX})(?:出版|發行|发行)?", cjk_line):
                add_candidate(candidates, "publisher", clean_publisher(standalone_pub.group("publisher")), page_idx, cjk_line, 0.98, "standalone_chinese_publisher")
            for generic_pub in re.finditer(rf"([\u3400-\u9fff·]{{2,40}}?{CHINESE_PUBLISHER_SUFFIX})", cjk_line):
                add_candidate(candidates, "publisher", clean_publisher(generic_pub.group(1)), page_idx, cjk_line, 0.86, "generic_chinese_publisher")

            year = re.search(r"((?:19|20)\d{2})\s*年(?:\s*\d{1,2}\s*月)?(?:\s*第\s*[一二三四五六七八九十\d]+\s*版)?", line)
            if year and ("出版" in line or "版" in line or "发行" in line):
                if "英译本" in line or "原版" in line or "原著" in line or ("据" in line and "译" in line) or ("版" in line and "译" in line):
                    rule, year_conf = "source_edition_year", 0.62
                elif re.search(r"(?:^|[：:])\s*(?:版次|出版时间|出版日期|出版发行)", line):
                    rule, year_conf = "chinese_edition_statement", 0.99
                elif re.search(r"第\s*[一二三四五六七八九十\d]+\s*版", line):
                    rule, year_conf = "chinese_edition_statement", 0.98
                elif "图书在版编目" in line or city_pub:
                    rule, year_conf = "chinese_catalog_year", 0.98
                elif "译者注" in line or re.search(r"第\s*\d+\s*页", line):
                    rule, year_conf = "referenced_publication_year", 0.68
                else:
                    rule, year_conf = "chinese_publication_year", 0.91
                add_candidate(candidates, "publish_year", year.group(1), page_idx, line, year_conf, rule)

            for window in windows:
                _extract_english_publication_statement(window, page_idx, candidates)
        _extract_english_title_page(lines, page_idx, candidates)

    detected: Dict[str, str] = {}
    evidence: Dict[str, object] = {}
    confidence: Dict[str, float] = {}
    conflicts: List[Dict[str, object]] = []
    for field, items in candidates.items():
        if not items:
            continue
        by_value: Dict[str, List[MetadataCandidate]] = {}
        for item in items:
            by_value.setdefault(item.value, []).append(item)
        ranked = sorted(
            by_value.items(),
            key=lambda pair: (-candidate_group_score(pair[1]), -len(pair[1]), min(it.page_idx for it in pair[1])),
        )
        value, support = ranked[0]
        top_score = candidate_group_score(support)
        if top_score < MIN_AUTO_CONFIDENCE.get(field, 0.88):
            continue
        best = max(support, key=lambda it: it.confidence)
        capped = min(0.99, top_score)
        detected[field] = value
        evidence[field] = {
            "source": "front_matter_text", "source_page": best.page_idx + 1,
            "evidence_text": best.evidence_text, "rule": best.rule,
            "confidence": round(capped, 4), "support_count": len(support),
        }
        confidence[field] = capped
        if len(ranked) > 1:
            second_val, second_support = ranked[1]
            if top_score - candidate_group_score(second_support) < 0.015 and not candidate_values_are_compatible(value, second_val):
                conflicts.append({"field": field, "values": [value, second_val]})

    if detected.get("title") and isinstance(evidence.get("title"), dict) and evidence["title"].get("rule") == "english_catalog_title":
        repaired = repair_english_title_casing(str(detected["title"]), texts)
        if repaired and repaired != detected["title"]:
            detected["title"] = repaired
            evidence["title"]["rule"] = "english_catalog_title_with_title_page_casing"
    return detected, evidence, confidence, conflicts


def _is_bibliographic_page(page_idx: int, text: str) -> bool:
    lowered = text.casefold()
    if any(marker in lowered for marker in _STRONG_BIB_MARKERS):
        return True
    if any(marker in lowered for marker in _NON_BIB_MARKERS):
        return False
    return page_idx < 8


def _translator_parts_from_filename(file_stem: str) -> List[str]:
    match = re.search(rf"著\s*(?P<names>[{CHINESE_NAME_CHARS}\s,，、;；]{{3,60}}?)\s*译", unicodedata.normalize("NFKC", file_stem))
    if not match:
        return []
    parts = [
        cleaned for raw in re.split(r"[,，、;；]+", match.group("names"))
        if re.fullmatch(r"[\u3400-\u9fff·]{2,8}", cleaned := re.sub(r"\s+", "", raw).strip(" ,，、;；()（）[]［］"))
    ]
    return parts if len(parts) >= 2 else []


def _reconcile_fused_people(ocr_value: str, filename_parts: Sequence[str]) -> Optional[str]:
    ocr_compact = _compact_name(ocr_value)
    if not ocr_compact or "，" in ocr_value or "、" in ocr_value:
        return None
    file_parts = [_compact_name(part) for part in filename_parts]
    if not file_parts or sum(len(p) for p in file_parts) != len(ocr_compact):
        return None
    slices: List[str] = []
    offset = differences = 0
    for file_part in file_parts:
        ocr_part = ocr_compact[offset : offset + len(file_part)]
        differences += sum(left != right for left, right in zip(ocr_part, file_part))
        slices.append(ocr_part)
        offset += len(file_part)
    return "，".join(slices) if differences <= max(1, len(ocr_compact) // 6) else None


def _extract_chinese_people(line: str, page_idx: int, candidates: Dict[str, List[MetadataCandidate]]) -> None:
    for pattern, rule, score in _CN_AUTHOR_RULES:
        if match := pattern.search(line):
            add_candidate(candidates, "author", clean_people(match.group("name")), page_idx, line, score, rule)
            if country := match.groupdict().get("country"):
                add_candidate(candidates, "country", country.strip(), page_idx, line, score, rule)
    for pattern, rule, score in _CN_TRANSLATOR_RULES:
        if match := pattern.search(line):
            add_candidate(candidates, "translator", clean_people(match.group("name")), page_idx, line, score, rule)


def _extract_english_people(
    text: str, page_idx: int, candidates: Dict[str, List[MetadataCandidate]], *, role_confidence: float,
) -> None:
    if m := re.search(rf"\btranslated\s+by\s+(?P<name>[{ENGLISH_NAME_CHARS}]{{2,80}}?)(?=$|[;|])", text, re.I):
        add_candidate(candidates, "translator", clean_people(m.group("name")), page_idx, text, role_confidence, "english_translated_by")
    if m := re.search(
        r"\bNames?\s*:\s*(?P<last>[A-Z][A-Za-zÀ-ÖØ-öø-ÿĀ-ž'’.\- ]+),\s*"
        r"(?P<first>[A-Z][A-Za-zÀ-ÖØ-öø-ÿĀ-ž'’.\- ]+?)(?:,\s*\d{4}[^,|]*?)?\s*,?\s*author\b",
        text, re.I,
    ):
        add_candidate(candidates, "author", f"{m.group('first').strip()} {m.group('last').strip()}", page_idx, text, 0.99, "english_catalog_author")
    # LoC CIP 分隔符两侧带空格（" / "），避免误切 24/7 这类题名。
    if m := re.search(r"\bTitle\s*:\s*(?P<title>.+?)\s+/\s+", text, re.I):
        title = re.sub(r"\s+([:;,.])", r"\1", m.group("title")).strip(" .")
        add_candidate(candidates, "title", title, page_idx, text, 0.98, "english_catalog_title")


def _extract_english_publication_statement(text: str, page_idx: int, candidates: Dict[str, List[MetadataCandidate]]) -> None:
    if m := re.search(r"\bPublished\s+by\s+(?P<publisher>[A-Z][A-Za-z0-9&'’.,\- ]{2,120}?)(?=$|\s+\d{1,6}\s+[A-Z])", text, re.I):
        add_candidate(candidates, "publisher", clean_publisher(_collapse_ws(m.group("publisher")).rstrip(" .,")), page_idx, text, 0.98, "english_published_by")
    if m := re.search(r"(?:Copyright\s*(?:©|\(c\))?|©)\s*(?P<year>(?:19|20)\d{2})\b", text, re.I):
        add_candidate(candidates, "publish_year", m.group("year"), page_idx, text, 0.99, "english_copyright_year")
    statement = re.search(
        rf"(?P<place>[A-Z][A-Za-z .\-]{{1,48}}(?:\s*[;,]\s*[A-Z][A-Za-z .\-]{{1,48}}){{0,2}})\s*:\s*"
        rf"(?P<publisher>{_ENGLISH_PUBLISHER_CORE})\s*,\s*(?P<bracket>\[)?(?P<year>(?:19|20)\d{{2}})\]?",
        text,
    )
    if not statement:
        return
    # 多个出版地（London ; New York）只取第一个；方括号年份（[2018]）置信度低于版权行 ©。
    first_place = re.split(r"\s*[;]\s*", _collapse_ws(statement.group("place")))[0].strip()
    add_candidate(candidates, "publish_place", first_place, page_idx, text, 0.92, "english_catalog_statement")
    add_candidate(candidates, "publisher", clean_publisher(_collapse_ws(statement.group("publisher"))), page_idx, text, 0.99, "english_catalog_statement")
    add_candidate(candidates, "publish_year", statement.group("year"), page_idx, text, 0.9 if statement.group("bracket") else 0.98, "english_catalog_statement")


def _extract_english_title_page(lines: Sequence[str], page_idx: int, candidates: Dict[str, List[MetadataCandidate]]) -> None:
    for index, line in enumerate(lines):
        pub_text = line
        pub_match = _EN_TITLE_PUBLISHER_RE.match(pub_text)
        if not pub_match and index + 1 < len(lines):
            pub_text = f"{line} {lines[index + 1]}"
            pub_match = _EN_TITLE_PUBLISHER_RE.match(pub_text)
        if not pub_match:
            continue
        add_candidate(candidates, "publisher", clean_publisher(_collapse_ws(pub_match.group("publisher"))), page_idx, pub_text, 0.94, "english_title_page_publisher")
        nearby = lines[index + 1 : index + 7]
        for field, pattern, rule in _EN_TITLE_NEARBY_RULES:
            if hit := next((ln for ln in nearby if pattern.match(ln)), None):
                add_candidate(candidates, field, hit, page_idx, hit, 0.95, rule)


def _embedded_pdf_metadata(path: Path) -> Dict[str, str]:
    try:
        import fitz  # type: ignore
        document = fitz.open(str(path))
    except Exception:
        return {}
    try:
        raw = document.metadata or {}
    finally:
        document.close()
    return {
        field: value for field in ("title", "author")
        if (value := _collapse_ws(str(raw.get(field) or ""))) and value.lower() not in _INVALID_EMBEDDED_VALUES
    }
