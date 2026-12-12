"""Real-browser regressions for UI states that DOM fakes cannot see.

Opt-in: runs only with ``MEFINDER_BROWSER_TESTS=1`` plus the dev-only
``playwright`` package (``requirements-browser-tests.txt``) and an installed Google Chrome (``channel="chrome"``,
so no browser download).  The regular gate and the main CI job skip it; the
``browser-regression`` CI job runs it without blocking while its stability is
being established.  See docs/issues/architecture-followup-2026-09.md.

Scope is the web layer served by the real backend on a disposable database.
The native pywebview two-window handoff is outside this harness and stays with
``test_reader_windows_native`` plus manual smoke checks.

    MEFINDER_BROWSER_TESTS=1 .venv-macos312-arm64/bin/python -m unittest tests.test_browser_regression
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import threading
import unittest
from contextlib import closing
from typing import Callable, List
from unittest import mock

import fitz

from src.me_finder.app_context import AppContext
from src.me_finder.database import delete_sources_from_database, replace_source_in_database
from src.me_finder.structured_reader import get_document_window
from src.me_finder.alignment.text_alignment import generate_alignment
from src.me_finder.components.alignment_runtime import ManagedAlignmentRuntime
from src.me_finder.parsers.vision_api import save_vision_provider
from src.me_finder.web import ManagedThreadingHTTPServer, make_handler
from tests import test_materials, test_text_alignment
from tests.test_batch_directory_import import write_test_docx
from tests.test_text_translation import TranslationEndpoint

try:
    from playwright.sync_api import Page, Route, sync_playwright
except ImportError:  # dev-only dependency
    sync_playwright = None

ENABLED = os.environ.get("MEFINDER_BROWSER_TESTS") == "1"
# The CI browser job sets this so a missing package or Chrome fails loudly
# instead of turning the whole job into a silent skip.
REQUIRED = os.environ.get("MEFINDER_BROWSER_TESTS_REQUIRED") == "1"
TIMEOUT_MS = 10_000

# Elements carrying ``hidden`` that still take up space on screen: the class of
# bug where a component rule such as ``display: grid`` overrides ``[hidden]``.
VISIBLE_HIDDEN_JS = """() => [...document.querySelectorAll('[hidden]')]
  .filter(node => getComputedStyle(node).display !== 'none' && node.getClientRects().length > 0)
  .map(node => node.tagName.toLowerCase() + (node.id ? '#' + node.id : '')
       + (node.className && typeof node.className === 'string' ? '.' + node.className.trim().split(/\\s+/).join('.') : ''))"""


def _alignment_fixture() -> unittest.TestCase:
    """German, Chinese and English EPUB versions of one work (disposable DB).

    Built lazily so unittest does not collect the borrowed fixture's own tests.
    """

    class Fixture(test_text_alignment.TextAlignmentTests):
        def runTest(self) -> None:  # pragma: no cover - fixture holder only
            pass

    fixture = Fixture()
    fixture.setUp()
    return fixture


@unittest.skipUnless(ENABLED or REQUIRED, "set MEFINDER_BROWSER_TESTS=1 to run real-browser regressions")
class BrowserRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if sync_playwright is None:
            if REQUIRED:
                raise RuntimeError("playwright is required by MEFINDER_BROWSER_TESTS_REQUIRED")
            raise unittest.SkipTest("playwright is a dev-only dependency")
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch(channel="chrome", headless=True)
        except Exception as error:
            cls.playwright.stop()
            if REQUIRED:
                raise
            raise unittest.SkipTest(f"Google Chrome is not available: {error}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self) -> None:
        self.fixture = _alignment_fixture()
        self.addCleanup(self.fixture.directory.cleanup)
        self.addCleanup(self.fixture.embedding_patch.stop)
        root = self.fixture.db.parent
        preferences = root / "config" / "preferences.json"
        preferences.parent.mkdir()
        environment = mock.patch.dict(os.environ, {"ME_FINDER_PREFERENCES": str(preferences)})
        environment.start()
        self.addCleanup(environment.stop)
        generate_alignment(self.fixture.db, "work-one", "pdf-de", "pdf-zh")
        with fitz.open() as pdf:
            original = pdf.new_page(width=160, height=100)
            original.draw_rect(fitz.Rect(0, 0, 80, 100), fill=(0, 0, 1), color=None)
            second = pdf.new_page(width=100, height=180)
            second.draw_rect(second.rect, fill=(0, 1, 0), color=None)
            pdf.save(root / "material-source.pdf")
        with closing(sqlite3.connect(self.fixture.db)) as connection, connection:
            connection.execute(
                "UPDATE source_files SET relative_path=?, payload_json=json_set(payload_json, '$.relative_path', ?) "
                "WHERE source_file_id='pdf-de'", ("material-source.pdf", "material-source.pdf")
            )

        handler = make_handler(self.fixture.db, app_context=AppContext.create(root, index_path=self.fixture.db))
        handler.log_message = lambda *args: None
        server = ManagedThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def stop_server() -> None:
            server.shutdown()
            handler.begin_shutdown()
            server.server_close()
            server.wait_for_handlers(timeout=5.0)
            handler.wait_for_durable_operations()
            handler.close_runtime()
            thread.join(timeout=5.0)

        self.addCleanup(stop_server)
        self.base_url = f"http://127.0.0.1:{server.server_port}"

        self.context = self.browser.new_context(viewport={"width": 1280, "height": 800})
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_default_timeout(TIMEOUT_MS)
        self.page_errors: List[str] = []
        self.page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        self.page.goto(self.base_url + "/")
        self.page.wait_for_load_state("networkidle")

    def tearDown(self) -> None:
        self.assertEqual(self.page_errors, [], "uncaught page errors")

    def test_default_startup_finishes_catalog_before_alignment_overview(self) -> None:
        events = []
        self.page.route("**/api/zotero/status", lambda route: route.fulfill(json={
            "phase": "idle", "rows": [], "documents": {"linked": 2},
            "last_success_at": "2026-11-21T01:00:00Z",
        }))
        self.page.on("request", lambda request: events.append("overview")
                     if "/api/translation-works/overview?" in request.url else None)
        self.page.on("requestfinished", lambda request: events.append("summary")
                     if "/api/library?view=summary" in request.url else None)
        self.page.goto(self.base_url + "/")
        self.wait_until(lambda: "overview" in events and "summary" in events,
                        "startup must load the shared catalog and works")
        self.assertLess(events.index("summary"), events.index("overview"), events)
        self.page.wait_for_load_state("networkidle")
        self.assertEqual(events, ["summary", "overview"])
        self.navigate("文献库")
        self.page.locator("#library-list .library-entry").first.wait_for()

    def test_translation_entry_is_visible_before_works_load(self) -> None:
        for available in (True, False):
            with self.subTest(available=available), mock.patch.object(
                ManagedAlignmentRuntime, "compute_status", return_value={"available": available}
            ):
                self.page.set_viewport_size({"width": 1280 if available else 780, "height": 800})
                held: list[Route] = []
                pattern = "**/api/library?view=summary"

                def hold_catalog(route: Route) -> None:
                    held.append(route)

                self.page.route(pattern, hold_catalog)
                try:
                    self.page.goto(self.base_url + "/", wait_until="domcontentloaded")
                    self.wait_until(lambda: bool(held), "hold the first catalog response")
                    entry = self.page.locator('.sidebar-item[data-page="works"]')
                    self.assertTrue(entry.is_visible())
                    self.assertEqual(entry.locator(".sidebar-item-tag").is_visible(), not available)
                    imports = self.page.locator('.sidebar-item[data-page="import"]')
                    initial_box = imports.bounding_box()
                    entry.click()
                    self.assertTrue(self.page.get_by_text("正在读取作品…", exact=True).is_visible())
                    held.pop().continue_()
                    self.page.locator(".tw-work-item").first.wait_for()
                    self.assertEqual(imports.bounding_box(), initial_box)
                    self.assertEqual(entry.locator(".sidebar-item-tag").is_visible(), not available)
                finally:
                    for route in held:
                        route.abort()
                    self.page.unroute(pattern, hold_catalog)

    def test_search_renders_mineru_formulas_without_losing_hit_highlights(self) -> None:
        text = (
            r"🔎 Bi/SnO $_{2}$ 的表征用 XRD，衍射角为 $27.16^{\circ}$。"
            r"成本为 $10 至 $20。转义符 \$5。未知公式 $\unknown_{2}$。"
        )
        cut = "上" * 175 + r"$636\ cm^{-1}$"
        late_formula = "文" * 96 + r"$SnO_{2}$，高亮公式"
        xrd = text.index("XRD")
        start = late_formula.index(r"_{2}")
        result = {
            "document_title": "MinerU 解析样例", "source_type": "pdf", "citation_page_start": "12",
            "match_type": "exact", "match_score": 1, "highlighted_html": "present",
            "paragraph_text": text, "match_start": xrd, "match_end": xrd + 3,
            "source_file_id": "pdf-de", "paragraph_id": "formula-fixture",
            "context_before": [{"text": r"上文 $2\theta$"}], "context_after": [{"text": cut}],
        }
        self.page.route("**/api/search", lambda route: route.fulfill(json={
            "total": 2,
            "results": [result, {
                **result, "paragraph_text": late_formula, "match_start": start, "match_end": start + 4,
            }],
        }))
        query = self.page.locator("#query")
        query.fill("XRD")
        query.press("Enter")
        hit = self.page.locator(".detail-hit")
        hit.wait_for()
        self.assertEqual(hit.locator("math").count(), 2)
        self.assertEqual(hit.locator("mark").inner_text(), "XRD")
        self.assertIn(r"$10 至 $20。转义符 \$5。未知公式 $\unknown_{2}$。", hit.inner_text())
        copied = hit.evaluate("""node => {
          const selection = getSelection();
          selection.selectAllChildren(node);
          const clipboardData = new DataTransfer();
          node.dispatchEvent(new ClipboardEvent('copy', {bubbles: true, cancelable: true, clipboardData}));
          selection.removeAllRanges();
          return [clipboardData.getData('text/plain'), clipboardData.getData('text/html')];
        }""")
        plain = text.replace(r" $_{2}$", "2").replace(r"$27.16^{\circ}$", "27.16°")
        self.assertEqual(copied, [plain, ""])
        self.page.evaluate("""() => {
          Object.defineProperty(navigator, 'clipboard', {value: {writeText: async text => { window.lastCopy = text; }}});
          const hit = document.querySelector('.detail-hit');
          getSelection().selectAllChildren(hit);
        }""")
        self.page.get_by_role("toolbar", name="选中文字操作").get_by_role("button", name="复制", exact=True).click()
        self.assertEqual(self.page.evaluate("window.lastCopy"), plain)
        self.page.evaluate("getSelection().removeAllRanges()")
        self.assertIn("12", self.page.locator(".detail-pills").inner_text())
        self.assertEqual(self.page.locator(".detail-context-before .detail-context-preview math").count(), 1)
        self.assertEqual(self.page.locator(".detail-context-after .detail-context-preview math").count(), 1)
        self.page.get_by_role("button", name="展开下文").click()
        self.assertTrue(self.page.locator(".detail-context-after .detail-context-full math").is_visible())
        self.assertEqual(self.page.locator(".result-snippet").nth(1).locator("mark math").count(), 1)
        self.page.locator(".result-row").nth(1).click()
        self.assertEqual(hit.locator("mark math").count(), 1)

    def test_search_renders_numbered_display_formulas_from_mineru(self) -> None:
        formulas = (
            r"\eta = (1 - C_{t} / C_{0}) \times 100 \%\tag{1}",
            r"(a h v)^{1/n} = A\left(h v - E_{g}\right)\tag{3}",
        )
        texts = [
            "光催化降解效率的计算如公式所示：\n$$\n" + formula + "\n$$\n式中各量的含义见正文"
            for formula in formulas
        ]
        self.page.route("**/api/search", lambda route: route.fulfill(json={
            "total": 2,
            "results": [{
                "document_title": "MinerU 独立公式反馈", "source_type": "pdf",
                "citation_page_start": "12", "match_type": "exact", "match_score": 1,
                "highlighted_html": "present", "paragraph_text": text,
                "match_start": text.index(r"\tag"), "match_end": text.index(r"\tag") + 7,
                "context_before": [{"text": texts[1 - index]}],
                "context_after": [{"text": r"行内 $E_{g}$、角度 $27.16^{\circ}$"}],
            } for index, text in enumerate(texts)],
        }))
        self.page.locator("#query").fill("公式")
        self.page.locator("#query").press("Enter")
        hit = self.page.locator(".detail-hit")
        hit.wait_for()
        for index, number in enumerate(("1", "3")):
            self.page.locator(".result-row").nth(index).click()
            self.assertEqual(hit.locator('math[display="block"]').count(), 1)
            self.assertIn(f"({number})", hit.locator("mtext").all_text_contents())
            self.assertEqual(hit.locator('mark math[display="block"]').count(), 1)
            self.assertNotIn("$$", hit.inner_text())
            self.assertNotIn(r"\tag", hit.inner_text())
            self.assertEqual(
                self.page.locator(".detail-context-before .detail-context-preview math[display=block]").count(),
                1,
            )
            self.assertEqual(self.page.locator(".detail-context-after .detail-context-preview math").count(), 2)
            self.assertEqual(self.page.locator(".detail-context-after math[display=block]").count(), 0)
            copied = hit.evaluate("""node => {
              const selection = getSelection();
              selection.selectAllChildren(node);
              const clipboardData = new DataTransfer();
              node.dispatchEvent(new ClipboardEvent('copy', {bubbles: true, cancelable: true, clipboardData}));
              selection.removeAllRanges();
              return clipboardData.getData('text/plain');
            }""")
            expression = ("η=(1−C_t/C0)×100% (1)", "(ahv)^(1/n)=A(hv−E_g) (3)")[index]
            self.assertEqual(copied, texts[index].split("$$")[0] + expression + texts[index].split("$$")[2])

    def test_mineru_accounts_can_be_deleted_directly_from_their_rows(self) -> None:
        url = self.base_url + "/api/mineru-accounts"
        for account_id, name, enabled in (("work", "工作账号", True), ("spare", "备用账号", False)):
            reply = self.context.request.post(url, data={
                "account_id": account_id, "display_name": name, "token": "fixture-token",
                "enabled": enabled,
            })
            self.assertEqual(reply.status, 200, reply.text())

        self.navigate("设置")
        self.page.get_by_role("tab", name="解析接口").click()
        spare_cfg = self.page.get_by_role("button", name="配置账号 备用账号")
        work_cfg = self.page.get_by_role("button", name="配置账号 工作账号")
        spare_cfg.wait_for()
        modal = self.page.locator("#api-config-modal")
        self.assertFalse(modal.is_visible())

        spare_cfg.click()
        modal.wait_for()
        del_btn = modal.locator("#mineru-modal-delete")
        dialog = self.page.locator("#app-dialog")
        cancel = dialog.get_by_role("button", name="取消", exact=True)
        confirm = dialog.get_by_role("button", name="删除", exact=True)

        del_btn.click()
        dialog.wait_for()
        self.assertEqual(dialog.locator("#app-dialog-title").inner_text(), "删除「备用账号」？")
        self.wait_until(lambda: cancel.evaluate("node => node === document.activeElement"),
                        "the confirmation should focus Cancel")
        self.page.keyboard.press("Enter")
        dialog.wait_for(state="hidden")
        self.assertTrue(modal.is_visible())
        self.assertEqual(len(self.context.request.get(url).json()["accounts"]), 2)

        def block_delete(route: Route) -> None:
            if route.request.method == "POST":
                route.fulfill(status=400, json={"error": "该账号仍有未完成的解析任务"})
            else:
                route.continue_()

        self.page.route(url, block_delete)
        del_btn.click()
        confirm.click()
        self.page.get_by_text("删除 MinerU 账号失败：该账号仍有未完成的解析任务").wait_for()
        self.assertTrue(del_btn.is_enabled())
        self.page.unroute(url, block_delete)

        del_btn.click()
        confirm.click()
        spare_cfg.wait_for(state="detached")
        modal.wait_for(state="hidden")
        self.assertEqual([item["account_id"] for item in self.context.request.get(url).json()["accounts"]], ["work"])

        work_cfg.click()
        modal.wait_for()
        modal.locator("#mineru-modal-delete").click()
        confirm.click()
        work_cfg.wait_for(state="detached")
        modal.wait_for(state="hidden")
        self.assertEqual(self.context.request.get(url).json()["accounts"], [])

        # 新建账号默认选中 90 天后原生日期，且未保存即可测连通。
        draft_tests = []

        def intercept_test(route: Route) -> None:
            draft_tests.append(route.request.post_data_json)
            route.fulfill(json={"ok": True, "latency_ms": 22})

        self.page.route("**/api/mineru-accounts/test", intercept_test)
        self.page.locator("#mineru-add-account").click()
        modal.wait_for()
        self.assertRegex(modal.locator("#mineru-expires-at").input_value(), r"^\d{4}-\d{2}-\d{2}$")
        modal.locator("#mineru-token").fill("draft-mineru-tok")
        modal.locator("#mineru-account-test").click()
        modal.locator("#mineru-modal-test-pill").get_by_text("已连通 · 22 ms").wait_for()
        self.assertEqual(draft_tests[0]["token"], "draft-mineru-tok")
        modal.locator("#mineru-account-cancel").click()
        modal.wait_for(state="hidden")

    def test_mineru_account_actions_do_not_save_service_draft(self) -> None:
        url = self.base_url + "/api/mineru-accounts"
        original = "https://mineru.net"
        draft = "https://draft.invalid"
        reply = self.context.request.post(url, data={
            "account_id": "work", "display_name": "工作账号", "token": "fixture-token",
            "enabled": True, "api_base": original,
        })
        self.assertEqual(reply.status, 200, reply.text())
        self.navigate("设置")
        self.page.get_by_role("tab", name="解析接口").click()
        page = self.page
        self.wait_until(lambda: page.locator("#api-settings-status").inner_text() == "配置已读取",
                        "both configs should be loaded")
        row = page.locator(".mineru-account-row").filter(has_text="工作账号")
        page.locator("#mineru-service-edit").click()
        address = page.locator("#mineru-api-base")
        address.fill(draft)
        page.locator("#mineru-service-control").get_by_role("button", name="取消").click()
        self.assertEqual(address.input_value(), original)
        switch = row.locator("label.ui-switch")
        self.assertTrue(switch.locator("input[type=checkbox]").is_checked())
        # The native input is intentionally zero-sized; click the visible track.
        switch.locator(".ui-switch-track").click()
        self.wait_until(lambda: not self.context.request.get(url).json()["accounts"][0]["enabled"],
                        "account should be disabled")
        self.assertFalse(switch.locator("input[type=checkbox]").is_checked())
        self.assertEqual(self.context.request.get(url).json()["api_base"], original)

        page.locator("#mineru-service-edit").click()
        address.fill(draft)
        test_requests = []

        def intercept_test(route: Route) -> None:
            test_requests.append(route.request.post_data_json)
            route.fulfill(json={"ok": True, "latency_ms": 22})

        page.route("**/api/mineru-accounts/test", intercept_test)
        row.get_by_role("button", name="配置账号").click()
        modal = page.locator("#api-config-modal")
        modal.wait_for()
        modal.locator("#mineru-account-test").click()
        modal.locator("#mineru-modal-test-pill").get_by_text("已连通 · 22 ms").wait_for()
        self.assertEqual(test_requests, [{"account_id": "work"}])
        modal.locator("#mineru-account-name").fill("已修改账号")
        modal.locator("#mineru-account-save").click()
        modal.wait_for(state="hidden")
        saved = self.context.request.get(url).json()
        self.assertEqual(saved["api_base"], original)
        self.assertEqual(saved["accounts"][0]["display_name"], "已修改账号")
        self.assertFalse(saved["accounts"][0]["enabled"])
        self.assertEqual(address.input_value(), draft)

    def test_vision_read_status_does_not_claim_draft_or_failed_save_is_saved(self) -> None:
        url = self.base_url + "/api/vision-providers"
        reply = self.context.request.post(url, data={
            "action": "save_provider", "provider": {
                "id": "work", "name": "停用接口", "api_base": "https://example.com/v1",
                "model": "fixture-vision", "text_model": "fixture-text",
                "api_key": "fixture-key", "enabled": False,
            },
        })
        self.assertEqual(reply.status, 200, reply.text())
        self.page.route("**/api/vision-providers/models", lambda route: route.fulfill(json={"models": []}))
        self.navigate("设置")
        self.page.get_by_role("tab", name="解析接口").click()
        page = self.page
        status = page.locator("#api-settings-status")
        self.wait_until(lambda: status.inner_text() == "配置已读取", "both configs should be loaded")
        page.locator('.settings-provider-row[data-provider-id="work"]').get_by_role("button", name="配置").click()
        modal = page.locator("#api-config-modal")
        modal.wait_for()
        modal.locator("#vision-provider-name").fill("草稿名称")
        self.assertIn("未保存", modal.locator("#vision-save-hint").inner_text())
        self.assertEqual(status.inner_text(), "配置已读取")

        def reject_save(route: Route) -> None:
            if route.request.method == "POST":
                route.fulfill(status=400, json={"error": "fixture refusal"})
            else:
                route.continue_()

        page.route(url, reject_save)
        modal.locator("#vision-save-provider").click()
        modal.get_by_text("保存失败：fixture refusal").wait_for()
        self.assertEqual(status.inner_text(), "配置已读取")
        self.assertEqual(modal.locator("#vision-provider-name").input_value(), "草稿名称")
        self.assertEqual(self.context.request.get(url).json()["providers"][0]["name"], "停用接口")
        modal.locator("#p-ed-cancel").click()
        modal.wait_for(state="hidden")
        page.unroute(url, reject_save)
        page.locator('.settings-provider-row[data-provider-id="work"]').get_by_role("button", name="配置").click()
        modal.wait_for()
        modal.locator("#vision-provider-name").fill("已修改接口")
        modal.locator("#vision-save-provider").click()
        modal.wait_for(state="hidden")
        saved = self.context.request.get(url).json()["providers"][0]
        self.assertEqual((saved["name"], saved["enabled"], saved["model"], saved["text_model"]),
                         ("已修改接口", False, "fixture-vision", "fixture-text"))

    def test_vision_provider_editor_adds_models_and_delete_preserves_other_draft(self) -> None:
        url = self.base_url + "/api/vision-providers"
        for provider_id, name in (("work", "工作接口"), ("spare", "备用接口")):
            reply = self.context.request.post(url, data={
                "action": "save_provider", "provider": {
                    "id": provider_id, "name": name, "api_base": "https://example.com/v1",
                    "model": "test-model", "api_key": "fixture-key", "enabled": True,
                },
            })
            self.assertEqual(reply.status, 200, reply.text())
        self.page.route("**/api/vision-providers/models", lambda route: route.fulfill(json={"models": []}))
        self.navigate("设置")
        self.page.get_by_role("tab", name="解析接口").click()
        panel = self.page.locator("#vision-api-settings")
        panel.get_by_role("button", name="配置 备用接口").wait_for()
        modal = self.page.locator("#api-config-modal")
        self.assertFalse(modal.is_visible())

        self.open_provider_catalog(self.page)
        add = self.page.locator("#vision-add-custom")
        add.click()
        modal.wait_for()
        self.assertEqual(modal.locator("#vision-editor-title").inner_text(), "添加服务商 · 自定义")
        modal.get_by_role("button", name="取消").click()
        modal.wait_for(state="hidden")
        self.assertTrue(add.evaluate("node => document.activeElement === node"))

        panel.get_by_role("button", name="配置 备用接口").click()
        modal.wait_for()
        dialog = self.page.locator("#app-dialog")
        modal.locator("#p-ed-del").click()
        dialog.wait_for()
        self.assertEqual(dialog.locator("#app-dialog-title").inner_text(), "删除「备用接口」？")
        cancel = dialog.get_by_role("button", name="取消")
        self.wait_until(lambda: cancel.evaluate("node => node === document.activeElement"),
                        "delete confirmation should focus Cancel")
        self.page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        modal.locator("#p-ed-del").click()
        dialog.get_by_role("button", name="删除").click()
        modal.wait_for(state="hidden")
        panel.get_by_role("button", name="配置 备用接口").wait_for(state="detached")

        edit = panel.get_by_role("button", name="配置 工作接口")
        edit.click()
        modal.wait_for()
        self.assertEqual(modal.locator("#vision-api-key").input_value(), "")
        self.assertEqual(modal.locator(".mchip.pick.on").count(), 1)
        empty_models = modal.get_by_text("接口没有返回模型，可手动添加模型 ID")
        modal.locator("#vision-model-refresh").click()
        empty_models.wait_for()
        modal.locator("#vision-provider-name").fill("修改中的接口")
        modal.locator("#vision-save-provider").click()
        modal.wait_for(state="hidden")
        panel.get_by_role("button", name="配置 修改中的接口").wait_for()
        saved = self.context.request.get(url).json()["providers"]
        self.assertEqual([(item["id"], item["name"], item["has_api_key"]) for item in saved],
                         [("work", "修改中的接口", True)])

        self.open_provider_catalog(self.page)
        add.click()
        modal.wait_for()
        modal.locator("#vision-api-base").fill("https://new.example.com/v1")
        modal.locator("#vision-api-key").fill("new-fixture-key")
        modal.locator("#vision-provider-name").fill("新增接口")
        modal.get_by_role("textbox", name="添加模型 ID").fill("demo-model")
        modal.get_by_role("button", name="添加模型").click()
        self.assertEqual(modal.locator("#vision-provider-name").input_value(), "新增接口")
        modal.locator("#vision-save-provider").click()
        try:
            modal.wait_for(state="hidden", timeout=3000)
        except Exception:
            raise AssertionError("save hint: " + modal.locator("#vision-save-hint").inner_text())
        added = next(item for item in self.context.request.get(url).json()["providers"]
                     if item["api_base"] == "https://new.example.com/v1")
        self.assertEqual(added["name"], "新增接口")
        self.assertEqual(added["enabled_models"], ["demo-model"])
        self.assertEqual(added["model"], "demo-model")
        panel.locator(f'.settings-provider-row[data-provider-id="{added["id"]}"]'
                      ).get_by_role("button", name="配置").wait_for()

    def test_provider_catalog_is_inline_and_add_focuses_search(self) -> None:
        page = self.page
        self.navigate("设置")
        page.get_by_role("tab", name="解析接口", exact=True).click()
        sheet = page.locator("#addSheet")
        sheet.wait_for()
        tiles = sheet.locator(".catalog-tile")
        self.assertGreaterEqual(tiles.count(), 57)
        for preset_id, label in (("magpie", "Magpie"), ("ccswitch", "CC Switch")):
            self.assertEqual(sheet.locator(f'[data-preset="{preset_id}"] .n').inner_text(), label)
        self.assertNotEqual(sheet.evaluate("node => getComputedStyle(node).position"), "fixed")
        self.assertTrue(sheet.evaluate("node => node.previousElementSibling.id === 'vision-api-settings'"))
        self.assertEqual(sheet.get_attribute("role"), None)
        page.locator("#vision-add-provider").click()
        query = sheet.locator("#cat-q")
        self.wait_until(lambda: query.evaluate("node => node === document.activeElement"),
                        "inline catalog search should receive focus")
        query.fill("Ollama")
        self.assertEqual(tiles.count(), 1)
        self.assertEqual(tiles.first.get_attribute("data-preset"), "ollama")
        page.keyboard.press("Escape")
        self.assertTrue(sheet.is_visible())

    def test_local_ocr_status_reorders_steps_in_automatic_flow(self) -> None:
        page = self.page
        self.navigate("设置")
        page.get_by_role("tab", name="解析接口", exact=True).click()
        card = page.locator("#active-chain-card")
        card.get_by_text("可选 · 未安装", exact=True).wait_for()
        titles = card.locator(".step-title")
        nums = card.locator(".step-num")
        without_ocr = ["原生文字层", "在线主力解析（PDF 视觉解析）", "在线失败兜底", "本地语种解析"]
        self.assertEqual(titles.all_text_contents(), without_ocr)
        self.assertEqual(nums.all_text_contents(), ["1", "2", "3", "4"])

        root = self.fixture.db.parent
        python, script = root / "fixture-python", root / "fixture-ocr.py"
        python.touch()
        script.touch()
        reply = page.request.post(self.base_url + "/api/local-ocr", data={
            "engines": {
                "ndlocr-lite": {"enabled": False, "python_path": str(python), "script_path": str(script)},
                "ndlkotenocr-lite": {"enabled": False},
            },
        })
        self.assertEqual(reply.status, 200, reply.text())
        page.reload(wait_until="networkidle")
        self.navigate("设置")
        page.get_by_role("tab", name="解析接口", exact=True).click()
        card.get_by_text("已安装 · 未启用", exact=True).wait_for()
        self.assertEqual(titles.all_text_contents(), without_ocr)
        with page.expect_response(lambda r: r.url.endswith("/api/local-ocr") and r.request.method == "POST") as saved:
            card.get_by_role("button", name="启用", exact=True).click()
        self.assertTrue(saved.value.ok)
        self.assertEqual(saved.value.request.post_data_json, {
            "action": "update_engine", "provider_id": "ndlocr-lite", "enabled": True,
        })
        card.get_by_text("语种分流", exact=True).wait_for()
        self.assertEqual(titles.all_text_contents(), [without_ocr[0], "语种分流", *without_ocr[1:3]])
        self.assertEqual(nums.all_text_contents(), ["1", "2", "3", "4"])
        self.assertTrue(card.locator(".branch-chip").get_by_text("日文 OCR", exact=True).is_visible())

        card.get_by_role("button", name="管理", exact=True).click()
        row = page.locator('[data-local-ocr-engine="ndlocr-lite"]')
        row.locator(".ui-switch-track").click()
        row.get_by_text("已保存", exact=True).wait_for()
        page.get_by_role("tab", name="解析接口", exact=True).click()
        card.get_by_text("已安装 · 未启用", exact=True).wait_for()
        self.assertEqual(titles.all_text_contents(), without_ocr)

    def test_local_ocr_switch_saves_only_enabled_and_paths_save_separately(self) -> None:
        url = self.base_url + "/api/local-ocr"
        root = self.fixture.db.parent
        files = [root / name for name in ("python", "ocr.py", "other_ocr.py")]
        for file in files:
            file.touch()
        python, script, replacement = map(str, files)
        engine = {"enabled": True, "python_path": python, "script_path": script}
        reply = self.context.request.post(url, data={
            "engines": {"ndlocr-lite": engine, "ndlkotenocr-lite": {"enabled": False}},
        })
        self.assertEqual(reply.status, 200, reply.text())
        self.navigate("设置")
        self.page.get_by_role("tab", name="本地引擎").click()
        panel = self.page.locator("#local-ocr-settings")
        row = panel.locator('[data-local-ocr-engine="ndlocr-lite"]')
        row.get_by_text("手动配置", exact=True).wait_for()
        self.assertFalse(panel.locator("#local-ocr-save").count())
        row.get_by_text("手动指定运行时").click()
        field = row.locator("#local-ocr-modern-script")
        field.fill(replacement)
        switch = row.locator('label.ui-switch')
        with self.page.expect_request(lambda request: request.url == url and request.method == "POST") as sent:
            switch.click()
        self.assertEqual(sent.value.post_data_json, {
            "action": "update_engine", "provider_id": "ndlocr-lite", "enabled": False,
        })
        row.get_by_text("已保存", exact=True).wait_for()
        self.assertEqual(field.input_value(), replacement)
        saved = self.context.request.get(url).json()["engines"][0]
        self.assertFalse(saved["enabled"])
        self.assertEqual(saved["script_path"], script)

        row.get_by_role("button", name="保存路径").click()
        row.get_by_text("路径已保存", exact=True).wait_for()
        saved = self.context.request.get(url).json()["engines"][0]
        self.assertFalse(saved["enabled"])
        self.assertEqual(saved["script_path"], replacement)

        def reject_save(route: Route) -> None:
            if route.request.method == "POST":
                route.fulfill(status=400, json={"error": "测试保存失败"})
            else:
                route.continue_()

        self.page.route(url, reject_save)
        switch.click()
        row.get_by_text("未能保存，已恢复原设置：测试保存失败").wait_for()
        self.assertFalse(row.get_by_role("switch").is_checked())
        self.assertEqual(switch.inner_text(), "关闭")

    def test_paddleocr_uses_local_settings_and_requires_manual_import_selection(self) -> None:
        self.navigate("设置")
        self.page.get_by_role("tab", name="本地引擎").click()
        panel = self.page.locator("#paddleocr-settings")
        panel.locator("#paddleocr-status").get_by_text("未安装", exact=True).wait_for()
        panel.get_by_text("高级：连接自部署服务").click()
        self.assertTrue(panel.locator(".managed-mineru-profile").is_hidden())
        panel.get_by_label("服务地址").fill("http://192.168.1.8:8080")
        panel.locator("label.ui-switch").click()
        self.assertTrue(panel.get_by_label("启用本地 PaddleOCR").is_checked())
        panel.get_by_role("button", name="保存设置").click()
        panel.get_by_text("已保存设置。", exact=True).wait_for()
        self.navigate("文献导入")
        option = self.page.locator("#paddleocr-parse-option")
        option.wait_for()
        self.assertTrue(self.page.locator('input[value="auto"][name="pdf-parse-mode"]').is_checked())
        with self.page.expect_response(lambda response: response.url.endswith('/api/preferences') and response.request.method == 'POST') as saved:
            option.click()
        self.assertEqual(saved.value.json()["pdf_parse_mode"], "paddleocr-local")
        self.navigate("设置")
        self.page.get_by_role("tab", name="本地引擎").click()
        advanced = panel.locator("details.mineru-local-advanced")
        if advanced.get_attribute("open") is None:
            panel.get_by_text("高级：连接自部署服务").click()
        panel.locator("label.ui-switch").click()
        panel.get_by_role("button", name="保存设置").click()
        panel.locator("#paddleocr-status").get_by_text("未启用", exact=True).wait_for()
        self.navigate("文献导入")
        self.assertTrue(option.locator("input").is_disabled())
        self.assertTrue(option.locator("input").is_checked(), "must not silently fall back to online OCR")

    def test_custom_appearance_controls_start_collapsed(self) -> None:
        self.navigate("设置")
        self.page.get_by_role("tab", name="外观").click()
        toggle = self.page.get_by_role("button", name=re.compile("自定义配色"))
        body = self.page.locator("#appearance-custom-body")
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")
        self.assertFalse(body.is_visible())
        self.assertEqual(self.page.locator("#appearance-mode-seg button").count(), 3)
        self.assertTrue(self.page.locator("#theme-options").is_visible())
        toggle.click()
        self.assertEqual(toggle.get_attribute("aria-expanded"), "true")
        self.assertTrue(body.is_visible())

    def test_about_links_homebrew_and_platform_visibility(self) -> None:
        self.page.add_init_script("""localStorage.removeItem('meFinderSidebarCollapsed');
        Object.defineProperty(navigator, 'clipboard', {value: {
          writeText: async text => { window.copiedCommand = text; }
        }});""")
        self.context.route("**/api/update/status", lambda route: route.fulfill(json={
            "status": "idle", "current_version": "0.5.9", "can_self_update": True,
            "message": "尚未检查更新",
        }))
        links = {
            "官方网站": "https://sabercomo.github.io/MEFinder/",
            "更新日志": "https://github.com/sabercomo/MEFinder/releases",
            "最近更新": "https://github.com/sabercomo/MEFinder/releases/latest",
            "去点 Star": "https://github.com/sabercomo/MEFinder",
        }
        for shell in ("", "macos", "win32"):
            with self.subTest(shell=shell):
                with mock.patch.dict(os.environ, {"ME_FINDER_DESKTOP_SHELL": shell}):
                    self.page.reload()
                    self.page.wait_for_load_state("networkidle")
                self.navigate("设置")
                self.page.get_by_role("tab", name="关于与更新").click()
                panel = self.page.locator("#software-update-settings")
                self.assertEqual(panel.locator(".about-update-card").evaluate("""node => {
                  const style = getComputedStyle(node);
                  return [style.borderTopWidth, style.borderTopStyle];
                }"""), ["1px", "solid"], "about content has a visible frame")
                for label, url in links.items():
                    link = panel.get_by_role("link", name=label, exact=True)
                    self.assertTrue(link.is_visible())
                    self.assertEqual(link.get_attribute("href"), url)
                    self.assertEqual(link.get_attribute("target"), "_blank")
                    self.assertIn("noopener", link.get_attribute("rel"))
                self.assertEqual(self.page.locator(".about-platform-windows").is_visible(), shell == "win32")
                self.assertEqual(self.page.locator(".about-platform-macos").is_visible(), shell == "macos")
                self.assertEqual(self.page.locator(".about-platform-browser").is_visible(), shell == "")
                if shell == "macos":
                    panel.get_by_role("button", name="复制命令").click()
                    self.assertEqual(self.page.evaluate("window.copiedCommand"),
                                     "brew update && brew upgrade --cask mefinder")
                    self.assertTrue(panel.get_by_role("button", name="已复制").is_visible())
                self.page.get_by_role("button", name="收起侧边栏").click()
                self.page.locator(".app-top-nav .sidebar-nav").wait_for()
                self.page.locator("html.nav-morph").wait_for(state="detached")
                for width in (320, 375, 414, 768, 1280):
                    self.page.set_viewport_size({"width": width, "height": 900})
                    overflow = panel.evaluate("""node => [...node.querySelectorAll('*')]
                      .filter(child => child.getClientRects().length &&
                        child.getBoundingClientRect().right > node.getBoundingClientRect().right + 1)
                      .map(child => child.className.baseVal ?? child.className)""")
                    self.assertEqual(overflow, [], f"about panel overflow: {shell}/{width}")
                    self.assertTrue(panel.get_by_role("link", name="去点 Star").evaluate(
                        "node => node.getBoundingClientRect().right <= innerWidth"))
                self.assert_hidden_really_hidden("about/" + shell)
                self.page.get_by_role("button", name="展开侧边栏").click()

    def test_navigation_moves_to_titlebar_and_preserves_page_and_choice(self) -> None:
        self.page.emulate_media(reduced_motion="reduce")
        self.page.locator("#query").fill("社会关系")
        self.page.evaluate("window.savedNavigation = document.querySelector('.sidebar-nav')")
        self.page.get_by_role("button", name="收起侧边栏").click()
        top = self.page.locator(".app-top-nav .sidebar-nav")
        self.assertTrue(top.is_visible())
        self.assertTrue(top.evaluate("nav => nav === window.savedNavigation"))
        self.assertFalse(self.page.locator(".sidebar").is_visible())
        self.assertEqual(self.page.locator("#query").input_value(), "社会关系")
        self.assertEqual(top.get_by_role("button", name="文献检索").get_attribute("aria-current"), "page")
        self.page.locator(".app-title-actions").get_by_role("button", name="设置").click()
        self.assertTrue(self.page.locator("#page-settings").is_visible())
        self.page.reload()
        self.assertTrue(top.is_visible())
        self.page.get_by_role("button", name="展开侧边栏").click()
        self.assertTrue(self.page.locator(".sidebar .sidebar-nav").is_visible())
        self.assertEqual(self.page.locator(".app-title-page").inner_text(), "文献检索")
        self.page.set_viewport_size({"width": 320, "height": 800})
        self.wait_until(top.is_visible, "narrow windows should use the top navigation")
        self.assertTrue(top.get_by_role("button", name="文献导入").is_visible())
        self.page.set_viewport_size({"width": 1280, "height": 800})
        self.wait_until(self.page.locator(".sidebar .sidebar-nav").is_visible,
                        "widening should restore the user's sidebar choice")

    def test_sidebar_expansion_snapshot_covers_the_animated_page(self) -> None:
        self.page.emulate_media(reduced_motion="no-preference")
        self.page.evaluate("localStorage.setItem('meFinderSidebarCollapsed', '1')")
        with mock.patch.dict(os.environ, {"ME_FINDER_DESKTOP_SHELL": "win32"}):
            self.page.reload()
        self.page.evaluate("""() => {
            const start = document.startViewTransition.bind(document);
            document.startViewTransition = update => {
                const transition = start(update);
                window.sidebarFrame = transition.ready.then(() => {
                    for (const animation of document.getAnimations()) animation.currentTime = 120;
                    const root = document.documentElement;
                    const group = getComputedStyle(root, '::view-transition-group(app-page)');
                    const snapshot = getComputedStyle(root, '::view-transition-new(app-page)');
                    return [parseFloat(group.width), parseFloat(snapshot.width)];
                });
                return transition;
            };
        }""")
        self.page.get_by_role("button", name="展开侧边栏").click()
        group_width, snapshot_width = self.page.evaluate("window.sidebarFrame")
        self.assertGreater(group_width, self.page.locator(".main-area").bounding_box()["width"])
        self.assertAlmostEqual(snapshot_width, group_width, delta=1)

    def test_titlebar_stays_in_one_row_and_keeps_the_sidebar_button_in_a_narrow_window(self) -> None:
        self.page.emulate_media(reduced_motion="reduce")
        self.page.set_viewport_size({"width": 531, "height": 800})
        bar = self.page.locator(".app-titlebar")
        nav = bar.locator(".app-top-nav")
        toggle = bar.get_by_role("button", name="展开侧边栏")
        toggle.wait_for(state="visible")
        self.page.locator('[data-page="works"]').evaluate("node => { node.hidden = false; }")
        self.assertEqual(nav.get_by_role("button").count(), 5)
        self.assertEqual(bar.bounding_box()["height"], 50)
        self.assertTrue(nav.evaluate("""node => {
            const style = getComputedStyle(node);
            return node.scrollWidth === node.clientWidth && parseFloat(style.borderTopRightRadius) > 0;
        }"""))
        self.assertTrue(nav.get_by_text("文献导入", exact=True).is_visible())
        brand = bar.get_by_text("MEFinder", exact=True)
        self.assertEqual(brand.bounding_box()["x"], 12)
        self.assertGreater(toggle.bounding_box()["x"], brand.bounding_box()["x"] + brand.bounding_box()["width"])
        toggle.click()
        self.assertTrue(self.page.locator(".sidebar #app-nav").is_visible())
        self.assertEqual(brand.bounding_box()["x"], 12)
        self.assertTrue(bar.get_by_role("button", name="收起侧边栏").is_visible())

    def test_about_macos_update_failure_and_retry(self) -> None:
        responses = [
            {"status": "error", "message": "无法连接 GitHub，请稍后重试"},
            {"status": "available", "latest_version": "0.6.0", "message": "发现新版本 v0.6.0",
             "release_url": "https://github.com/sabercomo/MEFinder/releases/tag/v0.6.0"},
            {"status": "up_to_date", "message": "当前已是最新版本"},
        ]
        self.context.route("**/api/macos-update", lambda route: route.fulfill(json=responses.pop(0)))
        with mock.patch.dict(os.environ, {"ME_FINDER_DESKTOP_SHELL": "macos"}):
            self.page.reload()
            self.page.wait_for_load_state("networkidle")
        self.navigate("设置")
        self.page.get_by_role("tab", name="关于与更新").click()
        check = self.page.locator("#macos-update-check")
        release = self.page.locator("#macos-update-release")
        for label in ("检查失败", "有新版本", "已是最新"):
            check.click()
            self.wait_until(lambda: self.page.locator("#macos-update-status").inner_text() == label,
                            "update state must settle")
            self.assertTrue(check.is_enabled())
            self.assertEqual(release.is_visible(), label == "有新版本")
            if label == "有新版本":
                self.assertEqual(release.inner_text(), "下载 v0.6.0 DMG")
                self.assertEqual(release.get_attribute("href"),
                                 "https://github.com/sabercomo/MEFinder/releases/tag/v0.6.0")
            else:
                self.assertIsNone(release.get_attribute("href"))

    def test_about_windows_update_download_and_ready(self) -> None:
        state = {"status": "idle", "can_self_update": True, "current_version": "0.5.9",
                 "message": "尚未检查更新"}
        self.context.route("**/api/update/status", lambda route: route.fulfill(json=state))
        self.context.route("**/api/update/check", lambda route: route.fulfill(json={
            **state, "status": "available", "latest_version": "0.6.0", "message": "发现新版本",
            "release_url": "https://github.com/sabercomo/MEFinder/releases/tag/v0.6.0",
        }))
        self.context.route("**/api/update/download", lambda route: route.fulfill(json={
            **state, "status": "ready", "latest_version": "0.6.0", "message": "更新已校验",
            "install_token": "test-token",
        }))
        with mock.patch.dict(os.environ, {"ME_FINDER_DESKTOP_SHELL": "win32"}):
            self.page.reload()
            self.page.wait_for_load_state("networkidle")
        self.navigate("设置")
        self.page.get_by_role("tab", name="关于与更新").click()
        self.page.get_by_role("button", name="检查更新", exact=True).click()
        self.page.get_by_role("button", name="下载 v0.6.0", exact=True).click()
        self.page.get_by_role("button", name="退出并安装", exact=True).wait_for()
        self.assertEqual(self.page.locator("#update-status-badge").inner_text(), "可安装")

    # ── helpers ────────────────────────────────────────────────────
    def navigate(self, label: str) -> None:
        self.page.locator(".sidebar-item", has_text=label).first.click()

    def open_provider_catalog(self, page) -> None:
        page.locator("#vision-add-provider").click()
        search = page.locator("#cat-q")
        self.wait_until(lambda: search.evaluate("node => node === document.activeElement"),
                        "inline catalog search should receive focus")

    def assert_hidden_really_hidden(self, state: str) -> None:
        self.assertEqual(self.page.evaluate(VISIBLE_HIDDEN_JS), [], f"[hidden] still visible in: {state}")

    def wait_until(self, predicate: Callable[[], bool], description: str) -> None:
        deadline = TIMEOUT_MS
        while deadline > 0:
            if predicate():
                return
            self.page.wait_for_timeout(100)
            deadline -= 100
        self.fail(description)

    def model_radios(self):
        return self.page.locator('input[name="alignment-embedding-model"]')

    def checked_models(self) -> List[str]:
        return self.page.eval_on_selector_all(
            'input[name="alignment-embedding-model"]',
            "inputs => inputs.filter(input => input.checked).map(input => input.value)",
        )

    def saved_model(self) -> str:
        response = self.context.request.get(self.base_url + "/api/preferences")
        return response.json()["alignment_embedding_model_id"]

    def pair_line(self, pattern: str):
        return self.page.locator(".tw-pair-line").filter(has_text=re.compile(pattern))

    def reader_page_labels(self) -> List[str]:
        return self.page.eval_on_selector_all(
            ".mef-reader-source-pane .mef-reader-item-label",
            "nodes => nodes.filter(node => node.getClientRects().length).map(node => node.textContent.trim())",
        )

    def stored_page_labels(self, source_id: str) -> List[str]:
        """Page wording the backend stores for each reading unit of a book."""

        items = get_document_window(self.fixture.db, source_id, count=10)["items"]
        return [str(item["page_display"]) for item in items]

    def give_books_distinct_pages(self) -> None:
        """Calibrate the German PDF to page 38 and give the EPUB publisher pages 27–28.

        With distinct page wording per book, a label left over from the
        previous book cannot pass for the new one.
        """

        with closing(sqlite3.connect(self.fixture.db)) as connection, connection:
            row = connection.execute(
                "SELECT row_id, payload_json FROM pdf_pages WHERE source_file_id = 'pdf-de'"
            ).fetchone()
            payload = json.loads(row[1])
            payload.update(citation_page="38", page_mapping_method="manual_segment",
                           segment_id="MAPSEG-000000-000000")
            connection.execute("UPDATE pdf_pages SET payload_json = ? WHERE row_id = ?",
                               (json.dumps(payload, ensure_ascii=False), row[0]))
            for index, page in ((0, "27"), (1, "28")):
                paragraph_id = f"epub-en-p{index}"
                payload = json.loads(connection.execute(
                    "SELECT payload_json FROM paragraphs WHERE paragraph_id = ?", (paragraph_id,)
                ).fetchone()[0])
                payload.update(page_source_type="epub_page_list", page_display=page,
                               original_page_start=page, original_page_end=page)
                connection.execute(
                    "UPDATE paragraphs SET page_source_type = 'epub_page_list', page_display = ?, "
                    "citation_page_start = ?, citation_page_end = ?, payload_json = ? "
                    "WHERE paragraph_id = ?",
                    (page, page, page, json.dumps(payload, ensure_ascii=False), paragraph_id),
                )

    def reader_texts(self) -> List[str]:
        return self.page.eval_on_selector_all(
            ".mef-reader-source-pane .mef-reader-item-text",
            "nodes => nodes.filter(node => node.getClientRects().length).map(node => node.textContent.trim())",
        )

    # ── scenarios ──────────────────────────────────────────────────
    def test_completed_import_updates_index_badge_without_reload(self) -> None:
        page = self.page
        badge = page.locator("#index-count")
        previous = badge.inner_text()
        document = self.fixture.db.parent / "新增索引计数.docx"
        write_test_docx(document, "这条新入库的独立正文用于核实右上角索引计数是否自动更新。")
        self.navigate("文献导入")
        page.locator("#file-input").set_input_files(document)
        page.locator(".import-item-status.done").wait_for()
        response = page.request.get(self.base_url + "/api/index-meta")
        self.assertTrue(response.ok)
        count = response.json()["eligible_paragraph_count"]
        expected = page.evaluate("count => '索引 ' + count.toLocaleString() + ' 条'", count)
        self.assertNotEqual(expected, previous)
        self.navigate("文献检索")
        self.wait_until(lambda: badge.inner_text() == expected, "导入后索引计数未刷新")

    def test_directory_batch_updates_completed_rows_without_rescan_or_reselection(self) -> None:
        page = self.page
        directory = self.fixture.db.parent / "scan-fixtures"
        directory.mkdir()
        for index in range(1, 5):
            write_test_docx(directory / f"scan-{index}.docx", f"只用于目录批量导入的测试正文：编号 {index}。")
        saved = page.request.post(self.base_url + "/api/preferences", data={"scan_directories": [str(directory)]})
        self.assertTrue(saved.ok)
        page.reload()
        self.navigate("文献导入")
        page.locator("#scan-dir-list .scan-dir-row-path").get_by_text(saved.json()["scan_directories"][0], exact=True).wait_for()
        page.get_by_role("button", name="开始扫描").click()

        def checkbox(index: int):
            return page.locator("#scan-results .scan-row", has_text=f"scan-{index}.docx").locator("input")

        checkbox(3).uncheck()
        checkbox(4).uncheck()
        held: list[Route] = []
        pattern = "**/api/import-status?job_id=*"
        page.route(pattern, lambda route: held.append(route))
        try:
            page.locator("#scan-import-btn").click()
            page.get_by_text("新文件 2 · 正在导入 2", exact=True).wait_for()
            # Existing next-batch selection runs after submission; a later
            # completion must preserve the user's changes to it.
            checkbox(4).uncheck()
            self.wait_until(lambda: len(held) == 2, "两个任务都应开始轮询")
            for route in held:
                route.continue_()
        finally:
            page.unroute(pattern)
        self.wait_until(lambda: page.locator(".import-item-status.done").count() == 2, "两个导入任务应完成")
        self.assertEqual(page.locator("#scan-results-summary").inner_text(), "新文件 2 · 已导入 2")
        self.assertTrue(checkbox(3).is_checked())
        self.assertFalse(checkbox(4).is_checked())

    def test_calibration_updates_open_drawer_badge_without_closing_panel(self) -> None:
        page = self.page
        status = "auto_mapped_partial"

        def catalog(route: Route) -> None:
            data = route.fetch().json()
            for item in data.get("items", [data.get("item", {})]):
                if item["source_file_id"] == "pdf-de":
                    item["status"] = status
                    if "pdf_profile" in item:
                        item["pdf_profile"]["mapping_status"] = (
                            "auto_mapped_high" if status == "auto_mapped_partial" else status
                        )
            route.fulfill(json=data)

        def calibration(route: Route) -> None:
            nonlocal status
            if route.request.method == "POST":
                self.assertEqual(route.request.post_data_json["source_id"], "pdf-de")
                status = "manual_mapped"
                route.fulfill(json={"ok": True})
            else:
                route.continue_()

        page.route("**/api/library?view=summary", catalog)
        page.route("**/api/library/document?source_id=pdf-de", catalog)
        page.route("**/api/calibration*", calibration)
        page.reload()
        page.wait_for_load_state("networkidle")
        self.navigate("文献库")
        page.locator('#library-stats button[data-status="page_pending"]').click()
        page.locator('#library-list .library-entry[data-id="pdf-de"]').click()
        badge = page.locator("#library-drawer-content .detail-pills .status-chip")
        self.assertEqual(badge.inner_text(), "部分页码已校准")
        toggle = page.locator("#cal-collapse-toggle")
        toggle.click()
        page.get_by_role("button", name="手动调整").click()
        page.get_by_role("button", name="添加分段").click()
        page.get_by_role("button", name="保存校准配置").click()
        page.locator("#cal-collapse-summary").get_by_text("页码已校准", exact=True).wait_for()
        self.assertEqual(badge.inner_text(), "页码已校准")
        self.assertEqual(toggle.get_attribute("aria-expanded"), "true")

    def _import_calibration_fixture(self) -> None:
        # Calibration rebuilds the real index. The alignment seeds are
        # SQLite-only and have no originals to rebuild from.
        delete_sources_from_database(("pdf-de", "pdf-zh", "epub-en"), self.fixture.db, backup_existing=False)
        path = self.fixture.db.parent / "CalibrationFixture.pdf"
        with fitz.open() as pdf:
            for chapter in ("First", "Second"):
                leaf = pdf.new_page()
                leaf.insert_textbox(leaf.rect + (50, 55, -50, -55),
                    f"{chapter} page. Calibration fixture passage traces the printed page.\n\n"
                    + ("This synthetic paragraph supplies enough text for the native PDF extractor. "
                       "The surrounding text is only used to establish a valid searchable page.\n\n") * 8,
                    fontsize=11)
            pdf.save(path)
        self.navigate("文献导入")
        self.page.locator("#file-input").set_input_files(path)
        self.page.locator(".import-item-status.done").wait_for()

    def _calibrate_fixture_to_page_42(self) -> None:
        page = self.page
        self.navigate("文献库")
        page.locator("#library-list .library-entry").filter(has_text="CalibrationFixture").click()
        page.locator("#cal-collapse-toggle").click()
        page.get_by_role("button", name="手动调整").click()
        page.get_by_role("button", name="添加分段").click()
        page.locator('[data-field="pdf_page_end"]').fill("2")
        page.get_by_placeholder("留空=不映射").fill("42")
        with page.expect_response(lambda response: response.url.endswith("/api/calibration")
                                  and response.request.method == "POST") as saved:
            page.get_by_role("button", name="保存校准配置").click()
        self.assertTrue(saved.value.ok, saved.value.text())
        page.locator("#cal-collapse-summary").get_by_text("页码已校准", exact=True).wait_for()

    def test_search_burst_runs_only_one_request_and_keeps_latest_filters(self) -> None:
        page = self.page
        calls: list[Route] = []
        page.route("**/api/search", lambda route: calls.append(route))
        query = page.locator("#query")
        query.fill("黑格尔法哲学批判")
        search = page.get_by_role("button", name="搜索", exact=True)
        search.click()
        self.wait_until(lambda: len(calls) == 1, "the first search should be in flight")

        for _ in range(8):
            search.click()
        query.fill("中间条件")
        query.press("Enter")
        query.fill("最终条件")
        page.locator('button[data-source="pdf"]').click()
        # Drain browser events while the initial response is deliberately held.
        page.wait_for_timeout(150)
        self.assertEqual(len(calls), 1, "obsolete searches must not reach the backend")

        calls[0].fulfill(status=500, json={"error": "过期错误不能覆盖新条件"})
        self.wait_until(lambda: len(calls) == 2, "the latest queued search should start")
        self.assertEqual(calls[1].request.post_data_json["query"], "最终条件")
        self.assertEqual(calls[1].request.post_data_json["source_type"], "pdf")
        self.assertEqual(page.locator("#results-status").inner_text(), "检索中…")
        calls[1].fulfill(json={"total": 0, "results": []})
        page.get_by_text("未找到匹配结果", exact=True).wait_for()
        self.assertEqual(len(calls), 2)

    def test_search_retries_one_early_transport_failure(self) -> None:
        page = self.page
        bodies = []

        def search(route: Route) -> None:
            bodies.append(route.request.post_data_json)
            if len(bodies) == 1:
                route.abort("connectionreset")
            else:
                route.fulfill(json={"total": 0, "results": []})

        page.route("**/api/search", search)
        query = page.locator("#query")
        query.fill("可重试的只读检索")
        query.press("Enter")
        page.get_by_text("未找到匹配结果", exact=True).wait_for(timeout=2500)
        self.assertEqual(len(bodies), 2)
        self.assertEqual(bodies[0], bodies[1])

    def test_search_does_not_replay_a_slow_failure_or_an_http_error(self) -> None:
        page = self.page
        page.clock.install()
        calls: list[Route] = []
        page.route("**/api/search", lambda route: calls.append(route))
        query = page.locator("#query")
        query.fill("长时间没有响应")
        query.press("Enter")
        self.wait_until(lambda: len(calls) == 1, "the slow search should start")
        page.clock.fast_forward(3000)
        calls[0].abort("connectionreset")
        page.locator("#results-status").filter(has_text="检索失败").wait_for()
        page.clock.fast_forward(1000)
        self.assertEqual(len(calls), 1)

        query.fill("索引正忙")
        query.press("Enter")
        self.wait_until(lambda: len(calls) == 2, "the next search must still start")
        calls[1].fulfill(status=503, json={"error": "索引正忙，请稍候"})
        page.locator("#results-status").filter(has_text="索引正忙，请稍候").wait_for()
        page.clock.fast_forward(1000)
        self.assertEqual(len(calls), 2)

    def test_search_refresh_during_inflight_search_runs_after_old_response(self) -> None:
        page = self.page
        calls: list[Route] = []
        page.route("**/api/search", lambda route: calls.append(route))
        query = page.locator("#query")
        query.fill("已提交的条件")
        query.press("Enter")
        self.wait_until(lambda: len(calls) == 1, "the search before calibration is in flight")
        query.fill("仍未提交的草稿")
        page.evaluate("MEFinder.refreshSearchForSource('pdf-zh'); undefined")
        page.wait_for_timeout(150)
        self.assertEqual(len(calls), 1)
        calls[0].fulfill(json={"total": 0, "results": []})
        self.wait_until(lambda: len(calls) == 2, "an invalidated search must actually run again")
        self.assertEqual(calls[1].request.post_data_json["query"], "已提交的条件")
        self.assertEqual(query.input_value(), "仍未提交的草稿")
        calls[1].fulfill(json={"total": 0, "results": []})
        page.get_by_text("未找到匹配结果", exact=True).wait_for()

    def test_calibration_refreshes_existing_search_without_submitting_draft(self) -> None:
        self._import_calibration_fixture()
        page = self.page
        self.navigate("文献检索")
        query = page.locator("#query")
        query.fill("Calibration fixture passage")
        query.press("Enter")
        rows = page.locator("#results-list .result-row")
        rows.first.get_by_text("页码尚未校准", exact=True).wait_for()
        row = rows.filter(has_text="Second page")
        row.click()
        query.fill("not submitted")
        self._calibrate_fixture_to_page_42()
        self.navigate("文献检索")
        row.get_by_text("第43页", exact=True).wait_for(timeout=3500)
        self.assertEqual(query.input_value(), "not submitted")
        detail = page.locator("#detail-panel")
        self.assertIn("Second page", detail.locator(".detail-hit").inner_text())
        self.assertIn("第43页", detail.inner_text())

    def test_reader_distinguishes_book_metadata_from_unverified_pages(self) -> None:
        self._import_calibration_fixture()
        self._calibrate_fixture_to_page_42()
        page = self.page
        self.navigate("文献检索")
        query = page.locator("#query")
        query.fill("Calibration fixture passage")
        query.press("Enter")
        row = page.locator("#results-list .result-row").filter(has_text="First page")
        row.get_by_text("第42页", exact=True).wait_for()
        row.click()
        page.get_by_role("button", name="查看结构化文本").click()
        page.get_by_role("button", name="复制引文", exact=True).click()
        context = page.locator(".mef-reader-citation-context")
        self.assertIn("书目信息不完整", context.inner_text())
        self.assertNotIn("页码未验证", context.inner_text())
        self.assertTrue(page.get_by_role("button", name="复制 GB/T 7714", exact=True).is_disabled())

    def test_bad_epub_import_does_not_offer_to_rebuild_index(self) -> None:
        page = self.page
        broken = self.fixture.db.parent / "bad-container.epub"
        broken.write_bytes(b"not a zip archive")
        self.navigate("文献导入")
        page.locator("#file-input").set_input_files(broken)
        item = page.locator(".import-item").filter(has_text=broken.name)
        status = item.locator(".import-item-status.error")
        status.wait_for()
        self.assertIn("不是有效的 ZIP 容器", status.inner_text())
        self.assertIn("换用有效的 EPUB", status.inner_text())
        self.assertNotIn("文件已解析", status.inner_text())
        self.assertEqual(item.get_by_role("button", name="重新建立索引").count(), 0)
        self.assertEqual(item.get_by_role("button", name="继续导入").count(), 0)
        self.assertFalse((self.fixture.db.parent / "corpus" / "raw_docx" / broken.name).exists())

    def test_import_poll_recovers_silently_from_one_transport_failure(self) -> None:
        self._assert_import_poll_recovers(disconnects=1)

    def test_import_poll_shows_retry_after_transport_budget_is_exhausted(self) -> None:
        self._assert_import_poll_recovers(disconnects=3)

    def _assert_import_poll_recovers(self, *, disconnects: int) -> None:
        state = {"calls": 0, "completed": False}

        def status(route: Route) -> None:
            state["calls"] += 1
            if state["calls"] <= disconnects:
                route.abort("connectionreset")
                return
            route.fulfill(json={
                "status": "completed" if state["completed"] else "processing",
                "phase": "completed" if state["completed"] else "rebuilding_index",
                "message": "导入完成" if state["completed"] else "正在写入本地 SQLite 索引…",
                "parse_route": "native",
            })

        self.page.route("**/api/import-status?job_id=browser-import", status)
        self.navigate("文献导入")
        self.page.evaluate("""() => {
          window.observedImportStatuses = [];
          new MutationObserver(() => {
            const status = document.querySelector('.import-item[data-id="browser-import"] .import-item-status');
            if (status) window.observedImportStatuses.push(status.textContent);
          }).observe(document.getElementById('import-queue'), {childList: true, subtree: true});
          MEFinder.importJobs.add({id: 'browser-import', jobId: 'browser-import',
            name: 'local.pdf', size: 1024, type: 'pdf', status: 'processing',
            detectedType: 'native_text', route: 'native', step: 2});
          MEFinder.imports.pollJob('browser-import');
        }""")
        item = self.page.locator('.import-item[data-id="browser-import"]')
        notice = item.locator(".import-item-status").filter(has_text="重试")
        if disconnects == 3:
            notice.wait_for()
            self.assertEqual(state["calls"], 3)
            self.assertIn("本地解析", item.locator(".import-step.active").inner_text())
        item.get_by_text("正在写入本地 SQLite 索引…", exact=True).wait_for()
        self.assertEqual(state["calls"], disconnects + 1)
        self.assertIn("建立索引", item.locator(".import-step.active").inner_text())
        self.assertEqual(item.locator(".error").count(), 0)
        state["completed"] = True
        item.locator(".import-item-status.done").wait_for()
        self.assertEqual(item.locator(".import-item-status").inner_text(), "导入完成")
        self.assertEqual(item.locator(".error").count(), 0)
        self.assertEqual(state["calls"], disconnects + 2)
        self.assertEqual(self.page.evaluate("observedImportStatuses.some(s => s.includes('重试'))"),
                         disconnects == 3)

    def test_import_task_survives_navigation_cancels_and_resumes_after_reload(self) -> None:
        state = {"status": "processing"}

        def status(route: Route) -> None:
            if state["status"] == "gone":
                route.fulfill(status=404, json={"error": "导入任务不存在。"})
            else:
                route.fulfill(json={**state, "message": "正在处理", "source_file_id": "pdf-zh"})

        self.page.route("**/api/import-status?*", status)
        self.page.route("**/api/import-active", lambda route: route.fulfill(json={"jobs": [{
            "job_id": "browser-import", "file_name": "队列验收.pdf", "file_type": "pdf",
            "status": "processing", "parse_route": "local_ocr",
        }]}))
        self.page.route("**/api/import-resume-dismiss", lambda route: route.fulfill(json={"state": "cancelling"}))
        self.page.evaluate("() => MEFinder.imports.loadActiveImports()")
        self.navigate("文献导入")
        row = self.page.locator(".import-item").filter(has_text="队列验收.pdf")
        row.locator(".import-item-remove").click()
        self.page.get_by_role("button", name="停止任务", exact=True).click()
        self.wait_until(lambda: "停止" in row.inner_text(), "cancel must remain visible")
        self.assertTrue(row.locator(".import-item-remove").is_disabled())
        self.navigate("文献检索")
        state["status"] = "gone"
        self.wait_until(lambda: self.page.evaluate("MEFinder.importJobs.snapshot().length") == 0,
                        "background polling must finish cancellation away from the import page")
        self.navigate("文献导入")
        self.assertFalse(row.is_visible())

        self.page.unroute("**/api/import-active")
        self.page.route("**/api/import-resumable", lambda route: route.fulfill(json={"jobs": [{
            "job_id": "browser-resume", "file_name": "恢复验收.pdf", "file_type": "pdf",
            "status": "paused", "can_resume": True, "failure_stage": "index", "parse_route": "vision",
        }]}))
        self.page.route("**/api/import-resume", lambda route: route.fulfill(json={"job_id": "browser-resume"}))
        state["status"] = "completed"
        self.page.reload()
        self.page.wait_for_load_state("networkidle")
        self.navigate("文献导入")
        row = self.page.locator(".import-item").filter(has_text="恢复验收.pdf")
        row.get_by_role("button", name="重新建立索引", exact=True).click()
        self.wait_until(lambda: self.page.evaluate("MEFinder.importJobs.snapshot()[0].status") == "done",
                        "resumed task must finish through the task owner")
        self.assertEqual(row.locator(".import-item-status.done").count(), 1)
        self.assertEqual(self.page.locator(".app-dialog-backdrop.open").count(), 0)

    def test_zotero_refreshes_search_library_and_versions_across_page_changes(self) -> None:
        catalog = self.context.request.get(self.base_url + "/api/library?view=summary").json()
        source = next(item for item in catalog["items"] if item["source_file_id"] == "pdf-zh")
        status = {"phase": "idle", "rows": [], "documents": {"linked": 0}}
        meta = {"eligible_paragraph_count": 179857}
        requests = []

        def summary(route: Route) -> None:
            requests.append(route.request.url)
            route.fulfill(json=catalog)

        self.page.route("**/api/library?view=summary", summary)
        self.page.route("**/api/zotero/status", lambda route: route.fulfill(json=status))
        self.page.route("**/api/index-meta", lambda route: route.fulfill(json=meta))
        self.page.reload(wait_until="networkidle")
        badge = self.page.locator("#index-count")
        self.assertEqual(badge.inner_text(), "索引 179,857 条")
        self.page.evaluate("searchStore.documentId = 'pdf-zh'")
        for count, label in enumerate(("文献检索", "译本对照", "文献库", "文献导入"), 1):
            with self.subTest(view=label):
                self.navigate(label)
                self.page.wait_for_load_state("networkidle")
                title = f"同步后的中文译本 {count}"
                source["title"] = title
                status["documents"]["linked"] = count
                meta["eligible_paragraph_count"] = 180183 + count
                before = len(requests)
                self.page.evaluate("() => MEFinder.zotero.start()")
                self.assertEqual(len(requests) - before, 1, "all views share one catalog request")
                self.assertEqual(badge.text_content(), f"索引 {meta['eligible_paragraph_count']:,} 条")
                self.navigate("文献检索")
                self.assertEqual(badge.inner_text(), f"索引 {meta['eligible_paragraph_count']:,} 条")
                self.assertEqual(self.page.locator("#document-select-label").inner_text(), title)
                self.page.locator("#document-select-trigger").click()
                self.assertIn(title, self.page.locator("#document-options").inner_text())
                self.page.locator("#document-select-trigger").click()
                self.navigate("译本对照")
                self.wait_until(
                    lambda: any(title in text for text in self.page.locator(".tw-version-sub").all_text_contents()),
                    "version metadata should update after Zotero completion",
                )
                self.navigate("文献库")
                self.page.wait_for_load_state("networkidle")
                self.assertIn(title, self.page.locator("#library-list").inner_text())

    def test_assign_search_keeps_ime_input_and_caret(self) -> None:
        self.navigate("译本对照")
        self.page.get_by_role("button", name="新建作品", exact=True).click()
        field = self.page.locator("#tw-assign-query")
        field.focus()
        self.page.evaluate("window.assignInput = document.getElementById('tw-assign-query')")
        cdp = self.context.new_cdp_session(self.page)
        self.addCleanup(cdp.detach)
        cdp.send("Input.imeSetComposition", {
            "text": "jingshen", "selectionStart": 8, "selectionEnd": 8,
        })
        self.assertTrue(self.page.evaluate(
            "window.assignInput === document.activeElement && window.assignInput.isConnected"
        ), "composition must keep the original input")
        cdp.send("Input.insertText", {"text": "精神"})
        self.assertEqual(field.input_value(), "精神")
        self.assertGreater(self.page.locator(".tw-pick-row").count(), 0)
        # Editing in the middle must retain the same node and insertion point.
        self.page.keyboard.press("Home")
        self.page.keyboard.insert_text("现象")
        self.assertEqual(field.input_value(), "现象精神")
        self.assertEqual(field.evaluate("node => node.selectionStart"), 2)
        self.assertTrue(self.page.evaluate("window.assignInput === document.activeElement"))

    def test_assign_menu_stays_at_trigger_width(self) -> None:
        self.navigate("译本对照")
        self.page.get_by_role("button", name="新建作品", exact=True).click()
        trigger = self.page.locator("#tw-assign-target .app-select-trigger")
        trigger.click()
        menu = self.page.locator(".tw-select-menu")
        menu.wait_for(state="visible")
        self.page.wait_for_timeout(200)  # wait for the existing entrance transition
        bounds = menu.bounding_box()
        anchor = trigger.bounding_box()
        self.assertAlmostEqual(bounds["width"], max(anchor["width"], 240), delta=1)
        self.assertAlmostEqual(bounds["x"], anchor["x"], delta=1)
        self.assertLessEqual(bounds["x"] + bounds["width"], 1280)
        menu.get_by_role("option", name="精神现象学").click()
        self.assertEqual(trigger.inner_text().strip(), "精神现象学")
        self.assertEqual(trigger.get_attribute("aria-expanded"), "false")

    def test_settings_opens_first_tab_and_remembers_manual_selection(self) -> None:
        with mock.patch.dict(os.environ, {"ME_FINDER_DESKTOP_SHELL": "macos"}):
            self.page.reload()
            self.page.wait_for_load_state("networkidle")
        self.navigate("设置")
        nav = self.page.get_by_role("tablist", name="设置分类")
        first_tab = nav.get_by_role("tab").first
        self.assertEqual(first_tab.inner_text(), "解析接口")
        self.assertEqual(first_tab.get_attribute("aria-selected"), "true")
        self.assertTrue(self.page.locator("#api-settings").is_visible())
        self.assertTrue(self.page.locator("#pdf-reader-settings").is_hidden())

        reader_tab = nav.get_by_role("tab", name="阅读与检索", exact=True)
        reader_tab.click()
        self.navigate("检索")
        self.navigate("设置")
        self.assertEqual(reader_tab.get_attribute("aria-selected"), "true")
        self.assertTrue(self.page.locator("#pdf-reader-settings").is_visible())
        self.assertTrue(self.page.locator("#api-settings").is_hidden())

    def test_settings_search_keeps_original_controls_and_restores_category(self) -> None:
        page = self.page
        self.navigate("设置")
        page.get_by_role("tab", name="外观").click()
        page.wait_for_load_state("networkidle")
        settings_posts = []
        page.on("request", lambda request: settings_posts.append(request.url) if request.method == "POST" else None)
        search = page.get_by_role("searchbox", name="搜索设置")
        apa = page.locator('input[name="citation-format"][value="apa"]')
        apa.evaluate("control => { window.originalCitationOption = control; }")
        search.fill("引文 APA")
        apa.locator("..").wait_for()
        self.assertTrue(apa.evaluate("control => control === window.originalCitationOption"))
        self.assertFalse(page.locator('[data-citation-style="mla"]').is_visible())
        with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/preferences")):
            page.locator('[data-citation-style="apa"]').click()
        self.assertTrue(apa.is_checked())
        post_count = len(settings_posts)
        search.fill("打开 PDF 原文")
        self.assertFalse(page.locator("#pdf-reader-settings").is_visible())
        search.fill("唯一无结果测试")
        page.get_by_text("没有匹配的设置", exact=True).wait_for()
        page.evaluate("""() => {
            const row = document.createElement('div');
            row.className = 'settings-choice-row';
            row.textContent = '唯一无结果测试';
            document.getElementById('backup-settings-body').append(row);
        }""")
        page.get_by_text("唯一无结果测试", exact=True).wait_for()
        page.set_viewport_size({"width": 375, "height": 680})
        self.assertTrue(search.is_visible())
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        search.press("Escape")
        self.assertEqual(search.input_value(), "")
        self.assertTrue(page.get_by_role("tab", name="外观").get_attribute("aria-selected") == "true")
        self.assertTrue(page.locator("#appearance-card").is_visible())
        self.assertEqual(len(settings_posts), post_count)

    def test_citation_style_saves_and_rolls_back_with_a_selected_search_result(self) -> None:
        page = self.page
        text = "Synthetic citation settings proof."
        replace_source_in_database(test_materials.document([text]), self.fixture.db, backup_existing=False)
        page.locator("#query").fill(text)
        page.locator("#query").press("Enter")
        hit = page.locator("#detail-panel .detail-hit")
        hit.get_by_text(text, exact=True).wait_for()

        self.navigate("设置")
        page.wait_for_load_state("networkidle")
        page.get_by_role("searchbox", name="搜索设置").fill("引文 APA")
        option = page.locator('[data-citation-style="apa"]')
        checkbox = option.locator("input")
        self.assertFalse(checkbox.is_checked())
        with page.expect_response(
            lambda response: response.url.endswith("/api/preferences") and response.request.method == "POST",
            timeout=3000,
        ) as saved:
            option.click()
        self.assertTrue(saved.value.ok)
        self.assertIn("apa", page.request.get(self.base_url + "/api/preferences").json()["citation_styles"])
        self.assertTrue(checkbox.is_checked())

        def reject_save(route: Route) -> None:
            if route.request.method == "POST":
                route.fulfill(status=500, json={"error": "测试保存失败"})
            else:
                route.continue_()

        page.route("**/api/preferences", reject_save)
        option.click()
        page.get_by_text("引文格式保存失败：测试保存失败", exact=True).wait_for()
        self.assertTrue(checkbox.is_checked())
        self.navigate("文献检索")
        self.assertEqual(hit.inner_text(), text)
        page.get_by_role("button", name="选择出处格式").click()
        page.locator('#citation-style-control [data-value="apa"]').wait_for()

    def test_reading_settings_link_directly_to_translation_and_alignment(self) -> None:
        groups = self.page.locator(".settings-nav-group").all_text_contents()
        self.assertEqual(groups[:4], ["解析", "阅读", "来源", "引用"])
        # MinerU 与自定义接口合并后，不再保留只有一项的「接口」分组。
        self.assertNotIn("接口", groups)
        page = self.page
        self.navigate("设置")
        nav = page.get_by_role("tablist", name="设置分类")
        reading = nav.locator(".settings-nav-group", has_text="阅读")
        tabs_in_reading = reading.evaluate("""heading => {
            const labels = [];
            for (let item = heading.nextElementSibling; item?.matches('[role=tab]'); item = item.nextElementSibling) {
                labels.push(item.textContent.trim());
            }
            return labels;
        }""")
        self.assertTrue(reading.is_visible())
        self.assertEqual(tabs_in_reading, ["阅读与检索", "文本翻译", "译本对齐"])
        self.assertEqual(nav.get_by_role("tab", name="插件", exact=True).count(), 0)

        nav.get_by_role("tab", name="文本翻译", exact=True).click()
        self.assertTrue(page.get_by_role("tabpanel", name="文本翻译").is_visible())
        self.assertTrue(page.locator("#tr-config").is_hidden())
        nav.get_by_role("tab", name="译本对齐", exact=True).click()
        self.assertTrue(page.locator("#text-alignment-settings").is_visible())
        self.assertTrue(page.locator("#text-translation-settings").is_hidden())
        # 缺少对齐计算组件时，入口仍可用，名称会带「只读」状态。
        page.get_by_role("button", name=re.compile(r"^译本对照(?: 只读)?$")).wait_for()

    def test_translation_settings_fill_the_available_width(self) -> None:
        page = self.page
        page.set_viewport_size({"width": 1660, "height": 900})
        self.navigate("设置")
        page.get_by_role("tab", name="文本翻译", exact=True).click()
        page.get_by_text("启用文本翻译", exact=True).click()
        form = page.locator(".translation-config")
        page.locator("#tr-config").wait_for()

        def assert_width(mode: str, width: int) -> None:
            bounds = form.evaluate("""form => {
                const right = node => node.getBoundingClientRect().right;
                const edge = right(form.parentElement);
                const card = form.querySelector('.tr-ledger-card');
                const rowPad = parseFloat(getComputedStyle(card.querySelector('.tr-row')).paddingRight);
                const slotsGap = right(card) - rowPad - right(form.querySelector('.translation-slots'));
                const langGap = right(form.querySelector('#tr-lang').parentElement) - right(form.querySelector('#tr-lang-trigger'));
                return {
                    formGap: edge - right(form),
                    slotsGap,
                    languageGap: langGap,
                    exteriorGap: right(form.closest('.settings-content')) - edge,
                    documentWidth: document.documentElement.scrollWidth,
                    overflow: form.scrollWidth - form.clientWidth,
                };
            }""")
            self.assertAlmostEqual(bounds["formGap"], 0, delta=1, msg=(mode, width, bounds))
            if width >= 900:
                self.assertAlmostEqual(bounds["languageGap"], 0, delta=1, msg=(mode, width, bounds))
                self.assertAlmostEqual(bounds["slotsGap"], 0, delta=1, msg=(mode, width, bounds))
            self.assertGreater(bounds["exteriorGap"], 0)
            self.assertEqual(bounds["documentWidth"], width)
            self.assertLessEqual(bounds["overflow"], 1)

        self.assertEqual(form.locator('input[type=url],input[type=password]').count(), 0)
        assert_width("bound", 1660)
        page.set_viewport_size({"width": 375, "height": 750})
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        assert_width("bound", 375)

    def test_custom_api_settings_fill_available_width(self) -> None:
        page = self.page
        self.navigate("设置")
        page.get_by_role("tab", name="解析接口", exact=True).click()
        panel = page.locator("#vision-api-settings")
        for width in (1660, 390):
            page.set_viewport_size({"width": width, "height": 900})
            panel.wait_for()
            self.assertAlmostEqual(panel.evaluate("""node => {
                const content = node.parentElement;
                const css = getComputedStyle(content);
                return content.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight)
                  - node.getBoundingClientRect().width;
            }"""), 0, delta=1)
            self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), width)

    def test_translation_prompt_is_a_full_multiline_editor(self) -> None:
        page = self.page
        self.navigate("设置")
        page.get_by_role("tab", name="文本翻译", exact=True).click()
        page.get_by_text("启用文本翻译", exact=True).click()
        page.locator(".translation-advanced summary").click()

        prompt = page.get_by_role("textbox", name="系统提示词")
        height = "node => node.offsetHeight"
        self.assertEqual(prompt.evaluate(height), 128)
        self.assertEqual(page.locator("#tr-lang-trigger").evaluate(height), 36)
        self.assertEqual(prompt.evaluate("node => getComputedStyle(node).resize"), "vertical")
        prompt.evaluate("node => node.scrollIntoView({block: 'center'})")
        box = prompt.bounding_box()
        x, y = box["x"] + box["width"] - 3, box["y"] + box["height"] - 3
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x, y + 48, steps=6)
        page.mouse.up()
        self.assertGreater(prompt.evaluate(height), 128)

        page.set_viewport_size({"width": 375, "height": 720})
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth === innerWidth"))

    def test_model_pool_refresh_filters_and_keeps_picked_models(self) -> None:
        page = self.page
        base = self.base_url + "/api/vision-providers"
        self.assertTrue(page.request.post(base, data={"action": "save_provider", "provider": {
            "id": "qwen", "name": "通义千问", "api_base": "https://example.invalid/v1",
            "api_key": "fixture-only", "model": "qwen3.8-max",
        }}).ok)
        catalog = [{"id": "demo/camera-a", "supports_images": True}, {"id": "demo/camera-b"},
                   {"id": "demo/text-only", "supports_images": False}]
        requests = []

        def models(route: Route) -> None:
            requests.append(route.request.post_data_json["provider"])
            route.fulfill(json={"models": catalog})

        page.route("**/api/vision-providers/models", models)
        self.navigate("设置")
        page.get_by_role("tab", name="解析接口", exact=True).click()
        page.get_by_role("button", name="配置 通义千问").click()
        modal = page.locator("#api-config-modal")
        modal.wait_for()
        chips = modal.locator(".mchip.pick")
        refresh = modal.locator("#vision-model-refresh")
        self.assertEqual(chips.all_text_contents(), ["qwen3.8-max"])

        def fetch() -> None:
            with page.expect_response(lambda r: r.url.endswith("/vision-providers/models")):
                refresh.click()
            page.wait_for_function("!document.getElementById('vision-model-refresh').disabled")

        self.assertEqual(requests, [])
        fetch()
        self.assertEqual(requests[0]["api_base"], "https://example.invalid/v1")
        self.assertEqual(requests[0]["api_key"], "")
        self.assertEqual(chips.all_text_contents(),
                         ["demo/camera-a", "demo/camera-b", "demo/text-only", "qwen3.8-max"])
        self.assertEqual(modal.locator(".mchip.pick.on").all_text_contents(), ["qwen3.8-max"])

        search = modal.get_by_role("searchbox", name="筛选模型")
        search.fill("camera")
        self.assertEqual(chips.all_text_contents(), ["demo/camera-a", "demo/camera-b"])
        search.fill("no-match")
        self.assertEqual(chips.count(), 0)
        search.fill("")

        catalog[:] = [{"id": "text-only-2", "supports_images": False}]
        fetch()
        self.assertEqual(chips.all_text_contents(), ["text-only-2", "qwen3.8-max"])
        # Refreshing only widens the catalog; the picked model stays enabled.
        modal.locator("#vision-save-provider").click()
        modal.wait_for(state="hidden")
        saved = page.request.get(base).json()["providers"][0]
        self.assertEqual(saved["model"], "qwen3.8-max")
        self.assertEqual(saved["enabled_models"], ["qwen3.8-max"])
        self.assertEqual(saved["catalog_models"], ["text-only-2", "qwen3.8-max"])

    def test_model_pool_chips_toggle_mode_and_failures_stay_scoped(self) -> None:
        p = self.page
        catalog = [{"id": "img/alpha", "supports_images": True}, {"id": "txt/beta", "supports_images": False}]
        p.route("**/api/vision-providers/models", lambda r: r.fulfill(json={"models": catalog}))
        self.navigate("设置")
        p.get_by_role("tab", name="解析接口", exact=True).click()
        self.open_provider_catalog(p)
        p.locator("#vision-add-custom").click()
        modal = p.locator("#api-config-modal")
        modal.wait_for()
        modal.locator("#vision-api-base").fill("http://localhost/v1")
        modal.get_by_role("textbox", name="添加模型 ID").fill("vl-a")
        modal.get_by_role("button", name="添加模型").click()
        modal.get_by_role("textbox", name="添加模型 ID").fill("vl-b")
        modal.get_by_role("button", name="添加模型").click()
        chips = modal.locator(".mchip.pick")
        self.assertEqual(chips.all_text_contents(), ["vl-a", "vl-b"])
        self.assertEqual(modal.locator(".mchip.pick.on").count(), 2)

        chips.filter(has_text="vl-b").click()
        self.assertEqual(modal.locator(".mchip.pick.on").all_text_contents(), ["vl-a"])
        self.assertIn("已选 1 / 2 个", modal.locator(".models-hint").inner_text())
        modal.get_by_role("button", name="全选").click()
        self.assertEqual(modal.locator(".mchip.pick.on").count(), 2)

        modal.get_by_role("button", name="全部提供").click()
        self.assertTrue(all(chip.is_disabled() for chip in chips.all()))
        self.assertIn("全部提供：共 2 个模型", modal.locator(".models-hint").inner_text())
        modal.get_by_role("button", name="仅所选").click()

        # Fetch failures stay in the models hint and never close the editor.
        p.route("**/api/vision-providers/models", lambda r: r.fulfill(status=400, json={"error": "目录不可用"}))
        modal.locator("#vision-model-refresh").click()
        modal.locator(".models-hint").get_by_text("目录不可用", exact=False).wait_for()
        self.assertTrue(modal.is_visible())
        modal.locator("#vision-provider-name").fill("芯片接口")
        modal.locator("#vision-save-provider").click()
        modal.wait_for(state="hidden")
        saved = p.request.get(self.base_url + "/api/vision-providers").json()["providers"][0]
        self.assertEqual(saved["name"], "芯片接口")
        self.assertEqual(saved["enabled_models"], ["vl-a", "vl-b"])
        self.assertEqual(saved["model"], "vl-a")

    def test_translation_binding_flows_through_chain_popover_and_delete_warning(self) -> None:
        p = self.page
        ledger = self.base_url + "/api/vision-providers"
        for uid in ("a", "b"):
            r = p.request.post(ledger, data={"action":"save_provider","provider":{
                "id":uid,"name":uid,"api_base":"http://localhost/v1","model":"vision","text_model":"text"}})
            self.assertTrue(r.ok)
        p.request.post(self.base_url + "/api/text-translation", data={"enabled":True,"provider_id":"a"})
        p.reload(wait_until="networkidle")
        self.navigate("设置")
        api = p.get_by_role("tab", name="解析接口", exact=True)
        tr = p.get_by_role("tab", name="文本翻译", exact=True)
        api.click()
        card = p.locator("#vision-api-settings")
        card.locator('.settings-provider-row[data-provider-id=a]').wait_for()
        translation_row = p.locator("#active-chain-card .pref-row")
        trigger = translation_row.locator('[data-consumer="translation"]')
        self.assertEqual(trigger.get_attribute("title"), "a · text")
        # 模型服务商卡片在最后一个服务商行收口，不留重复脚注或额外占位。
        self.assertEqual(card.locator("#api-translation-footnote").count(), 0)
        self.assertEqual(card.evaluate("node => node.lastElementChild.id"), "vision-provider-list")

        # 在流程卡中换模型，保存后直接更新顶部文本翻译用途行。
        trigger.click()
        pop = p.locator("#consumer-pop-root .pop")
        pop.wait_for()
        with p.expect_response(lambda r: r.url.endswith("/api/text-translation") and r.request.method == "POST"):
            pop.locator(".pop-opt").filter(has_text="text").nth(1).click()
        p.locator('[data-consumer="translation"][title="b · text"]').wait_for()
        self.assertEqual(p.request.get(self.base_url + "/api/text-translation").json()["provider_id"], "b")

        # 删除仍被翻译绑定的接口时，确认框列出受影响的用途。
        p.locator('.settings-provider-row[data-provider-id=b]').get_by_role("button", name="配置 b").click()
        modal = p.locator("#api-config-modal")
        modal.wait_for()
        modal.locator("#p-ed-del").click()
        body = p.locator("#app-dialog")
        body.wait_for()
        self.assertIn("文本翻译", body.inner_text())
        body.get_by_role("button", name="取消").click()
        modal.locator("#p-ed-cancel").click()

        # 关闭翻译后，顶部用途行仍反映已保存的启停状态。
        tr.click()
        with p.expect_response(lambda r: r.url.endswith("/api/text-translation") and r.request.method == "POST"):
            p.get_by_text("启用文本翻译", exact=True).click()
        api.click()
        translation_row.get_by_text("翻译开关已关闭，选择模型后自动开启", exact=True).wait_for()
        self.assertEqual(card.locator("#api-translation-footnote").count(), 0)

    def test_provider_modal_test_model_uses_unsaved_draft(self) -> None:
        p = self.page
        self.navigate("设置")
        p.get_by_role("tab", name="解析接口", exact=True).click()
        self.open_provider_catalog(p)
        p.locator("#vision-add-custom").click()
        modal = p.locator("#api-config-modal")
        modal.wait_for()
        modal.locator("#vision-api-base").fill("http://localhost/v1")
        modal.locator("#vision-provider-name").fill("纯文本")
        modal.get_by_role("textbox", name="添加模型 ID").fill("t")
        modal.get_by_role("button", name="添加模型").click()
        probes = []

        def test_provider(route: Route) -> None:
            probes.append(route.request.post_data_json)
            route.fulfill(json={"ok": True, "latency_ms": 10,
                                "checks": {"translation": {"model": "t", "ok": True}}})

        p.route("**/api/vision-providers/test", test_provider)
        modal.locator("#p-ed-test").click()
        modal.locator("#p-ed-test-pill").get_by_text("t 已连通 · 10 ms", exact=False).wait_for()
        self.assertEqual(probes[0]["provider"]["id"], "")
        self.assertEqual(probes[0]["provider"]["name"], "纯文本")
        self.assertEqual(probes[0]["provider"]["text_model"], "t")
        # 未保存草稿的探测不写入配置。
        self.assertEqual(p.request.get(self.base_url + "/api/vision-providers").json()["providers"], [])

        modal.locator("#vision-save-provider").click()
        modal.wait_for(state="hidden")
        row = p.locator(".settings-provider-row", has_text="纯文本")
        row.wait_for()
        self.assertIn("已启用 1 个模型", row.inner_text())
        row.locator(".ui-switch-track").click()
        row.get_by_text("已停用", exact=True).wait_for()
        saved = p.request.get(self.base_url + "/api/vision-providers").json()["providers"][0]
        self.assertEqual((saved["name"], saved["enabled"], saved["enabled_models"]),
                         ("纯文本", False, ["t"]))


    def test_managed_status_distinguishes_revoked_model_and_disconnect(self) -> None:
        p = self.page
        bridge = self.fixture.db.parent / "agent.json"
        config = {"base_url": "http://localhost/v1", "api_key": "fixture",
                  "models": [{"id": "v", "images": True}, {"id": "t", "images": False}]}
        ledger = self.base_url + "/api/vision-providers"
        with mock.patch.dict(os.environ, {"ME_FINDER_MAGPIE_CONNECTION": str(bridge)}):
            bridge.write_text(json.dumps(config))
            self.navigate("设置")
            api = p.get_by_role("tab", name="解析接口", exact=True)
            api.click()
            row = p.locator('.settings-provider-row[data-provider-id="magpie-agent"]')
            row.get_by_text("待配置",exact=True).wait_for()
            for overrides in ({"model":"t"}, {"text_model":"missing"}):
                payload = {"action":"save_provider", "provider":{"id":"magpie-agent","name":"Magpie",**overrides}}
                self.assertEqual(p.request.post(ledger, data=payload).status, 400)
            self.assertTrue(p.request.post(ledger, data={"action":"save_provider","provider":{
                "id":"magpie-agent","name":"Magpie","text_model":"t"}}).ok)
            bridge.write_text(json.dumps({**config, "models":[]}))
            p.reload(wait_until="networkidle")
            self.navigate("设置")
            api.click()
            row.get_by_text("模型不可用",exact=True).wait_for()
            bridge.unlink()
            p.reload(wait_until="networkidle")
            self.navigate("设置")
            api.click()
            row.get_by_text("待接入",exact=True).wait_for()

    def test_provider_modal_fits_mobile_and_keeps_save_visible(self) -> None:
        p = self.browser.new_page(has_touch=True, viewport={"width": 375, "height": 812})
        self.addCleanup(p.close)
        p.goto(self.base_url + "/", wait_until="networkidle")
        p.locator('[data-page="settings"]').click()
        p.get_by_role("tab", name="解析接口", exact=True).click()
        self.open_provider_catalog(p)
        p.locator("#vision-add-custom").click()
        modal = p.locator("#api-config-modal")
        modal.wait_for()
        modal.get_by_role("textbox", name="添加模型 ID").fill("mobile-model")
        modal.get_by_role("button", name="添加模型").click()
        self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        self.assertFalse(modal.evaluate("node => node.scrollWidth > node.clientWidth + 1"))
        box = modal.locator("#vision-save-provider").bounding_box()
        self.assertIsNotNone(box)
        self.assertGreaterEqual(box["height"], 40)

    def test_general_model_page_merged_into_provider_pool(self) -> None:
        page = self.page
        self.navigate("设置")
        page.get_by_role("tab", name="本地引擎", exact=True).click()
        page.get_by_text("语种专项 OCR", exact=True).wait_for()
        page.get_by_text("离线版面引擎", exact=True).wait_for()
        page.get_by_text("已启用 0 个本地引擎", exact=True).wait_for()
        self.assertTrue(page.locator("#local-engines-nav-count").is_hidden())
        # 「通用本地模型」不再单独占设置页；旧配置仍由导入页选项承接。
        self.assertEqual(page.locator("#general-model-settings").count(), 0)
        self.assertEqual(page.locator("#general-source-trigger").count(), 0)
        self.navigate("文献导入")
        self.assertEqual(page.locator("#general-model-parse-option").count(), 1)

    def test_local_engine_cards_match_reference_and_keep_actions_separate(self) -> None:
        page = self.page
        self.navigate("设置")
        page.get_by_role("tab", name="本地引擎", exact=True).click()
        lang = page.locator("#local-ocr-lang-card")
        manual = page.locator("#local-layout-engine-card")
        page.get_by_text("已启用 0 个本地引擎", exact=True).wait_for()
        self.assertEqual(lang.locator(".local-engine-title .tier-badge.is-free").all_text_contents(),
                         ["启用后优先", "启用后优先"])
        self.assertEqual(lang.locator(".local-ocr-head-actions button.primary svg").count(), 2)
        a, b = lang.bounding_box(), manual.bounding_box()
        self.assertAlmostEqual(b["y"] - a["y"] - a["height"], 18, delta=1)
        icon = lang.locator(".local-engine-icon").first.bounding_box()
        title = lang.get_by_text("语种专项 OCR", exact=True).bounding_box()
        self.assertEqual(icon["x"], title["x"])
        foot = lang.locator(".card-foot-left").bounding_box()
        link = lang.get_by_role("button", name="查看解析流程 →").bounding_box()
        self.assertGreaterEqual(link["x"], foot["x"] + foot["width"])
        self.assertLess(abs((link["y"] + link["height"] / 2) - (foot["y"] + foot["height"] / 2)), 2)

        for engine in ("mineru-local", "paddleocr"):
            row = manual.locator(f"#{engine}-settings")
            install = row.get_by_role("button", name="安装", exact=True)
            runtime = row.locator(f"#{engine}-runtime")
            service = row.locator("details.mineru-local-advanced")
            self.assertLess(install.bounding_box()["width"], 100)
            install.click()
            self.assertTrue(runtime.is_visible())
            self.assertIsNone(service.get_attribute("open"))
            self.assertEqual(install.get_attribute("aria-expanded"), "true")
            install.click()
            self.assertTrue(runtime.is_hidden())
            row.get_by_text("高级：连接自部署服务").click()
            self.assertTrue(row.get_by_label("服务地址").is_visible())
            self.assertTrue(runtime.is_hidden())
            row.get_by_text("高级：连接自部署服务").click()

        page.set_viewport_size({"width": 375, "height": 812})
        self.wait_until(lambda: lang.evaluate("node => node.clientWidth > 300"),
                        "settings viewport finishes switching to narrow layout")
        self.assertTrue(manual.evaluate("node => node.scrollWidth <= node.clientWidth + 1"))
        self.assertTrue(lang.evaluate("node => node.scrollWidth <= node.clientWidth + 1"))
        lang.get_by_role("button", name="查看解析流程 →").click()
        page.locator("#active-chain-card").wait_for()

    def test_local_engine_header_and_sidebar_share_enabled_count(self) -> None:
        url = self.base_url + "/api/mineru-local"
        page = self.page
        self.assertTrue(page.request.post(url, data={
            "endpoint": "http://127.0.0.1:9", "backend": "pipeline", "enabled": True,
        }).ok)
        self.addCleanup(lambda: page.request.post(url, data={
            "endpoint": "", "backend": "pipeline", "enabled": False,
        }))
        page.reload(wait_until="networkidle")
        page.locator('[data-page="settings"]').first.click()
        page.locator("#settings-search").wait_for()
        page.locator('button[data-target="local-ocr-settings"]').click()
        page.get_by_text("已启用 1 个本地引擎", exact=True).wait_for()
        self.assertEqual(page.locator("#local-engines-nav-count").inner_text(), "1")
        self.assertTrue(page.locator("#local-engines-nav-count").is_visible())

    def test_disconnected_agent_can_be_renamed_and_toggled_in_settings(self) -> None:
        bridge = self.fixture.db.parent / "bridge.json"
        with mock.patch.dict(os.environ, {"ME_FINDER_MAGPIE_CONNECTION": str(bridge)}):
            bridge.write_text(json.dumps({"base_url": "http://localhost/v1", "api_key": "fixture",
                                          "models": [{"id": "vl", "images": True}]}))
            page = self.page
            url = self.base_url + "/api/vision-providers"
            self.assertTrue(page.request.post(url, data={"action": "save_provider", "provider": {
                "id": "magpie-agent", "name": "Magpie", "model": "vl",
            }}).ok)
            bridge.unlink()
            self.navigate("设置")
            page.get_by_role("tab", name="解析接口", exact=True).click()
            row = page.locator('.settings-provider-row[data-provider-id="magpie-agent"]')
            row.get_by_role("button", name="配置 Magpie").click()
            page.locator("#api-config-modal").wait_for()
            page.locator("#vision-provider-name").fill("离线网关")
            page.locator("#vision-save-provider").click()
            row.get_by_role("button", name="配置 离线网关").wait_for(timeout=3000)
            row.locator(".ui-switch-track").click()
            row.get_by_text("已停用", exact=True).wait_for()
            result = page.request.get(url).json()["providers"][0]
            self.assertEqual((result["name"], result["model"], result["enabled"], result["configured"]),
                             ("离线网关", "vl", False, False))

    def test_local_gateway_preset_and_empty_translation_state(self) -> None:
        self.navigate("设置")
        page = self.page
        page.get_by_role("tab", name="解析接口", exact=True).click()
        self.open_provider_catalog(page)
        page.locator('#catalog-sections button[data-preset="ollama"]').click()
        modal = page.locator("#api-config-modal")
        modal.wait_for()
        self.assertTrue(page.locator("#addSheet").is_visible())
        self.assertEqual(modal.locator("#vision-api-base").input_value(), "http://localhost:11434/v1")
        self.assertEqual(modal.locator("#vision-provider-name").input_value(), "Ollama")
        self.assertGreaterEqual(modal.locator(".mchip.pick.on").count(), 1)
        modal.locator("#vision-provider-name").fill("本机 Ollama")
        modal.locator("#vision-save-provider").click()
        modal.wait_for(state="hidden")
        row = page.locator(".settings-provider-row", has_text="本机 Ollama")
        row.wait_for()
        self.assertIn("已启用 1 个模型", row.inner_text())
        self.assertIn("qwen2.5vl:7b", row.inner_text())
        # 尚未选择翻译模型时，用途行保持未配置状态。
        trans_row = page.locator("#active-chain-card .pref-row")
        self.assertIn("选择翻译模型", trans_row.inner_text())
        self.assertTrue(trans_row.locator('[data-consumer="translation"]').is_visible())

    def test_chain_route_popovers_and_translation_picklist(self) -> None:
        page = self.page
        page.emulate_media(reduced_motion="reduce")
        page.set_viewport_size({"width": 1280, "height": 820})
        self.assertTrue(page.request.post(self.base_url + "/api/mineru-accounts", data={
            "account_id": "m1", "display_name": "MinerU 账号", "token": "tok-1", "enabled": True,
        }).ok)
        self.assertTrue(page.request.post(self.base_url + "/api/vision-providers", data={
            "action": "save_provider", "provider": {
                "id": "v1", "name": "本机视觉", "api_base": "http://127.0.0.1:8000/v1",
                "model": "qwen2.5-vl", "text_model": "qwen2.5-chat",
            },
        }).ok)
        page.route("**/api/vision-providers/models", lambda r: r.fulfill(json={
            "models": [{"id": "qwen2.5-vl", "supports_images": True}, {"id": "qwen2.5-chat", "supports_images": True}],
        }))

        self.navigate("设置")
        page.get_by_role("tab", name="解析接口", exact=True).click()
        hero = page.locator("#active-chain-card")
        hero.get_by_text("自动解析流程与用途", exact=True).wait_for()
        steps = hero.locator(".step")
        pdf_trigger = hero.locator('.step-ops [data-consumer="pdf"]')
        self.assertIn("MinerU 云解析", pdf_trigger.inner_text())
        page.wait_for_load_state("networkidle")

        # 样稿的网格结构：右侧操作列，触发器按内容收口，窄屏移到文字下方。
        desktop = pdf_trigger.evaluate("""btn => {
            const step = btn.closest('.step').getBoundingClientRect();
            const box = btn.getBoundingClientRect();
            return {rightGap: Math.abs(box.right - step.right), widthRatio: box.width / step.width};
        }""")
        self.assertLessEqual(desktop["rightGap"], 1, desktop)
        self.assertLess(desktop["widthRatio"], 0.5, desktop)
        for width in (320, 375, 414, 768):
            page.set_viewport_size({"width": width, "height": 820})
            # wait for the app shell to move the rail into the top navigation
            # before measuring the settings column at the new viewport.
            page.locator("html.top-navigation").wait_for(state="attached")
            layout = hero.evaluate("""card => {
                const btn = card.querySelector('[data-consumer="pdf"]');
                const box = btn.getBoundingClientRect();
                const step = btn.closest('.step').getBoundingClientRect();
                return {card: card.clientWidth, scroll: card.scrollWidth,
                        button: box.width, step: step.width, overshoot: box.right - step.right};
            }""")
            self.assertLessEqual(layout["scroll"], layout["card"] + 1, (width, layout))
            self.assertLessEqual(layout["overshoot"], 1, (width, layout))
            self.assertLess(layout["button"], layout["step"], (width, layout))
        self.assertEqual(steps.count(), 4)
        page.set_viewport_size({"width": 1280, "height": 820})
        page.locator("html.top-navigation").wait_for(state="detached")

        # 流程弹层只做选择：PDF 主力、失败兜底与文本翻译共用同一模型池。
        pdf_trigger.click()
        pop = page.locator("#consumer-pop-root .pop")
        pop.wait_for()
        with page.expect_response(lambda r: r.url.endswith("/api/preferences") and r.request.method == "POST"):
            pop.locator(".pop-opt").filter(has_text="qwen2.5-vl").click()
        pdf_trigger.get_by_text("qwen2.5-vl", exact=True).wait_for()

        fallback_switch = page.locator("label.ui-switch:has(#vision-auto-fallback) .ui-switch-track")
        with page.expect_response(lambda r: r.url.endswith("/api/vision-providers") and r.request.method == "POST"):
            fallback_switch.click()
        fb_trigger = hero.locator('.step-ops [data-consumer="fallback"]')
        fb_trigger.click()
        pop.wait_for()
        with page.expect_response(lambda r: r.url.endswith("/api/vision-providers") and r.request.method == "POST") as saved:
            pop.locator(".pop-opt").filter(has_text="qwen2.5-chat").click()
        self.assertEqual(saved.value.request.post_data_json["fallback_provider_id"], "v1")
        self.assertEqual(saved.value.request.post_data_json["fallback_model"], "qwen2.5-chat")
        fb_trigger.get_by_text("qwen2.5-chat", exact=True).wait_for()

        hero.locator('.pref-row [data-consumer="translation"]').click()
        pop.wait_for()
        with page.expect_response(lambda r: r.url.endswith("/api/text-translation") and r.request.method == "POST") as binding:
            pop.locator(".pop-opt").filter(has_text="qwen2.5-chat").click()
        self.assertEqual(binding.value.request.post_data_json["provider_id"], "v1")
        hero.locator('.pref-row [data-consumer="translation"]').get_by_text("qwen2.5-chat", exact=True).wait_for()

        page.reload(wait_until="networkidle")
        self.navigate("设置")
        page.get_by_role("tab", name="解析接口", exact=True).click()
        fb_trigger.get_by_text("qwen2.5-chat", exact=True).wait_for()
        hero.locator(".pref-row").get_by_text("qwen2.5-chat", exact=True).wait_for()
        pdf_trigger.get_by_text("qwen2.5-vl", exact=True).wait_for()
        policy = page.request.get(self.base_url + "/api/vision-providers").json()
        self.assertEqual((policy["fallback_provider_id"], policy["fallback_model"]), ("v1", "qwen2.5-chat"))
        self.assertEqual(page.request.get(self.base_url + "/api/text-translation").json()["provider_id"], "v1")

    def _translation_save_fixture(
        self, *, unconfigured_a: bool = False, selected: str = "a", endpoints: dict[str, str] | None = None,
    ) -> None:
        page = self.page
        for uid in ("a", "b"):
            enabled = ["vision", uid + "-old", uid + "-next"]
            if uid == "a":
                enabled += ["a-new", "first-manual", "second-manual"]
            response = page.request.post(self.base_url + "/api/vision-providers", data={
                "action": "save_provider", "provider": {
                    "id": uid, "name": uid, "api_base": (endpoints or {}).get(uid, "http://127.0.0.1:1/v1"),
                    "model": "vision", "text_model": "" if unconfigured_a and uid == "a" else uid + "-old",
                    "enabled_models": enabled,
                },
            })
            self.assertTrue(response.ok, response.text())
        self.assertTrue(page.request.post(self.base_url + "/api/text-translation", data={
            "enabled": True, "mode": "bound", "provider_id": selected,
        }).ok)
        page.route("**/api/vision-providers/models", lambda route: route.fulfill(json={
            "models": [{"id": "a-next"}, {"id": "b-next"}],
        }))
        page.reload(wait_until="networkidle")
        self.navigate("设置")
        page.get_by_role("tab", name="文本翻译", exact=True).click()
        page.locator("#tr-provider-current").get_by_text(selected, exact=True).wait_for()
        page.locator("#tr-model-picker .pick-option.is-selected").get_by_text(selected + "-old", exact=True).wait_for()

    def test_model_pool_hides_disabled_roles_and_pauses_the_pinned_fallback(self) -> None:
        page = self.page
        ledger = self.base_url + "/api/vision-providers"
        provider = {
            "id": "model-pool", "name": "本机模拟接口", "api_base": "http://127.0.0.1:1/v1",
            "model": "vision", "text_model": "pinned", "enabled_models": ["vision", "pinned"],
            "catalog_models": ["vision", "pinned"],
        }

        def save(models: list[str]) -> None:
            response = page.request.post(ledger, data={
                "action": "save_provider", "provider": {**provider, "enabled_models": models},
            })
            self.assertTrue(response.ok, response.text())

        save(["vision", "pinned"])
        pinned = page.request.post(ledger, data={
            "action": "save_policy", "fallback_provider_id": "model-pool",
            "fallback_model": "pinned", "auto_fallback_from_mineru": True,
        })
        self.assertTrue(pinned.ok, pinned.text())
        save(["vision"])
        self.assertTrue(page.request.post(self.base_url + "/api/text-translation", data={
            "enabled": True, "mode": "bound", "provider_id": "model-pool",
        }).ok)
        page.route("**/api/vision-providers/models", lambda route: route.fulfill(json={
            "models": [{"id": "vision"}, {"id": "pinned"}],
        }))
        page.reload(wait_until="networkidle")
        self.navigate("设置")
        page.get_by_role("tab", name="解析接口", exact=True).click()
        chain = page.locator("#active-chain-card")
        chain.get_by_text("已暂停", exact=True).wait_for()
        self.assertTrue(chain.locator("#vision-auto-fallback").is_checked())
        chain.get_by_text("原翻译模型不可用，绑定已保留", exact=True).wait_for()
        chain.locator('[data-consumer="fallback"]').click()
        options = page.locator("#consumer-pop-root .pop-opt-main")
        options.get_by_text("vision", exact=True).wait_for()
        self.assertEqual(options.get_by_text("pinned", exact=True).count(), 0)
        page.keyboard.press("Escape")

        page.get_by_role("tab", name="文本翻译", exact=True).click()
        self._apply_manual_translation_model("pinned")
        page.locator("#tr-status.is-error").wait_for()
        config = page.request.get(self.base_url + "/api/text-translation").json()
        self.assertFalse(config["configured"])
        self.assertEqual(config["provider_id"], "model-pool")
        save(["vision", "pinned"])
        page.reload(wait_until="networkidle")
        self.navigate("设置")
        page.get_by_role("tab", name="解析接口", exact=True).click()
        chain.locator('[data-consumer="fallback"]').get_by_text("pinned", exact=True).wait_for()
        self.assertTrue(chain.locator("#vision-auto-fallback").is_checked())
        self.assertTrue(page.request.get(self.base_url + "/api/text-translation").json()["configured"])

    def _choose_translation_provider(self, provider_id: str) -> None:
        page = self.page
        page.locator("#tr-provider-trigger").click()
        page.locator("#tr-provider-options").get_by_role("option", name=provider_id, exact=True).click()

    def _apply_manual_translation_model(self, model: str) -> None:
        picker = self.page.locator("#tr-model-picker")
        picker.locator(".pick-manual-toggle").click()
        picker.locator(".pick-manual input").fill(model)
        picker.locator(".pick-manual button").click()

    def _assert_translation_roundtrip(self, provider_id: str, model: str) -> None:
        page = self.page
        saved = page.request.get(self.base_url + "/api/text-translation").json()
        self.assertEqual((saved["provider_id"], saved["model"]), (provider_id, model))
        self.assertEqual(page.locator("#tr-provider-picker").get_attribute("data-value"), provider_id)
        page.locator("#tr-model-picker .pick-option.is-selected").get_by_text(model, exact=True).wait_for()
        page.reload(wait_until="networkidle")
        self.navigate("设置")
        page.get_by_role("tab", name="文本翻译", exact=True).click()
        page.locator("#tr-provider-current").get_by_text(provider_id, exact=True).wait_for()
        page.locator("#tr-model-picker .pick-option.is-selected").get_by_text(model, exact=True).wait_for()

    def test_translation_delayed_model_save_cannot_override_later_provider(self) -> None:
        self._translation_save_fixture()
        page = self.page
        pending, bindings = [], []

        def hold_model(route: Route) -> None:
            if route.request.method == "POST" and route.request.post_data_json.get("action") == "save_provider":
                pending.append(route)
            else:
                route.continue_()

        def log_binding(route: Route) -> None:
            if route.request.method == "POST" and "provider_id" in route.request.post_data_json:
                bindings.append(route.request.post_data_json["provider_id"])
            route.continue_()

        page.route("**/api/vision-providers", hold_model)
        page.route("**/api/text-translation", log_binding)
        try:
            self._apply_manual_translation_model("a-new")
            self.wait_until(lambda: bool(pending), "model save should be in flight")
            self._choose_translation_provider("b")
            # Keep the first request held across a real second user action. The
            # short observation window lets the old unqueued path issue B.
            page.wait_for_timeout(200)
        finally:
            for route in pending:
                route.continue_()
            page.unroute("**/api/vision-providers", hold_model)
        self.wait_until(lambda: len(bindings) >= 2, "both binding saves should finish")
        page.wait_for_load_state("networkidle")
        self.assertEqual(bindings, ["a", "b"])
        page.wait_for_function("() => document.querySelector('#tr-status').textContent === '已保存'")
        self._assert_translation_roundtrip("b", "b-old")
        rows = page.request.get(self.base_url + "/api/vision-providers").json()["providers"]
        self.assertEqual(next(p for p in rows if p["id"] == "a")["text_model"], "a-new")

    def _assert_cross_entry_translation_save(self, *, first: str) -> None:
        endpoints = {uid: TranslationEndpoint(self) for uid in ("a", "b")}
        original = "Synthetic spectroscopy for translation route verification [36]."
        replace_source_in_database(test_materials.document([original]), self.fixture.db, backup_existing=False)
        self._translation_save_fixture(endpoints={uid: service.url for uid, service in endpoints.items()})
        page = self.page
        pending: list[Route] = []
        models = {"a": "a-new", "b": "b-next"}
        last = "b" if first == "a" else "a"
        bindings = []

        def hold_first(route: Route) -> None:
            payload = route.request.post_data_json if route.request.method == "POST" else {}
            if payload.get("action") == "save_provider" and payload["provider"].get("id") == first:
                pending.append(route)
            else:
                route.continue_()

        def log_binding(route: Route) -> None:
            if route.request.method == "POST" and "provider_id" in route.request.post_data_json:
                bindings.append(route.request.post_data_json["provider_id"])
            route.continue_()

        def choose(uid: str) -> None:
            if uid == "a":
                page.get_by_role("tab", name="文本翻译", exact=True).click()
                self._apply_manual_translation_model(models[uid])
            else:
                page.get_by_role("tab", name="解析接口", exact=True).click()
                page.locator('#active-chain-card [data-consumer="translation"]').click()
                page.locator("#consumer-pop-root .pop-opt").get_by_text(models[uid], exact=True).click()

        page.route("**/api/vision-providers", hold_first)
        page.route("**/api/text-translation", log_binding)
        try:
            choose(first)
            self.wait_until(lambda: bool(pending), "the first model save must still be in flight")
            choose(last)
            page.wait_for_timeout(200)
            self.assertEqual(bindings, [], "neither entry may bind before the first model save finishes")
        finally:
            for route in pending:
                route.continue_()
            page.unroute("**/api/vision-providers", hold_first)
        self.wait_until(lambda: len(bindings) == 2, "both entries must finish saving")
        self.assertEqual(bindings, [first, last])
        page.get_by_role("tab", name="文本翻译", exact=True).click()
        self._assert_translation_roundtrip(last, models[last])

        self.navigate("文献检索")
        page.locator("#query").fill("Synthetic spectroscopy")
        page.locator("#query").press("Enter")
        page.locator(".result-row").first.click()
        page.locator("#detail-panel .translation-trigger").click()
        page.locator("#search-translation-result").get_by_text(f"{last} · {models[last]}", exact=True).wait_for()
        self.assertEqual([request for _, _, request in endpoints[first].requests if request is not None], [])
        received = [request for _, _, request in endpoints[last].requests if request is not None]
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["model"], models[last])
        self.assertEqual(received[0]["messages"][1]["content"], original)

    def test_translation_settings_then_parser_settings_use_latest_interface(self) -> None:
        self._assert_cross_entry_translation_save(first="a")

    def test_parser_settings_then_translation_settings_use_latest_interface(self) -> None:
        self._assert_cross_entry_translation_save(first="b")

    def test_translation_partial_write_failure_reconciles_saved_state(self) -> None:
        self._translation_save_fixture(unconfigured_a=True, selected="b")
        page = self.page
        self._choose_translation_provider("a")

        def reject_binding(route: Route) -> None:
            if route.request.method == "POST" and route.request.post_data_json.get("provider_id") == "a":
                route.fulfill(status=500, json={"error": "fixture binding refused"})
            else:
                route.continue_()

        page.route("**/api/text-translation", reject_binding)
        try:
            self._apply_manual_translation_model("a-new")
            page.locator("#tr-status.is-error").wait_for()
            self.assertIn("翻译模型已保存，但默认接口切换失败", page.locator("#tr-status").inner_text())
            page.locator("#tr-provider-current").get_by_text("b", exact=True).wait_for()
            rows = page.request.get(self.base_url + "/api/vision-providers").json()["providers"]
            self.assertEqual(next(p for p in rows if p["id"] == "a")["text_model"], "a-new")
            self._assert_translation_roundtrip("b", "b-old")
        finally:
            page.unroute("**/api/text-translation", reject_binding)
        self._choose_translation_provider("a")
        page.wait_for_function("() => document.querySelector('#tr-status').textContent === '已保存'")
        self._assert_translation_roundtrip("a", "a-new")

    def test_translation_consecutive_manual_models_are_not_dropped(self) -> None:
        self._translation_save_fixture()
        page = self.page
        pending = []
        first = True

        def hold_first(route: Route) -> None:
            nonlocal first
            if first and route.request.method == "POST" and route.request.post_data_json.get("action") == "save_provider":
                first = False
                pending.append(route)
            else:
                route.continue_()

        page.route("**/api/vision-providers", hold_first)
        try:
            self._apply_manual_translation_model("first-manual")
            self.wait_until(lambda: bool(pending), "first model save should be pending")
            self._apply_manual_translation_model("second-manual")
        finally:
            for route in pending:
                route.continue_()
            page.unroute("**/api/vision-providers", hold_first)
        page.locator("#tr-model-picker .pick-option.is-selected").get_by_text("second-manual", exact=True).wait_for()
        self._assert_translation_roundtrip("a", "second-manual")
        rows = page.request.get(self.base_url + "/api/vision-providers").json()["providers"]
        models = next(p for p in rows if p["id"] == "a")["custom_models"]
        self.assertTrue({"first-manual", "second-manual"}.issubset(models))

    def test_translation_late_read_cannot_override_saved_model(self) -> None:
        self._translation_save_fixture()
        page = self.page
        stale = page.request.get(self.base_url + "/api/text-translation").json()
        pending = []
        first = True

        def hold_read(route: Route) -> None:
            nonlocal first
            if first and route.request.method == "GET":
                first = False
                pending.append(route)
            else:
                route.continue_()

        page.route("**/api/text-translation", hold_read)
        try:
            page.get_by_role("tab", name="文本翻译", exact=True).click()
            self.wait_until(lambda: bool(pending), "translation GET should be pending")
            self._apply_manual_translation_model("a-new")
            page.locator("#tr-model-picker .pick-option.is-selected").get_by_text("a-new", exact=True).wait_for()
        finally:
            for route in pending:
                route.fulfill(json=stale)
            page.unroute("**/api/text-translation", hold_read)
        page.wait_for_load_state("networkidle")
        self.assertEqual(page.evaluate("MEFinder.textTranslation.summary().model"), "a-new")
        self._assert_translation_roundtrip("a", "a-new")

    def test_a2_bound_translation_in_materials_and_search(self) -> None:
        provider = TranslationEndpoint(self)
        original = "Synthetic spectroscopy preserves 800 cm⁻¹ [23]."
        replace_source_in_database(test_materials.document([original]), self.fixture.db, backup_existing=False)
        page = self.page
        self.assertTrue(page.request.post(self.base_url + "/api/materials", data={
            "action": "collect", "tags": ["实验/表征"], "selections": [test_materials.selection(original)],
        }).ok)
        self.assertTrue(page.request.post(self.base_url + "/api/vision-providers", data={
            "action": "save_provider", "provider": {"id": "local", "name": "本地", "model": "visual",
            "text_model": "text-only", "api_base": provider.url, "api_key": "fixture-key"},
        }).ok)
        self.assertTrue(page.request.post(self.base_url + "/api/text-translation", data={
            "enabled": True,
        }).ok)
        page.reload()
        self.navigate("素材库")
        page.locator(".materials-excerpt-title").click()
        detail = page.locator("#materials-detail")
        detail.locator(".translation-trigger").click()
        detail.get_by_text("本地 · text-only", exact=True).wait_for()
        self.assertEqual(detail.locator(".materials-quote").inner_text(), original)
        self.navigate("文献检索")
        page.locator("#query").fill("Synthetic spectroscopy")
        page.locator("#query").press("Enter")
        page.locator(".result-row").first.click()
        self.assertTrue(page.request.post(self.base_url + "/api/text-translation/cache/clear", data={}).ok)
        provider.status = 503
        page.locator("#detail-panel .translation-trigger").click()
        retry = page.locator("#search-translation-result").get_by_role("button", name="重试")
        retry.wait_for()
        provider.status = 200
        retry.focus()
        retry.press("Enter")
        page.locator("#search-translation-result").get_by_text(provider.output, exact=True).wait_for()
        self.assertEqual(provider.requests[-1][2]["messages"][1]["content"], original)
        self.assertEqual(provider.requests[-1][2]["model"], "text-only")
        self.assertEqual(provider.requests[-1][1], "Bearer fixture-key")
        result_list = page.locator("#search-results-pane")
        initial_width = result_list.bounding_box()["width"]
        page.locator("#search-resizer").press("ArrowLeft")
        self.assertLess(result_list.bounding_box()["width"], initial_width)

    def test_material_tag_delete_collapse_and_pane_resize(self) -> None:
        page = self.page
        original = "Synthetic passage for material tag deletion."
        replace_source_in_database(test_materials.document([original]), self.fixture.db, backup_existing=False)
        materials = self.base_url + "/api/materials"
        self.assertTrue(page.request.post(materials, data={
            "action": "collect", "tags": ["实验/表征", "保留"], "selections": [test_materials.selection(original)],
        }).ok)
        self.navigate("素材库")
        page.locator(".materials-excerpt-title").click()
        sidebar = page.locator("#materials-sidebar")
        sidebar.wait_for()
        initial = sidebar.bounding_box()["width"]
        splitter = page.locator("#materials-tags-resizer")
        splitter.press("ArrowRight")
        self.assertGreater(sidebar.bounding_box()["width"], initial)
        splitter.press("Home")
        self.assertEqual(sidebar.bounding_box()["width"], initial)
        detail = page.locator("#materials-detail")
        detail.wait_for()
        detail_width = detail.bounding_box()["width"]
        grip = page.locator("#materials-detail-resizer").bounding_box()
        page.mouse.move(grip["x"] + 2, grip["y"] + 40)
        page.mouse.down()
        page.mouse.move(grip["x"] - 52, grip["y"] + 40, steps=5)
        page.mouse.up()
        self.assertGreater(detail.bounding_box()["width"], detail_width)

        page.get_by_role("button", name="收起标签目录").click()
        self.assertTrue(sidebar.is_hidden())
        self.assertTrue(splitter.is_hidden())
        page.get_by_role("button", name="展开标签").click()
        self.assertTrue(sidebar.is_visible())
        page.get_by_role("button", name="删除标签 实验", exact=True).click()
        dialog = page.locator("#app-dialog")
        self.assertIn("1 个子标签", dialog.inner_text())
        self.assertIn("1 条素材", dialog.inner_text())
        dialog.get_by_role("button", name="取消").click()
        page.get_by_role("button", name="删除标签 实验", exact=True).click()
        dialog.get_by_role("button", name="删除标签及子标签").click()
        page.get_by_role("button", name="删除标签 实验", exact=True).wait_for(state="detached")
        self.assertEqual(page.request.get(materials).json()["material_tags"], [{"path": "保留"}])
        self.assertEqual(page.locator(".materials-text-preview").inner_text(), original)
        self.assert_hidden_really_hidden("material pane actions")

    def test_saved_material_formulas_render_without_changing_the_excerpt(self) -> None:
        source = (
            r"加入 \(\mathrm{H}_{2}\mathrm{O}_{2}\)，复核 H₂O₂。成本 $10 至 $20，未识别的公式 $\unknown_{2}$。"
            "\n\\[\n" + r"\frac{a+b}{c}\tag{1}" + "\n\\]\n式中各量见原文。"
        )
        plain = (
            r"加入 H2O2，复核 H2O2。成本 $10 至 $20，未识别的公式 $\unknown_{2}$。"
            "\n(a+b)/c (1)\n式中各量见原文。"
        )
        document = test_materials.document([source], prefix="12")
        replace_source_in_database(document, self.fixture.db, backup_existing=False)
        selection = test_materials.selection(source)
        page = self.page
        api = self.base_url + "/api/materials"
        collected = page.request.post(api, data={
            "action": "collect", "tags": ["实验方法"], "selections": [selection],
        })
        self.assertTrue(collected.ok, collected.text())
        excerpt_id = collected.json()["excerpt_ids"][0]

        page.locator("#materials-nav").click()
        preview = page.locator(".materials-text-preview")
        preview.wait_for()
        page.locator(".materials-excerpt-title").click()
        quote = page.locator(".materials-quote")
        open_source = page.locator("#materials-detail").get_by_role("button", name="打开原文")
        self.wait_until(open_source.is_enabled, "excerpt location must settle before testing selection")

        for passage in (preview, quote):
            self.assertEqual(passage.locator("math").count(), 2)
            self.assertEqual(passage.locator('math[display="block"]').count(), 1)
            self.assertIn(r"$10 至 $20，未识别的公式 $\unknown_{2}$", passage.inner_text())
            copied = passage.evaluate("""node => {
              const selection = getSelection();
              selection.selectAllChildren(node);
              const clipboardData = new DataTransfer();
              node.dispatchEvent(new ClipboardEvent('copy', {bubbles:true, cancelable:true, clipboardData}));
              selection.removeAllRanges();
              return [clipboardData.getData('text/plain'), clipboardData.getData('text/html')];
            }""")
            self.assertEqual(copied, [plain, ""])
        partial = quote.evaluate("""node => {
          const range = document.createRange();
          range.setStart(node.querySelector('math mi').firstChild, 0);
          const after = node.querySelector('[data-formula-source]').nextSibling;
          range.setEnd(after, 1);
          const selection = getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          const clipboardData = new DataTransfer();
          node.dispatchEvent(new ClipboardEvent('copy', {bubbles:true, cancelable:true, clipboardData}));
          selection.removeAllRanges();
          return clipboardData.getData('text/plain');
        }""")
        self.assertEqual(partial, "H2O2，")

        located = page.request.post(api, data={"action": "locate", "excerpt_id": excerpt_id})
        self.assertTrue(located.ok, located.text())
        result = located.json()
        self.assertEqual({key: result["excerpt"][key] for key in selection}, selection)
        self.assertEqual(result["excerpt"]["citation_start"], "12")
        self.assertEqual(result["reader"]["targetIndex"], 0)
        with page.expect_download() as export:
            page.locator("#materials-export").click()
        self.assertIn(source, export.value.path().read_text(encoding="utf-8").replace("\n> ", "\n"))

    def test_material_copy_keeps_reference_numbers_and_wavenumber_units(self) -> None:
        source = (
            r"redox capability $[14,15]$ . Response range $[16,17]$ . "
            r"$3000 \sim 3300 \, cm^{-1}$; $800 \, cm^{-1}$ [24]; $-NH_{2}$."
            r" ($\cdot\mathrm{O}_{2}^{(-)}$ or $" r"{}^{1}\mathrm{O}_{2}$); "
            r"$22.7\times10^{-3}\mathrm{min}^{-1}$; $22.7\times10^{-3}min^{-1}$; "
            r"$5 0 { - } 4 5 0 \; \mathrm { c m } ^ { - 1 }$; "
            r"$6.1\times10^{-7}\mathrm{cm}^{2}\,\mathrm{s}^{-1}$; $7\times10^{4}\mathrm{kPa}$; "
            r"$3\,\times\,10^{-4}\,\mathrm{kg}^{-2}$; $\text{Hz}^{-1}$; $\left(a+b\right)^2$; "
            r"${ab}^{2}$; ${(a)+(b)}^2$; $10^{-3}x^{-1}$; $a^{(-3)}$; $\mathrm{H}_{2}\mathrm{O}_{2}$. "
            "现有纯文本 22.7×10⁻³min⁻¹。"
        )
        plain = (
            "redox capability [14,15] . Response range [16,17] . 3000∼3300 cm⁻¹; 800 cm⁻¹ [24]; −NH2."
            " (⋅O2⁻ or ¹O2); 22.7 × 10⁻³ min⁻¹; 22.7 × 10⁻³ min⁻¹; 50−450 cm⁻¹; "
            "6.1 × 10⁻⁷ cm² s⁻¹; 7 × 10⁴ kPa; 3 × 10⁻⁴ kg⁻²; Hz⁻¹; (a+b)²; "
            "(ab)²; ((a)+(b))²; 10⁻³x⁻¹; a^((−3)); H2O2. 现有纯文本 22.7×10⁻³min⁻¹。"
        )
        replace_source_in_database(test_materials.document([source], prefix="2"),
                                   self.fixture.db, backup_existing=False)
        page = self.page
        self.context.grant_permissions(["clipboard-read", "clipboard-write"])
        api = self.base_url + "/api/materials"
        selection = test_materials.selection(source)
        captured = page.request.post(api, data={
            "action": "collect", "tags": ["论文"], "selections": [selection],
        })
        self.assertTrue(captured.ok, captured.text())
        excerpt_id = captured.json()["excerpt_ids"][0]
        page.locator("#materials-nav").click()
        page.locator(".materials-excerpt-title").click()
        self.wait_until(page.locator("#materials-detail").get_by_role("button", name="打开原文").is_enabled,
                        "excerpt location must settle before testing selection")
        modifier = "Meta" if sys.platform == "darwin" else "Control"
        page.evaluate("""() => {
          const target = document.createElement('textarea');
          target.id = 'clipboard-test-target';
          target.addEventListener('paste', event => target.dataset.formats = event.clipboardData.types.join(','));
          document.body.appendChild(target);
        }""")
        target = page.locator("#clipboard-test-target")
        for selector in (".materials-text-preview", ".materials-quote"):
            passage = page.locator(selector)
            self.assertIn("[14,15]", passage.inner_text())
            self.assertNotIn("$", passage.inner_text())
            self.assertEqual(passage.locator("math").count(), 18)
            passage.evaluate("node => getSelection().selectAllChildren(node)")
            page.keyboard.press(modifier + "+c")
            page.evaluate("getSelection().removeAllRanges()")
            target.fill("")
            page.keyboard.press(modifier + "+v")
            self.assertEqual(target.input_value(), plain)
            self.assertEqual(target.get_attribute("data-formats"), "text/plain")

        result = page.request.post(api, data={"action": "locate", "excerpt_id": excerpt_id}).json()
        self.assertEqual({key: result["excerpt"][key] for key in selection}, selection)
        self.assertEqual(result["excerpt"]["citation_start"], "2")

    def test_material_copy_preserves_formula_structure_and_original_anchors(self) -> None:
        aligned = r"\begin{aligned}\epsilon_u &= \frac{\nu^3}{H^4}+\frac{1}{\rho V}\sum_{n}f_n \\ &-\sum_{n=1}^{N} Q_n \\ \end{aligned}\tag{A2}"
        underbrace = (
            r"R_y=\mathbb{E}(y_t\,y_t^{\operatorname H})="
            r"\Phi\underbrace{\Psi R_{h_V}\Psi^{\operatorname H}}_{\approx R_h}\Phi^{\operatorname H}+E\tag{7}"
        )
        axial_strain = r"\tilde{\varepsilon}_{zz}=\varepsilon+\kappa x,\tag{2}"
        grid = r"V_o=y=\begin{bmatrix}0& &R\end{bmatrix}\begin{bmatrix}I_L\\V_C\end{bmatrix}\tag{13}"
        accents = r"\begin{pmatrix}\dot{x}&\hat{y}\\\bar{z}&\ddot{q}\end{pmatrix}"
        cell_with_comma = r"\begin{bmatrix}a_{i,j}&b\end{bmatrix}"
        augmented = r"\left[\begin{array}{c|c}a&b\\c&d\end{array}\right]"
        group_tilde = r"\widetilde{ab}+\dot{I_L}"
        uncertain = r"9.\dot{6}8\times10^{3}"
        continued = r"\begin{array}{l}E=a+b\\\quad-c\end{array}"
        continued_columns = r"\begin{array}{lll}E&=&a+b\\&-&c\end{array}"
        fenced = r"\left[\begin{array}{l}E=a+b\\-c\end{array}\right]"
        bare_matrix = r"\begin{matrix}E=a+b\\-c\end{matrix}"
        formulas = (aligned, underbrace, axial_strain, grid, accents, cell_with_comma, group_tilde,
                    augmented, uncertain, continued, continued_columns, fenced, bare_matrix)
        prose = (r"Prices: $ 10 to $ 20. Since $ d(t) = D $, equation (18) becomes:" "\n"
                 r"Literal \$ 99, price $ 123; compare $ 9.68 \times 10^3 $ Hz; $ 5 $ stays literal." "\n"
                 "Incomplete $$ d(t) = D $; next $x$ is valid.\n"
                 "Ratios $ x / y $ and $ a + b / 2 $.\n"
                 "Literal price $ 12 / month $ and date $ 12/2026 $.\n"
                 "Hourly bids: $ 12 / h $ 15 / h.\n"
                 r"Escaped dollar beside math: \$$k$.")
        source = prose + "\n" + "\n".join(f"$$\n{tex}\n$$" for tex in formulas)
        plain = (
            "Prices: $ 10 to $ 20. Since d(t)=D, equation (18) becomes:\n"
            r"Literal \$ 99, price $ 123; compare 9.68 × 10³ Hz; $ 5 $ stays literal." "\n"
            "Incomplete $$ d(t) = D $; next x is valid.\n"
            "Ratios x/y and a+b/2.\n"
            "Literal price $ 12 / month $ and date $ 12/2026 $.\n"
            "Hourly bids: $ 12 / h $ 15 / h.\n"
            r"Escaped dollar beside math: \$k." "\n"
            "ϵ_u=(ν³)/(H⁴)+1/(ρV)∑_n f_n\n−∑_(n=1)^N Q_n (A2)\n"
            "R_y=𝔼(y_t y_t^H)=Φ⏟(ΨR_(h_V)Ψ^H; ≈R_h)Φ^H+E (7)\n"
            "ε\u0303_(zz)=ε+κx, (2)\n"
            "V_o=y=[[0, , R]][[I_L], [V_C]] (13)\n"
            "([x\u0307, y\u0302], [z\u0305, q\u0308])\n"
            "[[(a_(i,j)), b]]\n"
            f"tilde(ab)+dot(I_L)\n$$\n{augmented}\n$$\n$$\n{uncertain}\n$$\n"
            "E=a+b\n−c\nE = a+b\n− c\n[[E=a+b], [−c]]\n[[E=a+b], [−c]]"
        )
        replace_source_in_database(test_materials.document([source], prefix="10"),
                                   self.fixture.db, backup_existing=False)
        page = self.page
        self.context.grant_permissions(["clipboard-read", "clipboard-write"])
        api = self.base_url + "/api/materials"
        selection = test_materials.selection(source)
        captured = page.request.post(api, data={
            "action": "collect", "tags": ["复核"], "selections": [selection],
        })
        self.assertTrue(captured.ok, captured.text())
        excerpt_id = captured.json()["excerpt_ids"][0]
        page.locator("#materials-nav").click()
        page.locator(".materials-excerpt-title").click()
        self.wait_until(page.locator("#materials-detail").get_by_role("button", name="打开原文").is_enabled,
                        "excerpt location must settle before testing selection")
        modifier = "Meta" if sys.platform == "darwin" else "Control"
        for selector in (".materials-text-preview", ".materials-quote"):
            passage = page.locator(selector)
            self.assertEqual(passage.locator("math").count(), len(formulas) + 6)
            passage.evaluate("node => getSelection().selectAllChildren(node)")
            page.keyboard.press(modifier + "+c")
            self.assertEqual(page.evaluate("navigator.clipboard.readText()"), plain)
            page.evaluate("getSelection().removeAllRanges()")

        result = page.request.post(api, data={"action": "locate", "excerpt_id": excerpt_id}).json()
        self.assertEqual({key: result["excerpt"][key] for key in selection}, selection)
        self.assertEqual(result["reader"]["targetIndex"], 0)

    def test_drag_copy_material_preview_into_plain_text(self) -> None:
        source = r"加入 $H_{2}O_{2}$ 后继续搅拌。"
        replace_source_in_database(test_materials.document([source]), self.fixture.db, backup_existing=False)
        page = self.page
        self.context.grant_permissions(["clipboard-read", "clipboard-write"])
        captured = page.request.post(self.base_url + "/api/materials", data={
            "action": "collect", "tags": ["实验方法"], "selections": [test_materials.selection(source)],
        })
        self.assertTrue(captured.ok, captured.text())
        page.locator("#materials-nav").click()
        preview = page.locator(".materials-text-preview")
        preview.wait_for()
        edges = preview.evaluate("""node => {
          const first = node.firstChild, last = node.lastChild;
          const a = new Range(), b = new Range();
          a.setStart(first, 0);
          a.setEnd(first, 1);
          b.setStart(last, last.length - 1);
          b.setEnd(last, last.length);
          const start = a.getBoundingClientRect(), end = b.getBoundingClientRect();
          return [[start.left + 0.5, start.top + start.height / 2],
                  [end.right - 0.5, end.top + end.height / 2]];
        }""")
        page.mouse.move(*edges[0])
        page.mouse.down()
        page.mouse.move(*edges[1], steps=12)
        page.mouse.up()
        self.assertFalse(page.evaluate("getSelection().isCollapsed"))
        self.assertFalse(page.locator("#materials-detail").is_visible())
        modifier = "Meta" if sys.platform == "darwin" else "Control"
        page.keyboard.press(modifier + "+c")
        self.assertEqual(page.evaluate("navigator.clipboard.readText()"), "加入 H2O2 后继续搅拌。")
        preview.click()
        self.assertTrue(page.locator("#materials-detail").is_visible())

    def test_material_image_file_drop_and_paste_share_the_import_page(self) -> None:
        page = self.page
        page.locator("#materials-nav").click()
        page.locator("#materials-filter").fill("会隐藏新图片")
        type_trigger = page.get_by_role("button", name="素材类型：全部")
        type_trigger.focus()
        type_trigger.press("ArrowDown")
        page.wait_for_function("document.activeElement?.matches('#materials-type [data-value=all]')")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        self.assertTrue(page.get_by_role("button", name="素材类型：文字").evaluate(
            "button => document.activeElement === button"
        ))
        page.locator("#materials-add-image").click()
        with fitz.open() as pdf:
            pdf.new_page(width=720, height=540)
            png = pdf[0].get_pixmap().tobytes("png")
        page.locator("#materials-image-import input[type=file]").set_input_files(
            {"name": "diagram.png", "mimeType": "image/png", "buffer": png}
        )
        page.get_by_role("textbox", name="图片说明（可选）").fill("可检索图片说明")
        page.get_by_role("button", name="保存到素材库").click()
        image = page.locator("#materials-detail img")
        image.wait_for(state="visible")
        page.wait_for_function("document.querySelector('#materials-detail img').naturalWidth === 720")
        zoom = page.get_by_role("button", name="按原尺寸查看图片")
        self.assertEqual(zoom.get_attribute("aria-expanded"), "false")
        preview_width = image.bounding_box()["width"]
        self.assertLess(preview_width, 720)
        zoom.press("Enter")
        shrink = page.get_by_role("button", name="缩回图片预览")
        self.assertEqual(shrink.get_attribute("aria-expanded"), "true")
        self.assertEqual(image.bounding_box()["width"], 720)
        self.assertTrue(image.locator("../..").evaluate("pane => pane.scrollWidth > pane.clientWidth"))
        shrink.press("Space")
        self.assertEqual(zoom.get_attribute("aria-expanded"), "false")
        self.assertEqual(image.bounding_box()["width"], preview_width)
        self.assertEqual(page.locator("#materials-filter").input_value(), "")
        self.assertTrue(type_trigger.is_visible())
        type_trigger.click()
        page.get_by_role("option", name="文字").click()
        self.assertFalse(page.locator("#materials-excerpts img").is_visible())
        page.get_by_role("button", name="素材类型：文字").click()
        page.get_by_role("option", name="图片").click()
        self.assertTrue(page.locator("#materials-excerpts img").is_visible())
        self.assertTrue(page.get_by_role("button", name="导出").is_disabled())
        image_trigger = page.get_by_role("button", name="素材类型：图片")
        image_trigger.press("ArrowDown")
        page.get_by_role("option", name="图片").wait_for()
        page.keyboard.press("Escape")
        self.assertFalse(page.get_by_role("listbox", name="素材类型").is_visible())
        self.assertTrue(image_trigger.evaluate("button => document.activeElement === button"))
        self.assertIn("未整理", page.locator("#materials-detail").inner_text())

        for event_name in ("drop", "paste"):
            page.locator("#materials-layout").evaluate(
                """(target, {name, bytes}) => {
                  const transfer = new DataTransfer();
                  transfer.items.add(new File([new Uint8Array(bytes)], 'external.png', {type: 'image/png'}));
                  const event = name === 'drop' ? new DragEvent(name, {dataTransfer: transfer, bubbles: true})
                    : new ClipboardEvent(name, {clipboardData: transfer, bubbles: true});
                  target.dispatchEvent(event);
                }""",
                {"name": event_name, "bytes": list(png)},
            )
            page.locator(".image-workbench-image").wait_for(state="visible")
            self.assertTrue(page.get_by_role("button", name="裁剪", exact=True).is_hidden())
            page.get_by_role("button", name="移除", exact=True).click()
            page.get_by_role("button", name="取消", exact=True).click()
        page.get_by_role("button", name="新建标签").click()
        tag_dialog = page.get_by_role("dialog", name="新建标签")
        tag_dialog.wait_for()
        tag_bounds = tag_dialog.bounding_box()
        viewport = page.viewport_size
        self.assertAlmostEqual(tag_bounds["x"] + tag_bounds["width"] / 2, viewport["width"] / 2, delta=1)
        self.assertAlmostEqual(tag_bounds["y"] + tag_bounds["height"] / 2, viewport["height"] / 2, delta=1)
        tag_dialog.get_by_role("button", name="取消").click()

        for width in (1000, 535, 375, 320):
            page.set_viewport_size({"width": width, "height": 700})
            page.locator("#materials-add-image").click()
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            choose_image = page.get_by_role("button", name="选择图片", exact=True)
            self.assertEqual(choose_image.bounding_box()["height"], 36)
            page.get_by_role("tab", name="从 PDF 截取").click()
            choose_pdf = page.get_by_role("button", name="选择 PDF", exact=True)
            self.assertEqual(choose_pdf.bounding_box()["height"], 36)
            choose_pdf.click()
            crop_dialog = page.get_by_role("dialog", name="从 PDF 截图")
            crop_dialog.wait_for()
            crop_bounds = crop_dialog.bounding_box()
            self.assertAlmostEqual(crop_bounds["x"] + crop_bounds["width"] / 2, width / 2, delta=1)
            self.assertAlmostEqual(crop_bounds["y"] + crop_bounds["height"] / 2, 350, delta=1)
            crop_dialog.get_by_role("button", name="PDF 文献", exact=False).click()
            pdf_list = crop_dialog.get_by_role("listbox", name="PDF 文献")
            pdf_list.wait_for()
            options_bounds = pdf_list.bounding_box()
            self.assertGreaterEqual(options_bounds["x"], 0)
            self.assertLessEqual(options_bounds["x"] + options_bounds["width"], width)
            page.keyboard.press("Escape")
            self.assertFalse(pdf_list.is_visible())
            self.assertTrue(crop_dialog.is_visible())
            crop_dialog.get_by_role("button", name="取消", exact=True).click()
            page.get_by_role("button", name="取消", exact=True).click()

        page.locator("#materials-add-image").click()
        page.get_by_role("tab", name="从 PDF 截取").click()
        page.get_by_role("button", name="选择 PDF", exact=True).click()
        trigger = page.get_by_role("button", name=re.compile("^PDF 文献："))
        trigger.wait_for()
        trigger.press("ArrowDown")
        alternative = page.locator('#materials-pdf-options [data-value="pdf-zh"]')
        alternative.click()
        page.get_by_role("spinbutton", name="PDF 页码").fill("2")
        trigger.click()
        page.wait_for_function("document.activeElement?.matches('#materials-pdf-options .is-selected')")
        page.keyboard.press("p")
        target = page.locator('#materials-pdf-options [data-value="pdf-de"]')
        self.assertTrue(target.evaluate("element => document.activeElement === element"))
        page.keyboard.press("Enter")
        self.assertEqual(page.get_by_role("spinbutton", name="PDF 页码").input_value(), "1")
        self.assertTrue(trigger.evaluate("element => document.activeElement === element"))
        page.get_by_role("button", name="预览", exact=True).click()
        canvas = page.locator(".materials-crop-canvas")
        canvas.wait_for(state="visible")
        bounds = canvas.bounding_box()
        page.mouse.move(bounds["x"] + bounds["width"] * .10, bounds["y"] + bounds["height"] * .10)
        page.mouse.down()
        page.mouse.move(bounds["x"] + bounds["width"] * .40, bounds["y"] + bounds["height"] * .70)
        page.mouse.up()
        dialog = page.get_by_role("dialog", name="从 PDF 截图")
        selection = dialog.locator(".materials-crop-selection")
        original = selection.bounding_box()
        handle = dialog.get_by_role("button", name="调整选区右下角").bounding_box()
        x, y = handle["x"] + handle["width"] / 2, handle["y"] + handle["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 35, y - 20, steps=4)
        page.mouse.up()
        resized = selection.bounding_box()
        self.assertAlmostEqual(resized["width"] - original["width"], 35, delta=1)
        self.assertAlmostEqual(resized["height"] - original["height"], -20, delta=1)
        dialog.get_by_role("button", name="使用选区").click()
        image = page.locator(".image-workbench-image")
        selected_url = image.get_attribute("src")
        note = page.get_by_role("textbox", name="图片说明（可选）")
        note.fill("保留说明")
        page.get_by_role("button", name="裁剪", exact=True).click()
        dialog.get_by_role("status").get_by_text("PDF 第 1 / 2 页", exact=False).wait_for()
        self.assertEqual(selection.bounding_box(), resized)
        dialog.get_by_role("button", name="清除选区").click()
        dialog.get_by_role("button", name="取消").click()
        self.assertEqual(image.get_attribute("src"), selected_url)
        self.assertEqual(note.input_value(), "保留说明")
        page.get_by_role("button", name="保存到素材库").click()
        page.get_by_role("button", name="打开原文").wait_for()
        page.wait_for_function("document.querySelector('#materials-detail img')?.naturalWidth > 100")

    def test_material_pdf_preview_can_use_the_whole_page_without_dragging(self) -> None:
        page = self.page
        page.locator("#materials-nav").click()
        page.locator("#materials-add-image").click()
        page.get_by_role("tab", name="从 PDF 截取").click()
        page.get_by_role("button", name="选择 PDF", exact=True).click()
        dialog = page.get_by_role("dialog", name="从 PDF 截图")
        use = dialog.get_by_role("button", name="使用整页", exact=True)
        self.assertTrue(use.is_disabled())
        dialog.get_by_role("button", name=re.compile("^PDF 文献：")).click()
        dialog.locator('#materials-pdf-options [data-value="pdf-de"]').click()
        preview = dialog.get_by_role("button", name="预览", exact=True)
        preview.click()
        canvas = dialog.locator("canvas")
        canvas.wait_for(state="visible")
        first_width = canvas.evaluate("canvas => canvas.width")
        self.assertTrue(use.is_enabled(), "预览后即使没有框选也能使用整页")

        previous = dialog.get_by_role("button", name="上一页")
        next_page = dialog.get_by_role("button", name="下一页")
        page_number = dialog.get_by_role("spinbutton", name="PDF 页码")
        self.assertTrue(previous.is_disabled())
        held = []

        def hold_preview(route: Route) -> None:
            if route.request.method == "POST" and route.request.post_data_json.get("action") == "preview_pdf" \
                    and route.request.post_data_json["page"] == 2:
                held.append(route)
            else:
                route.continue_()

        footer = dialog.locator(".materials-form-actions")
        geometry = (dialog.bounding_box(), footer.bounding_box())
        page.route("**/api/materials", hold_preview)
        try:
            next_page.click()
            dialog.get_by_role("status").get_by_text("正在预览第 2 页", exact=False).wait_for()
            self.assertEqual((dialog.bounding_box(), footer.bounding_box()), geometry)
            self.assertTrue(canvas.is_visible())
            self.assertTrue(use.is_disabled())
            # Let a newer request for page 1 finish before delivering the old page 2.
            page_number.fill("1")
            dialog.get_by_role("status").get_by_text("PDF 第 1 / 2 页", exact=False).wait_for()
            self.assertEqual(len(held), 1)
            stale = held[0].fetch()
            page.evaluate("""data => {
                const decode = HTMLImageElement.prototype.decode;
                HTMLImageElement.prototype.decode = function () {
                    return decode.call(this).then(() => {
                        if (this.src !== data) return;
                        HTMLImageElement.prototype.decode = decode;
                        requestAnimationFrame(() => { window.staleMaterialPreviewDecoded = true; });
                    });
                };
            }""", stale.json()["data"])
            held[0].fulfill(response=stale)
            held.clear()
            page.wait_for_function("window.staleMaterialPreviewDecoded")
            self.assertEqual(canvas.evaluate("canvas => canvas.width"), first_width)
            self.assertIn("PDF 第 1 / 2 页", dialog.get_by_role("status").inner_text())
        finally:
            for route in held:
                route.continue_()
            page.unroute("**/api/materials", hold_preview)
        next_page.click()
        dialog.get_by_role("status").get_by_text("PDF 第 2 / 2 页", exact=False).wait_for()
        self.assertEqual((dialog.bounding_box(), footer.bounding_box()), geometry)
        self.assertEqual(page_number.input_value(), "2")
        self.assertLess(canvas.evaluate("canvas => canvas.width"), first_width)
        self.assertTrue(next_page.is_disabled())
        previous.click()
        dialog.get_by_role("status").get_by_text("PDF 第 1 / 2 页", exact=False).wait_for()
        self.assertEqual(canvas.evaluate("canvas => canvas.width"), first_width)
        page_number.press("ArrowUp")
        dialog.get_by_role("status").get_by_text("PDF 第 2 / 2 页", exact=False).wait_for()
        use.click()
        dialog.wait_for(state="hidden")
        page.locator(".image-workbench-image").wait_for(state="visible")
        self.assertTrue(page.get_by_role("button", name="裁剪", exact=True).is_visible())
        page.get_by_role("button", name="保存到素材库").click()
        page.get_by_role("button", name="打开原文").wait_for()
        with closing(sqlite3.connect(self.fixture.db)) as connection:
            origin = json.loads(connection.execute("SELECT origin FROM material_images").fetchone()[0])
        self.assertEqual(origin["box"], [0, 0, 1, 1])
        self.assertEqual(origin["page"], 2)

    def test_image_import_shows_existing_tags_and_keeps_draft_on_save_failure(self) -> None:
        page = self.page
        for path in ("理论/异化", "理论/社会学"):
            response = page.request.post(self.base_url + "/api/materials", data={"action": "create_tag", "path": path})
            self.assertTrue(response.ok)
        page.locator("#materials-nav").click()
        page.locator("#materials-add-image").click()
        editor = page.locator("#materials-image-import")
        tag = editor.get_by_role("button", name="理论 / 异化", exact=True)
        search = editor.get_by_role("searchbox", name="搜索或新建标签")
        tag.wait_for(timeout=4000)
        self.assertTrue(search.is_visible())
        self.assertEqual(editor.get_by_text("归类", exact=True).count(), 0)
        tag.click()
        self.assertEqual(tag.get_attribute("aria-pressed"), "true")
        tag.click()
        self.assertEqual(tag.get_attribute("aria-pressed"), "false")
        tag.click()
        search.fill("调研/记录")
        search.press("Enter")
        new_tag = editor.get_by_role("button", name="调研 / 记录", exact=True)
        self.assertEqual(new_tag.get_attribute("aria-pressed"), "true")

        with fitz.open() as pdf:
            png = pdf.new_page(width=260, height=190).get_pixmap().tobytes("png")
        editor.locator("input[type=file]").set_input_files(
            {"name": "observation.png", "mimeType": "image/png", "buffer": png}
        )
        image = editor.locator(".image-workbench-image")
        image.wait_for(state="visible")
        before = image.get_attribute("src")
        note = editor.get_by_role("textbox", name="图片说明（可选）")
        note.fill("观察记录")
        editor.get_by_role("tab", name="本地图片").press("ArrowRight")
        self.assertEqual(editor.get_by_role("tab", name="从 PDF 截取").get_attribute("aria-selected"), "true")
        self.assertTrue(editor.get_by_role("button", name="保存到素材库").is_disabled())
        editor.get_by_role("tab", name="本地图片").click()
        self.assertEqual(image.get_attribute("src"), before)
        self.assertEqual(note.input_value(), "观察记录")
        self.assertEqual(tag.get_attribute("aria-pressed"), "true")

        def fail_save(route: Route) -> None:
            if route.request.method == "POST" and route.request.post_data_json.get("action") == "collect_image":
                route.fulfill(status=500, json={"error": "暂时无法写入"})
            else:
                route.continue_()

        save = editor.get_by_role("button", name="保存到素材库")
        page.route("**/api/materials", fail_save)
        try:
            save.click()
            editor.get_by_role("status").get_by_text("保存失败 · 暂时无法写入").wait_for()
        finally:
            page.unroute("**/api/materials", fail_save)
        self.assertEqual(image.get_attribute("src"), before)
        self.assertEqual(note.input_value(), "观察记录")
        save.click()
        editor.wait_for(state="hidden")
        page.locator("#materials-detail img").wait_for(state="visible")
        with closing(sqlite3.connect(self.fixture.db)) as connection:
            rows = connection.execute("SELECT path FROM material_image_tags ORDER BY path").fetchall()
        self.assertEqual(rows, [("理论/异化",), ("调研/记录",)])

    def test_every_main_view_keeps_hidden_elements_off_screen(self) -> None:
        for label in ("文献检索", "文献库", "译本对照", "文献导入", "设置"):
            with self.subTest(view=label):
                self.navigate(label)
                self.page.wait_for_load_state("networkidle")
                self.assert_hidden_really_hidden(label)

    def test_switching_alignment_model_keeps_exactly_one_choice_and_persists(self) -> None:
        self.navigate("设置")
        self.page.get_by_role("tab", name="译本对齐", exact=True).click()
        radios = self.model_radios()
        radios.first.wait_for()
        self.wait_until(lambda: self.checked_models() == ["minilm-l12-v2"], "default model not selected")

        self.page.locator('input[name="alignment-embedding-model"][value="multilingual-e5-large"]').check()
        self.wait_until(lambda: self.saved_model() == "multilingual-e5-large", "model choice not saved")
        self.wait_until(lambda: not radios.first.is_disabled(), "radios stay disabled after saving")
        self.assertEqual(self.checked_models(), ["multilingual-e5-large"])
        self.assert_hidden_really_hidden("after model switch")

        # A rejected save must restore the previous choice, never leave both unchecked.
        def reject(route: Route) -> None:
            if route.request.method == "POST":
                route.fulfill(status=500, content_type="application/json",
                              body=json.dumps({"error": "模拟保存失败"}))
            else:
                route.continue_()

        self.page.route("**/api/preferences", reject)
        self.page.locator('input[name="alignment-embedding-model"][value="minilm-l12-v2"]').check()
        self.page.get_by_text("译本对齐模型保存失败").first.wait_for()
        self.wait_until(lambda: self.checked_models() == ["multilingual-e5-large"],
                        f"rejected save left {self.checked_models()} checked")
        self.page.unroute("**/api/preferences")
        self.assertEqual(self.saved_model(), "multilingual-e5-large")

    def test_model_pick_refused_while_preferences_load_keeps_the_stored_choice(self) -> None:
        # The Vue pilot defect: the controller refuses the pick without touching
        # the store, Vue sees no change, but the browser already unchecked the
        # old radio — leaving no model selected.  (docs/issues/vue-pilot-alignment-models.md)
        held: List[Route] = []

        def hold_reads(route: Route) -> None:
            if route.request.method == "GET":
                held.append(route)
            else:
                route.continue_()

        # Preferences load once at start-up; hold that read so the pick lands
        # while ``preferencesLoadPromise`` is pending.
        def release() -> None:
            while held:
                route = held.pop()
                try:
                    route.continue_()
                except Exception:  # the page may have dropped the request already
                    pass
            self.page.unroute("**/api/preferences")

        self.page.route("**/api/preferences", hold_reads)
        self.addCleanup(release)
        self.page.reload(wait_until="domcontentloaded")
        self.wait_until(lambda: bool(held), "start-up did not request preferences")
        self.navigate("设置")
        self.page.get_by_role("tab", name="译本对齐", exact=True).click()
        self.model_radios().first.wait_for()
        self.assertTrue(self.page.evaluate("() => !!settingsStore.preferencesLoadPromise"))
        self.wait_until(lambda: self.checked_models() == ["minilm-l12-v2"], "default model not selected")

        self.page.locator('input[name="alignment-embedding-model"][value="multilingual-e5-large"]').click()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.checked_models(), ["minilm-l12-v2"])

        release()
        self.page.wait_for_load_state("networkidle")
        self.assertEqual(self.saved_model(), "minilm-l12-v2")
        self.assertEqual(self.checked_models(), ["minilm-l12-v2"])

    def fake_alignment_jobs(self) -> dict:
        """Report the default model as installed and fake the job endpoints.

        Returns the controller dict: set ``done`` to finish the current job;
        ``started`` counts start requests.  Everything else hits the real backend.
        """

        job = {"done": False, "started": 0}

        def ready_models(route: Route) -> None:
            if route.request.method != "GET":
                route.continue_()
                return
            payload = route.fetch().json()
            for model in payload["models"]:
                if model["id"] == "minilm-l12-v2":
                    model.update(installed=True, state="installed")
            payload["compute"] = {"available": True, "provider": "builtin", "detail": ""}
            route.fulfill(json=payload)

        def start(route: Route) -> None:
            job["started"] += 1
            job["done"] = False
            route.fulfill(json={"ok": True, "job_id": f"browser-job-{job['started']}"})

        def status(route: Route) -> None:
            if job["done"]:
                route.fulfill(json={"ok": True})
            else:
                route.fulfill(status=202, json={"ok": True, "running": True, "progress": job.get("progress")})

        self.page.route("**/api/text-alignment/models", ready_models)
        self.page.route("**/api/text-alignments/start", start)
        self.page.route("**/api/text-alignments/status*", status)
        self.page.reload()
        self.page.wait_for_load_state("networkidle")
        self.navigate("译本对照")
        return job

    def test_alignment_progress_updates_and_clears_without_replacing_cancel(self) -> None:
        job = self.fake_alignment_jobs()
        line = self.pair_line(r"^English EPUB.*德文")
        line.get_by_role("button", name="生成对齐").click()
        cancel = line.get_by_role("button", name="取消")
        cancel.wait_for()
        cancel.focus()
        job["progress"] = {"stage": "embedding", "percent": 42, "eta_seconds": 120}
        line.get_by_text("文本计算 42%", exact=False).wait_for()
        self.assertIn("本阶段预计剩余约 2 分钟", line.inner_text())
        self.assertEqual(line.locator("progress").get_attribute("value"), "42")
        self.assertTrue(cancel.evaluate("node => node === document.activeElement"))
        job["progress"] = {"stage": "matching", "percent": 12, "eta_seconds": None}
        line.get_by_text("段落匹配 12%", exact=False).wait_for()
        self.assertIn("正在估算", line.inner_text())
        job["progress"] = {"stage": "saving", "percent": None, "eta_seconds": None}
        line.get_by_text("保存结果", exact=False).wait_for()
        self.assertEqual(line.locator("progress").count(), 0)
        job["done"] = True
        cancel.wait_for(state="detached")

    def test_running_alignment_disables_other_generate_actions_until_it_ends(self) -> None:
        job = self.fake_alignment_jobs()

        english_german = self.pair_line(r"^English EPUB.*德文")
        chinese_english = self.pair_line(r"^贺麟译本.*English EPUB")
        english_german.get_by_role("button", name="生成对齐").wait_for()
        self.assertTrue(english_german.get_by_role("button", name="生成对齐").is_enabled())

        english_german.get_by_role("button", name="生成对齐").click()
        english_german.get_by_role("button", name="取消").wait_for()
        self.assertTrue(chinese_english.get_by_role("button", name="生成对齐").is_disabled())
        for line in (english_german, chinese_english):
            buttons = line.get_by_role("button", name="正文范围")
            if buttons.count():
                self.assertTrue(buttons.first.is_disabled())
        self.assert_hidden_really_hidden("alignment running")

        job["done"] = True
        english_german.get_by_role("button", name="取消").wait_for(state="detached")
        self.wait_until(lambda: chinese_english.get_by_role("button", name="生成对齐").is_enabled(),
                        "generate stays disabled after the job ended")
        self.assertTrue(chinese_english.get_by_role("button", name="正文范围").is_enabled())
        self.assert_hidden_really_hidden("alignment finished")

    def test_batch_realign_runs_stale_pairs_one_by_one_and_reports_once(self) -> None:
        # Alignments computed with another model are stale for the active one.
        for target in ("pdf-zh", "epub-en"):
            generate_alignment(self.fixture.db, "work-one", "pdf-de", target,
                               embedding_model_id="multilingual-e5-large")
        job = self.fake_alignment_jobs()
        notice = self.page.locator(".tw-notice")
        notice.filter(has_text="2 组对齐需重新生成").wait_for()

        notice.get_by_role("button", name="全部重新对齐").click()
        self.page.get_by_role("button", name="开始重新对齐").click()
        notice.filter(has_text="正在重新对齐 1/2").wait_for()
        self.assertEqual(job["started"], 1)
        # While the queue runs, nothing else may start another job.
        self.assertEqual(self.page.get_by_role("button", name="生成对齐").count(),
                         self.page.locator("button:disabled", has_text="生成对齐").count())
        self.assertEqual(self.page.get_by_role("button", name=re.compile(r"^重新对齐 \d+ 组$")).count(), 0)
        self.assert_hidden_really_hidden("batch realign: first job")

        job["done"] = True
        notice.filter(has_text="正在重新对齐 2/2").wait_for()
        self.assertEqual(job["started"], 2)

        job["done"] = True
        self.page.get_by_text("已重新对齐 2 组").first.wait_for()
        notice.filter(has_text="正在重新对齐").wait_for(state="detached")
        self.assertEqual(job["started"], 2)
        self.assert_hidden_really_hidden("batch realign: finished")

    def test_reader_switching_books_shows_only_the_new_book(self) -> None:
        self.give_books_distinct_pages()
        german_pages = self.stored_page_labels("pdf-de")
        english_pages = self.stored_page_labels("epub-en")
        chinese_pages = self.stored_page_labels("pdf-zh")
        # Fixture sanity: each book's page wording differs from the others'.
        self.assertEqual(german_pages, ["引用页码：38"])
        self.assertEqual(english_pages, ["第 27 页", "第 28 页"])
        self.assertTrue(set(chinese_pages).isdisjoint(german_pages + english_pages))

        self.navigate("译本对照")
        versions = self.page.locator(".tw-btn.link", has_text="阅读")
        versions.first.wait_for()
        versions.first.click()  # German base version
        self.page.wait_for_url(re.compile(r"/reader\?source=pdf-de"))
        self.wait_until(lambda: any("Der Geist" in text for text in self.reader_texts()), "German text missing")
        self.assertEqual(self.page.locator("#mef-reader-title").inner_text(), "Phänomenologie des Geistes")
        self.assertEqual(self.reader_page_labels(), german_pages)
        self.assertEqual(self.page.locator(".sidebar").evaluate("node => node.offsetWidth"), 64)
        self.assert_hidden_really_hidden("reader: German")

        self.page.get_by_role("button", name="左栏版本").click()
        self.page.locator('[data-reader-target="epub-en"]').click()
        self.page.wait_for_url(re.compile(r"/reader\?source=epub-en"))
        self.wait_until(
            lambda: (texts := self.reader_texts()) != []
            and all("Der Geist" not in text for text in texts)
            and any("Spirit is actual" in text for text in texts),
            f"reader still shows stale text: {self.reader_texts()}",
        )
        self.assertEqual(self.page.locator("#mef-reader-title").inner_text(), "Phenomenology of Spirit")
        self.assertIn("English EPUB", self.page.get_by_role("button", name="左栏版本").inner_text())
        self.assertEqual(self.reader_page_labels(), english_pages)
        self.assert_hidden_really_hidden("reader: English after switch")

        self.page.locator(".mef-reader-back").click()
        self.page.wait_for_url(re.compile(r"/$"))
        self.page.locator(".tw-work-title").wait_for()
        self.assertEqual(self.page.locator(".mef-reader-source-pane:visible").count(), 0)
        self.assertGreater(self.page.locator(".sidebar").evaluate("node => node.offsetWidth"), 64)

        versions.nth(1).click()  # Chinese translation, reopened from the works page
        self.page.wait_for_url(re.compile(r"/reader\?source=pdf-zh"))
        self.wait_until(
            lambda: (texts := self.reader_texts()) != []
            and all("Spirit is actual" not in text for text in texts)
            and all("Der Geist" not in text for text in texts),
            f"reopened reader shows another book: {self.reader_texts()}",
        )
        self.assertEqual(self.page.locator("#mef-reader-title").inner_text(), "精神现象学")
        self.assertEqual(self.reader_page_labels(), chinese_pages)
        self.assert_hidden_really_hidden("reader: reopened Chinese")


if __name__ == "__main__":
    unittest.main()
