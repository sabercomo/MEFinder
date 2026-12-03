from __future__ import annotations

import importlib.metadata
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from pathlib import Path
from unittest import mock

import anyio
from jsonschema import Draft202012Validator
from mcp.client import Client
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from src.me_finder import __version__
from src.me_finder.mcp_server import (
    CONTRACT,
    INPUT_VALIDATORS,
    TOOL_CONTRACTS,
    TOOL_HANDLERS,
    _call_tool,
    _execute_tool,
    create_server,
)
from src.me_finder.structured_reader import UnsupportedSourceType
from tests.mcp_v1_fixture import (
    CALIBRATED_QUOTE,
    PARALLEL_SOURCE_ID,
    PDF_SOURCE_ID,
    add_mcp_parallel_fixture,
    build_mcp_v1_fixture,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class MCPServerProtocolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.runtime_root = Path(self.temp_dir.name) / "runtime"
        build_mcp_v1_fixture(self.runtime_root / "data" / "index.sqlite3")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def server_parameters(
        self,
        *,
        runtime_root: Path | None = None,
        code: str | None = None,
        read_only: bool = False,
    ) -> StdioServerParameters:
        if code is None:
            args = [
                "-m",
                "src.me_finder.mcp_server",
                "--runtime-root",
                str(runtime_root or self.runtime_root),
            ]
            if read_only:
                args.append("--read-only")
        else:
            args = ["-c", code]
        return StdioServerParameters(
            command=sys.executable,
            args=args,
            cwd=PROJECT_ROOT,
            env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")},
        )

    @asynccontextmanager
    async def client(self, *, read_only: bool = False) -> AsyncIterator[ClientSession]:
        async with stdio_client(self.server_parameters(read_only=read_only)) as streams:
            async with ClientSession(*streams) as session:
                initialized = await session.initialize()
                if read_only:
                    self.assertIn("只读", initialized.instructions)
                yield session

    def test_parallel_tool_requires_agent_calibration_and_abstention(self) -> None:
        description = next(
            tool["description"]
            for tool in CONTRACT["tools"]
            if tool["name"] == "find_parallel_passages"
        )
        for expected in (
            "Agent 校准模式",
            "anchor_distance",
            "confirmed",
            "ambiguous",
            "unavailable",
            "不得硬选",
        ):
            self.assertIn(expected, description)

    def test_initialize_tools_list_and_all_tool_calls(self) -> None:
        async def scenario() -> None:
            error_path = Path(self.temp_dir.name) / "protocol-stderr.log"
            with error_path.open("w+", encoding="utf-8") as errlog:
                started = time.monotonic()
                async with stdio_client(
                    self.server_parameters(),
                    errlog=errlog,
                ) as streams:
                    async with ClientSession(*streams) as session:
                        initialized = await session.initialize()
                        self.assertLess(time.monotonic() - started, 10)
                        self.assertEqual(initialized.server_info.name, "mefinder")
                        self.assertEqual(initialized.server_info.version, __version__)
                        self.assertEqual(
                            initialized.instructions,
                            CONTRACT["server"]["instructions"],
                        )

                        listed = await session.list_tools()
                        contract_tools = {
                            item["name"]: item for item in CONTRACT["tools"]
                        }
                        expected_defs = {
                            "list_material_tags": set(),
                            "read_tag_excerpts": set(),
                            "list_documents": {
                                "document",
                                "document_work",
                                "nullable_string",
                            },
                            "locate_quote": {
                                "citation_page",
                                "context_item",
                                "match",
                                "nullable_nonnegative_integer",
                                "nullable_string",
                                "page_mapping",
                                "physical_page",
                                "quote_section",
                                "reader_cursor",
                            },
                            "read_document_window": {
                                "citation_formats",
                                "citation_page",
                                "document_section",
                                "nullable_nonnegative_integer",
                                "nullable_string",
                                "page_mapping",
                                "physical_page",
                                "reader_item",
                                "reader_source",
                            },
                            "list_sections": {
                                "document_section",
                                "nullable_nonnegative_integer",
                                "nullable_string",
                                "reader_source",
                            },
                            "describe_page_mapping": {
                                "nullable_string",
                                "page_mapping_record",
                                "page_mapping_segment",
                                "reader_source",
                            },
                            "verify_quotes": {
                                "citation_page",
                                "context_item",
                                "match",
                                "nullable_nonnegative_integer",
                                "nullable_string",
                                "page_mapping",
                                "physical_page",
                                "quote_section",
                                "reader_cursor",
                                "verify_result",
                            },
                            "diff_quote": {
                                "citation_page",
                                "context_item",
                                "diff_segment",
                                "diff_stats",
                                "match",
                                "nullable_nonnegative_integer",
                                "nullable_string",
                                "page_mapping",
                                "physical_page",
                                "quote_section",
                                "reader_cursor",
                            },
                            "search_passages": {
                                "citation_page",
                                "context_item",
                                "nullable_nonnegative_integer",
                                "nullable_string",
                                "page_mapping",
                                "passage",
                                "passage_citation",
                                "physical_page",
                                "reader_cursor",
                                "relevance",
                            },
                            "find_parallel_passages": {
                                "citation_page",
                                "context_item",
                                "nullable_nonnegative_integer",
                                "nullable_string",
                                "parallel_candidate",
                                "parallel_correspondence",
                                "parallel_passage",
                                "parallel_segment_context",
                                "parallel_source",
                                "parallel_target",
                                "physical_page",
                                "reader_cursor",
                            },
                            "read_bibliographic_pages": {
                                "bibliographic_page",
                                "citation_page",
                                "nullable_nonnegative_integer",
                                "nullable_string",
                                "physical_page",
                                "reader_source",
                            },
                            "read_bibliographic_metadata": {
                                "bibliographic_field",
                                "bibliographic_update_request",
                                "nullable_string",
                                "reader_source",
                            },
                            "propose_bibliographic_update": {"nullable_string"},
                            "confirm_bibliographic_update": set(),
                            "propose_alignment_correction": {"override_segment"},
                            "confirm_alignment_correction": set(),
                            "revoke_alignment_correction": set(),
                            "list_alignment_corrections": {
                                "override_record",
                                "nullable_string",
                            },
                        }
                        self.assertEqual(
                            [item.name for item in listed.tools],
                            list(contract_tools),
                        )
                        for tool in listed.tools:
                            expected = contract_tools[tool.name]
                            self.assertEqual(tool.title, expected["title"])
                            self.assertEqual(tool.description, expected["description"])
                            self.assertEqual(
                                tool.input_schema,
                                expected["inputSchema"],
                            )
                            self.assertEqual(
                                tool.annotations.model_dump(
                                    by_alias=True,
                                    exclude_none=True,
                                ),
                                expected["annotations"],
                            )
                            self.assertEqual(
                                set(tool.output_schema["$defs"]),
                                expected_defs[tool.name],
                            )

                        documents = await session.call_tool("list_documents", {})
                        located = await session.call_tool(
                            "locate_quote",
                            {
                                "quote": CALIBRATED_QUOTE,
                                "mode": "exact",
                                "source_file_id": PDF_SOURCE_ID,
                            },
                        )
                        window = await session.call_tool(
                            "read_document_window",
                            {
                                "source_file_id": PDF_SOURCE_ID,
                                "count": 2,
                            },
                        )
                        passages = await session.call_tool(
                            "search_passages",
                            {"query": "可复核证据"},
                        )
                        parallel = await session.call_tool(
                            "find_parallel_passages",
                            {"quote": CALIBRATED_QUOTE, "mode": "exact"},
                        )
                        results = {
                            "list_documents": documents,
                            "locate_quote": located,
                            "read_document_window": window,
                            "search_passages": passages,
                            "find_parallel_passages": parallel,
                        }
                        for name, result in results.items():
                            self.assertFalse(result.is_error)
                            self.assertEqual(len(result.content), 1)
                            tool = next(
                                item for item in listed.tools if item.name == name
                            )
                            Draft202012Validator(tool.output_schema).validate(
                                result.structured_content
                            )
                        self.assertEqual(documents.structured_content["total"], 2)
                        self.assertEqual(located.structured_content["total"], 1)
                        self.assertEqual(len(window.structured_content["items"]), 2)
                        self.assertGreaterEqual(
                            len(passages.structured_content["passages"]), 1
                        )
                        self.assertEqual(
                            parallel.structured_content["correspondences"], []
                        )
                        self.assertEqual(
                            passages.structured_content["passages"][0]["relevance"][
                                "rank"
                            ],
                            1,
                        )
                        self.assertNotIn(CALIBRATED_QUOTE, located.content[0].text)
                errlog.seek(0)
                self.assertEqual(errlog.read(), "")

        anyio.run(scenario)

    def test_read_only_tools_match_full_mode_and_reject_pending_changes(self) -> None:
        database = self.runtime_root / "data" / "index.sqlite3"
        add_mcp_parallel_fixture(database)
        source = {"source_file_id": PDF_SOURCE_ID}
        quote = {**source, "quote": CALIBRATED_QUOTE}
        reads = {
            "list_documents": {},
            "locate_quote": quote,
            "read_document_window": {**source, "count": 2},
            "list_sections": source,
            "describe_page_mapping": source,
            "verify_quotes": {**source, "quotes": [CALIBRATED_QUOTE]},
            "diff_quote": quote,
            "search_passages": {**source, "query": "可复核证据"},
            "find_parallel_passages": {**quote, "target_source_file_id": PARALLEL_SOURCE_ID},
            "read_bibliographic_pages": source,
            "read_bibliographic_metadata": source,
            "list_alignment_corrections": source,
            "list_material_tags": {},
            "read_tag_excerpts": {"tag": "研究"},
        }
        bibliographic = {
            **source,
            "fields": [{"field": "isbn", "value": "9787010000000", "evidence_text": "合成版权页 ISBN 9787010000000"}],
        }
        alignment = {
            **source,
            "target_source_file_id": PARALLEL_SOURCE_ID,
            "source_segment_ids": ["fixture-parallel-source-segment"],
            "target_segment_ids": ["fixture-parallel-target-segment"],
        }

        async def successful(session: ClientSession, name: str, arguments: dict) -> dict:
            result = await session.call_tool(name, arguments)
            self.assertFalse(result.is_error, (name, result.structured_content))
            return result.structured_content

        async def scenario() -> None:
            async with self.client() as full:
                full_tools = (await full.list_tools()).tools
                # Mint genuine pending IDs and tokens in the synthetic library.
                book = await successful(full, "propose_bibliographic_update", bibliographic)
                link = await successful(full, "propose_alignment_correction", alignment)
                self.assertTrue(book["confirmation_token"])
                self.assertTrue(link["confirmation_token"])
                writes = {
                    "propose_bibliographic_update": bibliographic,
                    "propose_alignment_correction": alignment,
                    "confirm_bibliographic_update": {
                        "request_id": book["request_id"],
                        "confirmation_token": book["confirmation_token"],
                    },
                    "confirm_alignment_correction": {
                        "override_id": link["override_id"],
                        "confirmation_token": link["confirmation_token"],
                    },
                    "revoke_alignment_correction": {"override_id": link["override_id"]},
                }
                self.assertEqual({tool.name for tool in full_tools}, reads.keys() | writes.keys())
                expected = {name: await successful(full, name, args) for name, args in reads.items()}
                before = database.read_bytes()
                async with self.client(read_only=True) as reader:
                    # Call by name before tools/list. Even a valid token cannot enable writes.
                    for name, args in writes.items():
                        with self.subTest(tool=name):
                            result = await reader.call_tool(name, args)
                            self.assertTrue(result.is_error)
                            error = result.structured_content["error"]
                            self.assertEqual(error["code"], "tool_disabled")
                            self.assertFalse(error["retryable"])
                            Draft202012Validator(CONTRACT["errorSchema"]).validate(
                                result.structured_content
                            )
                    listed = (await reader.list_tools()).tools
                    self.assertEqual(listed, [tool for tool in full_tools if tool.name in reads])
                    for name, args in reads.items():
                        with self.subTest(tool=name):
                            self.assertEqual(await successful(reader, name, args), expected[name])
                self.assertEqual(database.read_bytes(), before)
                # Read-only attempts left both original confirmations usable locally.
                for name in ("confirm_bibliographic_update", "confirm_alignment_correction"):
                    await successful(full, name, writes[name])

        anyio.run(scenario)

    def test_read_only_locates_quotes_without_rebuilding_an_old_fts_index(self) -> None:
        database = self.runtime_root / "data" / "index.sqlite3"
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("DROP TABLE paragraphs_fts")
        before = database.read_bytes()

        async def scenario() -> None:
            async with self.client(read_only=True) as reader:
                result = await reader.call_tool("locate_quote", {
                    "source_file_id": PDF_SOURCE_ID, "quote": CALIBRATED_QUOTE, "mode": "exact",
                })
                self.assertFalse(result.is_error, result.structured_content)
                [match] = result.structured_content["matches"]
                self.assertEqual(match["source_file_id"], PDF_SOURCE_ID)
                self.assertEqual(match["match_type"], "exact")
                self.assertEqual(match["matched_text"], CALIBRATED_QUOTE)

        anyio.run(scenario)
        self.assertEqual(database.read_bytes(), before)

    def test_reads_saved_tag_tree_and_excerpts_over_stdio(self) -> None:
        from src.me_finder.database import build_database, delete_source_from_database
        from src.me_finder.materials.service import mutate_materials
        from tests.test_materials import SOURCE_ID, TEXTS, document, selection

        db = self.runtime_root / "data" / "index.sqlite3"
        build_database(document(TEXTS), db)
        mutate_materials(db, {"action": "collect", "tags": ["研究", "研究/光谱"],
                              "selections": [selection(TEXTS[0])]})
        mutate_materials(db, {"action": "collect", "tags": ["研究/制备"],
                              "selections": [selection(TEXTS[1], index=1)]})
        delete_source_from_database(SOURCE_ID, db, backup_existing=False)
        before = db.read_bytes()

        async def scenario() -> None:
            async with stdio_client(self.server_parameters()) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    tools = {tool.name: tool for tool in (await session.list_tools()).tools}

                    async def read(name: str, arguments: dict) -> dict:
                        result = await session.call_tool(name, arguments)
                        self.assertFalse(result.is_error)
                        Draft202012Validator(tools[name].output_schema).validate(result.structured_content)
                        return result.structured_content

                    tags = await read("list_material_tags", {})
                    self.assertEqual(tags["total"], 3)
                    self.assertEqual(tags["tags"][0], {"path": "研究", "excerpt_count": 2})
                    first = await read("read_tag_excerpts", {"tag": "研究", "limit": 1})
                    self.assertEqual(first["total"], 2)
                    self.assertTrue(first["has_more"])
                    self.assertEqual(first["excerpts"][0]["text"], TEXTS[1])
                    next_page = await read("read_tag_excerpts", {"tag": "研究", "limit": 1, "offset": 1})
                    excerpt = next_page["excerpts"][0]
                    self.assertFalse(next_page["has_more"])
                    self.assertEqual(excerpt["text"], TEXTS[0])
                    self.assertEqual(excerpt["tags"], ["研究", "研究/光谱"])
                    self.assertEqual(excerpt["citation_start"], "38")
                    self.assertEqual(excerpt["start_anchor"], selection(TEXTS[0])["start_anchor"])
                    empty = await read("read_tag_excerpts", {"tag": "不存在"})
                    self.assertEqual(empty["excerpts"], [])

        anyio.run(scenario)
        self.assertEqual(db.read_bytes(), before)

    def test_missing_index_initializes_and_returns_known_error(self) -> None:
        async def scenario() -> None:
            missing_root = Path(self.temp_dir.name) / "missing-runtime"
            error_path = Path(self.temp_dir.name) / "missing-stderr.log"
            with error_path.open("w+", encoding="utf-8") as errlog:
                async with stdio_client(
                    self.server_parameters(runtime_root=missing_root),
                    errlog=errlog,
                ) as streams:
                    async with ClientSession(*streams) as session:
                        initialized = await session.initialize()
                        self.assertEqual(initialized.server_info.name, "mefinder")
                        result = await session.call_tool("list_documents", {})
                        self.assertTrue(result.is_error)
                        Draft202012Validator(CONTRACT["errorSchema"]).validate(
                            result.structured_content
                        )
                        self.assertEqual(
                            result.structured_content["error"]["code"],
                            "index_not_found",
                        )

        anyio.run(scenario)

    def test_parallel_passage_tool_returns_persisted_alignment_over_stdio(self) -> None:
        add_mcp_parallel_fixture(self.runtime_root / "data" / "index.sqlite3")

        async def scenario() -> None:
            async with stdio_client(self.server_parameters()) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    result = await session.call_tool(
                        "find_parallel_passages",
                        {
                            "quote": CALIBRATED_QUOTE,
                            "mode": "exact",
                            "source_file_id": PDF_SOURCE_ID,
                            "target_source_file_id": PARALLEL_SOURCE_ID,
                        },
                    )
                    self.assertFalse(result.is_error, result.structured_content)
                    self.assertEqual(
                        result.structured_content["candidate_set_count"], 1
                    )
                    self.assertEqual(
                        result.structured_content["correspondences"][0]["candidates"]
                        [1]["text"],
                        "Technical judgments must be supported by verifiable evidence.",
                    )

        anyio.run(scenario)

    def test_invalid_input_and_missing_source_are_distinct_errors(self) -> None:
        async def scenario() -> None:
            error_path = Path(self.temp_dir.name) / "errors-stderr.log"
            with error_path.open("w+", encoding="utf-8") as errlog:
                async with stdio_client(
                    self.server_parameters(),
                    errlog=errlog,
                ) as streams:
                    async with ClientSession(*streams) as session:
                        await session.initialize()
                        invalid = await session.call_tool("locate_quote", {})
                        missing = await session.call_tool(
                            "locate_quote",
                            {
                                "quote": CALIBRATED_QUOTE,
                                "source_file_id": "missing-source",
                            },
                        )
                        self.assertEqual(
                            invalid.structured_content["error"]["code"],
                            "invalid_input",
                        )
                        self.assertEqual(
                            missing.structured_content["error"]["code"],
                            "source_not_found",
                        )

        anyio.run(scenario)

    def test_stdio_keeps_handler_prints_out_of_protocol_frames(self) -> None:
        code = """
from src.me_finder.mcp_server import create_server, run_stdio_server

class NoisyService:
    def list_documents(self, **arguments):
        print("handler-noise")
        return {
            "schema_version": "1",
            "total": 0,
            "has_more": False,
            "documents": [],
        }

run_stdio_server(create_server(NoisyService()))
"""

        async def scenario() -> None:
            error_path = Path(self.temp_dir.name) / "noise-stderr.log"
            with error_path.open("w+", encoding="utf-8") as errlog:
                async with stdio_client(
                    self.server_parameters(code=code),
                    errlog=errlog,
                ) as streams:
                    async with ClientSession(*streams) as session:
                        await session.initialize()
                        result = await session.call_tool("list_documents", {})
                        self.assertFalse(result.is_error)
                        self.assertEqual(result.structured_content["total"], 0)
                errlog.seek(0)
                self.assertIn("handler-noise", errlog.read())

        anyio.run(scenario)


class MCPToolDispatchTests(unittest.TestCase):
    """分发表、入参校验表与契约必须是同一组工具名。

    过去 _execute_tool 是 if/elif 链，最后一个分支是隐式兜底：往契约里加了新
    工具却忘了加分支时，请求会被静默当成 read_document_window 执行。改成表驱
    动后，这里冻结三者一致。
    """

    def test_dispatch_table_matches_contract_and_validators(self) -> None:
        contract_tools = {str(item["name"]) for item in CONTRACT["tools"]}
        self.assertEqual(set(TOOL_HANDLERS), contract_tools)
        self.assertEqual(set(INPUT_VALIDATORS), contract_tools)

    def test_read_only_fails_closed_for_unclassified_tools(self) -> None:
        service = mock.Mock()
        with (
            mock.patch.dict(TOOL_CONTRACTS["list_documents"], annotations={}),
            mock.patch.dict(TOOL_CONTRACTS["list_sections"], annotations={"readOnlyHint": "true"}),
        ):
            server = create_server(service, read_only=True)

        async def scenario() -> None:
            async with Client(server) as client:
                names = {tool.name for tool in (await client.list_tools()).tools}
                self.assertIn("locate_quote", names)
                for name in ("list_documents", "list_sections"):
                    self.assertNotIn(name, names)
                    denied = await client.call_tool(name, {})
                    self.assertEqual(denied.structured_content["error"]["code"], "tool_disabled")
                unknown = await client.call_tool("no_such_tool", {})
                self.assertEqual(unknown.structured_content["error"]["code"], "invalid_input")

        anyio.run(scenario)
        self.assertEqual(service.method_calls, [])

    def test_unknown_tool_raises_instead_of_falling_through(self) -> None:
        with self.assertRaises(ValueError):
            _execute_tool(object(), "no_such_tool", {})


class MCPServerErrorMappingTests(unittest.TestCase):
    class FailingService:
        def __init__(self, error: Exception) -> None:
            self.error = error

        def list_documents(self, **arguments) -> dict[str, object]:
            raise self.error

    def error_code(self, error: Exception) -> str:
        result = _call_tool(self.FailingService(error), "list_documents", {})
        self.assertTrue(result.is_error)
        Draft202012Validator(CONTRACT["errorSchema"]).validate(
            result.structured_content
        )
        return result.structured_content["error"]["code"]

    def test_known_runtime_errors_are_mapped(self) -> None:
        self.assertEqual(
            self.error_code(UnsupportedSourceType("unsupported")),
            "unsupported_source_type",
        )
        self.assertEqual(
            self.error_code(sqlite3.OperationalError("locked")),
            "index_unavailable",
        )

    def test_unknown_error_is_logged_and_sanitized(self) -> None:
        with mock.patch(
            "src.me_finder.mcp_server.LOGGER.exception"
        ) as logged:
            result = _call_tool(
                self.FailingService(RuntimeError("private failure detail")),
                "list_documents",
                {},
            )
        self.assertEqual(
            result.structured_content["error"]["code"],
            "internal_error",
        )
        self.assertNotIn("private failure detail", result.content[0].text)
        logged.assert_called_once()

    def test_sdk_dependency_is_pinned_for_both_release_targets(self) -> None:
        self.assertEqual(importlib.metadata.version("mcp"), "2.0.0")
        for name in ("requirements-macos.txt", "requirements-windows.txt"):
            requirements = (PROJECT_ROOT / name).read_text(encoding="utf-8")
            self.assertIn("mcp==2.0.0", requirements.splitlines())


if __name__ == "__main__":
    unittest.main()
