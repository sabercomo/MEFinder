"""Synthetic ownership diagnostic fixtures using the real schema and validators."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
from typing import Iterator

from src.me_finder.persistence.index_schema import SCHEMA
from src.me_finder.persistence.source_ownership import (
    validate_explicit_owners,
    validate_foreign_references,
)

SQL_PATH = Path(os.environ.get(
    "MEFINDER_REVIEW_SQL",
    Path(__file__).resolve().parents[1] / "docs/issues/source-replace-ownership-readonly.sql",
))
SQL = SQL_PATH.read_text(encoding="utf-8")


def statements(sql: str) -> Iterator[str]:
    buffer = ""
    for line in sql.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            yield buffer
            buffer = ""
    if buffer.strip():
        raise RuntimeError("Incomplete trailing SQL")


def run_sql(db: Path) -> list[list]:
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    result = []
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as connection:
        for statement in statements(SQL):
            cursor = connection.execute(statement)
            if cursor.description:
                result.extend([list(row) for row in cursor.fetchall()])
        assert connection.execute("PRAGMA query_only").fetchone()[0] == 1, "query_only not enabled"
    assert before == hashlib.sha256(db.read_bytes()).hexdigest(), "Database bytes changed"
    return result


def run_sqlite_cli(db: Path, executable: str) -> list[list]:
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    output = subprocess.run(
        [executable, "-batch", "-bail", "-json", "-readonly", str(db)],
        input=SQL, capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout
    assert before == hashlib.sha256(db.read_bytes()).hexdigest(), "Database bytes changed"
    return [list(row.values()) for row in json.loads(output)] if output.strip() else []


def source(connection: sqlite3.Connection, sid: str, payload: str | None = None) -> None:
    connection.execute(
        "INSERT INTO source_files(source_file_id,source_type,payload_json) VALUES(?, 'pdf', ?)",
        (sid, json.dumps({"source_file_id": sid}) if payload is None else payload),
    )


def volume(connection: sqlite3.Connection, vid: str, owner: str) -> None:
    connection.execute(
        "INSERT INTO volumes(volume_id,source_file_id,source_type,payload_json) VALUES(?, ?, 'pdf', ?)",
        (vid, owner, json.dumps({"volume_id": vid, "source_file_id": owner})),
    )


def paragraph(connection: sqlite3.Connection, work_id: str | None = "W", *, payload: str | None = None, volume_id: str | None = None, pid: str = "A-P") -> None:
    connection.execute(
        "INSERT INTO paragraphs(paragraph_id,source_file_id,volume_id,work_id,source_type,paragraph_index,"
        "eligible_for_search,text_raw,normalized_text,compact_text,plain_text,payload_json) "
        "VALUES(?, 'A', ?, ?, 'pdf', 0, 0, 'x', 'x', 'x', 'x', ?)",
        (pid, volume_id, work_id, json.dumps({"source_file_id": "A", "paragraph_id": pid}) if payload is None else payload),
    )


def python_result(connection: sqlite3.Connection, extracted: dict, source_id: str = "A") -> dict:
    try:
        validate_explicit_owners(extracted, source_id)
        validate_foreign_references(connection, extracted, source_id)
        return {"accepted": True}
    except ValueError as exc:
        return {"accepted": False, "type": type(exc).__name__, "message": str(exc)}


def work_payload_scenario(name: str, payload: str, *, typed_volume: str | bytes | None = None, extra_source: str | None = None, extra_volume: tuple[str, str] | None = None,
                          sqlite_cli: str | None = None) -> dict:
    with tempfile.TemporaryDirectory(prefix="mefinder-json-review-") as tmp:
        db = Path(tmp) / "test.sqlite3"
        with closing(sqlite3.connect(db)) as connection, connection:
            connection.executescript(SCHEMA)
            for sid in dict.fromkeys(["A", "B"] + ([extra_source] if extra_source else [])):
                source(connection, sid)
            if extra_volume:
                volume(connection, *extra_volume)
            connection.execute(
                "INSERT INTO works(work_id,volume_id,source_type,payload_json) VALUES('W',?,'pdf',?)",
                (typed_volume, payload),
            )
            paragraph(connection)
            py = python_result(connection, {"paragraphs": [{"paragraph_id": "NEW-P", "work_id": "W"}]})
        findings = run_sql(db)
        cli_findings = run_sqlite_cli(db, sqlite_cli) if sqlite_cli else []
    return {"name": name, "work_payload": payload, "typed_volume": typed_volume,
            "python": py, "findings": findings, "cli_findings": cli_findings}


def mismatched_reference_scenario(name: str, table: str, field: str, typed: str, payload_value: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mefinder-json-review-") as tmp:
        db = Path(tmp) / "test.sqlite3"
        with closing(sqlite3.connect(db)) as connection, connection:
            connection.executescript(SCHEMA)
            source(connection, "A")
            source(connection, "B")
            volume(connection, "A-V", "A")
            volume(connection, "B-V", "B")
            for sid in ("A", "B"):
                connection.execute(
                    "INSERT INTO works(work_id,volume_id,source_type,payload_json) VALUES(?, ?, 'pdf', '{}')",
                    (sid + "-W", sid + "-V"),
                )
            if table == "works":
                connection.execute(
                    "INSERT INTO works(work_id,volume_id,source_type,payload_json) VALUES('W', ?, 'pdf', ?)",
                    (typed, json.dumps({field: payload_value})),
                )
                paragraph(connection)
                extracted = {"paragraphs": [{"work_id": "W"}]}
            elif table == "paragraphs":
                paragraph(connection, typed if field == "work_id" else None, volume_id=typed if field == "volume_id" else None,
                          payload=json.dumps({field: payload_value, "source_file_id": "A"}))
                extracted = {"page_anchors": [{"start_paragraph_id": "A-P"}]}
            else:
                connection.execute("INSERT INTO toc_entries(volume_id,work_id,payload_json) VALUES(?, ?, ?)",
                                   (typed if field == "volume_id" else None, typed if field == "work_id" else None,
                                    json.dumps({field: payload_value, "source_file_id": "A"})))
                extracted = {}
            py = python_result(connection, extracted)
        findings = run_sql(db)
    return {"name": name, "python": py, "findings": findings}


def direct_invalid_scenario(value: object, typed_owner: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="mefinder-json-review-") as tmp:
        db = Path(tmp) / "test.sqlite3"
        with closing(sqlite3.connect(db)) as connection, connection:
            connection.executescript(SCHEMA)
            source(connection, typed_owner, json.dumps({"source_file_id": value}))
            py = python_result(connection, {"source_files": [{"source_file_id": value}]}, typed_owner)
        findings = run_sql(db)
    return {"name": "direct_invalid_" + repr(value), "python_incoming": py, "findings": findings}
