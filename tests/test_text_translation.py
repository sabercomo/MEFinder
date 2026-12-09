"""A1 contract with a real loopback OpenAI-compatible service and synthetic text."""

from __future__ import annotations

import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from src.me_finder.parsers.general_model import GENERAL_MODEL_PROVIDER_ID, save_general_model_config
from src.me_finder.parsers.vision_api import delete_vision_provider, save_vision_policy, save_vision_provider
from src.me_finder.text_translation.controller import TextTranslationController


class TranslationEndpoint:
    """HTTP fixture shared by the backend and browser regressions."""

    def __init__(self, case: unittest.TestCase) -> None:
        self.requests: list[tuple[str, str | None, dict | None]] = []
        self.status = 200
        self.redirect_to = ""
        self.finish_reason = "stop"
        self.entered: threading.Event | None = None
        self.release: threading.Event | None = None
        self.output = "保留光谱峰 cm⁻¹ 和引用 [23]。"
        state = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def respond(self, status: int, value: dict) -> None:
                body = json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                if state.redirect_to:
                    self.send_header("Location", state.redirect_to)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                state.requests.append((self.path, self.headers.get("Authorization"), None))
                self.respond(state.status, {"data": [{"id": "test-text"}]})

            def do_POST(self) -> None:
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                state.requests.append((self.path, self.headers.get("Authorization"), payload))
                if state.entered is not None and state.release is not None:
                    state.entered.set()
                    state.release.wait()
                value = {"choices": [{"message": {"content": state.output}, "finish_reason": state.finish_reason}]}
                self.respond(state.status, value if state.status == 200 else {"error": "pretend echoed key"})

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        case.addCleanup(thread.join, 5)
        case.addCleanup(server.server_close)
        case.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/v1"


class TextTranslationTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.plugin = TextTranslationController(self.root)
        self.endpoint = TranslationEndpoint(self)
        self.config_path = self.root / "config" / "text_translation.local.json"
        self.vision_path = self.root / "config" / "vision_api.local.json"
        self.general_path = self.root / "config" / "general_model.local.json"

    def save(self, **config) -> dict:
        status, value = self.plugin.save(config)
        self.assertEqual(status, 200, value)
        self.assertNotIn("api_key", value)
        return value

    def test_disabled_and_unconfigured_do_not_send_requests(self) -> None:
        status, config = self.plugin.settings({})
        self.assertEqual(status, 200)
        self.assertEqual((config["enabled"], config["configured"], config["mode"], config["providers"]),
                         (False, False, "bound", []))
        self.assertFalse(self.config_path.exists())
        self.assertEqual(self.plugin.translate({"text": "private excerpt"})[1]["code"], "disabled")
        self.save(enabled=True, provider_id="missing", model="test-text")
        self.assertEqual(self.plugin.translate({"text": "private excerpt"})[1]["code"], "unconfigured")
        for text in ("", "   ", "x" * 10001, [], "\ud800"):
            with self.subTest(text=type(text)):
                self.assertEqual(self.plugin.translate({"text": text})[0], 400)
        self.assertEqual(self.plugin.translate({"text": "passage", "api_base": self.endpoint.url})[0], 400)
        self.assertEqual(self.endpoint.requests, [])

    def test_only_text_interface_is_automatic_and_keeps_its_binding(self) -> None:
        def add(provider_id: str, **roles: str) -> None:
            save_vision_provider({
                "id": provider_id, "name": provider_id, "api_base": self.endpoint.url, **roles,
            }, self.vision_path)

        add("vision", model="image-model")
        add("first", text_model="first-text")
        self.assertEqual(self.plugin.settings({})[1]["provider_id"], "first")
        self.assertFalse(self.config_path.exists(), "读取不写文件")
        self.assertEqual(self.save(enabled=True)["provider_id"], "first")
        self.assertEqual(json.loads(self.config_path.read_text())["provider_id"], "first")
        add("second", text_model="second-text")
        self.assertEqual(self.plugin.translate({"text": "synthetic"})[1]["model"], "first-text")
        delete_vision_provider("first", self.vision_path)
        self.assertFalse(self.plugin.settings({})[1]["configured"])
        self.assertEqual(self.plugin.translate({"text": "do not send"})[1]["code"], "unconfigured")
        self.assertEqual(len(self.endpoint.requests), 1)
        self.save(provider_id="second")
        self.assertEqual(self.plugin.translate({"text": "synthetic"})[1]["model"], "second-text")

    def test_first_translation_pins_a_sole_interface_added_after_enabling(self) -> None:
        self.save(enabled=True)
        for name in ("first", "second"):
            save_vision_provider({
                "id": name, "name": name, "api_base": self.endpoint.url, "text_model": name + "-text",
            }, self.vision_path)
        self.assertFalse(self.plugin.settings({})[1]["configured"], "多个接口不能默认选列表首项")
        self.assertEqual(self.plugin.translate({"text": "synthetic"})[1]["code"], "unconfigured")
        self.assertEqual(self.endpoint.requests, [])
        delete_vision_provider("second", self.vision_path)
        self.assertEqual(self.plugin.translate({"text": "synthetic"})[1]["model"], "first-text")
        self.assertEqual(json.loads(self.config_path.read_text())["provider_id"], "first")

    def test_reuse_saved_vision_with_independent_model_and_no_mineru_fallback(self) -> None:
        def save_vision(provider_id: str, key: str) -> None:
            save_vision_provider({
                "id": provider_id, "name": provider_id, "api_base": self.endpoint.url,
                "api_key": key, "model": "vision-only",
            }, self.vision_path)

        save_vision("not-selected", "other-secret")
        save_vision("selected", "test-secret")
        save_vision_policy({"auto_fallback_from_mineru": True}, self.vision_path)
        before = self.vision_path.read_bytes()
        settings = self.save(enabled=True, mode="reuse", provider_id="selected", model="test-text", target_lang="de")
        self.assertTrue(settings["configured"])
        self.assertNotIn("test-secret", json.dumps(settings))
        self.assertNotIn("test-secret", self.config_path.read_text())
        self.assertEqual(self.endpoint.requests, [])
        text = "An actual synthetic excerpt with cm⁻¹ and ref. [23]."
        status, result = self.plugin.translate({"text": text})
        self.assertEqual((status, result["text"], result["model"], result["target_lang"]),
                         (200, self.endpoint.output, "test-text", "de"))
        path, authorization, request = self.endpoint.requests[-1]
        self.assertEqual((path, authorization, request["model"]), ("/v1/chat/completions", "Bearer test-secret", "test-text"))
        self.assertIn("Deutsch", request["messages"][0]["content"])
        self.assertEqual(request["messages"][1], {"role": "user", "content": text})
        self.assertEqual(before, self.vision_path.read_bytes())
        save_vision("selected", "rotated-secret")
        self.assertFalse(self.plugin.translate({"text": text})[1]["cached"])
        self.assertEqual(self.endpoint.requests[-1][1], "Bearer rotated-secret")
        delete_vision_provider("selected", self.vision_path)
        self.assertFalse(self.plugin.settings({})[1]["configured"])
        self.assertEqual(self.plugin.translate({"text": text})[1]["code"], "unconfigured")
        self.assertEqual(len(self.endpoint.requests), 2)

    def test_general_and_custom_without_key_and_with_separate_persistence(self) -> None:
        save_general_model_config({
            "enabled": True, "api_base": self.endpoint.url, "model": "general-vision",
        }, self.general_path)
        before = self.general_path.read_bytes()
        self.save(enabled=True, mode="reuse", provider_id=GENERAL_MODEL_PROVIDER_ID, model="for-general")
        self.assertEqual(self.plugin.translate({"text": "only this"})[0], 200)
        self.assertEqual(self.endpoint.requests[-1][1], None)
        self.assertEqual(self.endpoint.requests[-1][2]["model"], "for-general")

        self.save(mode="custom", api_base=self.endpoint.url, api_key="custom-secret", model="for-custom")
        config = TextTranslationController(self.root).settings({})[1]
        self.assertTrue(config["has_api_key"])
        self.assertNotIn("custom-secret", json.dumps(config))
        if os.name == "posix":
            self.assertEqual(self.config_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.plugin.test_connection({"text": "private"})[0], 200)
        self.assertEqual(self.endpoint.requests[-1][2]["messages"][1]["content"], "This is a translation connection test.")
        self.assertEqual(self.endpoint.requests[-1][1], "Bearer custom-secret")
        self.assertEqual(self.plugin.models({"api_key": ""})[1]["models"][0]["id"], "test-text")
        self.assertEqual(self.endpoint.requests[-1], ("/v1/models", "Bearer custom-secret", None))

        other = TranslationEndpoint(self)
        self.assertEqual(self.plugin.models({"api_base": other.url, "api_key": ""})[0], 200)
        self.assertIsNone(other.requests[-1][1])
        self.assertEqual(self.plugin.settings({})[1]["api_base"], self.endpoint.url)
        self.assertFalse(self.save(api_base=other.url)["has_api_key"])
        self.assertEqual(before, self.general_path.read_bytes())
        self.assertFalse(self.vision_path.exists())

    def test_cache_keys_clear_force_and_provider_errors_are_not_cached(self) -> None:
        self.save(enabled=True, mode="custom", api_base=self.endpoint.url, model="test-text")
        body = {"text": "spectrum"}
        self.assertFalse(self.plugin.translate(body)[1]["cached"])
        self.assertTrue(self.plugin.translate(body)[1]["cached"])
        self.assertEqual(len(self.endpoint.requests), 1)
        self.assertFalse(self.plugin.translate({**body, "force": True})[1]["cached"])
        self.assertEqual(len(self.endpoint.requests), 2)
        self.save(target_lang="ja", prompt="Keep bracketed references.")
        self.assertEqual(self.plugin.translate(body)[1]["target_lang"], "ja")
        self.assertIn("Keep bracketed references.", self.endpoint.requests[-1][2]["messages"][0]["content"])
        self.assertEqual(self.plugin.clear_cache({}), (200, {"cache_count": 0}))
        self.endpoint.status = 429
        status, error = self.plugin.translate(body)
        self.assertEqual((status, error["code"]), (502, "provider_error"))
        self.assertNotIn("pretend echoed key", str(error))
        self.endpoint.status = 200
        self.endpoint.finish_reason = "length"
        self.assertEqual(self.plugin.translate(body)[0], 502)
        self.endpoint.finish_reason = "stop"
        self.assertFalse(self.plugin.translate(body)[1]["cached"])
        self.assertTrue(self.plugin.translate(body)[1]["cached"])

    def test_redirect_is_not_followed_for_translation_or_model_discovery(self) -> None:
        other = TranslationEndpoint(self)
        self.save(enabled=True, mode="custom", api_base=self.endpoint.url, api_key="no-leak-secret", model="test-text")
        self.endpoint.redirect_to = other.url + "/models"
        self.endpoint.status = 302
        self.assertEqual(self.plugin.models({})[0], 502)
        self.assertEqual(self.plugin.translate({"text": "do not forward"})[0], 502)
        self.assertEqual(other.requests, [])

    def test_clear_does_not_repopulate_cache_from_an_inflight_translation(self) -> None:
        self.save(enabled=True, mode="custom", api_base=self.endpoint.url, model="test-text")
        self.endpoint.entered = threading.Event()
        self.endpoint.release = threading.Event()
        result = []
        thread = threading.Thread(target=lambda: result.append(self.plugin.translate({"text": "in flight"})), daemon=True)
        self.addCleanup(self.endpoint.release.set)
        thread.start()
        try:
            self.assertTrue(self.endpoint.entered.wait(5))
            self.assertEqual(self.plugin.clear_cache({})[1]["cache_count"], 0)
        finally:
            self.endpoint.release.set()
            thread.join(5)
        self.assertEqual(result[0][0], 200)
        self.assertEqual(self.plugin.settings({})[1]["cache_count"], 0)


if __name__ == "__main__":
    unittest.main()
