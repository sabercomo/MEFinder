"""Versioned trigram FTS index storage operations."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Callable

from .connection import PROJECT_BUSY_TIMEOUT_MS, connect_index, index_is_read_only, table_exists
from .index_schema import DATABASE_SCHEMA_VERSION, PARAGRAPH_FTS_VERSION
from .short_gram_index import install_short_gram_index

_FTS_OBJECT_NAMES = {
    "paragraphs_fts", "paragraphs_fts_ai", "paragraphs_fts_ad", "paragraphs_fts_au",
}
_FTS_DDL = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS paragraphs_fts USING fts5("
    "plain_text, content='paragraphs', content_rowid='rowid', "
    "tokenize='trigram', detail='full', columnsize=1)",
    "CREATE TRIGGER IF NOT EXISTS paragraphs_fts_ai AFTER INSERT ON paragraphs BEGIN "
    "INSERT INTO paragraphs_fts(rowid, plain_text) VALUES (new.rowid, new.plain_text); END",
    "CREATE TRIGGER IF NOT EXISTS paragraphs_fts_ad AFTER DELETE ON paragraphs BEGIN "
    "INSERT INTO paragraphs_fts(paragraphs_fts, rowid, plain_text) "
    "VALUES ('delete', old.rowid, old.plain_text); END",
    "CREATE TRIGGER IF NOT EXISTS paragraphs_fts_au AFTER UPDATE OF plain_text ON paragraphs BEGIN "
    "INSERT INTO paragraphs_fts(paragraphs_fts, rowid, plain_text) "
    "VALUES ('delete', old.rowid, old.plain_text); "
    "INSERT INTO paragraphs_fts(rowid, plain_text) VALUES (new.rowid, new.plain_text); END",
)


def _fts_objects_present(connection: sqlite3.Connection) -> bool:
    names = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE name IN "
            "('paragraphs_fts', 'paragraphs_fts_ai', 'paragraphs_fts_ad', 'paragraphs_fts_au')"
        )
    }
    return names == _FTS_OBJECT_NAMES


def _metadata_json(connection: sqlite3.Connection, key: str) -> object:
    row = connection.execute(
        "SELECT value_json FROM metadata WHERE key = ?", (key,)
    ).fetchone()
    if row is None:
        return None
    try:
        return json.loads(row[0])
    except (TypeError, ValueError, json.JSONDecodeError):
        return None


def database_has_fts5_search_index(connection: sqlite3.Connection) -> bool:
    """Return whether the versioned trigram FTS index is ready for queries."""

    if not _fts_objects_present(connection):
        return False
    version = _metadata_json(connection, "paragraph_fts_version")
    try:
        return version is not None and int(version) == PARAGRAPH_FTS_VERSION
    except (TypeError, ValueError):
        return False


def _database_uses_sparse_paragraph_payload(connection: sqlite3.Connection) -> bool:
    return _metadata_json(connection, "paragraph_payload_storage") == "sparse_text_v1"


def install_fts5_search_index(
    connection: sqlite3.Connection,
    *,
    rebuild: bool,
    install_short_gram: bool = True,
) -> bool:
    """Install the external-content trigram index on an open write connection.

    ``detail='full'`` and ``columnsize=1`` allow SQLite ``bm25()`` to score hits
    directly from the FTS5 index without re-reading ``paragraphs.plain_text``
    for every matched row (see ``reports/performance-fts5-bm25-2026-12-07.md``).
    """

    connection.execute("SAVEPOINT install_paragraphs_fts")
    try:
        if table_exists(connection, "paragraphs_fts") and not database_has_fts5_search_index(
            connection
        ):
            for name in ("paragraphs_fts_ai", "paragraphs_fts_ad", "paragraphs_fts_au"):
                connection.execute(f"DROP TRIGGER IF EXISTS {name}")
            connection.execute("DROP TABLE IF EXISTS paragraphs_fts")
            rebuild = True
        for statement in _FTS_DDL:
            connection.execute(statement)
        if rebuild:
            connection.execute(
                "INSERT INTO paragraphs_fts(paragraphs_fts) VALUES ('rebuild')"
            )
        if install_short_gram:
            # Degrades to the plain scan on its own when this SQLite cannot build it.
            install_short_gram_index(connection, rebuild=rebuild)
        connection.execute(
            "INSERT OR REPLACE INTO metadata(key, value_json) VALUES (?, ?)",
            ("paragraph_fts_version", json.dumps(PARAGRAPH_FTS_VERSION)),
        )
        connection.execute(
            "INSERT OR REPLACE INTO metadata(key, value_json) VALUES (?, ?)",
            ("database_schema_version", json.dumps(DATABASE_SCHEMA_VERSION)),
        )
        connection.execute(f"PRAGMA user_version = {DATABASE_SCHEMA_VERSION}")
        connection.execute("RELEASE SAVEPOINT install_paragraphs_fts")
        return True
    except sqlite3.OperationalError:
        # Some distributor-provided SQLite builds omit FTS5 or the trigram tokenizer.
        connection.execute("ROLLBACK TO SAVEPOINT install_paragraphs_fts")
        connection.execute("RELEASE SAVEPOINT install_paragraphs_fts")
        return False


def upgrade_fts5_search_index(connection: sqlite3.Connection) -> bool:
    """Rebuild ``paragraphs_fts`` once when upgrading from an older FTS layout."""

    if not table_exists(connection, "paragraphs") or not table_exists(connection, "metadata"):
        return False
    if database_has_fts5_search_index(connection):
        return False
    return install_fts5_search_index(connection, rebuild=True, install_short_gram=False)


_FTS_INSTALL_LOCK = threading.Lock()


def ensure_database_search_index(
    db_path: Path, optimize_database_storage: Callable[[Path], bool]
) -> bool:
    """Upgrade paragraph storage and create FTS once, with scan fallback."""

    db_path = Path(db_path)
    with _FTS_INSTALL_LOCK:
        connection = connect_index(
            db_path, row_factory=None, busy_timeout_ms=PROJECT_BUSY_TIMEOUT_MS
        )
        try:
            fts_ready = database_has_fts5_search_index(connection)
            if index_is_read_only():
                return fts_ready
            sparse_payload = _database_uses_sparse_paragraph_payload(connection)
            user_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if fts_ready and sparse_payload:
                return True
        finally:
            connection.close()

        if not sparse_payload and user_version <= DATABASE_SCHEMA_VERSION:
            try:
                if optimize_database_storage(db_path):
                    return True
            except (OSError, sqlite3.Error, ValueError):
                pass

        if fts_ready:
            return True

        connection = connect_index(
            db_path, write=True, row_factory=None, busy_timeout_ms=PROJECT_BUSY_TIMEOUT_MS
        )
        try:
            connection.execute("BEGIN IMMEDIATE")
            installed = install_fts5_search_index(connection, rebuild=True)
            if installed:
                connection.commit()
            else:
                connection.rollback()
            return installed
        except sqlite3.Error:
            connection.rollback()
            return False
        finally:
            connection.close()
