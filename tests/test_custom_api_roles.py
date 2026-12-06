"""A2: the model used for translation must not leak into PDF parsing."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.me_finder.parsers.api_registry import MAGPIE_ID, bound_provider
from src.me_finder.parsers.api_upgrade import migrate_api_bindings
from src.me_finder.parsers.general_model import resolve_general_model_config_path, save_general_model_config
from src.me_finder.parsers.openai_compatible import VisionAPIError
from src.me_finder.parsers.vision_api import (
    delete_vision_provider, discover_vision_models, save_vision_provider, save_vision_policy, test_vision_provider, vision_config_summary,
)


class RoleBindingsTests(unittest.TestCase):
    def test_text_only_excluded_from_fallback(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "providers.json"
            summary = save_vision_provider({"id": "text", "name": "翻译", "api_base": "http://localhost/v1",
                                            "model": "", "text_model": "text-1"}, path)
            self.assertFalse(summary["has_configured_provider"])
            self.assertEqual(bound_provider(path, "text", translation=True).model, "text-1")
            with self.assertRaises(VisionAPIError):
                bound_provider(path, "text")
            with self.assertRaises(VisionAPIError):
                save_vision_policy({"auto_fallback_from_mineru": True}, path)

    def test_managed_agent_preserves_roles_across_disconnect_and_catalog_changes(self):
        with TemporaryDirectory() as tmp:
            bridge = Path(tmp) / "agent.json"
            path = Path(tmp) / "providers.json"
            original = {"base_url": "http://localhost/v1", "api_key": "synthetic-agent-key",
                        "models": [{"id": "vision", "images": True}, {"id": "translate", "images": False}]}
            with patch.dict("os.environ", {"ME_FINDER_MAGPIE_CONNECTION": str(bridge)}):
                bridge.write_text(json.dumps(original))
                row = {"id": MAGPIE_ID, "name": "Magpie", "model": "vision", "text_model": "translate"}
                saved = save_vision_provider(row, path)
                self.assertEqual(len(saved["providers"]), 1)
                self.assertTrue(saved["providers"][0]["text_configured"])
                self.assertEqual(bound_provider(path, MAGPIE_ID).api_key, original["api_key"])
                self.assertNotIn(original["api_key"], path.read_text())
                self.assertNotIn(original["api_key"], json.dumps(saved))
                discovered = discover_vision_models({"id": MAGPIE_ID}, path)["models"]
                self.assertEqual({x["id"]: x["supports_images"] for x in discovered}, {"translate": False, "vision": True})
                bridge.write_text(json.dumps({**original, "models": original["models"][:1]}))
                with self.assertRaises(VisionAPIError):
                    bound_provider(path, MAGPIE_ID, translation=True)
                self.assertEqual(bound_provider(path, MAGPIE_ID).model, "vision")
                bridge.unlink()
                with self.assertRaises(VisionAPIError):
                    bound_provider(path, MAGPIE_ID)
                bridge.write_text(json.dumps(original))
                self.assertEqual(bound_provider(path, MAGPIE_ID, translation=True).model, "translate")
                delete_vision_provider(MAGPIE_ID, path)
                self.assertEqual(vision_config_summary(path)["providers"], [])

    def test_migration_keeps_separate_credentials_and_is_idempotent(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "config"
            folder.mkdir()
            ledger = folder / "vision_api.local.json"
            addr = "http://localhost/v1"
            save_vision_provider({"id": "prior", "name": "解析", "api_base": addr, "api_key": "first",
                                  "model": "vision"}, ledger)
            general = resolve_general_model_config_path(root)
            general.write_text(json.dumps({"api_base": addr, "api_key": "second", "model": "local-vl", "enabled": True}))
            tr = folder / "text_translation.local.json"
            tr.write_text(json.dumps({"mode": "custom", "api_base": addr, "api_key": "third",
                                      "model": "text", "enabled": True, "target_lang": "en"}))
            migrate_api_bindings(root)
            before = [f.read_bytes() for f in (ledger, tr, general)]
            migrate_api_bindings(root)
            self.assertEqual(before, [f.read_bytes() for f in (ledger, tr, general)])
            self.assertEqual(len(vision_config_summary(ledger)["providers"]), 3)
            self.assertEqual(bound_provider(ledger, "prior").api_key, "first")
            self.assertEqual(bound_provider(ledger, json.loads(general.read_text())["selected_provider_id"]).api_key, "second")
            config = json.loads(tr.read_text())
            self.assertEqual((config["mode"], config["target_lang"], config["api_key"]), ("bound", "en", ""))
            self.assertEqual(bound_provider(ledger, config["provider_id"], translation=True).api_key, "third")
            self.assertNotIn("api_key", json.loads(general.read_text()))

    def test_migration_reuses_exact_id_without_replacing_vision_model(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = root / "config/vision_api.local.json"
            save_vision_provider({"id": "shared", "name": "接口", "api_base": "http://localhost/v1",
                                  "model": "old-vl"}, ledger)
            (ledger.parent / "text_translation.local.json").write_text(json.dumps(
                {"mode": "reuse", "provider_id": "shared", "model": "old-text"}))
            migrate_api_bindings(root)
            self.assertEqual(bound_provider(ledger, "shared").model, "old-vl")
            self.assertEqual(bound_provider(ledger, "shared", translation=True).model, "old-text")

class RegistryLifecycleTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ledger = self.root / "config/vision_api.local.json"
        self.general = self.root / "config/general_model.local.json"
        self.bridge = self.root / "bridge.json"
        self.enterContext(patch.dict("os.environ", {
            "ME_FINDER_MAGPIE_CONNECTION": str(self.bridge),
            "ME_FINDER_VISION_CONFIG": str(self.ledger),
            "ME_FINDER_GENERAL_MODEL_CONFIG": str(self.general),
        }))
        self.manual = {"id": "other", "name": "普通接口", "api_base": "http://localhost/v1", "model": "m"}
        self.managed = {"id": MAGPIE_ID, "name": "Magpie", "model": "m", "text_model": "t"}
        self.connect()

    def connect(self):
        self.bridge.write_text(json.dumps({"base_url": "http://localhost/v1", "api_key": "fixture-bridge-key",
                                          "models": [{"id": "m", "images": True}, {"id": "t"}]}))

    def test_general_disable_with_unavailable_binding(self):
        for reason in ("disabled", "deleted"):
            with self.subTest(reason=reason):
                save_vision_provider(self.manual, self.ledger)
                save_general_model_config({"selected_provider_id": "other", "enabled": True}, self.general)
                if reason == "deleted":
                    delete_vision_provider("other", self.ledger)
                else:
                    save_vision_provider({**self.manual, "enabled": False}, self.ledger)
                off = {"selected_provider_id": "other", "enabled": False}
                self.assertFalse(save_general_model_config(off, self.general)["enabled"])
                self.assertEqual(json.loads(self.general.read_text()), off)
                with self.assertRaises(VisionAPIError):
                    save_general_model_config({**off, "enabled": True}, self.general)
                self.assertEqual(json.loads(self.general.read_text()), off)

    def test_manage_offline_without_replacing_connection_or_roles(self):
        save_vision_provider(self.managed, self.ledger)
        self.bridge.unlink()
        for enabled in (False, True):
            summary = save_vision_provider({**self.managed, "enabled": enabled, "name": "我的网关",
                                            "api_base": "https://ignored.invalid", "api_key": "must-not-persist"}, self.ledger)
            managed, = summary["providers"]
            self.assertEqual((managed["enabled"], managed["name"], managed["api_base"]), (enabled, "我的网关", ""))
            self.assertFalse(managed["configured"] or managed["text_configured"])
            with self.assertRaises(VisionAPIError):
                bound_provider(self.ledger, MAGPIE_ID, translation=True)
        self.assertNotIn("must-not-persist", self.ledger.read_text())
        self.connect()
        self.assertEqual(bound_provider(self.ledger, MAGPIE_ID).model, "m")
        self.assertEqual(bound_provider(self.ledger, MAGPIE_ID, translation=True).model, "t")

    def test_delete_hides_only_current_connection_even_if_app_misses_disconnect(self):
        save_vision_provider(self.manual, self.ledger)
        save_vision_provider(self.managed, self.ledger)
        delete_vision_provider(MAGPIE_ID, self.ledger)
        ids = lambda: [p["id"] for p in vision_config_summary(self.ledger)["providers"]]
        self.assertEqual(ids(), ["other"])
        self.bridge.unlink()
        self.connect()
        self.assertEqual(ids(), ["other", MAGPIE_ID])
        restored = vision_config_summary(self.ledger)["providers"][-1]
        self.assertEqual((restored["model"], restored["text_model"]), ("", ""))
        self.bridge.unlink()
        self.assertEqual(ids(), ["other"])

    def test_migration_and_unrelated_saves_do_not_adopt_discovered_agent(self):
        self.general.parent.mkdir(parents=True)
        self.general.write_text(json.dumps({**self.manual, "enabled": True}))
        migrate_api_bindings(self.root)
        self.assertNotIn(MAGPIE_ID, self.ledger.read_text())
        save_vision_provider(self.manual, self.ledger)
        save_vision_policy({"auto_fallback_from_mineru": True}, self.ledger)
        self.assertNotIn(MAGPIE_ID, self.ledger.read_text())
        self.bridge.unlink()
        self.assertEqual(len(vision_config_summary(self.ledger)["providers"]), 2)

    def test_repair_legacy_ghost_and_permanent_hide_without_altering_saved_bindings(self):
        ghost = {"id": MAGPIE_ID, "managed": "magpie", "name": "Magpie", "enabled": True}
        self.ledger.parent.mkdir(parents=True)
        self.ledger.write_text(json.dumps({"providers": [self.manual, ghost], "magpie_hidden": True}))
        self.bridge.unlink()
        migrate_api_bindings(self.root)
        repaired = json.loads(self.ledger.read_text())
        self.assertEqual(repaired["providers"], [self.manual])
        self.assertNotIn("magpie_hidden", repaired)
        self.connect()
        save_vision_provider(self.managed, self.ledger)
        self.bridge.unlink()
        migrate_api_bindings(self.root)
        self.assertEqual([p["id"] for p in vision_config_summary(self.ledger)["providers"]], ["other", MAGPIE_ID])

    def test_managed_changed_bindings_must_be_in_catalog_with_role_capability(self):
        save_vision_provider(self.managed, self.ledger)
        for wrong in ({"model": "t"}, {"model": "missing"}, {"text_model": "missing"}):
            before = self.ledger.read_bytes()
            with self.subTest(wrong=wrong), self.assertRaises(VisionAPIError):
                save_vision_provider({**self.managed, **wrong}, self.ledger)
            self.assertEqual(self.ledger.read_bytes(), before)
        self.bridge.unlink()
        with self.assertRaises(VisionAPIError):
            save_vision_provider({**self.managed, "text_model": "new"}, self.ledger)
        # Offline edits to local metadata are still valid.
        save_vision_provider({**self.managed, "name": "离线改名"}, self.ledger)

    def test_probe_reports_each_role_and_disallows_redirects_for_both(self):
        save_vision_provider({**self.manual, "text_model": "translate"}, self.ledger)
        with patch("src.me_finder.parsers.vision_api.OpenAICompatibleVisionClient") as client:
            client.return_value.test_connection.return_value = "vision-ok"
            client.return_value.complete_text.return_value = "text-ok"
            result = test_vision_provider("other", self.ledger)
            self.assertEqual([c.kwargs.get("allow_redirects") for c in client.call_args_list], [False, False])
            self.assertEqual({k: (v["model"], v["response_preview"]) for k, v in result["checks"].items()},
                             {"vision": ("m", "vision-ok"), "translation": ("translate", "text-ok")})
            client.return_value.test_connection.side_effect = VisionAPIError("视觉模型失败")
            result = test_vision_provider("other", self.ledger)
            self.assertFalse(result["ok"])
            self.assertFalse(result["checks"]["vision"]["ok"])
            self.assertTrue(result["checks"]["translation"]["ok"])

    def test_manual_provider_validates_control_chars_and_requires_any_role(self):
        with self.assertRaisesRegex(VisionAPIError, "视觉模型名称无效"):
            save_vision_provider({**self.manual, "model": "vl\x00bad"}, self.ledger)
        with self.assertRaisesRegex(VisionAPIError, "翻译模型名称无效"):
            save_vision_provider({**self.manual, "model": "", "text_model": "txt\x07bad"}, self.ledger)
        with self.assertRaisesRegex(VisionAPIError, "视觉解析模型或文本翻译模型"):
            save_vision_provider({**self.manual, "model": "", "text_model": ""}, self.ledger)
