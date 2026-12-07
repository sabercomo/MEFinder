"""Exact unscoped FTS5 top-K BM25 probe before touching full paragraph rows."""

from __future__ import annotations

import sqlite3
from typing import List, Optional


def read_unscoped_bm25_topk(
    connection: sqlite3.Connection,
    fts_query: str,
    limit: int,
    columns: str,
) -> Optional[List[sqlite3.Row]]:
    """Rank inside ``paragraphs_fts`` first when no source/scope filter applies.

    Returns ``None`` unless the probe window is mathematically guaranteed to
    contain the exact global top-``limit`` eligible rows (including BM25 ties),
    in which case the caller falls back to the full joined query.
    """

    if limit <= 0:
        return []
    probe = limit + max(64, limit // 2)
    raw_hits = connection.execute(
        "SELECT rowid, bm25(paragraphs_fts) AS bm25_score "
        "FROM paragraphs_fts WHERE paragraphs_fts MATCH ? "
        "ORDER BY bm25(paragraphs_fts), rowid LIMIT ?",
        (fts_query, probe),
    ).fetchall()
    if not raw_hits:
        return []
    hit_scores = [(int(hit[0]), float(hit[1])) for hit in raw_hits]

    eligible_ids = set()
    for offset in range(0, len(hit_scores), 500):
        chunk = [rowid for rowid, _score in hit_scores[offset : offset + 500]]
        placeholders = ", ".join("?" for _ in chunk)
        for row in connection.execute(
            f"SELECT rowid FROM paragraphs "
            f"WHERE rowid IN ({placeholders}) AND eligible_for_search = 1",
            chunk,
        ):
            eligible_ids.add(int(row[0]))

    eligible_hits = [item for item in hit_scores if item[0] in eligible_ids]
    exhausted = len(hit_scores) < probe
    strictly_before_cutoff = (
        len(eligible_hits) >= limit
        and eligible_hits[limit - 1][1] < hit_scores[-1][1]
    )
    if not (exhausted or strictly_before_cutoff):
        return None

    winners = eligible_hits[:limit]
    if not winners:
        return []
    rows: List[sqlite3.Row] = []
    # 3 parameters per tuple keeps chunks well below SQLite's 999 legacy bound.
    for offset in range(0, len(winners), 300):
        chunk = winners[offset : offset + 300]
        values_sql = ", ".join("(?, ?, ?)" for _ in chunk)
        params: List[object] = []
        for order_index, (rowid, score) in enumerate(chunk):
            params.extend((rowid, order_index, score))
        rows.extend(
            connection.execute(
                f"WITH picked(rid, ord, bm25_score) AS (VALUES {values_sql}) "
                f"SELECT {columns}, picked.bm25_score AS bm25_score "
                "FROM picked JOIN paragraphs p ON p.rowid = picked.rid "
                "ORDER BY picked.ord",
                params,
            ).fetchall()
        )
    return rows
