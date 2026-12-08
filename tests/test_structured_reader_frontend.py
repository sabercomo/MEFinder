from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

from tests.reader_source import reader_js_source


ROOT = Path(__file__).resolve().parents[1]
READER_JS = reader_js_source()
READER_CSS = (ROOT / "src" / "me_finder" / "static" / "reader.css").read_text(
    encoding="utf-8"
)
def _read_split_source(subdir: str, suffix: str, fallback: str) -> str:
    """app.js / app.css 已按功能拆分到 static/js|css/，按文件名排序拼接还原。"""

    static_dir = ROOT / "src" / "me_finder" / "static"
    parts = sorted((static_dir / subdir).glob(f"*{suffix}"), key=lambda p: p.name)
    if parts:
        return "".join(path.read_text(encoding="utf-8") for path in parts)
    return (static_dir / fallback).read_text(encoding="utf-8")


APP_CSS = _read_split_source("css", ".css", "app.css")
APP_JS = _read_split_source("js", ".js", "app.js")
INDEX_HTML = (ROOT / "src" / "me_finder" / "templates" / "index.html").read_text(
    encoding="utf-8"
)


class StructuredReaderFrontendTests(unittest.TestCase):
    def test_reader_toolbar_orders_back_versions_follow_cite_and_more(self) -> None:
        # 单行工具栏：返回 · 左栏版本 ·（添加对照版本 | 交换 · 右栏版本 · 关闭对照）· 跟随滚动 · 复制引文 · ⋯
        self.assertIn(".mef-reader-toolbar", READER_CSS)
        order = [
            "toolbar.appendChild(back)",
            "toolbar.appendChild(leftPicker.wrap)",
            "toolbar.appendChild(addPicker.wrap)",
            "toolbar.appendChild(swap)",
            "toolbar.appendChild(rightPicker.wrap)",
            "toolbar.appendChild(closeCompare)",
            "toolbar.appendChild(comparisonFollow)",
            "toolbar.appendChild(cite)",
            "toolbar.appendChild(morePicker.wrap)",
            "toolbar.appendChild(close)",
        ]
        positions = [READER_JS.index(marker) for marker in order]
        self.assertEqual(positions, sorted(positions))
        # 独立阅读窗口没有「返回」，只保留关闭窗口。
        self.assertIn("back.hidden = isReaderWindow", READER_JS)
        self.assertIn("close.hidden = !isReaderWindow", READER_JS)
        # 原「阅读 | 译本对照」分段切换不再存在，只保留添加 / 关闭对照这一套入口。
        self.assertNotIn("mef-reader-mode-seg", READER_JS)
        self.assertNotIn("open-comparison", READER_JS)
        self.assertIn("'添加对照版本'", READER_JS)

    def test_reader_dropdowns_are_listboxes_with_keyboard_support(self) -> None:
        self.assertIn("trigger.setAttribute('aria-haspopup', menuRole || 'listbox')", READER_JS)
        self.assertIn("menu.setAttribute('role', menuRole || 'listbox')", READER_JS)
        self.assertIn("item.setAttribute('role', options.role || 'option')", READER_JS)
        self.assertIn("aria-selected", READER_JS)
        keydown = READER_JS[READER_JS.index("function handleMenuKeydown(event)"):]
        keydown = keydown[:keydown.index("function renderToolbar()")]
        for key in ("'Escape'", "'ArrowDown'", "'ArrowUp'", "'Home'", "'End'", "'Tab'"):
            self.assertIn(key, keydown)
        self.assertIn("closeMenus(key)", keydown)
        self.assertIn("@media (prefers-reduced-motion: reduce)", READER_CSS)
        self.assertNotIn("transition: all", READER_CSS)
        self.assertIn("transform: scale(0.97)", READER_CSS)

    def test_unaligned_version_offers_generation_in_place(self) -> None:
        pending = READER_JS[READER_JS.index("function openPendingComparison(targetId, info)"):]
        pending = pending[:pending.index("function updateComparisonNotice()")]
        self.assertIn("'这两版尚未对齐'", pending)
        self.assertIn("'生成对齐'", pending)
        self.assertIn("关闭阅读器也会在后台继续", pending)
        self.assertIn("generateBlockedReason()", pending)
        # 左栏不跳走：只打开右栏的待生成面板。
        self.assertNotIn("openReader(", pending)
        self.assertIn("state.pendingCompareWith", READER_JS)

    def test_low_confidence_review_saves_one_to_many_or_no_counterpart(self) -> None:
        self.assertIn("correctionSaveEndpoint: '/api/text-alignments/corrections/save'", READER_JS)
        self.assertIn("correctionDeferEndpoint: '/api/text-alignments/corrections/defer'", READER_JS)
        self.assertIn("reviewCandidatesEndpoint: '/api/text-alignments/review-candidates'", READER_JS)
        review = READER_JS[READER_JS.index("async function openReviewPopover(trigger)"):]
        review = review[:review.index("\n  }\n") + len("\n  }\n")]
        for label in ("'保存校正'", "'译本无对应'", "'暂不处理'"):
            self.assertIn(label, review)
        self.assertIn("target_segment_ids: kind === 'none' ? [] : Array.from(checked)", review)
        self.assertIn("box.type = 'checkbox'", review)
        # 「!」不进入文本节点，引文偏移坐标系不受影响；暂不处理后变灰保留。
        self.assertIn("article.appendChild(flag)", READER_JS)
        self.assertIn("is-deferred", READER_JS)
        self.assertIn(".mef-reader-flag.is-deferred", READER_CSS)
        # 待检查口径只有后端一份：前端不再自己看 review_status / manual。
        flag_rule = READER_JS[READER_JS.index("function linkNeedsReview(link)"):]
        flag_rule = flag_rule[:flag_rule.index("function linkKey(link)")]
        self.assertIn("link.needs_review === true", flag_rule)
        self.assertNotIn("review_status", flag_rule)

    def test_reading_position_is_saved_per_work(self) -> None:
        self.assertIn("readingPositionEndpoint: '/api/translation-works/reading-position'", READER_JS)
        save = READER_JS[READER_JS.index("function saveReadingPositionNow()"):]
        save = save[:save.index("function scheduleReadingPositionSave()")]
        # 会话形状只有一份：位置、深链、交接窗口都从 currentReadingSession() 取。
        self.assertIn("var session = currentReadingSession();", save)
        self.assertIn("document_group_id: session.groupId", save)
        self.assertIn("right_source_file_id: session.compareWith || null", save)
        session = READER_JS[READER_JS.index("function currentReadingSession()"):]
        session = session[:session.index("function openInNewWindow()")]
        for field in ("sourceId:", "targetIndex:", "anchorId:", "groupId:", "compareWith:"):
            self.assertIn(field, session)
        close = READER_JS[READER_JS.index("function closeReader()"):]
        self.assertIn("var savedPosition = r.saveReadingPositionNow();", close)
        # 关闭时把刚写出的位置交回宿主，宿主不必再查一次、也不靠定时器等落库。
        self.assertIn("config.onOpenChange(false, savedPosition)", close)

    def test_reader_session_keeps_the_comparison_pane_across_reloads(self) -> None:
        # 右栏是会话的一部分：深链带上它，开关右栏时地址栏与服务端位置一起更新。
        self.assertIn("'off', 'h', 'q', 'c'", READER_JS)
        self.assertIn("if (compareWith) params.set('c', compareWith);", READER_JS)
        self.assertIn("compareWith: compareWith,", READER_JS)
        self.assertIn("state.lastHistoryCompare === compareWith", READER_JS)
        note = READER_JS[READER_JS.index("function noteReadingSessionChanged()"):]
        note = note[:note.index("function toggleComparisonFollow()")]
        self.assertIn("scheduleReaderDeepLink(", note)
        self.assertIn("scheduleReadingPositionSave();", note)
        self.assertIn("state.lastSession = Object.assign(currentReadingSession()", READER_JS)

    def test_reader_window_can_return_location_to_main_window(self) -> None:
        self.assertIn("global.pywebview.state.readerReturn = currentReadingSession()", READER_JS)
        self.assertIn("config.openInNewWindow(currentReadingSession())", READER_JS)
        self.assertIn("'在新窗口打开'", READER_JS)
        self.assertIn("'回到主窗口'", READER_JS)

    def test_comparison_default_target_remembers_last_choice_per_book(self) -> None:
        # 对照记忆按书保存，默认候选筛选后再恢复选择。
        self.assertIn("mef-reader-comparison-target:", READER_JS)
        self.assertIn("function rememberComparisonTarget(sourceId, targetId)", READER_JS)
        self.assertIn("function recallComparisonTarget(sourceId)", READER_JS)
        # 存取都要包 try/catch，隐私模式或禁用存储时静默回退。
        self.assertIn("global.localStorage.setItem(COMPARISON_TARGET_STORE_PREFIX", READER_JS)
        self.assertIn("global.localStorage.getItem(COMPARISON_TARGET_STORE_PREFIX", READER_JS)
        # 选定目标时写入记忆。
        show_start = READER_JS.index("function showComparison(")
        show_end = READER_JS.index("function closeComparison()", show_start)
        self.assertIn(
            "rememberComparisonTarget(state.sourceId, targetSourceId)",
            READER_JS[show_start:show_end],
        )
        # 在跨语言候选中恢复仍有效的记忆。
        render_start = READER_JS.index("function renderAlignmentActions()")
        render_end = READER_JS.index("async function loadAlignmentTargets(", render_start)
        render_body = READER_JS[render_start:render_end]
        self.assertIn("var remembered = recallComparisonTarget(state.sourceId)", render_body)
        self.assertIn("rememberedValid || String(defaultTargets[0].source_file_id", render_body)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_comparison_defaults_to_other_language_despite_same_language_memory(self) -> None:
        start = READER_JS.index("      var remembered = recallComparisonTarget(state.sourceId)")
        end = READER_JS.index("      state.defaultComparisonTarget = defaultTarget;", start)
        selection = READER_JS[start:end]
        script = """
const assert = require('assert');
function choose(language, targets, remembered, active='') {
  const state = {sourceId:'source', alignmentSourceLanguage:language,
    comparison:{open:!!active,targetSourceId:active}};
  const recallComparisonTarget = () => remembered;
""" + selection + """
  return defaultTarget;
}
const zh={source_file_id:'zh',language_code:'zh-Hans'};
const traditional={source_file_id:'traditional',language_code:'zh-Hant'};
const de={source_file_id:'de',language_code:'de'};
const en={source_file_id:'en',language_code:'en'};
assert.equal(choose('zh-Hans',[zh,de,en],'zh'),'de');
assert.equal(choose('zh-Hans',[zh,de,en],'en'),'en');
assert.equal(choose('zh-Hans',[traditional,de],'traditional'),'de');
assert.equal(choose('de',[de,zh],'de'),'zh');
assert.equal(choose('zh-Hans',[zh,de],'zh','zh'),'zh');
assert.equal(choose('zh-Hans',[zh],'zh'),'zh');
assert.equal(choose('und',[zh,de],'zh'),'zh');
"""
        result = subprocess.run([shutil.which("node"), "-e", script], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_two_hop_routed_comparison_offers_direct_alignment(self) -> None:
        # 间接关联（经基准换算）时说明条如实提示，并给「生成直接对齐」就地入口。
        notice = READER_JS[READER_JS.index("function updateComparisonNotice()"):]
        notice = notice[:notice.index("async function startComparisonAlignment(")]
        self.assertIn("target.via_source_file_id", notice)
        self.assertIn("'生成直接对齐'", notice)
        self.assertIn("换算，可能错位或漏段", notice)
        self.assertIn("readerBody.classList.toggle('is-indirect', !!viaId)", notice)
        self.assertIn("'对齐模型已更换，以下是旧结果'", notice)
        self.assertIn("function startComparisonAlignment(force)", READER_JS)
        self.assertIn("config.alignmentStartEndpoint", READER_JS)
        applied = READER_JS[READER_JS.index("async function applyAlignmentJobEnd(event)"):]
        applied = applied[:applied.index("  /* ── 新窗口")]
        self.assertIn("await r.loadAlignmentTargets(sourceId)", applied)
        self.assertIn("await r.loadWorkContext(sourceId)", applied)
        self.assertIn("state.elements.comparisonNotice.hidden = true", READER_JS)
        self.assertIn("state.alignmentGroupId = String(payload.document_group_id", READER_JS)
        # 两栏之间：直接对齐实线，间接关联虚线。
        self.assertIn(".mef-reader-body.is-indirect .mef-reader-comparison-pane { border-left: 1px dashed", READER_CSS)

    def test_reader_header_identifies_the_current_parsing_record(self) -> None:
        self.assertIn("eyebrow: eyebrow", READER_JS)
        self.assertIn("state.source.parser_label", READER_JS)
        # 解析记录（结构化文本 · MinerU）挪进 ⋯ 提示，不再占眉标；眉标固定「正在阅读」。
        self.assertIn("'结构化文本 · ' + state.source.parser_label", READER_JS)
        open_start = READER_JS.index("async function openReader(")
        open_end = READER_JS.index("function openForSearchResult(", open_start)
        self.assertIn("state.elements.eyebrow.textContent = '正在阅读'", READER_JS[open_start:open_end])

    def test_exposes_a_small_non_module_api_for_app_js(self) -> None:
        self.assertIn("global.MEFinderReader = Object.freeze", READER_JS)
        for method in (
            "open:",
            "openForSearchResult:",
            "close:",
            "goTo:",
            "configure:",
            "isOpen:",
        ):
            self.assertIn(method, READER_JS)
        self.assertIn("endpoint: '/api/document/pages'", READER_JS)
        self.assertIn("source_id:", READER_JS)
        self.assertIn("start:", READER_JS)
        self.assertIn("count:", READER_JS)

    def test_windowing_mounts_only_the_bounded_api_page_range(self) -> None:
        self.assertIn("function windowBounds(centerIndex)", READER_JS)
        self.assertIn("(config.radiusBatches * 2 + 1) * config.batchSize", READER_JS)
        self.assertIn("Math.min(100, count)", READER_JS)
        self.assertIn("state.items.clear()", READER_JS)
        self.assertIn("Array.from(state.items.keys())", READER_JS)
        self.assertIn("function trimMountedItems(mode)", READER_JS)
        self.assertIn("beforeSpacer", READER_JS)
        self.assertIn("afterSpacer", READER_JS)
        self.assertNotIn("for (index = 0; index < state.total;", READER_JS)
        self.assertNotIn("state.total - state.windowEnd", READER_JS)

    def test_current_page_and_window_boundaries_use_intersection_observers(self) -> None:
        self.assertGreaterEqual(READER_JS.count("new global.IntersectionObserver"), 2)
        self.assertIn("entry.intersectionRatio", READER_JS)
        self.assertIn("updateCurrentFromObserver()", READER_JS)
        self.assertIn("Math.abs(index - state.currentIndex)", READER_JS)
        self.assertIn("Math.abs(bestIndex - state.currentIndex)", READER_JS)
        self.assertIn("dataset.readerBoundary", READER_JS)
        self.assertIn("function scheduleScrollBoundaryCheck()", READER_JS)
        self.assertIn("viewport.scrollTop + viewport.clientHeight", READER_JS)
        self.assertNotIn("offsetTop", READER_JS)
        self.assertNotIn("getBoundingClientRect", READER_JS)
        self.assertNotIn("scroll-behavior: smooth", READER_CSS)
        render_start = READER_JS.index("function renderWindow(")
        render_end = READER_JS.index("\n  }\n", render_start) + len("\n  }\n")
        render_body = READER_JS[render_start:render_end]
        self.assertLess(
            render_body.index("r.positionSourceTarget(target)"),
            render_body.index("r.attachObservers(elements, beforeBoundary, afterBoundary)"),
        )
        self.assertNotIn("scrollIntoView", render_body)

    def test_search_hit_is_centered_and_seeds_the_first_comparison(self) -> None:
        position_start = READER_JS.index("function positionSourceTarget(target)")
        position_end = READER_JS.index("function responseItems(", position_start)
        position_body = READER_JS[position_start:position_end]
        self.assertIn("target.querySelector('mark') || target", position_body)
        self.assertIn("viewport.scrollTop", position_body)
        self.assertIn("viewport.scrollLeft = 0", position_body)
        self.assertNotIn("scrollIntoView", position_body)

        self.assertIn("function visibleSourceHighlightRange()", READER_JS)
        self.assertIn("state.resolvedHighlights.get(r.itemAnchor(item, index))", READER_JS)
        locate_start = READER_JS.index("async function locateInAlignedVersion")
        locate_end = READER_JS.index("\n  }\n", locate_start) + len("\n  }\n")
        locate_body = READER_JS[locate_start:locate_end]
        self.assertIn(
            "visibleSourceHighlightRange() || sourceCenterRange()",
            locate_body,
        )
        comparison_start = READER_JS.index("function showComparison(")
        comparison_end = READER_JS.index("function closeComparison()", comparison_start)
        comparison_body = READER_JS[comparison_start:comparison_end]
        self.assertNotIn("positionSourceTarget(", comparison_body)

    def test_home_and_end_jump_to_document_boundaries_without_blank_spacers(
        self,
    ) -> None:
        self.assertIn("function handleReaderNavigationKey(event)", READER_JS)
        self.assertIn("event.key === 'Home'", READER_JS)
        self.assertIn("goTo({targetIndex: 0})", READER_JS)
        self.assertIn("event.key === 'End'", READER_JS)
        self.assertIn("state.lastPosition !== null", READER_JS)
        self.assertIn("goTo({targetIndex: state.lastPosition})", READER_JS)
        self.assertNotIn("goTo({targetIndex: state.total - 1})", READER_JS)

    def test_deep_link_anchor_must_belong_to_the_loaded_source(self) -> None:
        self.assertIn("function responseContainsAnchor(", READER_JS)
        self.assertIn(
            "!responseContainsAnchor(items, responseStart, scrollAnchorId)",
            READER_JS,
        )
        self.assertIn("链接锚点不属于该文献或已失效", READER_JS)
        validation = READER_JS.index(
            "!responseContainsAnchor(items, responseStart, scrollAnchorId)"
        )
        mutation = READER_JS.index("state.total = r.clampInteger(", validation)
        self.assertLess(validation, mutation)

    def test_current_page_button_uses_backend_page_display_verbatim(self) -> None:
        self.assertIn("function backendPageDisplay(item)", READER_JS)
        self.assertIn("item.page_display.trim()", READER_JS)
        self.assertIn("var pageLabel = r.backendPageDisplay(item)", READER_JS)
        self.assertIn("state.elements.current.textContent = pageLabel", READER_JS)
        self.assertIn("dataset.readerAction = action", READER_JS)
        self.assertIn("'toggle-citation'", READER_JS)
        self.assertNotIn(
            "state.elements.current.textContent = 'PDF 第 '",
            READER_JS,
        )

    def test_page_citations_are_requested_from_backend_not_formatted_in_js(self) -> None:
        self.assertIn("citationEndpoint: '/api/document/citation'", READER_JS)
        self.assertIn("async function prefetchCitationRange(target)", READER_JS)
        self.assertIn("function copyCachedCitation(style)", READER_JS)
        self.assertIn("method: 'POST'", READER_JS)
        self.assertIn("'Content-Type': 'application/json'", READER_JS)
        for field in ("source_id:", "start_anchor_id:", "end_anchor_id:"):
            self.assertIn(field, READER_JS)
        request_start = READER_JS.index("async function prefetchCitationRange(target)")
        request_end = READER_JS.index("function copyCachedCitation(style)", request_start)
        request_body = READER_JS[request_start:request_end]
        self.assertNotIn("start_index:", request_body)
        self.assertNotIn("end_index:", request_body)
        self.assertNotIn("format:", request_body)
        self.assertIn("target.citationPayload = payload", request_body)
        self.assertIn("target.citationPayload.citation_formats", READER_JS)
        self.assertIn("formats[style]", READER_JS)
        self.assertIn("'chinese'", READER_JS)
        self.assertIn("'gb'", READER_JS)
        self.assertNotIn("function formatCitation", READER_JS)

    def test_clipboard_failure_has_a_local_fallback_and_clear_error(self) -> None:
        self.assertIn("global.navigator.clipboard.writeText", READER_JS)
        self.assertIn("document.createElement('textarea')", READER_JS)
        self.assertIn("document.execCommand('copy')", READER_JS)
        self.assertIn("无法写入剪贴板", READER_JS)
        self.assertIn(".mef-reader-clipboard-fallback", READER_CSS)

    def test_cross_item_selection_records_mounted_codepoint_boundaries(self) -> None:
        self.assertIn("function captureMountedSelection()", READER_JS)
        self.assertIn("selection.getRangeAt(0)", READER_JS)
        self.assertIn("document.createTreeWalker(", READER_JS)
        self.assertIn("NodeFilter.SHOW_TEXT", READER_JS)
        self.assertIn("closest('.mef-reader-item-text')", READER_JS)
        self.assertIn("state.elements.content.contains(startBody)", READER_JS)
        self.assertIn("state.elements.content.contains(endBody)", READER_JS)
        self.assertIn("utf16ToCodePointIndex(startItem.text_raw", READER_JS)
        self.assertIn("utf16ToCodePointIndex(endItem.text_raw", READER_JS)
        self.assertIn("startIndex: startIndex", READER_JS)
        self.assertIn("endIndex: endIndex", READER_JS)
        self.assertIn("state.citationRange = captured", READER_JS)
        self.assertIn("selectionBlocksWindowShift()", READER_JS)
        self.assertIn("选区端点必须都在当前已载入", READER_JS)
        self.assertIn(
            "if (state.open && state.selectionDragging) r.scheduleSelectionCapture()",
            READER_JS,
        )
        self.assertIn("state.citationRange = null", READER_JS)
        self.assertNotIn("load all pages for selection", READER_JS)

    def test_selection_can_locate_and_highlight_an_aligned_version(self) -> None:
        self.assertIn(
            "alignmentTargetsEndpoint: '/api/text-alignments/targets'",
            READER_JS,
        )
        self.assertIn(
            "alignmentLocateEndpoint: '/api/text-alignments/locate'",
            READER_JS,
        )
        self.assertIn("async function locateInAlignedVersion", READER_JS)
        for field in (
            "source_file_id:",
            "target_source_file_id:",
            "start_page_index:",
            "end_page_index:",
            "start_offset:",
            "end_offset:",
        ):
            self.assertIn(field, READER_JS)
        self.assertIn("pageMatchSpans: payload.page_match_spans", READER_JS)
        self.assertIn("'在' + alignmentTargetDisplayLabel(target) + '中定位'", READER_JS)
        self.assertIn("function alignmentTargetDisplayLabel(target)", READER_JS)
        self.assertIn(".mef-reader-alignment-action", READER_CSS)
        self.assertIn("'/api/text-alignments/start'", APP_JS)
        # 任务状态轮询只在 15-alignment-jobs.js 里一份；阅读器与作品页都只订阅，不自己查询。
        status_owners = sorted(
            path.name for path in (ROOT / "src" / "me_finder" / "static" / "js").glob("*.js")
            if "/api/text-alignments/status" in path.read_text(encoding="utf-8")
        )
        self.assertEqual(status_owners, ["15-alignment-jobs.js"])
        self.assertNotIn("/api/text-alignments/status", READER_JS)
        comparison_start = READER_JS.index("function renderComparisonWindow()")
        comparison_end = READER_JS.index("async function loadComparisonWindow", comparison_start)
        comparison_body = READER_JS[comparison_start:comparison_end]
        self.assertIn("target.querySelector('mark')", comparison_body)
        self.assertIn("viewport.scrollTop", comparison_body)
        self.assertIn("viewport.scrollLeft = 0", comparison_body)
        self.assertNotIn("scrollIntoView", comparison_body)

    def test_aligned_pdf_versions_can_read_side_by_side_by_segment(self) -> None:
        self.assertIn("function sourceCenterRange()", READER_JS)
        self.assertIn("caretPositionFromPoint", READER_JS)
        self.assertIn("function showComparison(payload, targetDisplayName)", READER_JS)
        self.assertIn("function scheduleComparisonFollow()", READER_JS)
        self.assertIn("function loadComparisonWindow", READER_JS)
        self.assertIn("'添加对照版本'", READER_JS)
        # 自动跟随从文字按钮改为开关（标签 + 轨道），状态用 is-active + aria-pressed 表达。
        self.assertIn("mef-reader-follow-switch", READER_JS)
        self.assertIn("跟随滚动", READER_JS)
        self.assertIn("dataset.readerComparison", READER_JS)
        self.assertIn("payload.previous_start", READER_JS)
        self.assertIn("payload.next_start", READER_JS)
        self.assertIn(".mef-reader-body.is-comparing", READER_CSS)
        self.assertIn(
            "grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);",
            READER_CSS,
        )
        self.assertNotIn("scrollTop / scrollHeight", READER_JS)

    def test_aligned_epub_uses_paragraph_spans_and_labels(self) -> None:
        highlight_start = READER_JS.index("function setComparisonHighlights(spans)")
        highlight_end = READER_JS.index("function comparisonItemAnchor(", highlight_start)
        highlight_body = READER_JS[highlight_start:highlight_end]
        for field in (
            "span.paragraph_id",
            "span.paragraph_char_start",
            "span.paragraph_char_end",
            "span.page_char_start",
            "span.page_char_end",
        ):
            self.assertIn(field, highlight_body)

        anchor_start = highlight_end
        anchor_end = READER_JS.index("function renderComparisonItem(", anchor_start)
        self.assertIn("item.paragraph_id", READER_JS[anchor_start:anchor_end])

        render_end = READER_JS.index("function updateComparisonControls(", anchor_end)
        render_body = READER_JS[anchor_end:render_end]
        self.assertIn("item.item_type === 'word_paragraph'", render_body)
        self.assertIn("'段落 ' + (absoluteIndex + 1)", render_body)
        self.assertIn("'本段无可显示文本'", render_body)

    def test_deep_link_uses_stable_anchors_and_validated_recovery_fields(self) -> None:
        self.assertIn("function parseReaderDeepLink(locationValue)", READER_JS)
        self.assertIn("pathname !== '/reader'", READER_JS)
        self.assertIn("var anchorId = String(params.get('page')", READER_JS)
        # Persisted Word anchors such as MEWJ-01-P000001 intentionally do not
        # share the source-01 prefix; source/anchor ownership is verified by
        # the backend rather than guessed from the string prefix.
        self.assertNotIn("anchorId.indexOf(sourceId + '-')", READER_JS)
        self.assertIn("(?:-PAGE-|-P)(\\d+)$", READER_JS)
        self.assertIn("/^[0-9a-f]{16}$/i", READER_JS)
        self.assertIn("codePointLength(rawQuote) > 50", READER_JS)
        self.assertIn("if (hashValue && !/^[0-9a-f]{16}$/i", READER_JS)
        self.assertIn("if (offsetValue && !offset)", READER_JS)
        self.assertIn("unknownParameter", READER_JS)
        self.assertIn(
            "preciseHighlightAvailable: spans.length ? true : undefined",
            READER_JS,
        )
        self.assertIn("params.getAll('source').length !== 1", READER_JS)
        self.assertIn("search.length > 1024", READER_JS)
        self.assertIn("page_text_hash: pageTextHash", READER_JS)
        self.assertIn("match_quote: matchQuote", READER_JS)
        self.assertIn("params.set('page', anchorId)", READER_JS)
        self.assertNotIn("params.set('page', String(index))", READER_JS)

    def test_each_citation_format_has_its_own_copy_gate(self) -> None:
        self.assertIn("function citationStyleCanCopy(target, style)", READER_JS)
        self.assertIn("formats[style + '_status'] === 'complete'", READER_JS)
        self.assertIn(
            "!citationStyleCanCopy(target, 'chinese')",
            READER_JS,
        )
        self.assertIn("!citationStyleCanCopy(target, 'gb')", READER_JS)
        self.assertIn("state.citationLoading = false;", READER_JS)

    def test_deep_link_history_updates_only_when_current_anchor_changes(self) -> None:
        self.assertIn("state.lastHistoryAnchor === anchorId", READER_JS)
        self.assertIn("function scheduleReaderDeepLink(item, index, anchorId)", READER_JS)
        self.assertIn("state.deepLinkTimer = global.setTimeout", READER_JS)
        self.assertIn("global.history.replaceState(", READER_JS)
        self.assertIn("state.lastHistoryAnchor = anchorId", READER_JS)
        self.assertIn("state.lastSession = Object.assign(currentReadingSession()", READER_JS)
        self.assertIn("function restoreReaderLocation()", READER_JS)
        self.assertIn("parseReaderDeepLink(global.location) || state.lastSession", READER_JS)
        self.assertIn("restore: r.restoreReaderLocation", READER_JS)
        self.assertIn("state.originalUrl || '/'", READER_JS)

    def test_each_item_has_an_independent_safe_dom_anchor(self) -> None:
        self.assertIn("article.id = 'mef-reader-anchor-'", READER_JS)
        self.assertIn("article.dataset.readerAnchor = anchorId", READER_JS)
        self.assertIn("item.anchor_id", READER_JS)
        self.assertIn("item.pdf_page_id", READER_JS)
        self.assertIn("item.paragraph_id", READER_JS)

    def test_empty_pdf_pages_render_an_explicit_placeholder(self) -> None:
        self.assertIn("if (item.is_empty || !text)", READER_JS)
        self.assertIn("'本页无文本层'", READER_JS)
        self.assertIn("body.classList.add('is-empty')", READER_JS)

    def test_codepoint_offsets_are_converted_before_utf16_slice(self) -> None:
        helper = re.search(
            r"function codePointToUtf16Index\(text, codePointOffset\) \{"
            r"(?P<body>.*?)\n  \}",
            READER_JS,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(helper)
        body = helper.group("body")
        self.assertIn("for (character of String(text || ''))", body)
        self.assertIn("utf16Index += character.length", body)
        self.assertIn("codePointsSeen += 1", body)
        # Every text slice is fed code-point→UTF-16 converted bounds, never raw
        # code-point offsets. The single slice in appendHighlightedText converts
        # both of its bounds.
        self.assertIn("codePointToUtf16Index(text, start)", READER_JS)
        self.assertIn("codePointToUtf16Index(text, end)", READER_JS)
        self.assertGreaterEqual(
            READER_JS.count("codePointToUtf16Index(text,"),
            2,
        )
        self.assertIn("offsetUnit === 'unicode_codepoint'", READER_JS)

    def test_highlighting_is_safe_and_does_not_inject_search_html(self) -> None:
        self.assertIn("document.createElement('mark')", READER_JS)
        # The slice is wrapped in a text node (never innerHTML), then the mark
        # adopts that node — HTML in the source text can never become markup.
        self.assertIn("var node = document.createTextNode(slice)", READER_JS)
        self.assertIn("mark.appendChild(node)", READER_JS)
        self.assertIn("document.createTextNode", READER_JS)
        self.assertNotIn(".innerHTML", READER_JS)
        self.assertIn("span.page_text_hash", READER_JS)
        self.assertIn("item.page_text_hash", READER_JS)
        self.assertIn("matchQuote: String(span.match_quote", READER_JS)
        self.assertIn("text.indexOf(quote, fromUtf16)", READER_JS)
        self.assertIn("utf16ToCodePointIndex", READER_JS)

    def test_hash_recovery_chooses_quote_nearest_the_saved_offset(self) -> None:
        self.assertIn(
            "function nearestQuoteRange(text, quote, savedCodePointStart)",
            READER_JS,
        )
        self.assertIn("text.indexOf(quote, fromUtf16)", READER_JS)
        self.assertIn("Math.abs(foundStart - savedCodePointStart)", READER_JS)
        self.assertIn("nearestQuoteRange(text, quote, range.start)", READER_JS)

    def test_cross_page_results_keep_every_page_span(self) -> None:
        self.assertIn("spans.forEach(function (span)", READER_JS)
        self.assertIn("state.highlights.get(anchorId).push", READER_JS)
        self.assertIn("pageMatchSpans: spans", READER_JS)
        self.assertNotIn("pageMatchSpans: [firstSpan]", READER_JS)

    def test_single_page_citation_is_prefetched_and_selection_caches_range(self) -> None:
        self.assertIn("citation_formats: item.citation_formats || {}", READER_JS)
        self.assertIn("page_range: {verified: item.page_verified === true}", READER_JS)
        self.assertIn("prefetchCitationRange(captured)", READER_JS)
        copy_start = READER_JS.index("function copyCachedCitation(style)")
        copy_end = READER_JS.index("\n  }\n", copy_start) + len("\n  }\n")
        self.assertNotIn("fetchFunction()", READER_JS[copy_start:copy_end])
        self.assertIn("writeClipboard(citation)", READER_JS[copy_start:copy_end])
        self.assertIn("formats.can_copy === true", READER_JS)

    def test_word_results_jump_to_and_highlight_the_matching_paragraph(self) -> None:
        self.assertIn("(sourceType === 'word' ? item.paragraph_id : '')", READER_JS)
        self.assertIn("paragraphId: item.paragraph_id", READER_JS)
        self.assertIn("matchStart: item.match_start", READER_JS)
        self.assertIn("matchEnd: item.match_end", READER_JS)
        self.assertIn("paragraphAnchor", READER_JS)
        self.assertIn("anchor_id: paragraphAnchor", READER_JS)
        self.assertIn("candidate != null", READER_JS)
        self.assertIn("candidate !== ''", READER_JS)
        self.assertIn("paragraphIndex: item.paragraph_index", READER_JS)
        self.assertIn("targetIndex: sourceType === 'word'", READER_JS)

    def test_legacy_doc_range_is_document_level_not_a_paragraph_page(self) -> None:
        self.assertIn("item.document_page_range", READER_JS)
        self.assertIn("item.page_source_type === 'toc_range_bound'", READER_JS)
        self.assertIn("item.page_source_type === 'unknown'", READER_JS)
        self.assertIn("'段落 ' + (absoluteIndex + 1)", READER_JS)
        self.assertIn("inferredPageContinuation", READER_JS)
        self.assertIn("!item.anchor_id", READER_JS)

    def test_fast_navigation_aborts_and_ignores_stale_requests(self) -> None:
        self.assertIn("state.abortController.abort()", READER_JS)
        self.assertIn("serial !== state.requestSerial", READER_JS)
        self.assertIn("error.name === 'AbortError'", READER_JS)

    def test_forward_pagination_uses_server_next_start_only_when_more_exists(self) -> None:
        self.assertIn("!state.hasMore || state.nextStart === null", READER_JS)
        self.assertIn("loadRange(state.nextStart, batchSize, 'forward'", READER_JS)
        self.assertIn("payload.next_start", READER_JS)

    def test_backward_pagination_uses_server_cursor_for_sparse_indices(self) -> None:
        self.assertIn("payload.previous_start", READER_JS)
        self.assertIn("state.previousStart === null", READER_JS)
        self.assertIn("loadRange(\n        state.previousStart,", READER_JS)
        self.assertNotIn("state.windowStart - batchSize", READER_JS)

    def test_old_indices_degrade_to_page_jump_with_an_explicit_notice(self) -> None:
        self.assertIn("options.precise_highlight_available === false", READER_JS)
        self.assertIn("此文献使用旧索引", READER_JS)
        self.assertIn("无法精确高亮", READER_JS)
        self.assertIn("重新导入后可启用精确定位", READER_JS)

    def test_styles_only_use_the_existing_theme_variable_family(self) -> None:
        self.assertIn(".mef-structured-reader", READER_CSS)
        self.assertIn("var(--surface-primary)", READER_CSS)
        self.assertIn("var(--text-primary)", READER_CSS)
        self.assertIn("var(--border-default)", READER_CSS)
        self.assertIn("var(--accent-fill)", READER_CSS)
        self.assertNotRegex(READER_CSS, r"#[0-9a-fA-F]{3,8}\b")
        reader_variables = set(re.findall(r"var\((--[\w-]+)", READER_CSS))
        app_variables = set(re.findall(r"(--[\w-]+)\s*:", APP_CSS))
        self.assertTrue(reader_variables)
        self.assertEqual(reader_variables - app_variables, set())

    def test_reader_styles_do_not_override_native_pdf_reader_settings(self) -> None:
        self.assertNotIn("pdf-reader-settings", READER_CSS)
        self.assertNotIn("desktop-pdf-settings", READER_CSS)
        self.assertNotIn("currentPdfOpenMode", READER_JS)

    def test_large_desktop_reader_increases_text_and_reading_measure(self) -> None:
        self.assertIn(
            "@media (min-width: 1500px) and (min-height: 800px)",
            READER_CSS,
        )
        self.assertIn("width: min(780px, calc(100% - 80px));", READER_CSS)
        self.assertIn("font-size: 19px; line-height: 1.85;", READER_CSS)
        # 常规阅读：18px 起，行距约 1.85，连续段落只在页码变化处标页码。
        self.assertRegex(READER_CSS, r"\.mef-reader-item-text \{[^}]*font-size: 18px;[^}]*line-height: 1.85;")
        self.assertIn(".mef-reader-item.is-continued .mef-reader-item-meta { display: none; }", READER_CSS)
        self.assertIn("function isPageContinuation(item, previousItem)", READER_JS)

    def test_reader_panel_is_contained_by_the_application_viewport(self) -> None:
        # 主窗口：阅读器占满内容区（不是大弹窗），侧栏由宿主收成图标栏。
        self.assertIn(".main-area { position: relative; }", READER_CSS)
        self.assertRegex(
            READER_CSS,
            r"\.mef-structured-reader \{[^}]*position: absolute;[^}]*inset: 0;[^}]*overflow: hidden;",
        )
        self.assertNotIn("mef-reader-backdrop", READER_JS)
        self.assertIn("document.querySelector('.main-area')", READER_JS)
        self.assertIn("config.onOpenChange(true)", READER_JS)
        self.assertIn("config.onOpenChange(false, savedPosition)", READER_JS)
        # 独立阅读窗口：占满整个窗口。
        self.assertIn('html[data-reader-window="true"] .mef-structured-reader { position: fixed; }', READER_CSS)
        self.assertRegex(
            READER_CSS,
            r"\.mef-reader-pane-header \{[^}]*flex-wrap: wrap;",
        )

    def test_search_detail_exposes_reader_without_replacing_open_original(self) -> None:
        self.assertIn("查看结构化文本", APP_JS)
        self.assertIn("function openSelectedStructuredReader()", APP_JS)
        self.assertIn("reader.openForSearchResult(item, {returnLabel: '检索结果'})", APP_JS)
        self.assertIn("function openSource(sourceId, page)", APP_JS)

    def test_reader_citation_error_and_missing_page_range_do_not_misreport(self) -> None:
        import json

        node = shutil.which("node")
        if not node:
            self.skipTest("node is required to execute reader citation helpers")
        script = r"""
const fs = require('fs');
const vm = require('vm');
const alerts = [];
const notices = [];
const makeEl = () => ({
  disabled: false,
  hidden: false,
  textContent: '',
  attrs: {},
  setAttribute(k, v) { this.attrs[k] = v; },
  querySelectorAll() { return []; },
});
const elements = {
  current: makeEl(),
  cite: makeEl(),
  citationBar: makeEl(),
  copyFootnote: makeEl(),
  copyGbt: makeEl(),
  clearSelection: makeEl(),
  tagSelection: makeEl(),
  alignmentActions: makeEl(),
  citationContext: makeEl(),
};
const state = {
  open: true,
  sourceId: 'S1',
  currentIndex: 0,
  items: new Map([[0, {text_raw: '正文', page_verified: true, citation_formats: {can_copy: false}}]]),
  citationLoading: false,
  citationMenuOpen: true,
  citationRange: null,
  citationRequestSerial: 0,
  selectionDragging: false,
  alignmentTargets: [],
  alignmentLoading: false,
  elements,
};
let nextFetch = async () => { throw new Error('服务暂时不可用'); };
const internal = {
  state,
  config: {citationEndpoint: '/api/document/citation'},
  itemAnchor: () => 'A0',
  codePointLength: s => Array.from(s).length,
  backendPageDisplay: () => '第 1 页',
  utf16ToCodePointIndex: (_s, i) => i,
  clampInteger: v => v,
  fetchFunction: () => (...args) => nextFetch(...args),
  setAlert: (msg, tone) => alerts.push({msg, tone}),
  notify: msg => notices.push(msg),
};
const ctx = {
  window: null,
  document: {},
  setTimeout: fn => { fn(); return 1; },
  __MEFinderReaderInternal: internal,
};
ctx.window = ctx;
const src = fs.readFileSync(process.argv[1], 'utf8');
vm.runInNewContext(src, ctx);

(async () => {
  // 1. Missing page_range with unverified citation_formats must report unverified page.
  state.citationRange = {
    startIndex: 0, endIndex: 0, startAnchorId: 'A0', endAnchorId: 'A0',
    startDisplay: '第 1 页', endDisplay: '第 1 页',
    citationPayload: {citation_formats: {page_verified: false, can_copy: false}},
  };
  internal.updateCitationControls();
  const missingRangeText = elements.citationContext.textContent;

  // 2. Prefetch failure must report real error message, not unverified page.
  state.citationRange = null;
  ctx.getSelection = () => ({
    isCollapsed: false,
    rangeCount: 1,
    toString: () => '正文',
    getRangeAt: () => ({
      startContainer: {nodeType: 1, closest: sel => sel === '.mef-reader-item-text' ? body : article},
      endContainer: {nodeType: 1, closest: sel => sel === '.mef-reader-item-text' ? body : article},
      startOffset: 0,
      endOffset: 2,
    }),
  });
  const article = {dataset: {readerIndex: '0'}};
  const body = {closest: () => article, contains: () => true};
  elements.content = {contains: () => true};
  ctx.document.createTreeWalker = () => ({nextNode: () => null});
  ctx.document.createRange = () => ({selectNodeContents(){}, setEnd(){}, toString: () => '正'});
  internal.scheduleSelectionCapture();
  await new Promise(resolve => setImmediate(resolve));
  const failedContext = elements.citationContext.textContent;
  await internal.copyCachedCitation('gb');
  const failedNotice = notices[notices.length - 1];
  console.log(JSON.stringify({missingRangeText, failedContext, failedNotice}));
})();
"""
        citation_js = Path(__file__).resolve().parents[1] / "src/me_finder/static/reader/10-citation.js"
        completed = subprocess.run(
            [node, "-e", script, str(citation_js)],
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(completed.stdout)
        self.assertIn("页码未验证", payload["missingRangeText"])
        self.assertNotIn("书目信息不完整", payload["missingRangeText"])
        self.assertIn("服务暂时不可用", payload["failedContext"])
        self.assertNotIn("页码未验证", payload["failedContext"])
        self.assertEqual(payload["failedNotice"], "服务暂时不可用")

    def test_accept_auto_mapping_and_metadata_save_refresh_existing_search(self) -> None:
        bib_js = (
            Path(__file__).resolve().parents[1]
            / "src/me_finder/static/js/40-bibliography.js"
        ).read_text(encoding="utf-8")
        for fn_name in ("async function acceptAutoMapping(", "async function saveBibliographicMetadata("):
            start = bib_js.index(fn_name)
            end = bib_js.index("\n  }", start)
            self.assertIn("refreshSearchForSource(sourceId)", bib_js[start:end], fn_name)


if __name__ == "__main__":
    unittest.main()
