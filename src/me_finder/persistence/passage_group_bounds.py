"""Bound independent trigram scans for small works groups."""

from __future__ import annotations

import sqlite3

from .paragraph_payload import PARAGRAPH_SELECT_COLUMNS
from .paragraph_scope import Scope, source_filter_clause

SOURCE_ROWID_BOUNDS = (
    " AND paragraphs_fts.rowid BETWEEN "
    "(SELECT min(rowid) FROM paragraphs WHERE source_file_id = ?) AND "
    "(SELECT max(rowid) FROM paragraphs WHERE source_file_id = ?)"
)


def read_bounded_group_rows(
    connection: sqlite3.Connection, predicate: str, terms: list[str], fts_query: str,
    source_type: str, scope: Scope, candidate_budget: int | None,
) -> sqlite3.Cursor | None:
    """Bound disjoint members; overlapping rowid ranges keep the original scan."""
    if scope is None or not 2 <= len(scope) <= 3:
        return None
    ids = sorted(scope)
    placeholders = ", ".join("(?)" for _ in ids)
    geometry = (
        f"WITH member_ids(source_id) AS (VALUES {placeholders}), "
        "bounds AS MATERIALIZED (SELECT source_id, "
        "(SELECT min(rowid) FROM paragraphs WHERE source_file_id = member_ids.source_id) AS first_row, "
        "(SELECT max(rowid) FROM paragraphs WHERE source_file_id = member_ids.source_id) AS last_row "
        "FROM member_ids), "
        "plan AS MATERIALIZED (SELECT NOT EXISTS (SELECT 1 FROM bounds a CROSS JOIN bounds b "
        "WHERE a.source_id < b.source_id AND a.first_row <= b.last_row "
        "AND b.first_row <= a.last_row) AS disjoint) "
    )
    source_clause, source_args = source_filter_clause(source_type, None, None, "p")
    limit = f" LIMIT {max(1, int(candidate_budget)) + 1}" if candidate_budget is not None else ""
    # A row beyond the first limit in any one source cannot appear in the
    # first limit of the combined result. Keep the final, global sentinel.
    select_ids = "SELECT rid FROM (SELECT paragraphs_fts.rowid AS rid FROM "
    fts = ("paragraphs_fts CROSS JOIN paragraphs p ON p.rowid = paragraphs_fts.rowid "
           "WHERE paragraphs_fts MATCH ? AND p.eligible_for_search = 1 ")
    finish = predicate + " ORDER BY paragraphs_fts.rowid" + limit + ")"
    member = (
        select_ids + "plan CROSS JOIN " + fts + "AND plan.disjoint = 1 "
        "AND paragraphs_fts.rowid BETWEEN "
        "(SELECT first_row FROM bounds WHERE source_id = ?) AND "
        "(SELECT last_row FROM bounds WHERE source_id = ?) "
        "AND p.source_file_id = ?" + source_clause + finish
    )
    group_clause, group_args = source_filter_clause(source_type, None, scope, "p")
    fallback = select_ids + fts + "AND NOT (SELECT disjoint FROM plan)" + group_clause + finish
    rows = " UNION ALL ".join([member] * len(ids) + [fallback])
    member_args = [
        value for sid in ids
        for value in (fts_query, sid, sid, sid, *source_args, *terms)
    ]
    return connection.execute(
        geometry + f"SELECT {PARAGRAPH_SELECT_COLUMNS} FROM ({rows} ORDER BY rid{limit}) q "
        "CROSS JOIN paragraphs p ON p.rowid = q.rid ORDER BY q.rid",
        [*ids, *member_args, fts_query, *group_args, *terms],
    )
