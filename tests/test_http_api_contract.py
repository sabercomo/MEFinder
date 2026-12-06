from __future__ import annotations

import ast
import json
import re
import unittest
from pathlib import Path

from src.me_finder.http_contract import (
    GET_API_ROUTES,
    HIGH_RISK_WRITE_CONTRACTS,
    POST_API_ROUTES,
)


ROOT = Path(__file__).resolve().parents[1]
WEB_PATH = ROOT / "src" / "me_finder" / "web.py"
# Route literals live in domain assembly functions; web_runtime merges them.
ROUTES_PATH = ROOT / "src" / "me_finder" / "http_routes.py"
MATERIAL_ROUTES_PATH = ROOT / "src" / "me_finder" / "materials" / "controller.py"
TRANSLATION_ROUTES_PATH = ROOT / "src" / "me_finder" / "text_translation" / "controller.py"
# 原先写在 web_http 里的特殊处理路由，B2 后各自在 controller 模块里声明。
EXTRA_ROUTE_PATHS = tuple(
    ROOT / "src" / "me_finder" / name
    for name in (
        "upload_import_controller.py",
        "search_controller.py",
        "calibration_config_controller.py",
    )
)
HTTP_PATH = ROOT / "src" / "me_finder" / "web_http.py"
CONTRACT_PATH = ROOT / "docs" / "contracts" / "v0.6.7-http-api.json"
WRITE_CONTRACT_PATH = (
    ROOT / "docs" / "contracts" / "v0.5.1-high-risk-write-api.json"
)


def _dictionary_keys(source_path: Path, names: set[str]) -> set[str]:
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    routes: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id not in names:
            continue
        if not isinstance(node.value, ast.Dict):
            continue
        routes.update(
            key.value
            for key in node.value.keys
            if isinstance(key, ast.Constant) and isinstance(key.value, str)
        )
    return routes


def _dictionary_literal_keys(source_path: Path) -> tuple[set[str], set[str]]:
    """``return {get...}, {post...}`` / ``post_routes = {...}`` keys of an assembly."""

    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    get_keys: set[str] = set()
    post_keys = _dictionary_keys(source_path, {"post_routes"})
    assemblies = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("assemble_")
    ]
    for node in (inner for fn in assemblies for inner in ast.walk(fn)):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple):
            first, second = (node.value.elts + [None, None])[:2]
            for target, value in ((get_keys, first), (post_keys, second)):
                if isinstance(value, ast.Dict):
                    target.update(
                        key.value
                        for key in value.keys
                        if isinstance(key, ast.Constant) and isinstance(key.value, str)
                    )
    return get_keys, post_keys


class HTTPAPIContractTests(unittest.TestCase):
    def test_json_contract_matches_python_contract(self) -> None:
        contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(contract["release"], "0.6.7")
        self.assertEqual(contract["get"], sorted(GET_API_ROUTES))
        self.assertEqual(contract["post"], sorted(POST_API_ROUTES))

    def test_route_tables_and_special_handlers_are_frozen(self) -> None:
        domains = (ROUTES_PATH, MATERIAL_ROUTES_PATH, TRANSLATION_ROUTES_PATH)
        get_routes = set().union(*(_dictionary_keys(path, {"get_routes"}) for path in domains))
        post_routes = set().union(*(_dictionary_keys(path, {"post_routes"}) for path in domains))
        for path in EXTRA_ROUTE_PATHS:
            get_routes |= _dictionary_literal_keys(path)[0]
            post_routes |= _dictionary_literal_keys(path)[1]
        self.assertEqual(get_routes, GET_API_ROUTES)
        self.assertEqual(post_routes, POST_API_ROUTES)

    def test_every_http_transport_api_literal_is_documented(self) -> None:
        source = HTTP_PATH.read_text(encoding="utf-8")
        literals = set(re.findall(r'"(/api/[^"?]+)"', source))
        self.assertLessEqual(literals, GET_API_ROUTES | POST_API_ROUTES)

    def test_high_risk_write_contract_matches_python_contract(self) -> None:
        contract = json.loads(WRITE_CONTRACT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(contract["release"], "0.5.1")
        self.assertEqual(contract["routes"], HIGH_RISK_WRITE_CONTRACTS)

    def test_high_risk_contract_is_selective_and_covers_priority_domains(self) -> None:
        routes = set(HIGH_RISK_WRITE_CONTRACTS)
        self.assertLess(routes, POST_API_ROUTES)
        self.assertTrue(any(path.startswith("/api/import") for path in routes))
        self.assertIn("/api/vision-providers", routes)
        self.assertIn("/api/mineru-accounts/service", routes)
        self.assertIn("/api/data-location/migrate", routes)

    def test_high_risk_contracts_define_typed_request_and_success_shapes(self) -> None:
        allowed_types = {
            "array",
            "boolean",
            "integer",
            "object",
            "string",
            "string|null",
        }
        for path, contract in HIGH_RISK_WRITE_CONTRACTS.items():
            with self.subTest(path=path):
                request = contract["request"]
                success = contract["success"]
                self.assertEqual(success["status"], [200])
                self.assertTrue(request["required"])
                self.assertTrue(success["required"])
                self.assertLessEqual(
                    set(request["required"].values()), allowed_types
                )
                self.assertLessEqual(
                    set(request["optional"].values()), allowed_types
                )
                self.assertLessEqual(
                    set(success["required"].values()), allowed_types
                )


if __name__ == "__main__":
    unittest.main()
