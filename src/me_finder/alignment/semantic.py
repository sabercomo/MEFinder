"""Cross-language embeddings, body-region inference, and monotonic semantic DP."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Dict, List, Protocol, Sequence, Tuple, TypeVar

if TYPE_CHECKING:
    import numpy as np

from .anchor_validation import drop_false_friend_anchors
from .anchors import (
    AnchorExtractorRegistry, CONTEXT_GATED_ANCHOR_PREFIXES,
    DEFAULT_ANCHOR_EXTRACTOR_REGISTRY, HeadingAnchor, MAX_ANCHOR_CORRIDOR_RATIO,
)
from .embedding_models import (
    AlignmentThresholds, DEFAULT_EMBEDDING_MODEL_ID, EmbeddingModelConfig,
    embedding_model_config,
)
from .embedding_runtime import (
    SemanticAlignmentCancelled, begin_embedding_run, embedding_cancel_requested,
    embedding_thread_count,
)
from .segment_quality import demote_noise_carried_links, demote_note_block_links
from .structure import (
    CHINESE_HEADING, ENDNOTES_HEADING, EXPLICIT_TRANSLATOR_NOTE, INLINE_NOTE_MARKER,
    MAX_HEADING_NUMBER, NumberedNoteBlock, TOC_LEADER, chinese_number,
    collected_note_blocks, heading_lines, latin_toc_titles, normalized_heading_title,
)

_T = TypeVar("_T")

EMBEDDING_RUNTIME_VERSION = "fastembed-0.8.0-mean-pooling"
_DEFAULT_THRESHOLDS = embedding_model_config(DEFAULT_EMBEDDING_MODEL_ID).thresholds
LOW_CONFIDENCE_THRESHOLD = _DEFAULT_THRESHOLDS.low
NOTE_BLOCK_CONFIDENCE_THRESHOLD = _DEFAULT_THRESHOLDS.note_block
NOTE_CANDIDATE_MARGIN = _DEFAULT_THRESHOLDS.margin
SEMANTIC_ALIGNMENT_VERSION = "20"
ALIGNMENT_REGION_VERSION = "3"
_MAX_PARAGRAPH_NUMBER = 9999
_MIN_STRUCTURAL_NOTE_CHAIN = 3
_MAX_INLINE_NOTE_WINDOW = 24
_SEARCH_BAND = 96
# Shared-token false-friend soft anchors (issue #18); see reports/d-anchor-acceptance-2026-09-07.md.
_ANCHOR_DISPLACEMENT_LIMIT = 50
_ANCHOR_BETTER_ALT_MARGIN = 0.05
_TRANSITIONS: Tuple[Tuple[int, int, float], ...] = (
    (1, 1, 0.0), (1, 2, 0.15), (2, 1, 0.15), (2, 2, 0.25),
    (1, 3, 0.35), (3, 1, 0.35), (2, 3, 0.45), (3, 2, 0.45),
    (3, 3, 0.55), (1, 0, 2.2), (0, 1, 2.2),
)
DECIMAL_SECTION = re.compile(r"^(\d{1,2})\.\s*(\d{1,2})\.?\s+(\D.*)$")
_OCR_DIGIT_CHARACTERS = "0-9IlOoSs"
_OCR_DIGIT_TRANS = str.maketrans({"I": "1", "l": "1", "O": "0", "o": "0", "S": "5", "s": "5"})
_OCR_NUMBER_TOKEN = rf"[{_OCR_DIGIT_CHARACTERS}](?:\s*[{_OCR_DIGIT_CHARACTERS}]){{0,4}}"
_CHINESE_PARAGRAPH_TOKEN = (
    rf"[零〇一二两三四五六七八九十百{_OCR_DIGIT_CHARACTERS}]"
    rf"(?:\s*[零〇一二两三四五六七八九十百{_OCR_DIGIT_CHARACTERS}]){{0,4}}"
)
_SECTION_SIGN_HEADING = re.compile(rf"^\s*§+\s*({_OCR_NUMBER_TOKEN})(?=$|[\s.:：。—–-])")
_CHINESE_PARAGRAPH_HEADING = re.compile(rf"^\s*第\s*({_CHINESE_PARAGRAPH_TOKEN})\s*节(?=$|[\s.:：。—–-])")
_AUTHOR_PREFACE_HEADING = re.compile(
    r"^(?:author(?:'s|’s)?\s+preface|preface|préface|avant-propos|vorwort|作者序|前言|序言)$",
    re.IGNORECASE,
)
# An author's Introduction opens the body (unlike 导读 / preface / foreword).
INTRODUCTION_HEADING = re.compile(
    r"^\s*(?:导论|導論|导言|導言|绪论|緒論|绪言|緒言|引言|introduction)(?=$|[\s：:.。，,—–-])",
    re.IGNORECASE,
)
_CHINESE_NUMERAL_CHARS = frozenset("零〇一二两三四五六七八九十百")
_ANCHOR_SORT_KEY = lambda item: (item.source_index, item.target_index, item.key)  # noqa: E731
LOGGER = logging.getLogger(__name__)


class SemanticAlignmentError(RuntimeError):
    pass


@dataclass(frozen=True)
class SemanticLink:
    source_start: int
    source_end: int
    target_start: int
    target_end: int
    cost: float
    confidence: float
    review_status: str
    anchor_key: str = ""


@dataclass(frozen=True)
class _NumberedHeading:
    index: int
    number: int
    body_weight: int


@dataclass(frozen=True)
class _InlineNoteCandidate:
    chapter_number: int
    note_number: int
    start: int


class EmbeddingProvider(Protocol):
    def __call__(self, texts: Sequence[str], cache_dir: Path) -> np.ndarray: ...


@dataclass(frozen=True)
class FastEmbedEmbeddingProvider:
    model: EmbeddingModelConfig
    local_files_only: bool = True
    progress_callback: Callable[[dict], None] | None = None

    def __call__(self, texts: Sequence[str], cache_dir: Path) -> np.ndarray:
        import numpy as np
        import onnxruntime
        from fastembed import TextEmbedding

        # Disable onnxruntime's native telemetry thread (exit mutex race + local-first contract).
        onnxruntime.disable_telemetry_events()
        embedding = TextEmbedding(
            model_name=self.model.hf_name, cache_dir=str(cache_dir),
            threads=embedding_thread_count(), local_files_only=self.local_files_only,
        )
        is_query = self.model.prefix_mode == "query"
        method = embedding.query_embed if is_query else embedding.embed
        prepared = [f"query: {t}" for t in texts] if is_query else list(texts)
        # E5's large ONNX activations at batch 64 can exhaust desktop RAM.
        batch_size = 4 if is_query else 64
        collected: List[np.ndarray] = []
        if self.progress_callback:
            self.progress_callback({"stage": "embedding", "completed": 0, "total": len(texts)})
        # FastEmbed yields per document, giving Python a cooperative cancel hook between ONNX batches.
        for vector in method(prepared, batch_size=batch_size):
            if embedding_cancel_requested():
                raise SemanticAlignmentCancelled("已取消译本对齐。")
            collected.append(np.asarray(vector, dtype=np.float32))
            if self.progress_callback and (len(collected) % batch_size == 0 or len(collected) == len(texts)):
                self.progress_callback({"stage": "embedding", "completed": len(collected), "total": len(texts)})
        vectors = np.stack(collected, axis=0) if collected else np.empty((0, 0), dtype=np.float32)
        _write_model_receipt(cache_dir, self.model)
        return vectors


def _write_model_receipt(cache_dir: Path, model: EmbeddingModelConfig) -> None:
    receipt = cache_dir / "installed" / f"{model.id}.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    temporary = receipt.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"id": model.id, "hf_name": model.hf_name}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    temporary.replace(receipt)


def embed_texts(
    texts: Sequence[str], cache_dir: Path, *,
    model_id: str = DEFAULT_EMBEDDING_MODEL_ID,
    local_files_only: bool = True,
    progress_callback: Callable[[dict], None] | None = None,
) -> np.ndarray:
    """Embed text with FastEmbed's CPU ONNX multilingual model."""
    # Clear any stale shutdown flag before starting a fresh inference run.
    begin_embedding_run()
    try:
        return FastEmbedEmbeddingProvider(embedding_model_config(model_id), local_files_only, progress_callback)(
            texts, cache_dir
        )
    except SemanticAlignmentCancelled:
        raise
    except Exception as exc:
        raise SemanticAlignmentError(
            "跨语言语义模型加载失败；请在设置 → 译本对齐中检查计算依赖并重新下载完整模型。"
        ) from exc


def _sequence_cache_path(
    texts: Sequence[str], cache_dir: Path, *, model_id: str = DEFAULT_EMBEDDING_MODEL_ID,
) -> Path:
    digest = hashlib.sha256()
    digest.update(model_id.encode("utf-8"))
    digest.update(b"\0")
    digest.update(EMBEDDING_RUNTIME_VERSION.encode("ascii"))
    for text in texts:
        encoded = text.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    return cache_dir / "document-vectors" / f"{digest.hexdigest()}.npy"


def embed_text_sequences(
    sequences: Sequence[Sequence[str]], cache_dir: Path, *,
    reusable_sequences: Sequence[Sequence[str]] = (),
    model_id: str = DEFAULT_EMBEDDING_MODEL_ID,
    progress_callback: Callable[[dict], None] | None = None,
) -> List[np.ndarray]:
    """Cache document vectors and reuse unchanged segments after re-segmentation."""
    import numpy as np

    paths = [_sequence_cache_path(texts, cache_dir, model_id=model_id) for texts in sequences]
    results: List[np.ndarray | None] = [None] * len(sequences)
    missing: List[int] = []
    for index, path in enumerate(paths):
        if path.is_file():
            results[index] = np.load(path, allow_pickle=False)
        else:
            missing.append(index)
    if missing:
        vectors_by_text: Dict[str, np.ndarray] = {}
        for reusable_texts in reusable_sequences:
            reusable_path = _sequence_cache_path(reusable_texts, cache_dir, model_id=model_id)
            if not reusable_path.is_file():
                continue
            reusable_vectors = np.load(reusable_path, allow_pickle=False)
            if len(reusable_vectors) != len(reusable_texts):
                raise SemanticAlignmentError("已有语义向量缓存与 Segment 数量不一致。")
            for text, vector in zip(reusable_texts, reusable_vectors):
                vectors_by_text.setdefault(text, vector)
        uncached = list(dict.fromkeys(
            text for index in missing for text in sequences[index] if text not in vectors_by_text
        ))
        if uncached:
            kwargs = {"progress_callback": progress_callback} if progress_callback else {}
            vectors_by_text.update(zip(uncached, embed_texts(uncached, cache_dir, model_id=model_id, **kwargs)))
        for index in missing:
            vectors = np.stack([vectors_by_text[t] for t in sequences[index]], axis=0).astype(np.float32, copy=False)
            path = paths[index]
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp.npy")
            np.save(temporary, vectors, allow_pickle=False)
            os.replace(temporary, path)
            results[index] = vectors
    return [vectors for vectors in results if vectors is not None]


def cached_text_sequence_vectors(
    texts: Sequence[str], cache_dir: Path, *, model_id: str = DEFAULT_EMBEDDING_MODEL_ID,
) -> np.ndarray | None:
    """Load vectors already produced for one complete segment sequence."""
    path = _sequence_cache_path(texts, cache_dir, model_id=model_id)
    if not path.is_file():
        return None
    try:
        import numpy as np
    except ModuleNotFoundError as exc:
        if exc.name != "numpy":
            raise
        return None
    vectors = np.load(path, allow_pickle=False, mmap_mode="r")
    if len(vectors) != len(texts):
        raise SemanticAlignmentError("已有语义向量缓存与 Segment 数量不一致。")
    return _normalized_rows(np.asarray(vectors, dtype=np.float32))


def mutual_nearest_target_index(
    source_vectors: np.ndarray, target_vectors: np.ndarray,
    selected_source_indices: Sequence[int], *,
    low_confidence_threshold: float = LOW_CONFIDENCE_THRESHOLD,
) -> int | None:
    """Return the strongest target that also chooses the selected source."""
    import numpy as np

    if not len(source_vectors) or not len(target_vectors):
        return None
    selected = np.asarray(sorted(set(selected_source_indices)), dtype=np.int64)
    reverse_owners = np.argmax(source_vectors @ target_vectors.T, axis=0)
    candidates = np.flatnonzero(np.isin(reverse_owners, selected))
    if not len(candidates):
        return None
    selected_vector = source_vectors[selected].sum(axis=0)
    selected_vector /= max(float(np.linalg.norm(selected_vector)), 1e-12)
    scores = target_vectors[candidates] @ selected_vector
    best_offset = int(np.argmax(scores))
    return None if float(scores[best_offset]) < low_confidence_threshold else int(candidates[best_offset])


def _normalized_lines(text: str) -> List[str]:
    return [re.sub(r"\s+", " ", raw).strip(" \t/｜|") for raw in text.splitlines()]


def _anchor_compatible(candidate: HeadingAnchor, fixed_anchors: Sequence[HeadingAnchor]) -> bool:
    return all(
        candidate.source_index != fixed.source_index
        and candidate.target_index != fixed.target_index
        and (candidate.source_index < fixed.source_index) == (candidate.target_index < fixed.target_index)
        for fixed in fixed_anchors
    )


def _longest_monotonic_chain(
    items: Sequence[_T],
    precedes: Callable[[_T, _T], bool],
    weight: Callable[[_T], Tuple[int, ...]] | None = None,
) -> List[_T]:
    """Return the highest-scoring strictly monotonic subsequence (earliest-wins ties)."""
    if not items:
        return []
    paths: List[Tuple[int, ...]] = []
    scores: List[Tuple[int, ...]] = []
    for idx, item in enumerate(items):
        item_score = (1, *(weight(item) if weight is not None else ()))
        best_path, best_score = (idx,), item_score
        for prev_idx, prev_item in enumerate(items[:idx]):
            if not precedes(prev_item, item):
                continue
            proposed = tuple(a + b for a, b in zip(scores[prev_idx], item_score))
            if proposed > best_score:
                best_path, best_score = paths[prev_idx] + (idx,), proposed
        paths.append(best_path)
        scores.append(best_score)
    chosen = paths[max(range(len(items)), key=scores.__getitem__)]
    return [items[idx] for idx in chosen]


def _number_token(value: str) -> int:
    """Read OCR-confused digits without changing the surrounding heading text."""
    normalized = re.sub(r"\s+", "", value).translate(_OCR_DIGIT_TRANS)
    if normalized.isdigit():
        return int(normalized)
    return chinese_number(normalized) if all(ch in _CHINESE_NUMERAL_CHARS for ch in normalized) else 0


def _paragraph_number(line: str) -> int:
    match = _SECTION_SIGN_HEADING.match(line) or _CHINESE_PARAGRAPH_HEADING.match(line)
    if match is None:
        return 0
    suffix = line[match.end() :].strip().lstrip(".:：。—–-").lstrip()
    if suffix and (suffix[0].isdigit() or suffix[0].islower()):
        return 0
    return _number_token(match.group(1))


def _paragraph_heading_positions(texts: Sequence[str]) -> Dict[str, int]:
    """Choose the body sequence of numbered paragraphs, not its TOC copy."""
    candidates: List[_NumberedHeading] = []
    have_numbered_body = False
    for index, text in enumerate(texts):
        lines = [line for line in _normalized_lines(text) if line]
        if have_numbered_body and any(ENDNOTES_HEADING.fullmatch(line) for line in lines):
            break
        numbered = [(line, _paragraph_number(line)) for line in lines if not TOC_LEADER.search(line)]
        numbered.extend(
            (f"第{lines[i + 1]}", _paragraph_number(f"第{lines[i + 1]}"))
            for i, line in enumerate(lines[:-1]) if line == "第"
        )
        numbered = [(line, n) for line, n in numbered if 0 < n <= _MAX_PARAGRAPH_NUMBER]
        if not numbered or len(numbered) > 4:
            continue
        have_numbered_body = True
        body_weight = min(500, sum(not ch.isspace() for ch in text))
        candidates.extend(_NumberedHeading(index, n, body_weight) for _line, n in numbered)
    # Longest increasing sequence favours body text length then later position over TOC copies.
    selected = _longest_monotonic_chain(
        candidates, lambda prev, cur: prev.number < cur.number, lambda c: (c.body_weight, c.index),
    )
    return {f"paragraph:{c.number}": c.index for c in selected}


def document_heading_positions(texts: Sequence[str]) -> Dict[str, int]:
    positions: Dict[str, int] = {}
    decimal_positions: Dict[str, int] = {}
    numbered_sections = any(
        match is not None and match.group(2) in {"章", "篇", "部"}
        for text in texts for line in text.splitlines()
        for match in (CHINESE_HEADING.fullmatch(line.strip()),)
    )
    toc_titles, toc_indices = latin_toc_titles(texts, numbered_sections=numbered_sections)
    last_heading_index = max(
        (
            index for index, text in enumerate(texts)
            if index not in toc_indices and (
                heading_lines(text, numbered_sections=numbered_sections)
                or any(normalized_heading_title(line) in toc_titles for line in text.splitlines())
            )
        ),
        default=-1,
    )
    current_chapter = last_section = 0
    for index, text in enumerate(texts):
        if index in toc_indices:
            continue
        lines = _normalized_lines(text)
        if index > last_heading_index and (positions or decimal_positions) and any(
            ENDNOTES_HEADING.fullmatch(line) for line in lines
        ):
            break
        first_line = lines[0] if lines else ""
        # Skip a trailing numeric footnote marker sharing the segment with the next heading.
        if re.fullmatch(r"\$\^\{\d+\}\$", first_line) and len(lines) > 1:
            first_line = lines[1]
        decimal = DECIMAL_SECTION.fullmatch(first_line)
        if (
            decimal is not None and len(first_line) <= 100
            and not first_line.endswith((".", ";", ":", "。", "；", "："))
            and not re.search(r"\d$", first_line) and not TOC_LEADER.search(first_line)
        ):
            ch_num, sec_num = int(decimal[1]), int(decimal[2])
            if 0 < ch_num <= MAX_HEADING_NUMBER and 0 < sec_num <= MAX_HEADING_NUMBER:
                decimal_positions.setdefault(f"chapter:{ch_num}:section:{sec_num}", index)
        if not decimal_positions and any(_AUTHOR_PREFACE_HEADING.fullmatch(line) for line in lines):
            positions.setdefault("preface:author", index)
        matches = heading_lines(text, numbered_sections=numbered_sections)
        for line in lines:
            toc_key = toc_titles.get(normalized_heading_title(line))
            if toc_key is not None:
                positions.setdefault(toc_key, index)
                parts = toc_key.split(":")
                if not matches or (len(parts) == 2 and not any(kind == "chapter" for kind, _ in matches)):
                    current_chapter = int(parts[1])
                    last_section = int(parts[3]) if len(parts) == 4 else 0
        if len(matches) > 4:
            continue
        for kind, number in matches:
            if kind == "chapter":
                if number == current_chapter:
                    positions.setdefault(f"chapter:{number}", index)
                    continue
                if number != current_chapter + 1:
                    continue
                current_chapter, last_section, key = number, 0, f"chapter:{number}"
            else:
                if number == 1 and (current_chapter == 0 or last_section > 1):
                    current_chapter, last_section = current_chapter + 1, 0
                if not current_chapter:
                    continue
                key, last_section = f"chapter:{current_chapter}:section:{number}", number
            positions.setdefault(key, index)
    positions.update(decimal_positions)
    positions.update(_paragraph_heading_positions(texts))
    return positions


def find_heading_anchors(source_texts: Sequence[str], target_texts: Sequence[str]) -> List[HeadingAnchor]:
    """Pair chapter/section headings by structural ordinal, excluding TOC blocks."""
    source, target = document_heading_positions(source_texts), document_heading_positions(target_texts)
    candidates = sorted(
        (HeadingAnchor(source[k], target[k], k) for k in source.keys() & target.keys()),
        key=lambda item: (item.source_index, item.target_index, not item.key.startswith("paragraph:"), item.key),
    )
    unique: List[HeadingAnchor] = []
    seen: set[Tuple[int, int]] = set()
    for cand in candidates:
        coords = (cand.source_index, cand.target_index)
        if coords not in seen:
            seen.add(coords)
            unique.append(cand)
    if not unique:
        return []
    # Freeze edition-independent paragraph ordinals before picking the longest compatible chapter chain.
    paragraph_anchors = [c for c in unique if c.key.startswith("paragraph:")]
    secondary = [c for c in unique if not c.key.startswith("paragraph:") and _anchor_compatible(c, paragraph_anchors)]
    if not secondary:
        return paragraph_anchors
    chosen = _longest_monotonic_chain(
        secondary,
        lambda prev, cur: prev.source_index < cur.source_index and prev.target_index < cur.target_index,
        lambda c: (c.source_index + c.target_index,),
    )
    return sorted([*paragraph_anchors, *chosen], key=_ANCHOR_SORT_KEY)


def _normalized_rows(vectors: np.ndarray) -> np.ndarray:
    import numpy as np
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)


def _vector_prefix(vectors: np.ndarray) -> np.ndarray:
    import numpy as np
    return np.vstack([np.zeros((1, vectors.shape[1]), dtype=np.float32), np.cumsum(vectors, axis=0)])


def _group_vector(prefix: np.ndarray, start: int, end: int) -> np.ndarray:
    import numpy as np
    vector = prefix[end] - prefix[start]
    return vector / max(float(np.linalg.norm(vector)), 1e-12)


def _group_rows(prefix: np.ndarray) -> Dict[int, np.ndarray]:
    import numpy as np
    return {
        count: (
            _normalized_rows(prefix[count:] - prefix[:-count])
            if len(prefix) > count
            else np.empty((0, prefix.shape[1]), dtype=np.float32)
        )
        for count in range(1, 4)
    }


def _similarity(
    source_prefix: np.ndarray, target_prefix: np.ndarray,
    source_start: int, source_end: int, target_start: int, target_end: int,
) -> float:
    import numpy as np
    if source_start == source_end or target_start == target_end:
        return 0.0
    return float(np.clip(_group_vector(source_prefix, source_start, source_end) @ _group_vector(target_prefix, target_start, target_end), -1.0, 1.0))


def _transition_cost(
    source_prefix: np.ndarray, target_prefix: np.ndarray,
    source_lengths: Sequence[int], target_lengths: Sequence[int],
    source_start: int, target_start: int, source_count: int, target_count: int,
    length_ratio: float, penalty: float,
) -> Tuple[float, float]:
    source_length = sum(source_lengths[source_start : source_start + source_count])
    target_length = sum(target_lengths[target_start : target_start + target_count])
    if source_count == 0 or target_count == 0:
        return penalty + math.log1p(source_length + target_length) / 12.0, 0.0
    similarity = _similarity(
        source_prefix, target_prefix,
        source_start, source_start + source_count, target_start, target_start + target_count,
    )
    length_cost = 0.18 * abs(math.log(max(target_length, 1) / max(length_ratio * source_length, 1.0)))
    return penalty + (1.0 - similarity) * 3.0 + length_cost, similarity


def _align_partition(
    source_prefix: np.ndarray, target_prefix: np.ndarray,
    source_lengths: Sequence[int], target_lengths: Sequence[int],
    source_offset: int, source_end: int, target_offset: int, target_end: int,
    source_groups: Dict[int, np.ndarray], target_groups: Dict[int, np.ndarray],
    low_confidence_threshold: float,
    progress_callback: Callable[[dict], None] | None = None,
) -> List[SemanticLink]:
    import numpy as np
    source_count, target_count = source_end - source_offset, target_end - target_offset
    if not source_count and not target_count:
        return []
    length_ratio = sum(target_lengths[target_offset:target_end]) / max(sum(source_lengths[source_offset:source_end]), 1)
    src_len_prefix = np.concatenate(([0], np.cumsum(source_lengths, dtype=np.int64)))
    tgt_len_prefix = np.concatenate(([0], np.cumsum(target_lengths, dtype=np.int64)))
    # Band only needs to cover adjacent per-row jumps; centre line already scales by target/source.
    band = max(_SEARCH_BAND, math.ceil(target_count / max(source_count, 1)) + 3)
    row_bounds: List[Tuple[int, int]] = []
    back_rows: List[bytearray] = []
    recent_costs: Dict[int, Tuple[int, List[float]]] = {}

    for i in range(source_count + 1):
        if progress_callback and i % 32 == 0:
            progress_callback({"stage": "matching", "completed": source_offset + i, "total": len(source_lengths)})
        if source_count:
            expected_j = round(i * target_count / source_count)
            row_start, row_end = max(0, expected_j - band), min(target_count, expected_j + band)
        else:
            row_start, row_end = 0, target_count
        row_bounds.append((row_start, row_end))
        costs = [math.inf] * (row_end - row_start + 1)
        backs = bytearray([255]) * len(costs)
        if i == 0 and row_start == 0:
            costs[0] = 0.0
        recent_costs[i] = (row_start, costs)
        target_positions = np.arange(row_start, row_end + 1, dtype=np.int64)
        transition_rows: List[np.ndarray] = []
        for di, dj, penalty in _TRANSITIONS:
            t_costs = np.full(len(costs), math.inf, dtype=np.float32)
            prev_i, prev_js = i - di, target_positions - dj
            valid = (prev_i >= 0) & (prev_js >= 0)
            if np.any(valid):
                abs_src, abs_tgts = source_offset + prev_i, target_offset + prev_js[valid]
                src_len = int(src_len_prefix[abs_src + di] - src_len_prefix[abs_src])
                tgt_len = tgt_len_prefix[abs_tgts + dj] - tgt_len_prefix[abs_tgts]
                if di == 0 or dj == 0:
                    t_costs[valid] = penalty + np.log1p(src_len + tgt_len) / 12.0
                else:
                    sims = target_groups[dj][abs_tgts] @ source_groups[di][abs_src]
                    length_cost = 0.18 * np.abs(np.log(np.maximum(tgt_len, 1) / max(length_ratio * src_len, 1.0)))
                    t_costs[valid] = penalty + (1.0 - sims) * 3.0 + length_cost
            transition_rows.append(t_costs)
        for j in range(row_start, row_end + 1):
            if i == 0 and j == 0:
                continue
            cell = j - row_start
            best, best_t = math.inf, 255
            for t_idx, (di, dj, _penalty) in enumerate(_TRANSITIONS):
                prev_row = recent_costs.get(i - di)
                if prev_row is None or j - dj < 0:
                    continue
                prev_start, prev_costs = prev_row
                prev_off = j - dj - prev_start
                if not 0 <= prev_off < len(prev_costs):
                    continue
                prev_cost = prev_costs[prev_off]
                if math.isinf(prev_cost):
                    continue
                cand = prev_cost + float(transition_rows[t_idx][cell])
                if cand < best:
                    best, best_t = cand, t_idx
            costs[cell], backs[cell] = best, best_t
        back_rows.append(backs)
        recent_costs.pop(i - 4, None)

    dest_start, dest_costs = recent_costs[source_count]
    dest_off = target_count - dest_start
    if not 0 <= dest_off < len(dest_costs) or math.isinf(dest_costs[dest_off]):
        raise SemanticAlignmentError("语义对齐路径超出章节搜索带。")

    links: List[SemanticLink] = []
    i, j = source_count, target_count
    while i or j:
        t_idx = back_rows[i][j - row_bounds[i][0]]
        if t_idx == 255:
            raise SemanticAlignmentError("无法回溯完整的语义对齐路径。")
        di, dj, penalty = _TRANSITIONS[t_idx]
        prev_i, prev_j = i - di, j - dj
        cost, conf = _transition_cost(
            source_prefix, target_prefix, source_lengths, target_lengths,
            source_offset + prev_i, target_offset + prev_j, di, dj, length_ratio, penalty,
        )
        status = "unmatched" if not di or not dj else ("automatic" if conf >= low_confidence_threshold else "rejected")
        links.append(SemanticLink(
            source_offset + prev_i, source_offset + i, target_offset + prev_j, target_offset + j,
            cost, conf, status,
        ))
        i, j = prev_i, prev_j
    links.reverse()
    return links


def _validate_soft_anchors(
    anchors: Sequence[HeadingAnchor],
    source_prefix: np.ndarray, target_prefix: np.ndarray, low_threshold: float,
    source_lengths: Sequence[int] = (), target_lengths: Sequence[int] = (),
    source_groups: Dict[int, np.ndarray] | None = None,
    target_groups: Dict[int, np.ndarray] | None = None,
) -> List[HeadingAnchor]:
    """Refuse surface-matched soft anchors that fail semantic floor or corridor checks."""
    validated: List[HeadingAnchor] = []
    previous: HeadingAnchor | None = None
    for anchor in anchors:
        if anchor.key.startswith(CONTEXT_GATED_ANCHOR_PREFIXES):
            sim = _similarity(
                source_prefix, target_prefix,
                anchor.source_index, anchor.source_index + 1, anchor.target_index, anchor.target_index + 1,
            )
            if sim < low_threshold:
                continue
            if previous is not None:
                ds, dt = anchor.source_index - previous.source_index, anchor.target_index - previous.target_index
                if ds > 0 and dt > 0 and max(ds, dt) > MAX_ANCHOR_CORRIDOR_RATIO * min(ds, dt):
                    continue
        validated.append(anchor)
        previous = anchor
    if source_groups is not None and target_groups is not None and len(source_lengths):
        validated = drop_false_friend_anchors(
            validated, source_prefix, target_prefix, source_lengths,
            target_lengths, source_groups, target_groups, low_threshold,
            align_partition=_align_partition,
            context_prefixes=CONTEXT_GATED_ANCHOR_PREFIXES,
            displacement_limit=_ANCHOR_DISPLACEMENT_LIMIT,
            better_alt_margin=_ANCHOR_BETTER_ALT_MARGIN,
        )
    return validated


def _align_monotonic_sequences(
    source_texts: Sequence[str], target_texts: Sequence[str],
    source_vectors: np.ndarray, target_vectors: np.ndarray,
    boundary_anchors: Sequence[HeadingAnchor] = (), *,
    source_language: str = "und", target_language: str = "und",
    anchor_registry: AnchorExtractorRegistry | None = DEFAULT_ANCHOR_EXTRACTOR_REGISTRY,
    thresholds: AlignmentThresholds = _DEFAULT_THRESHOLDS,
    structural_anchors: Sequence[HeadingAnchor] | None = None,
    progress_callback: Callable[[dict], None] | None = None,
) -> Tuple[List[SemanticLink], List[HeadingAnchor]]:
    source_count, target_count = len(source_texts), len(target_texts)
    source_prefix, target_prefix = _vector_prefix(source_vectors), _vector_prefix(target_vectors)
    source_groups, target_groups = _group_rows(source_prefix), _group_rows(target_prefix)
    source_lengths = [max(1, sum(not ch.isspace() for ch in t)) for t in source_texts]
    target_lengths = [max(1, sum(not ch.isspace() for ch in t)) for t in target_texts]
    if structural_anchors is None:
        structural_anchors = find_heading_anchors(source_texts, target_texts)
    paragraph_anchors = [a for a in structural_anchors if a.key.startswith("paragraph:")]

    boundary_candidates: List[HeadingAnchor] = []
    seen_coords: set[Tuple[int, int]] = set()
    for b in sorted(boundary_anchors, key=_ANCHOR_SORT_KEY):
        coords = (b.source_index, b.target_index)
        if (
            b.key.startswith("folio:") and coords not in seen_coords
            and 0 <= b.source_index <= source_count and 0 <= b.target_index <= target_count
            and _anchor_compatible(b, paragraph_anchors)
        ):
            seen_coords.add(coords)
            boundary_candidates.append(b)
    boundaries = _longest_monotonic_chain(
        boundary_candidates,
        lambda prev, cur: prev.source_index < cur.source_index and prev.target_index < cur.target_index,
    )
    fixed = [*paragraph_anchors, *boundaries]
    secondary = [a for a in structural_anchors if not a.key.startswith("paragraph:") and _anchor_compatible(a, fixed)]
    anchors = sorted([*fixed, *secondary], key=_ANCHOR_SORT_KEY)
    if anchor_registry is not None:
        extra = anchor_registry.extract(source_language, target_language, (source_texts, target_texts), fixed_anchors=anchors)
        anchors = sorted([*anchors, *extra], key=_ANCHOR_SORT_KEY)
    anchors = _validate_soft_anchors(
        anchors, source_prefix, target_prefix, thresholds.low,
        source_lengths, target_lengths, source_groups, target_groups,
    )

    def align_span(s0: int, s1: int, t0: int, t1: int) -> List[SemanticLink]:
        return _align_partition(
            source_prefix, target_prefix, source_lengths, target_lengths,
            s0, s1, t0, t1, source_groups, target_groups, thresholds.low,
            progress_callback=progress_callback,
        )

    links: List[SemanticLink] = []
    s_cur = t_cur = 0
    for anchor in anchors:
        links.extend(align_span(s_cur, anchor.source_index, t_cur, anchor.target_index))
        if anchor.key.startswith("folio:"):
            s_cur, t_cur = anchor.source_index, anchor.target_index
            continue
        conf = _similarity(
            source_prefix, target_prefix,
            anchor.source_index, anchor.source_index + 1, anchor.target_index, anchor.target_index + 1,
        )
        links.append(SemanticLink(
            anchor.source_index, anchor.source_index + 1, anchor.target_index, anchor.target_index + 1,
            1.0 - conf, conf, "automatic", anchor.key,
        ))
        s_cur, t_cur = anchor.source_index + 1, anchor.target_index + 1
    links.extend(align_span(s_cur, source_count, t_cur, target_count))
    return links, anchors


def _body_chapter_positions(texts: Sequence[str]) -> List[Tuple[int, int]]:
    return sorted(
        (index, int(key.split(":")[1]))
        for key, index in document_heading_positions(texts).items()
        if re.fullmatch(r"chapter:\d+", key)
    )


def _inline_note_candidates(texts: Sequence[str], *, include_translator: bool = False) -> List[_InlineNoteCandidate]:
    chapters = _body_chapter_positions(texts)
    if not chapters:
        return []
    candidates: List[_InlineNoteCandidate] = []
    seen: set[Tuple[int, int, int]] = set()
    cursor = current_chapter = 0
    for index, text in enumerate(texts):
        while cursor < len(chapters) and chapters[cursor][0] <= index:
            current_chapter, cursor = chapters[cursor][1], cursor + 1
        if not current_chapter or (not include_translator and EXPLICIT_TRANSLATOR_NOTE.search(text)):
            continue
        for match in INLINE_NOTE_MARKER.finditer(text):
            key = (current_chapter, int(match.group(1)), index)
            if key not in seen:
                seen.add(key)
                candidates.append(_InlineNoteCandidate(*key))
    return candidates


def _note_marker_inventory(texts: Sequence[str]) -> Tuple[List[_InlineNoteCandidate], set[int]]:
    blocks = collected_note_blocks(texts)
    if blocks:
        points: List[_InlineNoteCandidate] = []
        translator_chapters: set[int] = set()
        for b in blocks:
            if EXPLICIT_TRANSLATOR_NOTE.search(" ".join(texts[b.start : min(b.end, b.start + 3)])):
                translator_chapters.add(b.chapter_number)
            else:
                points.append(_InlineNoteCandidate(b.chapter_number, b.note_number, b.start))
        return points, translator_chapters
    raw = _inline_note_candidates(texts, include_translator=True)
    translator_chapters = {p.chapter_number for p in raw if EXPLICIT_TRANSLATOR_NOTE.search(texts[p.start])}
    return [p for p in raw if not EXPLICIT_TRANSLATOR_NOTE.search(texts[p.start])], translator_chapters


def _exact_structural_note_chain(
    source_points: Sequence[_InlineNoteCandidate], target_points: Sequence[_InlineNoteCandidate],
) -> List[Tuple[_InlineNoteCandidate, _InlineNoteCandidate]]:
    src_by_num: Dict[int, List[_InlineNoteCandidate]] = {}
    tgt_by_num: Dict[int, List[_InlineNoteCandidate]] = {}
    for p in source_points:
        src_by_num.setdefault(p.note_number, []).append(p)
    for p in target_points:
        tgt_by_num.setdefault(p.note_number, []).append(p)
    candidates = sorted(
        (
            (src_by_num[n][0], tgt_by_num[n][0])
            for n in src_by_num.keys() & tgt_by_num.keys()
            if len(src_by_num[n]) == len(tgt_by_num[n]) == 1
        ),
        key=lambda pair: (pair[0].start, pair[1].start),
    )
    return _longest_monotonic_chain(
        candidates,
        lambda prev, cur: (
            prev[0].start < cur[0].start
            and prev[1].start < cur[1].start
            and prev[0].note_number < cur[0].note_number
        ),
    )


def _structural_note_marker_overrides(source_texts: Sequence[str], target_texts: Sequence[str]) -> List[SemanticLink]:
    src_pts, src_tr = _note_marker_inventory(source_texts)
    tgt_pts, tgt_tr = _note_marker_inventory(target_texts)
    links: List[SemanticLink] = []
    chapters = sorted({p.chapter_number for p in src_pts} & {p.chapter_number for p in tgt_pts})
    for ch in chapters:
        src_ch = sorted((p for p in src_pts if p.chapter_number == ch), key=lambda p: p.start)
        tgt_ch = sorted((p for p in tgt_pts if p.chapter_number == ch), key=lambda p: p.start)
        strictly_inc = lambda seq: all(a.note_number < b.note_number for a, b in zip(seq, seq[1:]))  # noqa: E731
        if ch in (src_tr | tgt_tr) and len(src_ch) == len(tgt_ch) and strictly_inc(src_ch) and strictly_inc(tgt_ch):
            pairs = list(zip(src_ch, tgt_ch))
        else:
            pairs = _exact_structural_note_chain(src_ch, tgt_ch)
        if len(pairs) < _MIN_STRUCTURAL_NOTE_CHAIN:
            continue
        links.extend(
            SemanticLink(s.start, s.start + 1, t.start, t.start + 1, 0.0, 1.0, "note_automatic", f"note-marker:{ch}:{s.note_number}:{t.note_number}")
            for s, t in pairs
        )
    return links


def _best_inline_note_window(
    block: NumberedNoteBlock, candidate: _InlineNoteCandidate,
    source_prefix: np.ndarray, target_prefix: np.ndarray, target_count: int,
) -> Tuple[int, float]:
    limit = min(target_count, candidate.start + _MAX_INLINE_NOTE_WINDOW)
    scores = [
        _similarity(source_prefix, target_prefix, block.content_start, block.end, candidate.start, end)
        for end in range(candidate.start + 1, limit + 1)
    ]
    peak = max(scores)
    chosen_offset = next(offset for offset, score in enumerate(scores, start=1) if score >= peak - 0.01)
    return candidate.start + chosen_offset, peak


def _directional_note_overrides(
    collected_texts: Sequence[str], inline_texts: Sequence[str],
    collected_vectors: np.ndarray, inline_vectors: np.ndarray,
    thresholds: AlignmentThresholds,
) -> List[SemanticLink]:
    blocks, candidates = collected_note_blocks(collected_texts), _inline_note_candidates(inline_texts)
    if not blocks or not candidates:
        return []
    collected_prefix, inline_prefix = _vector_prefix(collected_vectors), _vector_prefix(inline_vectors)
    proposals: List[Tuple[float, NumberedNoteBlock, _InlineNoteCandidate, int]] = []
    for block in blocks:
        scored = sorted(
            (
                (score, cand, end)
                for cand in candidates
                if cand.chapter_number == block.chapter_number and cand.note_number == block.note_number
                for end, score in (_best_inline_note_window(block, cand, collected_prefix, inline_prefix, len(inline_texts)),)
            ),
            key=lambda item: item[0],
        )
        if not scored or scored[-1][0] < thresholds.note_block:
            continue
        if len(scored) > 1 and scored[-1][0] - scored[-2][0] < thresholds.margin:
            continue
        score, cand, end = scored[-1]
        proposals.append((score, block, cand, end))

    occupied: set[int] = set()
    selected: List[SemanticLink] = []
    for score, block, cand, end in sorted(proposals, key=lambda item: item[0], reverse=True):
        seg_range = set(range(cand.start, end))
        if occupied & seg_range:
            continue
        occupied |= seg_range
        selected.append(SemanticLink(
            block.start, block.end, cand.start, end, 1.0 - score, score,
            "note_automatic", f"note:{block.chapter_number}:{block.note_number}",
        ))
    return selected


def _note_override_links(
    source_texts: Sequence[str], target_texts: Sequence[str],
    source_vectors: np.ndarray, target_vectors: np.ndarray,
    thresholds: AlignmentThresholds,
) -> List[SemanticLink]:
    content = _directional_note_overrides(source_texts, target_texts, source_vectors, target_vectors, thresholds)
    if not content:
        reverse = _directional_note_overrides(target_texts, source_texts, target_vectors, source_vectors, thresholds)
        content = [
            SemanticLink(l.target_start, l.target_end, l.source_start, l.source_end, l.cost, l.confidence, l.review_status, l.anchor_key)
            for l in reverse
        ]
    markers = _structural_note_marker_overrides(source_texts, target_texts)
    return [
        *content,
        *(
            m for m in markers
            if not any(
                link.source_start <= m.source_start < link.source_end
                and link.target_start <= m.target_start < link.target_end
                for link in content
            )
        ),
    ]


def _apply_note_overrides(links: Sequence[SemanticLink], overrides: Sequence[SemanticLink]) -> List[SemanticLink]:
    if not overrides:
        return list(links)
    src_segs = {i for link in overrides for i in range(link.source_start, link.source_end)}
    tgt_segs = {i for link in overrides for i in range(link.target_start, link.target_end)}
    result = [
        replace(link, review_status="rejected")
        if any(i in src_segs for i in range(link.source_start, link.source_end))
        or any(i in tgt_segs for i in range(link.target_start, link.target_end))
        else link
        for link in links
    ]
    result.extend(overrides)
    return sorted(result, key=lambda l: (l.source_start, l.target_start, l.source_end, l.target_end))


def align_semantic_sequences(
    source_texts: Sequence[str], target_texts: Sequence[str], embeddings: np.ndarray,
    boundary_anchors: Sequence[HeadingAnchor] = (), *,
    source_language: str = "und", target_language: str = "und",
    anchor_registry: AnchorExtractorRegistry | None = DEFAULT_ANCHOR_EXTRACTOR_REGISTRY,
    thresholds: AlignmentThresholds = _DEFAULT_THRESHOLDS,
    structural_anchors: Sequence[HeadingAnchor] | None = None,
    progress_callback: Callable[[dict], None] | None = None,
) -> Tuple[List[SemanticLink], List[HeadingAnchor]]:
    """Align segments with structural links and partition-only folio boundaries."""
    import numpy as np

    source_count, target_count = len(source_texts), len(target_texts)
    if progress_callback:
        progress_callback({"stage": "matching", "completed": 0, "total": source_count})
    if not source_count or not target_count:
        raise SemanticAlignmentError("两本文献都必须至少包含一个 Segment。")
    normalized = _normalized_rows(np.asarray(embeddings, dtype=np.float32))
    source_vectors, target_vectors = normalized[:source_count], normalized[source_count:]
    links, anchors = _align_monotonic_sequences(
        source_texts, target_texts, source_vectors, target_vectors, boundary_anchors,
        source_language=source_language, target_language=target_language,
        anchor_registry=anchor_registry, thresholds=thresholds,
        structural_anchors=structural_anchors, progress_callback=progress_callback,
    )
    if progress_callback:
        progress_callback({"stage": "matching", "completed": source_count, "total": source_count})
        progress_callback({"stage": "checking"})
    overrides = _note_override_links(source_texts, target_texts, source_vectors, target_vectors, thresholds)
    aligned = demote_note_block_links(
        demote_noise_carried_links(_apply_note_overrides(links, overrides), source_texts, target_texts),
        source_texts, target_texts,
    )
    rejected_keys = {link.anchor_key for link in aligned if link.review_status == "rejected" and link.anchor_key}
    rejected_counts = {
        kind: sum(key.startswith(f"{kind}:") for key in rejected_keys)
        for kind in ("chapter", "paragraph", "preface", "term", "number", "name")
    }
    LOGGER.info("semantic anchors rejected_after_alignment=%s", rejected_counts)
    return aligned, anchors


def alignment_transitions() -> List[List[int]]:
    return [[di, dj] for di, dj, _penalty in _TRANSITIONS]
