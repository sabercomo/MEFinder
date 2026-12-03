"""STDIO MCP adapter for the local literature-verification service."""

from __future__ import annotations

import argparse
import copy
import json
import logging
import os
import shlex
import shutil
import sqlite3
import subprocess
import sys
from contextlib import nullcontext, redirect_stdout
from pathlib import Path
from typing import Callable, Mapping, Sequence

import anyio
from jsonschema import Draft202012Validator, ValidationError
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp_types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
    ToolAnnotations,
)

from . import __version__
from .application import LiteratureVerificationService
from .persistence.connection import read_only_index_access
from .structured_reader import SourceNotFound, UnsupportedSourceType


LOGGER = logging.getLogger(__name__)
CONTRACT_PATH = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "contracts"
    / "v0.5.1-mcp-v1-tools.json"
)
ERROR_MESSAGES = {
    "invalid_input": "输入参数不符合工具契约。",
    "tool_disabled": "当前 MCP 连接为只读，该工具已禁用。",
    "index_not_found": "当前 MEFinder 数据目录中没有文献索引。",
    "index_unavailable": "MEFinder 文献索引暂时不可用。",
    "source_not_found": "未找到指定文献。",
    "unsupported_source_type": "该文献类型不支持结构化阅读。",
    "internal_error": "MEFinder MCP 内部错误。",
}


def _load_contract() -> dict[str, object]:
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


CONTRACT = _load_contract()
TOOL_CONTRACTS = {
    str(item["name"]): item
    for item in CONTRACT["tools"]
    if isinstance(item, Mapping)
}
ERROR_RETRYABILITY = {
    str(item["code"]): bool(item["retryable"])
    for item in CONTRACT["errors"]
    if isinstance(item, Mapping)
}
INPUT_VALIDATORS = {
    name: Draft202012Validator(tool["inputSchema"])
    for name, tool in TOOL_CONTRACTS.items()
}


def _definition_references(value: object) -> set[str]:
    references: set[str] = set()
    if isinstance(value, Mapping):
        reference = value.get("$ref")
        if isinstance(reference, str) and reference.startswith("#/$defs/"):
            references.add(reference.removeprefix("#/$defs/"))
        for nested in value.values():
            references.update(_definition_references(nested))
    elif isinstance(value, list):
        for nested in value:
            references.update(_definition_references(nested))
    return references


def _advertised_output_schema(tool: Mapping[str, object]) -> dict[str, object]:
    schema = copy.deepcopy(tool["outputSchema"])
    definitions = CONTRACT["$defs"]
    required = _definition_references(schema)
    pending = set(required)
    while pending:
        name = pending.pop()
        nested = _definition_references(definitions[name])
        pending.update(nested - required)
        required.update(nested)
    schema["$defs"] = {
        name: copy.deepcopy(definition)
        for name, definition in definitions.items()
        if name in required
    }
    return schema


def _tool_definitions() -> list[Tool]:
    return [
        Tool(
            name=name,
            title=str(tool["title"]),
            description=str(tool["description"]),
            inputSchema=copy.deepcopy(tool["inputSchema"]),
            outputSchema=_advertised_output_schema(tool),
            annotations=ToolAnnotations.model_validate(tool.get("annotations", {})),
        )
        for name, tool in TOOL_CONTRACTS.items()
    ]


TOOLS = _tool_definitions()


def _success_text(tool_name: str, result: Mapping[str, object]) -> str:
    if tool_name == "list_material_tags":
        return f"找到 {result['total']} 个素材标签。"
    if tool_name == "read_tag_excerpts":
        return f"找到 {result['total']} 条文字摘录。"
    if tool_name == "list_documents":
        return f"找到 {result['total']} 篇文献。"
    if tool_name == "locate_quote":
        return f"找到 {result['total']} 个原句候选。"
    if tool_name == "search_passages":
        return f"按相关性召回了 {len(result['passages'])} 段原文（相关性排序，非逐字命中）。"
    if tool_name == "find_parallel_passages":
        return (
            f"返回 {result['candidate_set_count']} 组待 Agent 校准的跨版本候选，"
            f"共 {len(result['correspondences'])} 个对照结果。"
        )
    if tool_name == "verify_quotes":
        return (
            f"核对了 {result['total']} 条引文："
            f"{result['verified_count']} 条逐字命中，"
            f"{result['approximate_count']} 条疑似错引，"
            f"{result['not_found_count']} 条未找到。"
        )
    if tool_name == "diff_quote":
        return {
            "identical": "引文与原句完全一致。",
            "different": "引文与原句存在差异，详见 diff。",
            "not_found": "未在索引中找到可比对的原句。",
        }[str(result["status"])]
    if tool_name == "read_bibliographic_pages":
        likely = sum(
            1
            for group in (result["front"], result["back"])
            for page in group
            if page.get("likely_copyright_page")
        )
        return (
            f"读取了前部 {len(result['front'])} 页、尾部 {len(result['back'])} 页候选，"
            f"其中 {likely} 页疑似版权页。"
        )
    if tool_name == "read_bibliographic_metadata":
        present = sum(
            1 for field in result["fields"] if field["status"] == "present"
        )
        return (
            f"题录字段 {present}/{len(result['fields'])} 已填，"
            f"缺失 {len(result['missing_fields'])} 项，存疑 {len(result['invalid_fields'])} 项。"
        )
    if tool_name == "list_sections":
        if not result["sections"]:
            return "该文献没有可识别的章节标题，请用 read_document_window 按位置阅读。"
        return f"共 {len(result['sections'])} 个章节，可按 section_index 读取。"
    if tool_name == "describe_page_mapping":
        return (
            f"页码映射分 {len(result['segments'])} 段，"
            f"{result['calibrated_units']}/{result['total_units']} 个位置有可引用页码。"
        )
    if tool_name == "propose_bibliographic_update":
        fills = sum(1 for item in result["fields"] if item["action"] == "fill")
        conflicts = sum(1 for item in result["fields"] if item["action"] == "conflict")
        if result["request_id"] is None:
            return f"没有可补的空字段（{conflicts} 项与已有值冲突，已有值保留），未记录请求。"
        return (
            f"已记录待确认的书目补全：{fills} 个空字段待填，{conflicts} 项冲突不会覆盖。"
            "尚未写入。请把每个字段的值与原书依据交给用户复核，用户明确同意后再用 "
            f"request_id 与 confirmation_token 确认。request_id={result['request_id']}"
        )
    if tool_name == "confirm_bibliographic_update":
        return str(result["note"])
    if tool_name == "propose_alignment_correction":
        return (
            "已记录待确认的对齐修正提议，尚未生效。请向用户复核源句与目标段及判断依据，"
            f"用户明确同意后再用 override_id 与 confirmation_token 确认。override_id={result['override_id']}"
        )
    if tool_name == "confirm_alignment_correction":
        return (
            "对齐修正已确认生效，普通阅读与查询将优先采用它。"
            f"override_id={result['override_id']}"
        )
    if tool_name == "revoke_alignment_correction":
        return (
            f"已撤销对齐修正（原状态 {result['previous_status']}），该选区恢复使用自动对齐，"
            "可随时重新提议。"
        )
    if tool_name == "list_alignment_corrections":
        return f"共 {result['total']} 条人工对齐修正记录。"
    return f"读取了 {len(result['items'])} 个文献位置。"


def _error_result(code: str) -> CallToolResult:
    payload = {
        "schema_version": "1",
        "error": {
            "code": code,
            "message": ERROR_MESSAGES[code],
            "retryable": ERROR_RETRYABILITY[code],
        },
    }
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            )
        ],
        structuredContent=payload,
        isError=True,
    )


# One entry per advertised tool.  A table (rather than an if/elif chain with a
# fallthrough) keeps an unregistered name from being silently executed as some
# other tool; ``test_mcp_server`` asserts these keys equal the contract's.
TOOL_HANDLERS: dict[
    str,
    Callable[[LiteratureVerificationService, Mapping[str, object]], dict[str, object]],
] = {
    "list_material_tags": lambda service, arguments: service.list_material_tags(),
    "read_tag_excerpts": lambda service, arguments: service.read_tag_excerpts(
        arguments["tag"], limit=arguments.get("limit", 20), offset=arguments.get("offset", 0),
    ),
    "list_documents": lambda service, arguments: service.list_documents(
        query=arguments.get("query"),
        source_type=arguments.get("source_type", "all"),
        limit=arguments.get("limit", 20),
    ),
    "locate_quote": lambda service, arguments: service.locate_quote(
        arguments["quote"],
        mode=arguments.get("mode", "auto"),
        source_file_id=arguments.get("source_file_id"),
        source_type=arguments.get("source_type", "all"),
        limit=arguments.get("limit", 5),
    ),
    "verify_quotes": lambda service, arguments: service.verify_quotes(
        arguments["quotes"],
        mode=arguments.get("mode", "auto"),
        source_file_id=arguments.get("source_file_id"),
        source_type=arguments.get("source_type", "all"),
        matches_per_quote=arguments.get("matches_per_quote", 1),
    ),
    "search_passages": lambda service, arguments: service.search_passages(
        arguments["query"],
        source_file_id=arguments.get("source_file_id"),
        source_type=arguments.get("source_type", "all"),
        limit=arguments.get("limit", 10),
    ),
    "find_parallel_passages": lambda service, arguments: (
        service.find_parallel_passages(
            arguments["quote"],
            mode=arguments.get("mode", "auto"),
            source_file_id=arguments.get("source_file_id"),
            target_source_file_id=arguments.get("target_source_file_id"),
            target_language_code=arguments.get("target_language_code"),
            limit=arguments.get("limit", 5),
        )
    ),
    "diff_quote": lambda service, arguments: service.diff_quote(
        arguments["quote"],
        source_file_id=arguments.get("source_file_id"),
        source_type=arguments.get("source_type", "all"),
        mode=arguments.get("mode", "fuzzy"),
    ),
    "read_bibliographic_pages": lambda service, arguments: (
        service.read_bibliographic_pages(
            arguments["source_file_id"],
            front=arguments.get("front", 5),
            back=arguments.get("back", 5),
        )
    ),
    "read_bibliographic_metadata": lambda service, arguments: (
        service.read_bibliographic_metadata(arguments["source_file_id"])
    ),
    "read_document_window": lambda service, arguments: (
        service.read_document_window(
            arguments["source_file_id"],
            start=arguments.get("start"),
            count=arguments.get("count", 10),
            section_index=arguments.get("section_index"),
        )
    ),
    "list_sections": lambda service, arguments: (
        service.list_sections(arguments["source_file_id"])
    ),
    "describe_page_mapping": lambda service, arguments: (
        service.describe_page_mapping(arguments["source_file_id"])
    ),
    "propose_bibliographic_update": lambda service, arguments: (
        service.propose_bibliographic_update(
            source_file_id=arguments["source_file_id"],
            fields=arguments["fields"],
        )
    ),
    "confirm_bibliographic_update": lambda service, arguments: (
        service.confirm_bibliographic_update(
            request_id=arguments["request_id"],
            confirmation_token=arguments["confirmation_token"],
        )
    ),
    "propose_alignment_correction": lambda service, arguments: (
        service.propose_alignment_correction(
            source_file_id=arguments["source_file_id"],
            target_source_file_id=arguments["target_source_file_id"],
            source_segment_ids=arguments["source_segment_ids"],
            target_segment_ids=arguments["target_segment_ids"],
            evidence=arguments.get("evidence"),
        )
    ),
    "confirm_alignment_correction": lambda service, arguments: (
        service.confirm_alignment_correction(
            override_id=arguments["override_id"],
            confirmation_token=arguments["confirmation_token"],
        )
    ),
    "revoke_alignment_correction": lambda service, arguments: (
        service.revoke_alignment_correction(
            override_id=arguments["override_id"],
        )
    ),
    "list_alignment_corrections": lambda service, arguments: (
        service.list_alignment_corrections(
            source_file_id=arguments.get("source_file_id"),
            target_source_file_id=arguments.get("target_source_file_id"),
            status=arguments.get("status"),
            limit=arguments.get("limit", 50),
        )
    ),
}


def _execute_tool(
    service: LiteratureVerificationService,
    tool_name: str,
    arguments: Mapping[str, object],
) -> dict[str, object]:
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        raise ValueError(f"unknown MCP tool: {tool_name}")
    return handler(service, arguments)


def _call_tool(
    service: LiteratureVerificationService,
    tool_name: str,
    arguments: Mapping[str, object],
) -> CallToolResult:
    validator = INPUT_VALIDATORS.get(tool_name)
    if validator is None:
        return _error_result("invalid_input")
    try:
        validator.validate(arguments)
        result = _execute_tool(service, tool_name, arguments)
    except ValidationError:
        return _error_result("invalid_input")
    except UnsupportedSourceType:
        return _error_result("unsupported_source_type")
    except SourceNotFound:
        return _error_result("source_not_found")
    except FileNotFoundError:
        return _error_result("index_not_found")
    except ValueError:
        return _error_result("invalid_input")
    except (sqlite3.Error, OSError):
        return _error_result("index_unavailable")
    except Exception:
        LOGGER.exception("Unhandled MCP tool error: %s", tool_name)
        return _error_result("internal_error")
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=_success_text(tool_name, result),
            )
        ],
        structuredContent=result,
        isError=False,
    )


def create_server(
    service: LiteratureVerificationService | None = None,
    *,
    read_only: bool = False,
) -> Server[dict[str, object]]:
    """Create one MCP server with its own tool visibility and dispatch policy."""
    verification_service = service or LiteratureVerificationService()
    # Only an explicit boolean in the bundled contract grants read-only access.
    available_tools = {
        tool.name: tool
        for tool in TOOLS
        if not read_only
        or TOOL_CONTRACTS[tool.name].get("annotations", {}).get("readOnlyHint") is True
    }

    async def list_tools(
        _context: object,
        _params: PaginatedRequestParams | None,
    ) -> ListToolsResult:
        return ListToolsResult(tools=list(available_tools.values()))

    async def call_tool(
        _context: object,
        params: CallToolRequestParams,
    ) -> CallToolResult:
        if params.name not in available_tools:
            code = "tool_disabled" if params.name in TOOL_CONTRACTS else "invalid_input"
            return _error_result(code)
        with read_only_index_access() if read_only else nullcontext():
            return _call_tool(verification_service, params.name, params.arguments or {})

    server_contract = CONTRACT["server"]
    return Server(
        str(server_contract["name"]),
        # Clients see the app build; the contract file keeps its own revision.
        version=__version__,
        instructions=str(server_contract["readOnlyInstructions" if read_only else "instructions"]),
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


async def _serve_stdio(server: Server[dict[str, object]]) -> None:
    async with stdio_server() as (read_stream, write_stream):
        with redirect_stdout(sys.stderr):
            await server.run(
                read_stream,
                write_stream,
                server.create_initialization_options(),
            )


def run_stdio_server(server: Server[dict[str, object]]) -> None:
    anyio.run(_serve_stdio, server)


def _run_chatgpt_tunnel(tunnel_id: str, runtime_root: Path | None, *, read_only: bool) -> int:
    client = shutil.which("tunnel-client")
    if not client:
        raise SystemExit("请从 OpenAI Platform 的 Tunnels 页面下载 tunnel-client 并加入 PATH。")
    if not os.environ.get("CONTROL_PLANE_API_KEY"):
        raise SystemExit("请在当前终端设置隧道运行密钥 CONTROL_PLANE_API_KEY 后重试。")

    # tunnel-client parses its stdio command with shell-style quoting on all OSes.
    sidecar = [sys.executable]
    if not getattr(sys, "frozen", False):
        sidecar.append(str(Path(__file__).resolve().parents[2] / "mefinder_mcp.py"))
    if runtime_root is not None:
        sidecar.extend(["--runtime-root", str(runtime_root.resolve())])
    if read_only:
        sidecar.append("--read-only")
    command = [
        client, "run", "--control-plane.tunnel-id", tunnel_id,
        "--mcp.command", shlex.join(sidecar),
        "--health.listen-addr", "127.0.0.1:0",
    ]
    try:
        return subprocess.run(command, check=False).returncode
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        raise SystemExit(f"启动 tunnel-client 失败：{exc}") from exc


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the MEFinder MCP server.")
    parser.add_argument(
        "--runtime-root",
        type=Path,
        help="Override the MEFinder runtime data root for source-mode testing.",
    )
    parser.add_argument(
        "--read-only", action="store_true",
        help="Expose only read-only tools and disable index updates (also through a tunnel).",
    )
    parser.add_argument(
        "--chatgpt-tunnel",
        metavar="TUNNEL_ID",
        help="Run OpenAI tunnel-client in the foreground to connect this library to ChatGPT.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = _parse_args(argv)
    if args.chatgpt_tunnel is not None:
        status = _run_chatgpt_tunnel(
            args.chatgpt_tunnel, args.runtime_root, read_only=args.read_only,
        )
        raise SystemExit(status)
    logging.basicConfig(level=logging.WARNING)
    # MCP clients kill the sidecar on timeout/session end; recover the onefile
    # extraction directories those kills leave in the system temp location.
    from .onefile_cleanup import start_background_cleanup

    start_background_cleanup()
    service = (
        LiteratureVerificationService(lambda: args.runtime_root)
        if args.runtime_root is not None
        else LiteratureVerificationService()
    )
    run_stdio_server(create_server(service, read_only=args.read_only))


if __name__ == "__main__":
    main()
