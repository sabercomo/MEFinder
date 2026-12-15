"""Cross-release synthetic runtime check; never point this at a real library.

The seed process imports v0.6.9's code, not the candidate's.  MCP probes use
actual installed executables.  HTTP recovery runs from the respective source
checkout, with all external parser calls replaced by deterministic test doubles.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing, contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.request import ProxyHandler, Request, build_opener

BASE_SHA = "91998ec89c0b707bde1912441d4de545f5918a98"
QUOTE = "\u9752\u94dc\u6307\u5357\u9488\u8bb0\u5f55\u4e86\u8fd9\u6b21\u72ec\u7279\u7684\u89c2\u5bdf"
TAG = "upgrade-fixture/notes"
PROVIDER = "upgrade-fixture"
TABLES = (
    "source_files", "volumes", "works", "paragraphs", "pdf_pages",
    "pdf_page_mappings", "page_anchors", "document_groups", "document_group_members",
    "material_tags", "material_excerpts", "material_excerpt_tags",
)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def json_read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def json_write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(before, after, name):
    # Fail on lost records, changed ordering, offsets, pagination, etc. No
    # normalization of the actual application response is permitted here.
    require(before == after, f"upgrade changed {name}")


def database_snapshot(database):
    require(database.is_file(), "existing database disappeared")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
                "SQLite integrity check failed")
        out = {}
        for table in TABLES:
            cursor = db.execute(f'SELECT * FROM "{table}"')
            columns = [item[0] for item in cursor.description]
            rows = [list(row) for row in cursor]
            out[table] = {"columns": columns, "rows": sorted(rows, key=repr)}
        require(len(out["source_files"]["rows"]) == 9, "fixture must contain nine documents")
        require(len(out["paragraphs"]["rows"]) == 72, "fixture must contain 72 paragraphs")
        for table in ("pdf_pages", "pdf_page_mappings", "document_groups", "material_excerpts",
                      "material_excerpt_tags"):
            require(out[table]["rows"], f"fixture must contain {table}")
        return out


def use_source(source, *, baseline=False):
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    require((sha == BASE_SHA) == baseline, f"unexpected checkout: {sha}")
    sys.path.insert(0, str(source))
    import src.me_finder as app
    require(Path(app.__file__).resolve().is_relative_to(source), "wrong source import")
    if baseline:
        require(app.__version__ == "0.6.9", "baseline version mismatch")
    print(f"source={sha} version={app.__version__}", flush=True)


@contextmanager
def runtime_server(root):
    from src.me_finder.web import make_handler
    env = {"ME_FINDER_VISION_CONFIG": str(root / "config/vision_api.local.json"),
           "ME_FINDER_MINERU_CONFIG": str(root / "config/mineru_api.local.json"),
           "ME_FINDER_PREFERENCES": str(root / "config/preferences.json"),
           "ME_FINDER_MAGPIE_CONNECTION": str(root / "config/no-magpie.json")}
    cwd = Path.cwd()
    with patch.dict(os.environ, env):
        os.chdir(root)
        handler = server = None
        try:
            handler = make_handler(root / "data/index.sqlite3")
            handler.log_message = lambda *_args: None
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            if server is not None:
                server.shutdown()
                server.server_close()
            if handler is not None:
                handler.close_runtime()
            os.chdir(cwd)


def request(base, route, payload=None, *, pdf=None):
    headers = {}
    data = None
    if pdf is not None:
        data = pdf
        headers = {"Content-Type": "application/pdf", "X-File-Name": "upgrade-interrupted.pdf",
                   "X-PDF-Parse-Mode": "auto"}
    elif payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
    with build_opener(ProxyHandler({})).open(Request(base + route, data=data, headers=headers), timeout=30) as response:
        result = json.load(response)
    require(isinstance(result, dict) and not result.get("error"), f"request failed: {route}: {result}")
    return result


def wait_status(base, job, expected):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        result = request(base, "/api/import-status?job_id=" + job)
        if result.get("status") in (expected, "failed", "completed", "cancelled"):
            require(result.get("status") == expected, f"unexpected import status: {result}")
            return result
        time.sleep(.05)
    raise AssertionError(f"import never reached {expected}: {job}")


def source_search(database):
    from src.me_finder.application.script_search import execute_with_script_folding
    from src.me_finder.application.search_service import SearchRequest
    from src.me_finder.search.engine import SearchEngine
    cases = {
        "exact": SearchRequest(QUOTE, "exact", source_file_id="bench-000"),
        "group": SearchRequest("\u5386\u53f2\u6761\u4ef6", "exact", source_file_ids=("bench-000", "bench-003", "bench-006")),
        "compact": SearchRequest("socialrelations", "compact", source_file_id="bench-001"),
    }
    engine = SearchEngine(database)
    try:
        result = {name: execute_with_script_folding(engine, req, enabled=False) for name, req in cases.items()}
    finally:
        engine.close()
    for name, response in result.items():
        require(response["total"] > 0, f"empty baseline search: {name}")
    return json.loads(json.dumps(result, ensure_ascii=False))


def checkpoint(root):
    files = list((root / "corpus/processed/vision/results").rglob("page-000001.json"))
    require(len(files) == 1, f"expected exactly one completed first-page checkpoint: {files}")
    return files[0]


def model_bindings(base):
    result = request(base, "/api/vision-providers")
    rows = {p["id"]: p for p in result["providers"]}
    p = rows[PROVIDER]
    require(p["model"] == "vision-fixture" and p["text_model"] == "text-fixture", "role binding lost")
    require(set(p["enabled_models"]) == {"vision-fixture", "text-fixture"}, "enabled models lost")
    require(result["fallback_provider_id"] == PROVIDER and result["fallback_model"] == "vision-fixture"
            and result["auto_fallback_from_mineru"], "fallback binding lost")
    return {"provider": {k: p[k] for k in ("id", "model", "text_model", "model_mode", "enabled_models", "enabled")},
            "policy": {k: result[k] for k in ("fallback_provider_id", "fallback_model", "auto_fallback_from_mineru")}}


def seed(root, state):
    import fitz
    from scripts.performance_fixture import create_fixture
    from src.me_finder.materials.service import mutate_materials
    from src.me_finder.pdf.runtime_page_mapping import apply_mapping_to_database
    from src.me_finder.parsers.mineru_api import MinerUError
    from src.me_finder.parsers.openai_compatible import OpenAICompatibleVisionClient, VisionAPIError

    database = root / "data/index.sqlite3"
    if database.exists():
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
            require(db.execute("SELECT count(*) FROM source_files").fetchone() == (0,),
                    "refusing to overwrite a nonempty library")
    require(not state.exists(), "fixture state already exists")
    root.mkdir(parents=True, exist_ok=True)
    (root / "config").mkdir(exist_ok=True)
    if not (root / "config/pdf_imports.json").exists():
        json_write(root / "config/pdf_imports.json", {"documents": []})
    create_fixture(root, documents=7, paragraphs=8, alignment_paragraphs=8)
    # Use the historical live mapping writer; this is accepted automatic
    # calibration, not a manual desktop UI test.
    mapping = apply_mapping_to_database(database, "bench-000", [{
        "pdf_page_start": 0, "pdf_page_end": 1, "citation_page_start": "101",
        "number_style": "arabic", "confidence": 1.0, "method": "auto_sequence",
    }])
    require(mapping["pages"] == 2 and mapping["paragraphs"] == 8, "calibration not applied")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        raw = db.execute("SELECT text_raw FROM paragraphs WHERE paragraph_id=?", ("bench-000-p000000",)).fetchone()[0]
    offset = raw.index(QUOTE)
    excerpt = mutate_materials(database, {"action": "collect", "tags": [TAG], "selections": [{
        "source_id": "bench-000", "kind": "paragraph", "start_anchor": "bench-000-p000000",
        "end_anchor": "bench-000-p000000", "start_offset": offset, "end_offset": offset + len(QUOTE),
        "text": QUOTE,
    }]})
    require(excerpt["created"] == 1, "excerpt not persisted")
    excerpt_id = excerpt["excerpt_ids"][0]
    mutate_materials(database, {"action": "edit", "excerpt_id": excerpt_id, "note": "upgrade synthetic note"})
    with fitz.open() as doc:
        for i in range(2):
            doc.new_page(width=160, height=100).draw_rect(fitz.Rect(5, 5, 30 + i, 50), fill=(0, 0, 1))
        pdf = doc.tobytes()
    calls = []

    def extract(client, _image):
        calls.append((client.config.provider_id, client.config.model))
        if len(calls) == 2:
            raise VisionAPIError("synthetic interruption", stop_document=True)
        return "Synthetic first page survives an upgrade."

    with (patch("src.me_finder.import_assembly.detect_imported_pdf", return_value={
            "detected_pdf_type": "scanned", "pdf_page_count": 2}),
          patch("src.me_finder.import_assembly.parse_pdf_with_mineru", side_effect=MinerUError(
              "synthetic MinerU failure", allow_parser_fallback=True)) as mineru,
          patch.object(OpenAICompatibleVisionClient, "extract_page", autospec=True, side_effect=extract),
          runtime_server(root) as base):
        saved = request(base, "/api/vision-providers", {"action": "save_provider", "provider": {
            "id": PROVIDER, "name": PROVIDER, "api_base": "http://127.0.0.1:1/v1",
            "model": "vision-fixture", "text_model": "text-fixture", "enabled": True,
            "model_mode": "picked", "enabled_models": ["vision-fixture", "text-fixture"],
            "catalog_models": ["vision-fixture", "text-fixture"],
        }})
        require(saved["ok"], "provider not saved")
        request(base, "/api/vision-providers", {"action": "save_policy", "auto_fallback_from_mineru": True,
            "fallback_provider_id": PROVIDER, "fallback_model": "vision-fixture"})
        bindings = model_bindings(base)
        uploaded = request(base, "/api/import", pdf=pdf)
        require(uploaded["ok"], "old import not accepted")
        job = str(uploaded["job_id"])
        failed = wait_status(base, job, "failed")
        require(failed["can_resume"], "old import not resumable")
        require(mineru.call_count == 1 and calls == [(PROVIDER, "vision-fixture")] * 2, "old parser did not reach second page")
    journal = root / "corpus/processed/import_jobs" / f"{job}.json"
    record = json_read(journal)
    require(record["context"]["provider_id"] == PROVIDER and "vision_model" not in record["context"],
            "not a genuine pre-pinned-model journal")
    first = checkpoint(root)
    json_write(state, {"job": job, "checkpoint_hash": digest(first), "excerpt_id": excerpt_id,
                       "bindings": bindings, "database": database_snapshot(database),
                       "search": source_search(database)})
    print("v0.6.9 generated nonempty library, saved calibration/excerpt and interrupted real import", flush=True)


def verify(root, state):
    from src.me_finder.materials.service import mutate_materials
    from src.me_finder.parsers.openai_compatible import OpenAICompatibleVisionClient
    database = root / "data/index.sqlite3"
    before = json_read(state)
    compare(before["database"], database_snapshot(database), "persistent database rows")
    compare(before["search"], source_search(database), "exact/group/compact search responses")
    located = mutate_materials(database, {"action": "locate", "excerpt_id": before["excerpt_id"]})
    require(located["status"] == "located" and located["excerpt"]["text"] == QUOTE, "excerpt anchor no longer locates")
    first = checkpoint(root)
    compare(before["checkpoint_hash"], digest(first), "first-page checkpoint")
    calls = []

    def extract(client, _image):
        calls.append((client.config.provider_id, client.config.model))
        return "Synthetic second page recovered after upgrade."

    with (patch("src.me_finder.import_assembly.parse_pdf_with_mineru", side_effect=AssertionError("unexpected MinerU call")) as mineru,
          patch.object(OpenAICompatibleVisionClient, "extract_page", autospec=True, side_effect=extract),
          runtime_server(root) as base):
        compare(before["bindings"], model_bindings(base), "active model bindings")
        restored = request(base, "/api/import-resumable")["jobs"]
        require(before["job"] in [j["job_id"] for j in restored], "legacy journal not restored")
        require(not calls, "opening runtime submitted parser requests")
        resumed = request(base, "/api/import-resume", {"job_id": before["job"]})
        require(resumed["ok"], "resume not accepted")
        wait_status(base, before["job"], "completed")
        require(calls == [(PROVIDER, "vision-fixture")] and mineru.call_count == 0,
                f"resume requested wrong model or repeated pages: {calls}")
    compare(before["checkpoint_hash"], digest(first), "reused first-page checkpoint")
    require(not (root / "corpus/processed/import_jobs" / f'{before["job"]}.json').exists(), "finished journal not cleared")
    located = mutate_materials(database, {"action": "locate", "excerpt_id": before["excerpt_id"]})
    require(located["status"] == "located" and located["excerpt"]["text"] == QUOTE, "resume lost old excerpt")
    print("candidate source preserved nonempty database, search, bindings, and resumed only unfinished page", flush=True)


async def mcp_snapshot(exe, state, *, baseline):
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
    import anyio
    # Intentionally omit --runtime-root: test the installed sidecar's default
    # runtime resolution, not a separately injected path.
    calls = {
        "documents": ("list_documents", {}, "documents"),
        "quote": ("locate_quote", {"quote": QUOTE, "mode": "exact", "source_file_id": "bench-000"}, "matches"),
        "passages": ("search_passages", {"query": QUOTE, "source_file_id": "bench-000"}, "passages"),
        "reader": ("read_document_window", {"source_file_id": "bench-000", "count": 2}, "items"),
        "mapping": ("describe_page_mapping", {"source_file_id": "bench-000"}, "segments"),
        "tags": ("list_material_tags", {}, "tags"),
        "excerpts": ("read_tag_excerpts", {"tag": TAG}, "excerpts"),
    }
    out = {}
    with anyio.fail_after(90):
        async with stdio_client(StdioServerParameters(command=str(exe))) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                for key, (name, arguments, field) in calls.items():
                    result = await session.call_tool(name, arguments)
                    require(not result.is_error and isinstance(result.structuredContent, dict), f"MCP {name} failed")
                    data = result.structuredContent
                    require(data.get(field), f"MCP {name} returned empty {field}")
                    out[key] = data
    require(out["documents"]["total"] == 9 and out["mapping"]["calibrated_units"] == 2,
            "installed sidecar read wrong or uncalibrated runtime")
    excerpts = out["excerpts"]["excerpts"]
    require(any(item["text"] == QUOTE and item["citation_start"] == "101"
                and item["note"] == "upgrade synthetic note" for item in excerpts),
            "calibrated excerpt or note missing")
    if baseline:
        json_write(state, out)
    else:
        compare(json_read(state), out, "installed MCP responses")
    print(f"installed MCP {'baseline' if baseline else 'candidate'}: seven nonempty responses", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("seed", "verify", "mcp-before", "mcp-after"))
    p.add_argument("--source", type=Path)
    p.add_argument("--runtime", type=Path)
    p.add_argument("--exe", type=Path)
    p.add_argument("--state", type=Path, required=True)
    a = p.parse_args()
    # This script is a release-runner tool. Require an explicit CI-created
    # scratch directory outside the installed data, not a normal user's library.
    require(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_TEMP"),
            "only run against disposable CI runtime")
    require(a.state.resolve().is_relative_to(Path(os.environ["RUNNER_TEMP"]).resolve()), "state must be under RUNNER_TEMP")
    if a.phase in ("seed", "verify"):
        require(a.source is not None and a.runtime is not None, "source/runtime required")
        expected = Path(os.environ["LOCALAPPDATA"]) / "MEFinder/runtime"
        require(a.runtime.resolve() == expected.resolve(), "unexpected installed runtime path")
        use_source(a.source.resolve(), baseline=a.phase == "seed")
        (seed if a.phase == "seed" else verify)(a.runtime.resolve(), a.state.resolve())
    else:
        import anyio
        require(a.exe is not None and a.exe.is_file(), "installed sidecar required")
        # anyio.run does not forward keyword arguments to the coroutine.
        async def run():
            await mcp_snapshot(a.exe.resolve(), a.state.resolve(), baseline=a.phase == "mcp-before")
        anyio.run(run)


if __name__ == "__main__":
    main()
