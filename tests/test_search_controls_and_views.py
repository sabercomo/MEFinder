from __future__ import annotations

import re
import unittest
from pathlib import Path

from src.me_finder.web import HTML


WEB_SOURCE = "\n".join(
    Path(f"src/me_finder/{name}").read_text(encoding="utf-8")
    for name in ("web.py", "web_runtime.py", "import_assembly.py", "settings_assembly.py", "http_routes.py", "web_http.py", "upload_import_controller.py")
)
ORCHESTRATOR_SOURCE = Path(
    "src/me_finder/application/import_orchestrator.py"
).read_text(encoding="utf-8")
PARSER_EXECUTOR_SOURCE = Path(
    "src/me_finder/application/import_parser_executor.py"
).read_text(encoding="utf-8")
DOCUMENT_IMPORT_COORDINATOR_SOURCE = Path(
    "src/me_finder/application/document_import_coordinator.py"
).read_text(encoding="utf-8")
IMPORT_JOB_CONTROLLER_SOURCE = Path(
    "src/me_finder/import_job_controller.py"
).read_text(encoding="utf-8")
DOCUMENT_QUERY_SOURCE = Path(
    "src/me_finder/application/document_query_service.py"
).read_text(encoding="utf-8")
PARSER_SETTINGS_CONTROLLER_SOURCE = Path(
    "src/me_finder/parser_settings_controller.py"
).read_text(encoding="utf-8")
METADATA_COORDINATOR_SOURCE = Path(
    "src/me_finder/application/bibliographic_metadata_coordinator.py"
).read_text(encoding="utf-8")
SEARCH_SERVICE_SOURCE = Path(
    "src/me_finder/application/search_service.py"
).read_text(encoding="utf-8")


class SearchControlsAndViewsTests(unittest.TestCase):
    def test_search_detail_is_flush_without_outer_card_frame(self):
        for selector in ("results-detail-pane", "detail-card", "detail-scroll", "detail-actions"):
            rules = re.findall(r"\." + selector + r"\s*\{([^}]*)\}", HTML)
            self.assertTrue(rules, selector)
            for rule in rules:
                self.assertNotIn("border-radius:", rule, selector)
                if selector == "results-detail-pane":
                    self.assertNotIn("padding:", rule)
                if selector == "detail-card":
                    self.assertNotIn("border:", rule)

    def test_edition_alignment_model_download_shows_determinate_progress(self) -> None:
        self.assertIn("<span>译本对齐</span>", HTML)
        self.assertIn(">译本对齐模型</span>", HTML)
        self.assertIn('aria-label="译本对齐模型"', HTML)
        self.assertNotIn("<span>文本对齐</span>", HTML)
        self.assertIn("alignmentModelDownloadProgress(model)", HTML)
        self.assertIn("progress.setAttribute('aria-valuenow'", HTML)
        self.assertIn("transfer.ratio * 100", HTML)

    def test_search_controls_share_one_row_without_native_source_or_limit_selects(self) -> None:
        self.assertIn('class="search-controls-row"', HTML)
        self.assertIn('id="query" class="search-box" placeholder="搜索引文"', HTML)
        self.assertNotIn('placeholder="输入中文引文…"', HTML)
        self.assertIn('id="source-type-control"', HTML)
        self.assertIn('data-source="word"', HTML)
        self.assertIn('data-source="epub"', HTML)
        self.assertNotIn('>Word / EPUB</button>', HTML)
        self.assertIn('id="document-select"', HTML)
        self.assertIn('id="limit-select"', HTML)
        self.assertNotIn('id="filter-source"', HTML)
        self.assertNotIn('id="filter-limit"', HTML)
        self.assertIn('data-value="200"', HTML)
        self.assertIn('data-value="all"', HTML)
        self.assertIn("searchStore.limit = limit === 'all'", HTML)

    def test_search_surfaces_missing_document_group_scope(self) -> None:
        self.assertIn("if (!resp.ok || data.error) throw new Error", HTML)
        self.assertIn(
            "if (searchStore.groupId && !libraryStore.documentGroups.some(function(g) { return g.document_group_id === searchStore.groupId; }))",
            HTML,
        )
        self.assertRegex(
            HTML,
            r"searchStore\.groupId = '';\s+updateSearchDocumentLabel\(\);",
        )

    def test_primary_search_and_library_dropdowns_use_application_menus(self) -> None:
        self.assertIn('id="library-sort-field-select"', HTML)
        # 排序方向合并成一个可点按钮（升/降切换），不再是独立下拉。
        self.assertIn('id="library-sort-dir"', HTML)
        self.assertIn('data-action="templateClick039"', HTML)
        self.assertIn("function toggleLibrarySortDirection()", HTML)
        self.assertIn("function setLibrarySortOption(event, control, value)", HTML)
        self.assertIn("'source_type'", HTML)
        self.assertIn("function librarySortProjection(source)", HTML)
        self.assertIn("localStorage.setItem('meFinderLibrarySortField'", HTML)
        self.assertIn("choices.id = 'citation-style-control'", HTML)
        self.assertIn('segment-style-select', HTML)

    def test_search_detail_context_is_compact_expandable_and_actions_are_docked(self) -> None:
        self.assertIn("const DETAIL_CONTEXT_PREVIEW_CHARS = 180", HTML)
        self.assertIn("const characters = Array.from(String(text || ''))", HTML)
        self.assertIn("characters.slice(-DETAIL_CONTEXT_PREVIEW_CHARS)", HTML)
        self.assertIn("characters.slice(0, DETAIL_CONTEXT_PREVIEW_CHARS)", HTML)
        self.assertIn("var label = side === 'before' ? '上文' : '下文'", HTML)
        self.assertIn("searchNode('button', 'detail-context-toggle'", HTML)
        self.assertIn("toggle.setAttribute('aria-expanded', 'false')", HTML)
        self.assertIn("toggle.dataset.characterTruncated = truncated ? 'true' : 'false'", HTML)
        self.assertIn("toggle.hidden = !truncated", HTML)
        self.assertIn("function refreshDetailContextToggles(panel)", HTML)
        self.assertIn("preview.scrollHeight > preview.clientHeight + 1", HTML)
        self.assertIn("function observeDetailContextLayout(panel)", HTML)
        self.assertIn("new ResizeObserver(function()", HTML)
        self.assertIn("detailContextResizeObserver.observe(detailScroll)", HTML)
        self.assertIn("function toggleDetailContext(button)", HTML)
        self.assertIn("preview.hidden = expanded", HTML)
        self.assertIn("full.hidden = !expanded", HTML)
        self.assertRegex(
            HTML,
            r"\.detail-context-preview\s*\{[^}]*-webkit-line-clamp:\s*4",
        )

        detail_start = HTML.index("function showDetail(item)")
        detail_end = HTML.index("function showEmptyDetail()", detail_start)
        detail_source = HTML[detail_start:detail_end]
        self.assertLess(
            detail_source.index("card.appendChild(scroll)"),
            detail_source.index("card.appendChild(actions)"),
        )
        self.assertIn("panel.querySelector('.detail-scroll')", detail_source)
        self.assertNotIn("document.querySelector('.results-detail-pane')", detail_source)
        self.assertRegex(HTML, r"\.detail-scroll\s*\{[^}]*overflow-y:\s*auto")
        self.assertRegex(HTML, r"\.detail-actions\s*\{[^}]*flex:\s*0 0 auto")
        self.assertRegex(
            HTML,
            r"\.detail-actions\s*\{[^}]*padding:\s*16px 28px 24px[^}]*gap:\s*8px",
        )
        self.assertNotRegex(HTML, r"\.detail-actions\s*\{[^}]*position:\s*sticky")
        self.assertRegex(HTML, r"\.detail-card\s*\{[^}]*overflow:\s*visible")
        primary_open_action = "detailAction('打开原文', 'openSearchSource', true)"
        self.assertIn(primary_open_action, detail_source)
        self.assertIn("format.id = 'detail-format-control'", detail_source)
        self.assertIn("trigger.setAttribute('aria-label', '选择出处格式')", detail_source)
        self.assertIn("trigger.setAttribute('aria-haspopup', 'menu')", detail_source)
        self.assertIn("formatMenu.setAttribute('role', 'menu')", detail_source)
        format_control = detail_source.index("format.id = 'detail-format-control'")
        copy_action = detail_source.index("detailAction('复制出处', 'copySelectedCitation')")
        structured_action = detail_source.index("detailAction('查看结构化文本', 'openSelectedStructuredReader')")
        open_action = detail_source.index(primary_open_action)
        self.assertLess(format_control, copy_action)
        self.assertLess(copy_action, structured_action)
        self.assertLess(structured_action, open_action)
        self.assertIn("choices.id = 'citation-style-control'", detail_source)
        self.assertIn("citationStyleMenuNode()", detail_source)
        self.assertNotIn('id="detail-copy-control"', detail_source)
        self.assertNotIn("复制原文", detail_source)
        self.assertNotIn("复制原文与出处", detail_source)
        self.assertNotIn('id="detail-more-control"', detail_source)
        self.assertNotIn('aria-label="更多操作" title="更多操作"', detail_source)
        self.assertNotIn("补全书目信息", detail_source)
        self.assertIn("function logicalPageSideLabel(side, precision)", HTML)
        self.assertIn(
            "detailPageRow(pageDetail, '双开位置', logicalPageSideLabel(item.logical_page_side, item.spread_hit_precision))",
            detail_source,
        )
        self.assertNotIn("function runSearchDetailAction(event, action)", HTML)
        self.assertNotIn("if (action === 'copy-original')", HTML)
        self.assertNotIn("if (action === 'copy-citation')", HTML)
        self.assertNotIn("if (action === 'copy-combined')", HTML)
        self.assertNotIn("function copySelectedOriginal()", HTML)
        self.assertNotIn("function copySelectedOriginalAndCitation()", HTML)
        self.assertIn("function copySelectedCitation()", HTML)
        self.assertIn("copyText(citationForItem(item));", HTML)
        self.assertIn("if (label) label.textContent = citationStyleDisplayLabel(citationStyle);", HTML)
        self.assertIn("function openSelectedStructuredReader()", HTML)
        self.assertIn("async function openSource(sourceId, page)", HTML)
        self.assertIn("async function openMetadataForSource(sourceId)", HTML)
        self.assertIn(".detail-format-trigger", HTML)
        self.assertIn(".detail-format-menu", HTML)
        actions_css = re.search(r"\.detail-actions\s*\{([^}]*)\}", HTML)
        self.assertIsNotNone(actions_css)
        self.assertNotIn("box-shadow", actions_css.group(1))

        keydown_start = HTML.index("document.addEventListener('keydown', function(e)")
        keydown_end = HTML.index("/* ═══ Helpers ═══ */", keydown_start)
        keydown_source = HTML[keydown_start:keydown_end]
        self.assertIn("isSearchShortcutInteractiveTarget(e.target)", keydown_source)
        self.assertIn("e.target.id !== 'query'", keydown_source)
        self.assertIn("'button, input, textarea, select, summary, a[href]", HTML)

    def test_narrow_search_layout_opens_one_detail_with_a_list_return(self) -> None:
        self.assertIn("selectResult(0, false)", HTML)
        self.assertIn("function selectResult(index, openNarrowDetail)", HTML)
        self.assertIn("if (openNarrowDetail !== false) showSearchResultDetail();", HTML)
        self.assertIn("function showSearchResultDetail()", HTML)
        self.assertIn("area.classList.add('is-detail-open')", HTML)
        self.assertIn("function showSearchResultsList()", HTML)
        self.assertIn("area.classList.remove('is-detail-open')", HTML)
        self.assertIn("detailAction('', 'showSearchResultsList')", HTML)
        self.assertIn("返回结果列表", HTML)
        self.assertIn("@media (max-width: 959px)", HTML)
        self.assertIn(".results-area.is-detail-open > .results-list-pane { display: none; }", HTML)
        self.assertRegex(
            HTML,
            r"\.results-area\.is-detail-open\s*>\s*\.results-detail-pane\s*\{[^}]*display:\s*block",
        )
        self.assertRegex(HTML, r"\.detail-mobile-toolbar\s*\{\s*display:\s*none")

        row_start = HTML.index("function resultRowNode(item, index)")
        row_end = HTML.index("function searchResultsArea()", row_start)
        row_source = HTML[row_start:row_end]
        self.assertLess(row_source.index("result-score"), row_source.index("result-match-type"))
        self.assertLess(row_source.index("result-match-type"), row_source.index("result-title"))

    def test_dynamic_search_handlers_are_registered(self) -> None:
        actions = (
            "selectSearchScopeAll", "selectSearchGroup", "selectSearchDocument",
            "selectSearchResult", "togglePageDetail", "showSearchResultsList",
            "selectCitationStyle", "copySelectedCitation",
            "openSelectedStructuredReader", "openSearchSource",
        )
        for action in actions:
            with self.subTest(action=action):
                self.assertRegex(HTML, rf"MEFinderActions\.register(?:Inline)?\('{action}'")
        self.assertIn("global.openSource = openSource;", HTML)

    def test_search_detail_warns_before_incomplete_citation_copy(self) -> None:
        detail_start = HTML.index("function showDetail(item)")
        detail_end = HTML.index("function showEmptyDetail()", detail_start)
        detail_source = HTML[detail_start:detail_end]
        self.assertIn("citationAvailabilityNode(item)", detail_source)
        self.assertLess(
            detail_source.index("citationAvailabilityNode(item)"),
            detail_source.index("var body = searchNode('div', 'detail-body')"),
        )

        availability_start = HTML.index("function citationAvailabilityNode(item)")
        availability_end = HTML.index("function updateDetailCitationAvailability()", availability_start)
        availability_source = HTML[availability_start:availability_end]
        self.assertIn("citationIsComplete(item)", availability_source)
        self.assertNotIn("_status']", availability_source)
        self.assertIn("出处信息不完整", availability_source)
        self.assertIn("暂不可生成完整引文；仍可查看正文和打开原文。", availability_source)
        self.assertIn("status.setAttribute('role', 'status')", availability_source)
        self.assertIn("status.hidden = citationIsComplete(item)", HTML)
        self.assertIn("updateDetailCitationAvailability();", HTML)
        self.assertIn(".detail-citation-status[hidden] { display: none !important; }", HTML)

        self.assertIn("if (!citationIsComplete(item)) { showCitationMetadataError(item); return; }", HTML)
        self.assertEqual(
            HTML.count("if (!citationIsComplete(item)) { showCitationMetadataError(item); return; }"),
            1,
        )
        self.assertIn("return formats[citationStyle] || formats.chinese || formats.gb || item.copy_text || '';", HTML)

    def test_library_filters_by_language_alongside_file_type(self) -> None:
        # 语言与文件类型是筛选弹层里的两组分面（不再是平铺分段控件）。
        self.assertIn('id="filter-opts-lang"', HTML)
        self.assertIn('id="filter-opts-type"', HTML)
        self.assertIn("else if (kind === 'lang') libraryStore.languageFilter = value;", HTML)
        self.assertIn("libraryLanguageCode(s) === libraryStore.languageFilter", HTML)
        self.assertIn("libraryLanguageFacetOptions(scopeSources, libraryStore.defaultLanguage)", HTML)

    def test_library_filters_by_document_type(self) -> None:
        self.assertIn('id="filter-opts-doctype"', HTML)
        self.assertIn("{v:'book', label:'著作'", HTML)
        self.assertIn("{v:'journal_article', label:'期刊论文'", HTML)
        self.assertIn("{v:'thesis', label:'学位论文'", HTML)
        self.assertLess(
            HTML.index("{v:'journal_article', label:'期刊论文'"),
            HTML.index("{v:'thesis', label:'学位论文'"),
        )
        self.assertIn("if (kind === 'doctype') libraryStore.documentTypeFilter = value;", HTML)
        self.assertIn("function libraryDocType(source)", HTML)
        self.assertIn("libraryDocType(s) === libraryStore.documentTypeFilter", HTML)

    def test_library_filter_lives_in_one_button_before_the_toolbar(self) -> None:
        # 三个筛选收进一个「筛选」按钮，位于视图切换/排序之前（Notion / Linear 范式）。
        filter_btn = HTML.index('id="library-filter"')
        view_switch = HTML.index('class="view-switch"', filter_btn)
        self.assertLess(filter_btn, view_switch)
        # 弹层分面按 文献类型 → 语言 → 文件 排列。
        pop = HTML[filter_btn:view_switch]
        self.assertLess(pop.index('id="filter-opts-doctype"'), pop.index('id="filter-opts-lang"'))
        self.assertLess(pop.index('id="filter-opts-lang"'), pop.index('id="filter-opts-type"'))

    def test_registered_pdf_can_be_resubmitted_to_mineru_from_the_drawer(self) -> None:
        self.assertIn('"/api/mineru-reparse"', WEB_SOURCE)
        self.assertNotIn("原生文本，本地解析即可，无需 MinerU OCR", WEB_SOURCE)
        self.assertIn("force_mineru=True,", IMPORT_JOB_CONTROLLER_SOURCE)
        self.assertIn(
            'display_file_name=str(record.get("file_name") or "")',
            IMPORT_JOB_CONTROLLER_SOURCE,
        )
        self.assertIn("self._source_record(source_file_id)", IMPORT_JOB_CONTROLLER_SOURCE)
        self.assertIn(
            "self._imports.active_job_for_source(source_file_id)",
            IMPORT_JOB_CONTROLLER_SOURCE,
        )
        self.assertIn(
            "self._imports.start_import_job(",
            IMPORT_JOB_CONTROLLER_SOURCE,
        )
        self.assertIn("function submitMineruReparse(sourceId)", HTML)
        self.assertNotIn("function pollMineruReparse(sourceId, jobId)", HTML)
        self.assertIn("importStore.queue.push(queueItem)", HTML)
        self.assertIn("navigateTo('import')", HTML)
        self.assertIn("global.MEFinder.importJobs.reparse(sourceId, source)", HTML)
        self.assertIn("queue.scrollIntoView({behavior: 'smooth', block: 'start'})", HTML)
        self.assertIn("MinerU 在线解析", HTML)
        self.assertIn("重新 OCR", HTML)
        self.assertNotIn("src.pdf_profile.detected_pdf_type !== 'native_text'", HTML)
        self.assertIn("将把这份 PDF 上传到 MinerU 在线服务重新解析", HTML)

    def test_import_page_progressively_reveals_local_mineru_mode(self) -> None:
        # 三种常用方式常驻；只有用户主动启用本地部署后才显示第四种方式。
        self.assertIn('name="pdf-parse-mode"', HTML)
        self.assertIn('value="auto" checked', HTML)
        self.assertIn('value="mineru"', HTML)
        self.assertIn('id="mineru-local-parse-option" hidden', HTML)
        self.assertIn('value="mineru-local"', HTML)
        self.assertIn('value="vision"', HTML)
        self.assertIn("function selectedPdfParseMode()", HTML)
        self.assertIn("function setPdfParseMode(mode)", HTML)
        self.assertIn("pdf_parse_mode: mode", HTML)
        self.assertIn("settingsStore.currentPdfParseMode = normalizePdfParseMode(data.pdf_parse_mode)", HTML)
        self.assertIn('data-action-change="templateChange056"', HTML)
        self.assertIn(
            "['auto','mineru','mineru-local','vision','general-local-model','paddleocr-local']", HTML
        )
        self.assertIn("syncMineruLocalImportOption(!!config.enabled)", HTML)
        self.assertIn("option.hidden = !enabled", HTML)
        self.assertIn(".pdf-parse-option[hidden] { display: none; }", HTML)
        self.assertIn("if (!enabled && input && input.checked)", HTML)
        self.assertIn(
            "if (!parserStore.mineruConfigLoaded) "
            "global.MEFinder.parserRuntime.loadMineruConfig()",
            HTML,
        )
        self.assertIn("parse_mode: q.parseMode || 'auto'", HTML)
        self.assertIn("parseMode: !isPackage && ext === '.pdf' ? pdfParseMode : null", HTML)
        self.assertIn("/api/import-upload/start", HTML)
        self.assertIn("q.file.slice(offset, end)", HTML)
        self.assertIn('accept=".pdf,.docx,.epub,.mefinder,.mefinder.zip"', HTML)
        self.assertIn("['.pdf', '.docx', '.epub']", HTML)
        self.assertIn("import_kind: importKind || 'document'", HTML)
        self.assertNotIn("companion_upload_id", HTML)
        self.assertNotIn("'parsed_result'", HTML)
        self.assertIn("pdf_parse_mode: selectedPdfParseMode()", HTML)
        self.assertIn("vision_provider_id: selectedVisionProviderId()", HTML)
        self.assertIn('request.headers.get("X-PDF-Parse-Mode", "auto")', WEB_SOURCE)
        self.assertIn('payload.get("pdf_parse_mode", "auto")', WEB_SOURCE)
        self.assertIn('"mineru-local"', DOCUMENT_IMPORT_COORDINATOR_SOURCE)
        self.assertIn('profile["mineru_local"] = True', DOCUMENT_IMPORT_COORDINATOR_SOURCE)
        self.assertIn(
            '"parse_route": parse_route',
            DOCUMENT_IMPORT_COORDINATOR_SOURCE,
        )
        parse_css_start = HTML.index("/* PDF 解析方式：")
        parse_css_end = HTML.index(".import-vision-select", parse_css_start)
        parse_css = HTML[parse_css_start:parse_css_end]
        self.assertNotIn("grid-template-columns: repeat(3", parse_css)
        self.assertIn(".pdf-parse-mode {\n  display: flex;\n  flex-direction: column;", HTML)
        self.assertIn(".pdf-parse-option-vision .pdf-parse-card", HTML)
        self.assertIn(".import-vision-select[hidden] { display: none; }", HTML)
        self.assertIn("container.hidden = providers.length === 0;", HTML)
        self.assertIn(".pdf-parse-option strong { color: var(--text-primary); font-size: 14px;", HTML)

    def test_directory_batch_import_is_bounded_and_isolates_pdf_index_writes(self) -> None:
        self.assertIn("ImportTaskQueue(worker_count=2)", WEB_SOURCE)
        self.assertIn("def start_native_import_batch(", ORCHESTRATOR_SOURCE)
        self.assertIn("def start_remote_import_batch(", ORCHESTRATOR_SOURCE)
        self.assertIn("def index_registered_pdf(", ORCHESTRATOR_SOURCE)
        self.assertIn("self._index_runtime.replace_source(", ORCHESTRATOR_SOURCE)
        self.assertIn(
            "self.fail_import_at_index(job_id, exc, parsed=True)",
            ORCHESTRATOR_SOURCE,
        )
        self.assertIn(
            "native_pdf_job_ids = self._jobs.start_native_import_batch(",
            DOCUMENT_IMPORT_COORDINATOR_SOURCE,
        )
        self.assertIn(
            "word_job_ids = self._jobs.start_native_import_batch(word_items)",
            DOCUMENT_IMPORT_COORDINATOR_SOURCE,
        )
        self.assertIn(
            "remote_job_ids = self._jobs.start_remote_import_batch(",
            DOCUMENT_IMPORT_COORDINATOR_SOURCE,
        )
        self.assertNotIn("for raw in raw_paths[:50]", WEB_SOURCE)
        self.assertIn("一次最多批量导入 50 个文件，请分批选择。", WEB_SOURCE)
        self.assertIn("const SCAN_IMPORT_BATCH_LIMIT = 50", HTML)
        self.assertIn("groups.ready.concat(groups.ocr)", HTML)
        self.assertIn("autoSelectable.slice(0, SCAN_IMPORT_BATCH_LIMIT)", HTML)
        self.assertIn("section('需 OCR 的新文件', groups.ocr, true, autoSelected)", HTML)
        self.assertIn("function handleScanCheckChange(input)", HTML)
        self.assertIn("checked > SCAN_IMPORT_BATCH_LIMIT", HTML)
        self.assertIn("function setupScanResultDragSelection()", HTML)
        self.assertIn("targetChecked: !input.checked", HTML)
        # marquee 建框收尾抽入共用 begin/endDragSelectionMarquee 后，类名经调用点传入。
        self.assertIn("beginDragSelectionMarquee(state, results, 'scan-selection-marquee', event)", HTML)
        self.assertIn("checkedCount < SCAN_IMPORT_BATCH_LIMIT", HTML)
        self.assertIn("setupScanResultDragSelection();", HTML)
        self.assertIn("下一批 ' + nextBatchCount + ' 个已自动勾选", HTML)
        self.assertIn("个未导入：", HTML)
        self.assertIn("if (submittedPaths.has(entry.path)) entry.status = 'processing'", HTML)
        # 扫描结果的拖动框选与文献库共用同一套内容坐标/边缘滚动实现，
        # 否则一次同样只能选中屏幕里放得下的那几行。
        self.assertIn("function scanScrollContainer()", HTML)
        self.assertIn("function updateScanDragSelection()", HTML)
        self.assertIn("}, dragSelectionAnchor(scroller, event));", HTML)
        self.assertIn("runDragSelectionAutoScroll(state, updateScanDragSelection);", HTML)
        self.assertIn("dragSelectionHits(item, box, state.scroller)", HTML)
        self.assertNotIn(
            "var hit = !!box && rect.right >= left && rect.left <= right "
            "&& rect.bottom >= top && rect.top <= bottom;",
            HTML,
        )
        self.assertNotIn("failed.forEach(function(err) { console.warn('import-local failed:', err.path, err.error); });\n    await runDirectoryScan();", HTML)

    def test_explicit_save_settings_show_unsaved_hint(self) -> None:
        """C-02：需显式保存的设置区块（MinerU 服务地址 / 弹窗配置）改动或确认后生效。"""

        self.assertIn("function markSettingsSectionDirty(hintId)", HTML)
        self.assertIn("有未保存的修改，记得点保存", HTML)
        self.assertIn("mineruStatus.textContent = '有未保存的修改'", HTML)
        self.assertIn("vision-save-provider", HTML)
        self.assertIn("mineru-account-save", HTML)

    def test_parse_modes_sit_above_dropzone_with_progressive_failure_recovery(self) -> None:
        """恢复 0.3.8 层级，并只在失败后渐进显示视觉 API 恢复区。"""

        self.assertNotIn('class="import-intro">', HTML)
        drop = HTML.index('id="drop-zone"')
        modes = HTML.index('class="pdf-parse-section"')
        scan = HTML.index('id="scan-section"')
        queue = HTML.index('id="import-queue"')
        self.assertLess(modes, drop)
        self.assertLess(drop, scan)
        self.assertLess(scan, queue)
        self.assertIn("padding: 36px 32px;", HTML)
        self.assertIn("height: 36px; padding: 0 12px", HTML)
        self.assertIn('id="import-recovery-panel" hidden', HTML)
        self.assertIn('id="import-recovery-provider"', HTML)
        self.assertIn("function importQueueNeedsRecoverySelector()", HTML)
        self.assertIn("panel.hidden = !shouldShow", HTML)
        self.assertIn("q.status === 'error'", HTML)
        self.assertNotIn('class="pdf-parse-details"', HTML)
        # I-02：扫描只列出文件、不直接导入。
        self.assertIn("扫描后勾选要导入的文件，再点「导入所选」", HTML)

    def test_optional_vision_api_and_mineru_fallback_are_wired(self) -> None:
        chain_card = HTML.index('id="active-chain-card"')
        mineru_section = HTML.index('<span class="settings-section-title" id="mineru-block-title">MinerU 云解析</span>')
        vision_section = HTML.index('<span class="settings-section-title" id="custom-api-block-title">模型服务商</span>')
        self.assertLess(chain_card, mineru_section)
        self.assertLess(mineru_section, vision_section)
        self.assertIn('id="import-vision-provider"', HTML)
        self.assertIn('id="import-vision-provider-options"', HTML)
        self.assertIn("vision-auto-fallback", HTML)
        self.assertIn("function loadVisionProviders()", HTML)
        self.assertIn("function renderActiveChain()", HTML)
        self.assertIn("function retryImportWithVision(id)", HTML)
        self.assertIn("function visionRetryProviderFor(q)", HTML)
        self.assertIn("var retryProvider = visionRetryProviderFor(q);", HTML)
        self.assertIn("function filterImportVisionProviders(value)", HTML)
        self.assertIn("function importVisionSearchKeydown(event)", HTML)
        self.assertIn("function positionImportVisionMenu()", HTML)
        self.assertIn("providers.length > 8", HTML)
        self.assertIn("max-height: min(360px, calc(100vh - 24px))", HTML)
        self.assertIn("position: fixed", HTML)
        self.assertIn("q.mineruFailed = !!data.mineru_failed;", HTML)
        self.assertIn("mineruFailed: !!job.mineru_failed", HTML)
        render_start = HTML.index("function renderVisionProviders()")
        render_end = HTML.index("async function loadVisionProviders()", render_start)
        self.assertIn("global.MEFinder.imports?.renderQueue?.();", HTML[render_start:render_end])
        self.assertIn("fetch('/api/import-retry'", HTML)
        self.assertIn('"X-Vision-Provider-ID"', WEB_SOURCE)
        self.assertIn('"/api/vision-providers"', WEB_SOURCE)
        self.assertIn(
            'summary.get("auto_fallback_from_mineru")', PARSER_EXECUTOR_SOURCE
        )
        self.assertIn(
            "can_retry_with_provider=bool(fallback)", PARSER_EXECUTOR_SOURCE
        )
        self.assertIn(
            "fallback = providers[0] if providers else None",
            PARSER_EXECUTOR_SOURCE,
        )
        self.assertNotIn(
            'default_id = str(summary.get("default_provider_id") or "")',
            PARSER_EXECUTOR_SOURCE,
        )

    def test_mineru_settings_support_independent_token_accounts(self) -> None:
        self.assertIn("mineru-token", HTML)
        self.assertIn('id="mineru-account-list"', HTML)
        self.assertIn("mineru-account-name", HTML)
        self.assertIn("mineru-expires-at", HTML)
        self.assertIn("default90DaysIso()", HTML)
        self.assertIn('id="api-config-modal"', HTML)
        self.assertNotIn('id="mineru-editor-card"', HTML)
        self.assertIn("mineru-account-row", HTML)
        self.assertIn("function openMineruAccountModal(", HTML)
        self.assertIn('id="mineru-add-account"', HTML)
        self.assertIn("addButton.hidden = false", HTML)
        self.assertIn("添加 MinerU 账号", HTML)
        self.assertIn("mineru-modal-test-pill", HTML)
        self.assertIn("mineru-account-cancel", HTML)
        self.assertIn("mineru-modal-delete", HTML)
        self.assertIn("mineru-remove-btn", HTML)
        self.assertNotIn('id="mineru-account-remove"', HTML)
        self.assertIn('id="parser-provider-list"', HTML)
        self.assertIn('id="parser-stat-books"', HTML)
        self.assertIn('data-target="statistics-settings"', HTML)
        self.assertIn("showSettingsCategory('statistics-settings')", HTML)
        api_nav = HTML.index('data-target="api-settings"')
        statistics_nav = HTML.index('data-target="statistics-settings"')
        citation_nav = HTML.index('data-target="citation-format-settings"')
        self.assertLess(api_nav, statistics_nav)
        self.assertLess(statistics_nav, citation_nav)
        api_start = HTML.index('id="api-settings" role="tabpanel"')
        statistics_start = HTML.index('id="statistics-settings"', api_start)
        citation_start = HTML.index('id="citation-format-settings"', statistics_start)
        self.assertNotIn('id="parser-provider-list"', HTML[api_start:statistics_start])
        self.assertIn('id="parser-provider-list"', HTML[statistics_start:citation_start])
        self.assertNotIn('id="mineru-access-key-id"', HTML)
        self.assertNotIn('id="mineru-secret-access-key"', HTML)
        self.assertIn("fetch('/api/mineru-accounts'", HTML)
        self.assertIn("fetch('/api/mineru-accounts/service'", HTML)
        self.assertIn("fetch('/api/mineru-accounts/test'", HTML)
        self.assertIn('id="mineru-local-settings"', HTML)
        self.assertIn(
            '<section class="mineru-local-settings" id="mineru-local-settings">',
            HTML,
        )
        self.assertIn('<strong>MinerU 本地部署</strong>', HTML)
        self.assertIn('<details class="mineru-local-advanced">', HTML)
        self.assertNotIn('<details class="mineru-local-advanced" open', HTML)
        self.assertNotIn('<details class="mineru-local-settings"', HTML)
        self.assertIn('高级：连接自部署服务', HTML)
        self.assertIn('MEFinder 托管运行时', HTML)
        self.assertIn('安装推荐配置', HTML)
        self.assertIn('VLM 高精度', HTML)
        self.assertIn("fetch('/api/mineru-local'", HTML)
        self.assertIn("fetch('/api/mineru-local/test'", HTML)
        self.assertIn("fetch('/api/mineru-local/component'", HTML)
        self.assertIn('id="local-ocr-settings"', HTML)
        self.assertIn('data-target="local-ocr-settings"', HTML)
        self.assertIn("fetch('/api/local-ocr'", HTML)
        self.assertIn("fetch('/api/local-ocr/test'", HTML)
        self.assertIn("managed.download_speed_bps", HTML)
        self.assertIn("managed.eta_seconds", HTML)
        self.assertIn("正在检测网速…", HTML)
        self.assertIn("'预计剩余约 '", HTML)
        lang_card = HTML[HTML.index('id="local-ocr-lang-card"'):HTML.index('id="local-layout-engine-card"')]
        self.assertIn("启用任一语种 OCR 后，「解析接口」会自动将其设为自动流程的第 2 步（本地优先）。", lang_card)
        self.assertIn("查看解析流程 →", lang_card)
        self.assertNotIn("自动导入保持「自动选择」即可", lang_card)
        local_ocr_loader = HTML[
            HTML.index("async function loadLocalOCRConfig()"):
            HTML.index("function localOCRPaths(fields)")
        ]
        self.assertIn("if (status && !parserStore.localOCRConfig)", local_ocr_loader)
        self.assertNotIn('id="local-ocr-save"', HTML)
        self.assertEqual(HTML.count('data-action-change="toggleLocalOCREngine"'), 2)
        self.assertEqual(HTML.count('data-action="saveLocalOCRPaths"'), 2)
        # MinerU / PaddleOCR 本地部署共享网格内保存行范式。
        self.assertEqual(
            HTML.count('class="settings-control settings-actions settings-save-row"'),
            2,
        )
        # 通用本地模型设置页已并入「模型服务商」的本机网格，不再单独占卡内保存条。
        local_settings = HTML[
            HTML.index('id="local-ocr-settings"'):
            HTML.index('id="statistics-settings"')
        ]
        self.assertNotIn('id="general-model-settings"', local_settings)
        self.assertNotIn('id="general-model-save"', HTML)
        self.assertIn(".settings-save-row > .action-btn.primary", HTML)
        self.assertIn(".settings-editor-actions > .action-btn.primary", HTML)
        self.assertIn('"/api/local-ocr"', WEB_SOURCE)
        self.assertIn('"/api/local-ocr/test"', WEB_SOURCE)
        self.assertIn("global.MEFinder.imports.pollJob(item.id)", HTML)
        self.assertIn('切换到本地部署', HTML)
        self.assertIn("fetch('/api/parser-statistics'", HTML)
        self.assertIn("async function loadParserStatistics()", HTML)
        self.assertIn("不是官网用量或计费数据", HTML)
        self.assertIn("按解析服务", HTML)
        self.assertIn(
            "def migrate_legacy_mineru_account(self)",
            PARSER_SETTINGS_CONTROLLER_SOURCE,
        )
        self.assertIn(
            "parser_settings_controller.migrate_legacy_mineru_account()",
            WEB_SOURCE,
        )
        self.assertNotIn("access_key_id: document.getElementById", HTML)
        self.assertNotIn("secret_access_key: document.getElementById", HTML)

    def test_api_settings_collapse_and_fallback_uses_one_auto_saving_switch(self) -> None:
        self.assertIn('id="api-settings" role="tabpanel"', HTML)
        self.assertIn('data-target="api-settings"', HTML)
        self.assertIn("showSettingsCategory('api-settings')", HTML)
        self.assertIn('id="active-chain-card"', HTML)
        self.assertIn('id="mineru-api-settings"', HTML)
        self.assertIn('id="vision-api-settings"', HTML)
        self.assertNotIn('data-target="mineru-api-settings"', HTML)
        self.assertNotIn('data-target="vision-api-settings"', HTML)
        self.assertIn("function showSettingsCategory(sectionId)", HTML)
        self.assertIn("'自动解析流程与用途'", HTML)
        self.assertIn("function renderActiveChain()", HTML)
        self.assertIn('id="consumer-pop-root"', HTML)
        self.assertIn("actionChange: 'toggleHeroFallback'", HTML)
        self.assertIn("function setVisionAutoFallback(enabled)", HTML)
        self.assertNotIn('id="vision-default-provider"', HTML)
        self.assertNotIn('class="vision-default-select-wrap"', HTML)
        self.assertNotIn("function saveVisionPolicy()", HTML)
        self.assertNotIn("保存切换设置", HTML)
        policy_start = HTML.index("async function setVisionAutoFallback(enabled)")
        policy_end = HTML.index("/* ═══ Import ═══ */", policy_start)
        policy_script = HTML[policy_start:policy_end]
        self.assertNotIn("default_provider_id", policy_script)
        self.assertIn("if (toggle) toggle.disabled = true;", policy_script)
        self.assertIn("toggle.checked = previous;", policy_script)

    def test_vision_models_can_be_discovered_or_entered_manually(self) -> None:
        self.assertIn("id: 'vision-model-refresh'", HTML)
        self.assertIn("function buildPickList(cfg)", HTML)
        # 目录是设置页的一部分，「添加服务商」只跳到页内搜索。
        self.assertIn('id="addSheet" aria-labelledby="catalog-title"', HTML)
        self.assertNotIn('id="catalog-backdrop"', HTML)
        self.assertIn("openCatalog: focusProviderCatalog", HTML)
        # 0.6.9 模型池：候选模型以勾选芯片呈现，可筛选、全选并手动补充模型 ID。
        self.assertIn("'models-filter'", HTML)
        self.assertIn("'mchip pick'", HTML)
        self.assertIn("'全部提供'", HTML)
        self.assertIn("'添加模型 ID'", HTML)
        self.assertNotIn("id: 'vision-model'", HTML)
        self.assertNotIn("id: 'vision-model-pop'", HTML)
        self.assertNotIn("id: 'vision-text-options'", HTML)
        self.assertNotIn("id: 'vision-fetch-text'", HTML)
        self.assertNotIn("data: {modelRole: 'vision'}", HTML)
        self.assertNotIn("data: {modelRole: 'translation'}", HTML)
        self.assertNotIn("id: 'role-vision-enabled'", HTML)
        self.assertNotIn("id: 'role-translation-enabled'", HTML)
        self.assertNotIn('id="use-vision"', HTML)
        self.assertNotIn('id="use-translation"', HTML)
        self.assertNotIn('id="vision-provider-enabled"', HTML)
        self.assertNotIn('id="mineru-account-enabled"', HTML)
        self.assertIn("fetch('/api/vision-providers/models'", HTML)
        self.assertIn('"/api/vision-providers/models"', WEB_SOURCE)
        self.assertIn(
            "manual_entry_allowed", PARSER_SETTINGS_CONTROLLER_SOURCE
        )
        # 模型列表不做能力分组/徽章：硬编码清单追不上模型换代，只会误导。
        self.assertNotIn("visionModelCapability", HTML)
        self.assertNotIn("visionModelPriority", HTML)
        self.assertNotIn("visionModelBadgeHTML", HTML)
        self.assertNotIn("capability_label", HTML)
        self.assertNotIn("OCR 专用", HTML)
        self.assertNotIn("支持图片", HTML)
        self.assertNotIn("不支持图片", HTML)
        self.assertNotIn("待确认 · 请测试", HTML)

        brand_start = HTML.index("var VISION_BRAND_RULES = [")
        brand_end = HTML.index("];", brand_start)
        brand_rules = HTML[brand_start:brand_end]
        # DeepSeek 现已支持视觉：排在通义千问、Kimi 之后、智谱 GLM 之前，不再标「不支持」。
        self.assertGreater(
            brand_rules.index("{re: /deepseek/i"),
            brand_rules.index("{re: /moonshot/i"),
        )
        self.assertLess(
            brand_rules.index("{re: /deepseek/i"),
            brand_rules.index("{re: /bigmodel|zhipu/i"),
        )
        self.assertIn("base: 'https://api.deepseek.com'}", brand_rules)
        self.assertNotIn("unsupported", brand_rules)
        self.assertNotIn("vision-model-badge", HTML)
        self.assertNotIn("通义千问、DeepSeek 等视觉模型", HTML)

    def test_backup_export_import_is_wired(self) -> None:
        self.assertIn('id="backup-settings"', HTML)
        self.assertIn('data-target="backup-settings"', HTML)
        self.assertIn(
            "showSettingsCategory('backup-settings')",
            HTML,
        )
        self.assertIn('data-action="templateClick169"', HTML)
        self.assertIn('id="backup-import-choose"', HTML)
        self.assertNotIn('id="backup-import-path"', HTML)
        self.assertIn("function exportBackup()", HTML)
        self.assertIn("function chooseDesktopExportDirectory()", HTML)
        self.assertIn("desktopShell !== 'macos' && desktopShell !== 'win32'", HTML)
        self.assertIn("fetch('/api/export-directory/choose'", HTML)
        self.assertIn("payload.output_dir = outputDirectory", HTML)
        self.assertIn("function importBackup()", HTML)
        self.assertIn('<small id="backup-export-hint">', HTML)
        self.assertIn("备份包含素材库中的图片、页码、书目和偏好。源文献需单独备份", HTML)
        self.assertIn("fetch('/api/backup/export'", HTML)
        self.assertIn("fetch('/api/backup/import/choose'", HTML)
        self.assertIn("fetch('/api/backup/import'", HTML)
        self.assertIn('"/api/backup/export"', WEB_SOURCE)
        self.assertIn('"/api/backup/import/choose"', WEB_SOURCE)
        self.assertIn('"/api/backup/import"', WEB_SOURCE)
        # backup_service is imported by the composition root; tolerate any
        # single-line or parenthesized import formatting.
        self.assertIn("from .backup_service import", WEB_SOURCE)
        self.assertIn("restore_backup", WEB_SOURCE)
        self.assertIn("write_backup", WEB_SOURCE)

    def test_document_transfer_setting_controls_export_payload(self) -> None:
        self.assertIn('data-target="document-transfer-settings"', HTML)
        self.assertIn('id="document-transfer-settings"', HTML)
        self.assertIn('value="data_only"', HTML)
        self.assertIn('value="with_pdf"', HTML)
        self.assertIn("function setDocumentExportMode(mode)", HTML)
        self.assertIn(
            "include_source_pdf: settingsStore.currentDocumentExportMode === 'with_pdf'",
            HTML,
        )

    def test_every_top_level_settings_section_is_a_switchable_panel(self) -> None:
        settings_start = HTML.index('<div class="settings-page-content">')
        settings_end = HTML.index('</div><!-- /main-area -->', settings_start)
        settings_html = HTML[settings_start:settings_end]
        sections = re.findall(
            r'<section class="([^"]+)" id="([^"]+)" role="tabpanel">',
            settings_html,
        )
        expected_ids = {
            "appearance-card",
            "pdf-reader-settings",
            "text-alignment-settings",
            "zotero-settings",
            "software-update-settings",
            "data-location-settings",
            "api-settings",
            "local-ocr-settings",
            "statistics-settings",
            "citation-format-settings",
            "bib-completion-settings",
            "backup-settings",
            "document-transfer-settings",
        }
        self.assertEqual({section_id for _, section_id in sections}, expected_ids)
        for classes, section_id in sections:
            self.assertIn("settings-section", classes)
            self.assertIn(f'data-target="{section_id}"', settings_html)
            self.assertRegex(settings_html, rf'data-target="{section_id}" data-action="templateClick\d+"')

    def test_batch_metadata_detection_is_wired(self) -> None:
        self.assertIn('id="batch-metadata-btn"', HTML)
        self.assertIn("function runBatchMetadataDetection()", HTML)
        self.assertIn("fetch('/api/bibliographic-metadata/batch-detect'", HTML)
        self.assertIn('"/api/bibliographic-metadata/batch-detect"', WEB_SOURCE)
        self.assertIn(
            "self._queries.batch_metadata_candidates(",
            METADATA_COORDINATOR_SOURCE,
        )
        self.assertIn(
            "def batch_metadata_candidates(", DOCUMENT_QUERY_SOURCE
        )
        self.assertIn('if source == "manual":', DOCUMENT_QUERY_SOURCE)
        self.assertIn("batchmeta-", METADATA_COORDINATOR_SOURCE)

    def test_online_metadata_auto_match_threshold_defaults_to_90_percent(self) -> None:
        self.assertIn("const ONLINE_METADATA_AUTO_MATCH_THRESHOLD_DEFAULT = 0.90;", HTML)
        self.assertIn("function automaticBatchCandidateIndex(candidates)", HTML)
        self.assertIn("score >= onlineMetadataAutoMatchThreshold", HTML)
        self.assertIn("var automaticIndex = automaticBatchCandidateIndex(candidates);", HTML)
        self.assertNotIn(
            "candidates.length === 1 && candidates[0].match && candidates[0].match.level === 'high'",
            HTML,
        )

    def test_online_auto_match_threshold_has_its_own_settings_category(self) -> None:
        self.assertIn('data-target="bib-completion-settings"', HTML)
        self.assertIn('id="bib-completion-settings"', HTML)
        self.assertIn('id="online-auto-match-range"', HTML)
        self.assertIn("setOnlineAutoMatchThreshold(this.value)", HTML)
        self.assertIn("function loadOnlineAutoMatchThreshold()", HTML)
        # 匹配门槛属于“书目补全”，不能塞进“引文格式”一级菜单
        bib_at = HTML.index('data-target="bib-completion-settings"')
        citation_at = HTML.index('data-target="citation-format-settings"')
        self.assertNotEqual(bib_at, citation_at)

    def test_online_auto_match_slider_does_not_dispatch_synthetic_input(self) -> None:
        """程序性回填绝不能 dispatch 合成 input（0.5.4 起每轮启动递归写偏好 80+ 次）。

        inline oninput 会把合成事件当用户输入再进 setOnlineAutoMatchThreshold，
        它又调 syncOnlineAutoMatchControl，形成 persistDisplayPreference 风暴；
        且值未变化时不得写偏好。
        """

        sync_at = HTML.index("function syncOnlineAutoMatchControl()")
        sync_body = HTML[sync_at:HTML.index("function automaticBatchCandidateIndex", sync_at)]
        self.assertNotIn("dispatchEvent", sync_body)
        self.assertIn("--range-fill", sync_body)
        set_at = HTML.index("function setOnlineAutoMatchThreshold(pct)")
        set_body = HTML[set_at:sync_at]
        self.assertIn(
            "Math.round(onlineMetadataAutoMatchThreshold * 100) === value", set_body
        )

    def test_citation_format_preferences_filter_the_result_dropdown(self) -> None:
        api_at = HTML.index('data-target="api-settings"')
        citation_at = HTML.index('data-target="citation-format-settings"')
        appearance_at = HTML.index('data-target="appearance-card"')
        self.assertLess(api_at, citation_at)
        self.assertLess(citation_at, appearance_at)
        self.assertIn("const DEFAULT_CITATION_STYLES = ['chinese', 'gb'];", HTML)
        self.assertIn("meFinderEnabledCitationStylesV1", HTML)
        self.assertIn("loadLocalCitationStyles() || DEFAULT_CITATION_STYLES.slice()", HTML)
        self.assertIn("saveLocalCitationStyles(enabledCitationStyles)", HTML)
        self.assertIn("body: JSON.stringify({citation_style: citationStyle})", HTML)
        self.assertIn("function citationStyleMenuNode()", HTML)
        self.assertIn("function setCitationStyleEnabled(style, checked)", HTML)
        for style in ("chinese", "gb", "chicago", "apa", "mla"):
            self.assertIn(f'name="citation-format" value="{style}"', HTML)
        self.assertIn("body: JSON.stringify({citation_styles: enabledCitationStyles})", HTML)

    def test_directory_scan_ui_and_endpoints_are_wired(self) -> None:
        self.assertIn('id="scan-section"', HTML)
        self.assertIn('id="scan-dir-list"', HTML)
        self.assertIn('id="scan-dir-input"', HTML)
        self.assertIn("function runDirectoryScan()", HTML)
        self.assertIn("function addScanDirectoryPaths(values)", HTML)
        self.assertIn("data.folders", HTML)
        self.assertIn("function importSelectedScanned()", HTML)
        self.assertIn("fetch('/api/scan-directories')", HTML)
        self.assertIn("fetch('/api/import-local'", HTML)
        self.assertIn("导入会将文件复制到应用语料目录，原文件留在原处", HTML)
        self.assertIn("可一次扫描多个文件夹", HTML)
        self.assertIn("目录数量上限", HTML)
        self.assertNotIn("消耗 MinerU 配额", HTML)
        self.assertIn('"/api/scan-directories"', WEB_SOURCE)
        self.assertIn('"/api/import-local"', WEB_SOURCE)
        self.assertIn(
            "不在已配置的文献目录内",
            DOCUMENT_IMPORT_COORDINATOR_SOURCE,
        )

    def test_drawer_file_info_collapses_and_editor_is_type_aware(self) -> None:
        self.assertIn("collapse.id = 'drawer-file-info'", HTML)
        self.assertIn("function toggleDrawerSection(event, sectionId)", HTML)
        self.assertIn("libraryNode('div', 'drawer-collapse-body')", HTML)
        self.assertIn("types.id = 'bib-doctype-control'", HTML)
        for label in ("著作", "期刊论文", "学位论文"):
            self.assertIn(label, HTML)
        self.assertNotIn("typeButton('book','图书')", HTML)
        self.assertNotIn("typeButton('translated_book','译著')", HTML)
        self.assertIn("function bibliographicEditorNode(src)", HTML)
        self.assertIn("docType === 'journal_article' || docType === 'thesis'", HTML)
        self.assertIn("function setBibliographicType(sourceId, docType)", HTML)
        self.assertIn("'出版刊物'", HTML)
        self.assertIn("'卷次'", HTML)
        self.assertIn("'期号'", HTML)
        self.assertIn("'页码（起止页）'", HTML)
        self.assertIn("var translator = value('translator', 'translator');", HTML)
        self.assertIn("editorDocType === 'journal_article' || editorDocType === 'thesis'", HTML)
        self.assertIn("['author','title','journal_name','publish_year','issue']", HTML)
        self.assertIn("['author','title','publisher','publish_year']", HTML)
        self.assertIn("['publisher','publisher','学校'", HTML)
        self.assertIn("docType === 'thesis' && field === 'publisher' ? '学校'", HTML)

    def test_import_runs_bibliographic_recognition_and_missing_markers_ignore_isbn(self) -> None:
        self.assertIn('phase="metadata_recognition"', ORCHESTRATOR_SOURCE)
        self.assertIn(
            "self._persist_metadata(source_file_id, metadata)",
            ORCHESTRATOR_SOURCE,
        )
        self.assertIn("if (field === 'isbn'", HTML)
        self.assertIn('bibliographic-missing', HTML)

    def test_document_scope_is_searchable_and_sent_to_backend(self) -> None:
        self.assertIn('id="document-filter-query"', HTML)
        self.assertIn('function renderSearchDocumentOptions()', HTML)
        self.assertIn('function selectSearchDocument(event, sourceId)', HTML)
        self.assertIn("fetch('/api/library?view=summary')", HTML)
        self.assertIn("searchStore.sourceFiles = data.items || []", HTML)
        self.assertNotIn("fetch('/api/sources')", HTML)
        self.assertIn("var bib = source.bibliographic || source.bibliographic_metadata || {}", HTML)
        self.assertIn('source_file_id: searchStore.documentId || null', HTML)
        self.assertIn('payload.get("source_file_id")', SEARCH_SERVICE_SOURCE)

    def test_library_has_persistent_list_and_card_views(self) -> None:
        self.assertIn('aria-label="文献库显示方式"', HTML)
        self.assertIn('id="library-view-list"', HTML)
        self.assertIn('id="library-view-grid"', HTML)
        self.assertIn("localStorage.setItem('meFinderLibraryView', libraryStore.viewMode)", HTML)
        self.assertIn('library-view-grid', HTML)
        self.assertIn("'library-card' : 'library-row') + ' library-entry'", HTML)

    def test_calibration_lives_inside_library_drawer_not_a_page(self) -> None:
        self.assertNotIn('id="page-calibration"', HTML)
        self.assertNotIn('aria-label="页码校准显示方式"', HTML)
        self.assertNotIn("meFinderCalibrationView", HTML)
        self.assertIn('id="library-drawer-calibration"', HTML)
        self.assertIn("persistDisplayPreference('library_view', libraryStore.viewMode)", HTML)


if __name__ == "__main__":
    unittest.main()
