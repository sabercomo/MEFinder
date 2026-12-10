"""前端纯逻辑的单元测试。

页码映射算术过去困在 updateCalPreview 的 DOM 读写里，无法单独测试。阶段 3 把它
逐位抽到 static/js/06-pure.js 的 calibrateCitationForIndex 后，这里用 node 执行该纯
函数，对照**独立手算**的期望值，第一次为这段核心算术建立回归覆盖。

node 不可用时整类跳过（与构建门禁一致：node 已是打包/语法检查的既有依赖）。
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PURE_JS = ROOT / "src" / "me_finder" / "static" / "js" / "06-pure.js"
NODE = shutil.which("node")

# node 侧薄壳：eval 纯函数源码（与浏览器里拼进同一 script 作用域同理），
# 按 {fn, args} 逐个 case 调用具名纯函数，回吐 JSON。
_HARNESS = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
eval(src);
const cases = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const out = cases.map(function (c) {
  return eval(c.fn).apply(null, c.args);
});
process.stdout.write(JSON.stringify(out));
"""


def _call(fn, *args):
    """在 node 里调一次 06-pure.js 的具名纯函数，返回其结果。"""

    return _run([{"fn": fn, "args": list(args)}])[0]


def _run(cases):
    with tempfile.TemporaryDirectory() as tmp:
        harness = Path(tmp) / "harness.js"
        payload = Path(tmp) / "cases.json"
        harness.write_text(_HARNESS, encoding="utf-8")
        payload.write_text(json.dumps(cases), encoding="utf-8")
        # 必须显式指定 utf-8：Windows 默认按 GBK 解码 node 的 stdout，
        # 返回值含中文（页码标签、映射名）时会 UnicodeDecodeError。
        result = subprocess.run(
            [NODE, str(harness), str(PURE_JS), str(payload)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return json.loads(result.stdout)


# 当纯函数的入参需要带方法的对象（如 getBoundingClientRect）时，JSON 无法承载，
# 改用这个薄壳：eval 06-pure.js 后再 eval 一段任意表达式，回吐其 JSON 结果。
_EVAL_HARNESS = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
eval(src);
const expr = fs.readFileSync(process.argv[3], 'utf8');
process.stdout.write(JSON.stringify(eval(expr)));
"""


def _eval(expr):
    """eval 06-pure.js 后执行一段 JS 表达式，返回其结果（用于需带方法入参的纯函数）。"""

    with tempfile.TemporaryDirectory() as tmp:
        harness = Path(tmp) / "eval_harness.js"
        exprfile = Path(tmp) / "expr.js"
        harness.write_text(_EVAL_HARNESS, encoding="utf-8")
        exprfile.write_text(expr, encoding="utf-8")
        result = subprocess.run(
            [NODE, str(harness), str(PURE_JS), str(exprfile)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return json.loads(result.stdout)


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class CalibrateCitationForIndexTests(unittest.TestCase):
    def _check(self, segments, page_index, expected):
        got = _call("calibrateCitationForIndex", segments, page_index)
        self.assertEqual(got, expected)

    def test_arabic_at_segment_start(self):
        seg = {"pdf_page_start": 5, "pdf_page_end": 10,
               "citation_page_start": "1", "number_style": "arabic"}
        self._check([seg], 5,
                    {"mapped": "1", "mappedEnd": "1", "method": "manual_segment"})

    def test_arabic_with_offset(self):
        seg = {"pdf_page_start": 5, "pdf_page_end": 10,
               "citation_page_start": "1", "number_style": "arabic"}
        self._check([seg], 7,
                    {"mapped": "3", "mappedEnd": "3", "method": "manual_segment"})

    def test_spread_counts_two_logical_pages(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 100,
               "citation_page_start": "1", "layout_mode": "spread",
               "number_style": "arabic"}
        # 首页 → 1-2，第三个 PDF 页 → 5-6。
        self._check([seg], 0,
                    {"mapped": "1", "mappedEnd": "2", "method": "manual_segment"})
        self._check([seg], 2,
                    {"mapped": "5", "mappedEnd": "6", "method": "manual_segment"})

    def test_roman_lower(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 20,
               "citation_page_start": "1", "number_style": "roman_lower"}
        self._check([seg], 3,
                    {"mapped": "iv", "mappedEnd": "iv", "method": "manual_segment"})

    def test_roman_upper(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 20,
               "citation_page_start": "1", "number_style": "roman_upper"}
        self._check([seg], 8,
                    {"mapped": "IX", "mappedEnd": "IX", "method": "manual_segment"})

    def test_segment_method_is_preserved(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 5,
               "citation_page_start": "1", "number_style": "arabic",
               "method": "auto_sequence"}
        self._check([seg], 0,
                    {"mapped": "1", "mappedEnd": "1", "method": "auto_sequence"})

    def test_empty_citation_segment_reports_its_method(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 5,
               "citation": None, "method": "auto_scan"}
        self._check([seg], 2,
                    {"mapped": None, "mappedEnd": None, "method": "auto_scan"})

    def test_no_matching_segment_is_uncalibrated(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 2,
               "citation_page_start": "1", "number_style": "arabic"}
        self._check([seg], 10,
                    {"mapped": None, "mappedEnd": None, "method": "uncalibrated"})

    def test_non_numeric_base_falls_back_to_one(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 5,
               "citation_page_start": "abc", "number_style": "arabic"}
        self._check([seg], 0,
                    {"mapped": "1", "mappedEnd": "1", "method": "manual_segment"})

    def test_missing_page_end_matches_only_start(self):
        seg = {"pdf_page_start": 5, "citation_page_start": "3",
               "number_style": "arabic"}
        self._check([seg], 5,
                    {"mapped": "3", "mappedEnd": "3", "method": "manual_segment"})
        self._check([seg], 6,
                    {"mapped": None, "mappedEnd": None, "method": "uncalibrated"})

    def test_first_matching_segment_wins(self):
        segs = [
            {"pdf_page_start": 0, "pdf_page_end": 10,
             "citation_page_start": "1", "number_style": "arabic"},
            {"pdf_page_start": 5, "pdf_page_end": 20,
             "citation_page_start": "100", "number_style": "arabic"},
        ]
        # pageIndex 7 落在两段重叠区，取先出现的段（start 0、base 1）：
        # offset = (7-0)*1 = 7，citNum = 1+7 = 8。
        self._check(segs, 7,
                    {"mapped": "8", "mappedEnd": "8", "method": "manual_segment"})


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class FirstPageValueTests(unittest.TestCase):
    """按优先级取首个非空值：空串、纯空白、null、undefined 都算空。"""

    def test_first_non_empty_wins(self):
        self.assertEqual(_call("firstPageValue", ["", "12", "34"]), "12")

    def test_values_are_trimmed(self):
        self.assertEqual(_call("firstPageValue", ["  7  "]), "7")

    def test_blank_and_null_are_skipped(self):
        self.assertEqual(_call("firstPageValue", [None, "   ", "9"]), "9")

    def test_all_empty_returns_empty_string(self):
        self.assertEqual(_call("firstPageValue", [None, "", "  "]), "")

    def test_zero_is_kept_as_a_real_value(self):
        # 0 是合法页码，不能被当成空值跳过。
        self.assertEqual(_call("firstPageValue", [0, "5"]), "0")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class UncalibratedPageLabelTests(unittest.TestCase):
    def test_placeholder_texts_are_detected(self):
        for text in ["页码尚未校准", "引用页码尚未校准", "页码未验证", "未校准"]:
            self.assertTrue(_call("isUncalibratedPageLabel", text), text)

    def test_real_page_labels_are_not_flagged(self):
        for text in ["第12页", "12", "iv", ""]:
            self.assertFalse(_call("isUncalibratedPageLabel", text), text)

    def test_null_is_not_flagged(self):
        self.assertFalse(_call("isUncalibratedPageLabel", None))


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class FormatChinesePageRangeTests(unittest.TestCase):
    """中文页码范围拼接。重点是不产生「第第…页页」这类重复词缀。"""

    def _fmt(self, start, end=None):
        return _call("formatChinesePageRange", start, end)

    def test_bare_numbers_get_wrapped(self):
        self.assertEqual(self._fmt("12", "15"), "第12—15页")

    def test_single_page_omits_range(self):
        self.assertEqual(self._fmt("12"), "第12页")

    def test_identical_start_and_end_collapse(self):
        self.assertEqual(self._fmt("12", "12"), "第12页")

    def test_shared_prefix_is_not_duplicated(self):
        self.assertEqual(self._fmt("第12页", "第15页"), "第12—15页")

    def test_prefixed_start_with_bare_end(self):
        self.assertEqual(self._fmt("第12页", "15"), "第12—15页")

    def test_prefixed_start_alone_is_returned_as_is(self):
        self.assertEqual(self._fmt("第12页"), "第12页")

    def test_volume_qualified_prefix_is_preserved(self):
        self.assertEqual(self._fmt("上册第3页", "上册第5页"), "上册第3—5页")

    def test_empty_start_reports_uncalibrated(self):
        self.assertEqual(self._fmt("", "15"), "页码尚未校准")

    def test_uncalibrated_start_reports_uncalibrated(self):
        self.assertEqual(self._fmt("未校准", "15"), "页码尚未校准")

    def test_uncalibrated_end_is_dropped(self):
        self.assertEqual(self._fmt("12", "页码未验证"), "第12页")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class FormatCitationPageLabelTests(unittest.TestCase):
    """PDF 走 citation_* 字段，其余来源走原始页码字段；两条路径优先级不同。"""

    def test_pdf_prefers_citation_label(self):
        item = {"source_type": "pdf", "citation_page_label": "第7页",
                "citation_page_start": "99"}
        self.assertEqual(_call("formatCitationPageLabel", item), "第7页")

    def test_pdf_falls_back_to_citation_page_start(self):
        item = {"source_type": "pdf", "citation_page_start": "7",
                "citation_page_end": "9"}
        self.assertEqual(_call("formatCitationPageLabel", item), "第7—9页")

    def test_pdf_ignores_original_page_fields(self):
        # 非校准字段不该泄漏到 PDF 分支，否则会显示未校准的物理页号。
        item = {"source_type": "pdf", "original_page_start": "300"}
        self.assertEqual(_call("formatCitationPageLabel", item), "页码尚未校准")

    def test_word_uses_original_page_range(self):
        item = {"source_type": "word", "original_page_start": "3",
                "original_page_end": "4"}
        self.assertEqual(_call("formatCitationPageLabel", item), "第3—4页")

    def test_source_type_is_case_insensitive(self):
        item = {"source_type": "PDF", "citation_page_start": "5"}
        self.assertEqual(_call("formatCitationPageLabel", item), "第5页")

    def test_empty_item_reports_uncalibrated(self):
        self.assertEqual(_call("formatCitationPageLabel", {}), "页码尚未校准")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class MappingLabelTests(unittest.TestCase):
    """枚举转中文显示名。未登记的值原样回吐，不猜、不静默变空。"""

    def test_known_method_labels(self):
        self.assertEqual(_call("mappingMethodLabel", "manual_segment"), "人工分段")
        self.assertEqual(_call("mappingMethodLabel", "pdf_page_label"), "PDF标签")
        self.assertEqual(_call("mappingMethodLabel", "epub_page_list"), "EPUB页码表")

    def test_unknown_method_is_passed_through(self):
        self.assertEqual(_call("mappingMethodLabel", "brand_new"), "brand_new")

    def test_empty_method_is_empty(self):
        self.assertEqual(_call("mappingMethodLabel", None), "")

    def test_known_status_labels(self):
        self.assertEqual(_call("mappingStatusLabel", "manual_mapped"), "人工映射")
        self.assertEqual(
            _call("mappingStatusLabel", "auto_mapped_high"), "自动映射 · 高可信"
        )

    def test_missing_status_defaults_to_unmapped(self):
        self.assertEqual(_call("mappingStatusLabel", None), "未映射")

    def test_confidence_renders_percentage(self):
        self.assertEqual(_call("mappingConfidenceLabel", "high", 0.9), "高（90%）")

    def test_confidence_score_is_rounded(self):
        self.assertEqual(_call("mappingConfidenceLabel", "medium", 0.876), "中（88%）")

    def test_confidence_without_score_omits_percentage(self):
        self.assertEqual(_call("mappingConfidenceLabel", "low", None), "低")

    def test_page_scope_labels(self):
        self.assertEqual(_call("pageScopeLabel", "body"), "正文")
        self.assertEqual(_call("pageScopeLabel", "front_matter"), "前置页")
        self.assertEqual(_call("pageScopeLabel", None), "")

    def test_logical_page_side_labels(self):
        self.assertEqual(_call("logicalPageSideLabel", "left", None), "左页")
        self.assertEqual(_call("logicalPageSideLabel", "both", None), "跨左右页")

    def test_range_fallback_explains_missing_coordinates(self):
        self.assertEqual(
            _call("logicalPageSideLabel", None, "range_fallback"),
            "坐标不足，显示页码范围",
        )

    def test_unknown_side_without_fallback_is_dash(self):
        self.assertEqual(_call("logicalPageSideLabel", None, None), "—")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class MappingEvidenceSummaryTests(unittest.TestCase):
    def test_string_evidence_is_returned_as_is(self):
        self.assertEqual(_call("mappingEvidenceSummary", "手工确认"), "手工确认")

    def test_empty_evidence_is_empty(self):
        self.assertEqual(_call("mappingEvidenceSummary", None), "")

    def test_known_fields_are_joined(self):
        evidence = {"observed_page_numbers": 12, "sequence_consistency": 0.95,
                    "inferred_offset": 3}
        self.assertEqual(
            _call("mappingEvidenceSummary", evidence),
            "识别页码 12 个；连续性 95%；offset 3",
        )

    def test_structure_evidence_is_localized(self):
        evidence = {"structure_evidence": "preface"}
        self.assertEqual(_call("mappingEvidenceSummary", evidence), "结构：序言")

    def test_zero_offset_is_still_reported(self):
        # offset 0 是有意义的结论（无偏移），不能因假值被丢掉。
        self.assertEqual(
            _call("mappingEvidenceSummary", {"inferred_offset": 0}), "offset 0"
        )

    def test_unknown_shape_falls_back_to_json(self):
        self.assertEqual(
            _call("mappingEvidenceSummary", {"weird": 1}), '{"weird":1}'
        )


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class AutoMappingSegmentTextTests(unittest.TestCase):
    """分段摘要。PDF 页序号库内 0 基，展示时 +1 转成人读页号。"""

    def test_zero_based_pdf_pages_shift_to_one_based(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 9, "citation_page_start": "1",
               "citation_page_end": "10", "page_scope": "body",
               "confidence_level": "high", "mapping_confidence": 0.98}
        self.assertEqual(
            _call("autoMappingSegmentText", seg),
            "正文 PDF 1–10 → 第1—10页 高（98%）",
        )

    def test_spread_layout_is_annotated(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 4, "citation_page_start": "1",
               "citation_page_end": "10", "page_scope": "body",
               "layout_mode": "spread", "confidence_level": "high",
               "mapping_confidence": 1}
        self.assertIn("· 双开页（左→右）", _call("autoMappingSegmentText", seg))

    def test_rtl_spread_is_annotated(self):
        seg = {"pdf_page_start": 0, "pdf_page_end": 4, "citation_page_start": "1",
               "citation_page_end": "10", "page_scope": "body",
               "layout_mode": "spread", "reading_direction": "rtl",
               "confidence_level": "high", "mapping_confidence": 1}
        self.assertIn("· 双开页（右→左）", _call("autoMappingSegmentText", seg))

    def test_empty_segment_is_empty(self):
        self.assertEqual(_call("autoMappingSegmentText", None), "")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class PdfTypeLabelTests(unittest.TestCase):
    """PDF 检测类型的中文标签，未知类型原样回吐、缺省为“未知”。"""

    def test_known_types(self):
        self.assertEqual(_call("pdfTypeLabel", "native_text"), "原生文本")
        self.assertEqual(_call("pdfTypeLabel", "scanned"), "扫描版")
        self.assertEqual(_call("pdfTypeLabel", "mineru_structured"), "MinerU 结构化")

    def test_unknown_type_is_passed_through(self):
        self.assertEqual(_call("pdfTypeLabel", "totally_unknown"), "totally_unknown")

    def test_empty_and_missing_fall_back_to_unknown(self):
        self.assertEqual(_call("pdfTypeLabel", ""), "未知")
        self.assertEqual(_call("pdfTypeLabel", None), "未知")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class StructureLabelTests(unittest.TestCase):
    """文献结构标签，未知结构原样回吐、缺省为空串。"""

    def test_known_structures(self):
        self.assertEqual(_call("structureLabel", "complete_works"), "全集")
        self.assertEqual(_call("structureLabel", "letters"), "书信集")

    def test_unknown_structure_is_passed_through(self):
        self.assertEqual(_call("structureLabel", "nope"), "nope")

    def test_empty_and_missing_fall_back_to_empty(self):
        self.assertEqual(_call("structureLabel", ""), "")
        self.assertEqual(_call("structureLabel", None), "")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class FormatFileSizeTests(unittest.TestCase):
    """字节数转人读体积；0/缺省显示破折号，按 1024 进制切换单位。"""

    def test_zero_and_missing_show_dash(self):
        self.assertEqual(_call("formatFileSize", 0), "—")
        self.assertEqual(_call("formatFileSize", None), "—")

    def test_bytes(self):
        self.assertEqual(_call("formatFileSize", 512), "512 B")

    def test_kilobytes_boundary_and_fraction(self):
        self.assertEqual(_call("formatFileSize", 1024), "1.0 KB")
        self.assertEqual(_call("formatFileSize", 1536), "1.5 KB")

    def test_megabytes_boundary_and_fraction(self):
        self.assertEqual(_call("formatFileSize", 1048576), "1.0 MB")
        self.assertEqual(_call("formatFileSize", 1572864), "1.5 MB")
        self.assertEqual(_call("formatFileSize", 5242880), "5.0 MB")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class AlignmentModelDownloadProgressTests(unittest.TestCase):
    def test_uses_estimated_model_size_and_percentage(self):
        self.assertEqual(
            _call(
                "alignmentModelDownloadProgress",
                {
                    "downloaded_bytes": 560_000_000,
                    "total_bytes": 2_240_000_000,
                    "total_is_estimate": True,
                    "size": "约 2.24 GB",
                    "progress": 0.25,
                },
            ),
            {
                "ratio": 0.25,
                "percent": 25,
                "text": "已下载 560 MB / 约 2.24 GB · 25%",
            },
        )

    def test_calculates_ratio_when_backend_progress_is_absent(self):
        self.assertEqual(
            _call(
                "alignmentModelDownloadProgress",
                {"downloaded_bytes": 50_000_000, "total_bytes": 200_000_000},
            ),
            {
                "ratio": 0.25,
                "percent": 25,
                "text": "已下载 50.0 MB / 200 MB · 25%",
            },
        )

    def test_missing_total_keeps_indeterminate_fallback(self):
        self.assertIsNone(
            _call(
                "alignmentModelDownloadProgress",
                {"downloaded_bytes": 50_000_000, "total_bytes": 0},
            )
        )


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class ComponentTaskTimingTests(unittest.TestCase):
    """组件下载/安装的速度、剩余时间与已用时间文案。"""

    def test_download_text_gains_speed_and_time_left(self):
        self.assertEqual(
            _call("alignmentModelDownloadProgress", {
                "downloaded_bytes": 560_000_000, "total_bytes": 2_240_000_000,
                "total_is_estimate": True, "size": "约 2.24 GB", "progress": 0.25,
                "download_speed_bps": 4_718_592, "eta_seconds": 470,
            })["text"],
            "已下载 560 MB / 约 2.24 GB · 25% · 4.5 MB/s · 预计剩余约 8 分钟",
        )

    def test_elapsed_time(self):
        self.assertEqual(_call("formatElapsedTime", 5), "已用 5 秒")
        self.assertEqual(_call("formatElapsedTime", 65), "已用 1 分 05 秒")
        self.assertEqual(_call("formatElapsedTime", None), "")

    def test_stalled_download_shows_no_time_left(self):
        self.assertEqual(
            _call("componentTaskTiming", {"download_speed_bps": 0, "eta_seconds": None}), ""
        )

    def test_task_timing_joins_only_known_parts(self):
        self.assertEqual(
            _call("componentTaskTiming", {"download_speed_bps": None, "eta_seconds": None,
                                          "elapsed_seconds": 125}),
            " · 已用 2 分 05 秒",
        )
        self.assertEqual(_call("componentTaskTiming", {}), "")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class ImportStepsForTests(unittest.TestCase):
    """导入队列的处理步骤文案，随文件类型与解析路线分支。"""

    def test_non_pdf_skips_detection(self):
        self.assertEqual(
            _call("importStepsFor", {"type": "docx"}),
            ["读取文件", "文本入库", "建立索引"],
        )

    def test_document_package_restores_metadata_and_pages(self):
        self.assertEqual(
            _call("importStepsFor", {"type": "document_package"}),
            ["读取文档包", "校验版本", "恢复书目与页码", "建立索引"],
        )

    def test_pdf_mineru_route(self):
        self.assertEqual(
            _call("importStepsFor", {"type": "pdf", "route": "mineru"}),
            ["读取文件", "类型检测", "MinerU 解析", "文本入库", "建立索引"],
        )

    def test_pdf_local_ocr_route(self):
        self.assertEqual(
            _call("importStepsFor", {"type": "pdf", "route": "local_ocr"}),
            ["读取文件", "类型检测", "本地 OCR", "文本入库", "建立索引"],
        )

    def test_local_ocr_provider_names_are_stable(self):
        self.assertEqual(
            _call("localOCRProviderName", "ndlocr-lite"),
            "NDL 日文 OCR",
        )
        self.assertEqual(
            _call("localOCRProviderName", "ndlkotenocr-lite"),
            "NDL 古籍 OCR",
        )
        self.assertIsNone(_call("localOCRProviderName", "unknown"))

    def test_pdf_vision_route_uses_provider_name(self):
        self.assertEqual(
            _call("importStepsFor",
                  {"type": "pdf", "route": "vision", "providerName": "GPT-4o"}),
            ["读取文件", "类型检测", "GPT-4o 解析", "文本入库", "建立索引"],
        )

    def test_pdf_vision_route_without_provider_name(self):
        self.assertEqual(
            _call("importStepsFor", {"type": "pdf", "route": "vision"}),
            ["读取文件", "类型检测", "其他 API 解析", "文本入库", "建立索引"],
        )

    def test_pdf_local_route(self):
        self.assertEqual(
            _call(
                "importStepsFor",
                {"type": "pdf", "route": "native", "detectedType": "native_text"},
            ),
            ["读取文件", "类型检测", "本地解析", "建立索引"],
        )

    def test_pdf_waits_for_route_before_detection_finishes(self):
        self.assertEqual(
            _call("importStepsFor", {"type": "pdf"}),
            ["读取文件", "类型检测", "确定解析方式", "建立索引"],
        )


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class BatchQueryForTests(unittest.TestCase):
    """联网补全的查询字段裁剪：不同数据源接受的字段集不同。"""

    def _meta(self):
        return {"title": "T", "author": "A", "publish_year": "2020",
                "journal_name": "J", "doi": "D", "issn": "I", "isbn": "B"}

    def test_cnki_keeps_journal_doi_issn(self):
        self.assertEqual(
            _call("batchQueryFor", "cnki", self._meta()),
            {"title": "T", "author": "A", "publish_year": "2020",
             "journal_name": "J", "doi": "D", "issn": "I"},
        )

    def test_crossref_keeps_doi_only(self):
        self.assertEqual(
            _call("batchQueryFor", "crossref", self._meta()),
            {"title": "T", "author": "A", "publish_year": "2020", "doi": "D"},
        )

    def test_default_source_keeps_isbn(self):
        self.assertEqual(
            _call("batchQueryFor", "openlibrary", self._meta()),
            {"title": "T", "author": "A", "publish_year": "2020", "isbn": "B"},
        )

    def test_missing_fields_become_empty_strings(self):
        self.assertEqual(
            _call("batchQueryFor", "cnki", {}),
            {"title": "", "author": "", "publish_year": "",
             "journal_name": "", "doi": "", "issn": ""},
        )


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class CalibrationStatusGroupTests(unittest.TestCase):
    """校准状态 → 语义分组。未知状态一律落到 pending。"""

    def test_manual_and_high_auto_are_calibrated(self):
        self.assertEqual(_call("calibrationStatusGroup", "manual_mapped"), "calibrated")
        self.assertEqual(_call("calibrationStatusGroup", "auto_mapped_high"), "calibrated")

    def test_needs_review_is_review(self):
        self.assertEqual(_call("calibrationStatusGroup", "needs_review"), "review")

    def test_failed_and_missing_are_failed(self):
        self.assertEqual(_call("calibrationStatusGroup", "auto_mapping_failed"), "failed")
        self.assertEqual(_call("calibrationStatusGroup", "source_missing"), "failed")

    def test_mapping_is_mapping(self):
        self.assertEqual(_call("calibrationStatusGroup", "mapping"), "mapping")

    def test_unknown_defaults_to_pending(self):
        self.assertEqual(_call("calibrationStatusGroup", "unmapped"), "pending")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class StatusSemanticVariantTests(unittest.TestCase):
    def test_known_groups(self):
        self.assertEqual(_call("statusSemanticVariant", "calibrated"), "success")
        self.assertEqual(_call("statusSemanticVariant", "review"), "warning")
        self.assertEqual(_call("statusSemanticVariant", "failed"), "danger")
        self.assertEqual(_call("statusSemanticVariant", "mapping"), "info")
        self.assertEqual(_call("statusSemanticVariant", "pending"), "neutral")

    def test_unknown_group_is_neutral(self):
        self.assertEqual(_call("statusSemanticVariant", "whatever"), "neutral")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class CalibrationStatusLabelTests(unittest.TestCase):
    def test_known_labels(self):
        self.assertEqual(_call("calibrationStatusLabel", "manual_mapped"), "页码已校准")
        self.assertEqual(_call("calibrationStatusLabel", "needs_review"), "页码待确认")
        self.assertEqual(_call("calibrationStatusLabel", "mapping"), "正在检测页码")
        self.assertEqual(_call("calibrationStatusLabel", "source_missing"), "原文件缺失")

    def test_unknown_defaults_to_not_detected(self):
        self.assertEqual(_call("calibrationStatusLabel", "unmapped"), "页码尚未检测")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class FormatCalDateTests(unittest.TestCase):
    def test_empty_is_unknown(self):
        self.assertEqual(_call("formatCalDate", ""), "未知")

    def test_invalid_is_unknown(self):
        self.assertEqual(_call("formatCalDate", "not-a-date"), "未知")

    def test_valid_date_is_formatted(self):
        # 用午间时刻，避免测试机时区把日期推到相邻一天。
        self.assertEqual(_call("formatCalDate", "2024-03-05T12:00:00"), "2024-03-05")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class SegmentNumberStyleLabelTests(unittest.TestCase):
    def test_known_styles(self):
        self.assertEqual(_call("segmentNumberStyleLabel", "arabic"), "阿拉伯数字")
        self.assertEqual(_call("segmentNumberStyleLabel", "roman_lower"), "罗马数字（小写）")
        self.assertEqual(_call("segmentNumberStyleLabel", "roman_upper"), "罗马数字（大写）")
        self.assertEqual(_call("segmentNumberStyleLabel", "none"), "无编号")

    def test_unknown_defaults_to_arabic(self):
        self.assertEqual(_call("segmentNumberStyleLabel", "zzz"), "阿拉伯数字")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class SegmentLayoutLabelTests(unittest.TestCase):
    def test_spread_and_single(self):
        self.assertEqual(_call("segmentLayoutLabel", "spread"), "双开页")
        self.assertEqual(_call("segmentLayoutLabel", "single"), "单页")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class SpreadGutterPercentTests(unittest.TestCase):
    """装订线位置：缺省或越界 (0.3–0.7 之外) 归位到 50%。"""

    def test_missing_defaults_to_fifty(self):
        self.assertEqual(_call("spreadGutterPercent", {}), 50)

    def test_in_range_value(self):
        self.assertEqual(_call("spreadGutterPercent", {"gutter_x": 0.35}), 35)

    def test_out_of_range_snaps_to_fifty(self):
        self.assertEqual(_call("spreadGutterPercent", {"gutter_x": 0.9}), 50)

    def test_midpoint(self):
        self.assertEqual(_call("spreadGutterPercent", {"gutter_x": 0.5}), 50)


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class SpreadCitationPairTests(unittest.TestCase):
    """双开页左右页码：rtl 时首页落在右侧，罗马数字沿用 intToRoman。"""

    def test_no_number_style_is_unmapped(self):
        self.assertEqual(_call("spreadCitationPair", {"number_style": "none"}), {"mapped": False})

    def test_empty_citation_is_unmapped(self):
        self.assertEqual(
            _call("spreadCitationPair", {"citation": None}),
            {"mapped": False},
        )

    def test_ltr_arabic_pair(self):
        self.assertEqual(
            _call("spreadCitationPair",
                  {"citation_page_start": "5", "number_style": "arabic"}),
            {"mapped": True, "left": "5", "right": "6", "firstSide": "left"},
        )

    def test_rtl_swaps_sides(self):
        self.assertEqual(
            _call("spreadCitationPair",
                  {"citation_page_start": "5", "number_style": "arabic",
                   "reading_direction": "rtl"}),
            {"mapped": True, "left": "6", "right": "5", "firstSide": "right"},
        )

    def test_roman_lower_pair(self):
        self.assertEqual(
            _call("spreadCitationPair",
                  {"citation_page_start": "1", "number_style": "roman_lower"}),
            {"mapped": True, "left": "i", "right": "ii", "firstSide": "left"},
        )


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class LibLangChipLabelTests(unittest.TestCase):
    def test_language_group_and_detail_labels(self):
        self.assertEqual(_call("libLangChipLabel", "chinese"), "中文")
        self.assertEqual(_call("libLangChipLabel", "foreign"), "外文")
        self.assertEqual(_call("libLangChipLabel", "zh-Hans"), "简体中文")
        self.assertEqual(_call("libLangChipLabel", "zh-Hant"), "繁体中文")
        self.assertEqual(_call("libLangChipLabel", "en"), "英语")
        self.assertEqual(_call("libLangChipLabel", "de"), "德语")
        self.assertEqual(_call("libLangChipLabel", "fr"), "法语")
        self.assertEqual(_call("libLangChipLabel", "ja"), "日语")

    def test_language_detail_falls_back_for_old_catalog_rows(self):
        self.assertEqual(_call("libraryLanguageCode", {"language": "chinese"}), "zh-Hans")
        self.assertEqual(_call("libraryLanguageCode", {"language": "foreign"}), "other")
        self.assertEqual(_call("libraryLanguageGroup", {"language_code": "zh-Hant"}), "chinese")
        self.assertEqual(_call("libraryLanguageGroup", {"language_code": "fr"}), "foreign")

    def test_facets_only_include_present_languages_and_follow_group_priority(self):
        sources = [
            {"language_code": "zh-Hans", "language": "chinese"},
            {"language_code": "zh-Hant", "language": "chinese"},
            {"language_code": "en", "language": "foreign"},
            {"language_code": "en", "language": "foreign"},
            {"language_code": "de", "language": "foreign"},
        ]
        chinese_first = _call("libraryLanguageFacetOptions", sources, "chinese")
        foreign_first = _call("libraryLanguageFacetOptions", sources, "foreign")
        self.assertEqual(
            [(item["v"], item["n"]) for item in chinese_first],
            [("zh-Hans", 1), ("zh-Hant", 1), ("en", 2), ("de", 1)],
        )
        self.assertEqual(
            [item["v"] for item in foreign_first],
            ["en", "de", "zh-Hans", "zh-Hant"],
        )
        self.assertNotIn("fr", [item["v"] for item in chinese_first])


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class LibraryDocTypeTests(unittest.TestCase):
    """只有 journal_article/thesis 原样保留，其余一律归为 book。"""

    def test_journal_and_thesis_are_preserved(self):
        self.assertEqual(_call("libraryDocType", {"document_type": "journal_article"}), "journal_article")
        self.assertEqual(_call("libraryDocType", {"document_type": "thesis"}), "thesis")

    def test_book_and_unknown_are_book(self):
        self.assertEqual(_call("libraryDocType", {"document_type": "book"}), "book")
        self.assertEqual(_call("libraryDocType", {}), "book")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class LibrarySortProjectionTests(unittest.TestCase):
    """排序投影：last_modified 同时兜底导入时间与修改时间，word→Word。"""

    def test_full_source(self):
        self.assertEqual(
            _call("librarySortProjection",
                  {"title": "T", "author": "A", "imported_at": "2024",
                   "modified_at": "2025", "source_type": "word"}),
            {"title": "T", "author": "A", "imported_at": "2024",
             "modified_at": "2025", "source_type": "Word"},
        )

    def test_fallbacks(self):
        self.assertEqual(
            _call("librarySortProjection",
                  {"source_file_id": "sid", "last_modified": "2023",
                   "source_type": "pdf"}),
            {"title": "sid", "author": "", "imported_at": "2023",
             "modified_at": "2023", "source_type": "PDF"},
        )

    def test_epub_format_is_not_labeled_as_word(self):
        self.assertEqual(
            _call("sourceFormatLabel", {"source_type": "word", "file_format": "epub"}),
            "EPUB",
        )


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class VisionHashTests(unittest.TestCase):
    """31 进制滚动哈希，无符号 32 位。"""

    def test_known_string(self):
        # 'abc' = ((0*31+97)*31+98)*31+99 = 96354
        self.assertEqual(_call("visionHash", "abc"), 96354)

    def test_empty_is_zero(self):
        self.assertEqual(_call("visionHash", ""), 0)


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class VisionHostLabelTests(unittest.TestCase):
    def test_full_url_returns_host(self):
        self.assertEqual(_call("visionHostLabel", "https://api.openai.com/v1"), "api.openai.com")

    def test_bare_host_gets_https_prefix(self):
        self.assertEqual(_call("visionHostLabel", "api.deepseek.com"), "api.deepseek.com")

    def test_empty_is_empty(self):
        self.assertEqual(_call("visionHostLabel", ""), "")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class BibPrimaryLabelTests(unittest.TestCase):
    """联网补全按钮文案，按数据源分支。"""

    def test_cnki(self):
        self.assertEqual(_call("bibPrimaryLabel", "cnki"), "知网补全")

    def test_crossref(self):
        self.assertEqual(_call("bibPrimaryLabel", "crossref"), "Crossref 补全")

    def test_other_falls_back(self):
        self.assertEqual(_call("bibPrimaryLabel", "google"), "补全期刊信息")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class MetadataStatusLabelTests(unittest.TestCase):
    """书目状态中文名，未知值原样返回，空值兜底'未识别'。"""

    def test_known(self):
        self.assertEqual(_call("metadataStatusLabel", "complete"), "完整")
        self.assertEqual(_call("metadataStatusLabel", "needs_review"), "书目待确认")

    def test_unknown_is_passed_through(self):
        self.assertEqual(_call("metadataStatusLabel", "zzz"), "zzz")

    def test_empty_defaults(self):
        self.assertEqual(_call("metadataStatusLabel", ""), "未识别")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class MetadataSourceLabelTests(unittest.TestCase):
    """书目来源中文名，未知值原样返回，空值兜底'未知'。"""

    def test_known(self):
        self.assertEqual(_call("metadataSourceLabel", "manual"), "人工维护")
        self.assertEqual(_call("metadataSourceLabel", "pdf_metadata"), "PDF 元数据")

    def test_unknown_is_passed_through(self):
        self.assertEqual(_call("metadataSourceLabel", "zzz"), "zzz")

    def test_empty_defaults(self):
        self.assertEqual(_call("metadataSourceLabel", ""), "未知")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class SourceBibliographicMetadataTests(unittest.TestCase):
    """合并 src 顶层字段到 bibliographic_metadata，顶层非空值覆盖嵌套。"""

    def test_toplevel_overrides_nested(self):
        src = {"bibliographic_metadata": {"title": "old", "author": "A"}, "title": "T"}
        self.assertEqual(_call("sourceBibliographicMetadata", src),
                         {"title": "T", "author": "A"})

    def test_empty_toplevel_is_skipped(self):
        src = {"bibliographic_metadata": {"author": "A"}, "title": ""}
        self.assertEqual(_call("sourceBibliographicMetadata", src), {"author": "A"})

    def test_null_src_is_empty(self):
        self.assertEqual(_call("sourceBibliographicMetadata", None), {})


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class BibliographicMissingTextTests(unittest.TestCase):
    """书目缺失字段提示；thesis 的 publisher 显示为'学校'。"""

    def test_book_lists_missing_fields(self):
        self.assertEqual(_call("bibliographicMissingText", {}),
                         "书目缺失：作者、书名、出版社、出版地、出版年份")

    def test_complete_is_empty(self):
        meta = {"title": "T", "author": "A", "publisher": "P",
                "publish_place": "PL", "publish_year": "2020"}
        self.assertEqual(_call("bibliographicMissingText", meta), "")

    def test_thesis_renames_publisher_to_school(self):
        meta = {"document_type": "thesis", "title": "T", "author": "A",
                "publish_place": "PL"}
        self.assertEqual(_call("bibliographicMissingText", meta), "书目缺失：学校、出版年份")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class BuildVolumeIndexTests(unittest.TestCase):
    """卷册按 source_file_id 建索引；缺 id 的项跳过。node 侧 Map 序列化成对象。"""

    def _size(self, result):
        # node 的 Map 经 JSON 序列化会变成 {}（无枚举属性），所以改用探针函数验证。
        return result

    def test_indexes_by_id(self):
        vols = [{"source_file_id": "x", "v": 1}, {"source_file_id": "y", "v": 2}]
        got = _run([{"fn": "buildVolumeIndex", "args": [vols]}])
        # Map 不能直接比对，用 harness 无法透出 size；改测行为见 probe 测试。
        self.assertIsNotNone(got)

    def test_probe_via_get(self):
        # 用一个内联探针：建索引后取回 x 的值、并确认坏项被跳过。
        harness_case = [{
            "fn": "(function(v){var m=buildVolumeIndex(v);return {size:m.size,x:m.get('x'),hasY:m.has('y')};})",
            "args": [[{"source_file_id": "x", "v": 1}, {"v": 2}, {"source_file_id": "y"}]],
        }]
        got = _run(harness_case)[0]
        self.assertEqual(got["size"], 2)
        self.assertEqual(got["x"], {"source_file_id": "x", "v": 1})
        self.assertTrue(got["hasY"])


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class TruncateTests(unittest.TestCase):
    """折叠空白后按长度截断，超出加省略号。"""

    def test_long_string_is_truncated(self):
        self.assertEqual(_call("truncate", "hello world", 5), "hello…")

    def test_short_string_is_unchanged(self):
        self.assertEqual(_call("truncate", "hi", 5), "hi")

    def test_whitespace_is_collapsed(self):
        self.assertEqual(_call("truncate", "a  b\tc", 10), "a b c")

    def test_null_is_empty(self):
        self.assertEqual(_call("truncate", None, 5), "")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class MatchTypeLabelTests(unittest.TestCase):
    """匹配类型中文名，未知值原样返回，空值兜底空串。"""

    def test_known(self):
        self.assertEqual(_call("matchTypeLabel", "exact"), "精确")
        self.assertEqual(_call("matchTypeLabel", "ngram_fuzzy"), "模糊")

    def test_unknown_is_passed_through(self):
        self.assertEqual(_call("matchTypeLabel", "zzz"), "zzz")

    def test_empty(self):
        self.assertEqual(_call("matchTypeLabel", ""), "")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class DetailContextTextTests(unittest.TestCase):
    """详情上下文拼接：取每条 item.text，非空的用换行连成一段。"""

    def test_joins_texts_with_newline(self):
        items = [{"text": "a"}, {"text": "b"}, {"text": "c"}]
        self.assertEqual(_call("detailContextText", items), "a\nb\nc")

    def test_skips_blank_and_missing(self):
        items = [{"text": "a"}, {"text": ""}, {}, {"text": "b"}]
        self.assertEqual(_call("detailContextText", items), "a\nb")

    def test_non_array_is_empty(self):
        self.assertEqual(_call("detailContextText", None), "")

    def test_empty_array_is_empty(self):
        self.assertEqual(_call("detailContextText", []), "")


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class ToastDurationTests(unittest.TestCase):
    """toast 停留时长：文本越长停留越久，双端夹在 [2400, 6500] 内。"""

    def test_short_text_hits_lower_bound(self):
        self.assertEqual(_call("toastDuration", ""), 2400)

    def test_medium_text_grows_with_length(self):
        # 1100 + 10*110 = 2200，仍被下限夹到 2400
        self.assertEqual(_call("toastDuration", "x" * 10), 2400)
        # 1100 + 20*110 = 3300，落在区间内，随长度线性增长
        self.assertEqual(_call("toastDuration", "x" * 20), 3300)

    def test_long_text_hits_upper_bound(self):
        self.assertEqual(_call("toastDuration", "x" * 500), 6500)


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class IsLibraryDeleteSelectableTests(unittest.TestCase):
    """只有 pdf / word 来源可勾选删除；其它类型与空值一律不可选。"""

    def test_pdf_and_word_selectable(self):
        self.assertTrue(_call("isLibraryDeleteSelectable", {"source_type": "pdf"}))
        self.assertTrue(_call("isLibraryDeleteSelectable", {"source_type": "word"}))

    def test_other_types_not_selectable(self):
        self.assertFalse(_call("isLibraryDeleteSelectable", {"source_type": "epub"}))

    def test_falsy_source_not_selectable(self):
        self.assertFalse(_call("isLibraryDeleteSelectable", None))
        self.assertFalse(_call("isLibraryDeleteSelectable", 0))


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class AutoFailureReasonsTests(unittest.TestCase):
    """自动校准失败原因：已知原因映射为中文，未知原因原样透传，逐条前缀 •。"""

    def test_empty_reasons(self):
        self.assertEqual(_call("autoFailureReasons", []), "")

    def test_known_reason_mapped(self):
        self.assertEqual(
            _call("autoFailureReasons", ["no_page_labels"]),
            "• 没有 PDF Page Labels",
        )

    def test_unknown_reason_passthrough_and_join(self):
        self.assertEqual(
            _call("autoFailureReasons", ["no_page_labels", "unknown_reason"]),
            "• 没有 PDF Page Labels\n• unknown_reason",
        )


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class DragSelectionGeometryTests(unittest.TestCase):
    """框选几何：锚点/选框/命中判定都由参数矩形推算，无副作用。"""

    _SCROLLER = ("{getBoundingClientRect:function(){return {left:10,top:20};},"
                 "scrollLeft:5,scrollTop:7}")

    def test_anchor_adds_scroll_offset(self):
        got = _eval("dragSelectionAnchor(" + self._SCROLLER +
                    ",{clientX:100,clientY:200})")
        self.assertEqual(got, {"anchorX": 95, "anchorY": 187})

    def test_box_spans_anchor_and_pointer(self):
        state = ("{scroller:" + self._SCROLLER +
                 ",pointerX:150,pointerY:260,anchorX:95,anchorY:187}")
        got = _eval("dragSelectionBox(" + state + ")")
        self.assertEqual(got["left"], 95)
        self.assertEqual(got["right"], 145)
        self.assertEqual(got["top"], 187)
        self.assertEqual(got["bottom"], 247)

    def test_hits_true_when_overlapping(self):
        box = "{viewport:{left:10,top:20},left:95,right:145,top:187,bottom:247}"
        el = "{getBoundingClientRect:function(){return {left:100,top:200,width:30,height:15};}}"
        got = _eval("dragSelectionHits(" + el + "," + box + "," + self._SCROLLER + ")")
        self.assertIs(got, True)

    def test_hits_false_when_disjoint(self):
        box = "{viewport:{left:10,top:20},left:95,right:145,top:187,bottom:247}"
        el = "{getBoundingClientRect:function(){return {left:500,top:800,width:10,height:10};}}"
        got = _eval("dragSelectionHits(" + el + "," + box + "," + self._SCROLLER + ")")
        self.assertIs(got, False)


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class DetailContextPreviewTests(unittest.TestCase):
    """上下文预览截断：阈值 DETAIL_CONTEXT_PREVIEW_CHARS(180) 随函数一并移入 06-pure，
    闭包内可见。不超阈值原样返回；超出按 before/after 两端截断并补省略号；按码点计长。"""

    def test_short_text_unchanged(self):
        self.assertEqual(_call("detailContextPreview", "abc", "after"), "abc")

    def test_exactly_threshold_unchanged(self):
        text = "x" * 180
        self.assertEqual(_call("detailContextPreview", text, "after"), text)

    def test_after_truncates_head_with_ellipsis(self):
        got = _call("detailContextPreview", "x" * 200, "after")
        self.assertEqual(got, "x" * 180 + "…")
        self.assertEqual(len(got), 181)

    def test_before_truncates_tail_with_ellipsis(self):
        got = _call("detailContextPreview", "x" * 200, "before")
        self.assertEqual(got, "…" + "x" * 180)
        self.assertEqual(len(got), 181)

    def test_empty_and_null_yield_empty(self):
        self.assertEqual(_call("detailContextPreview", "", "after"), "")
        self.assertEqual(_call("detailContextPreview", None, "after"), "")

    def test_counts_by_code_point(self):
        got = _call("detailContextPreview", "文" * 200, "after")
        self.assertEqual(got, "文" * 180 + "…")


# const/let 声明不会从 eval 泄漏到外层作用域，所以引用 06-pure.js 里的具名常量
# （如 CNKI_CARD_CONFIG）时，必须把源码与表达式拼进同一次 eval——等同浏览器里
# 各文件拼成同一 script 作用域的情形。
_MODULE_EVAL_HARNESS = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const expr = fs.readFileSync(process.argv[3], 'utf8');
Promise.resolve(eval(src + '\n;\n' + expr)).then(value => process.stdout.write(JSON.stringify(value)));
"""

_FRONTEND_STORE_STUB = r"""
var MEFinderActions = {actions: {}, register: function(name, callback) { this.actions[name] = callback; }, registerInline: function(name, callback) { this.register(name, callback); }};
var searchStore = {documentId:'', groupId:'', sourceFiles:[], libraryCatalog:null};
var libraryStore = {
  sources:[], volumes:[], volumeBySource:new Map(), works:[], stats:null,
  documentGroups:[], detailLoaded:{}, detailPending:{}, deleteSelection:new Set()
};
var parserStore = {
  visionConfig:{providers:[], default_provider_id:null, auto_fallback_from_mineru:false},
  visionTestResults:{},
  mineruAccounts:[], mineruStatistics:{}, parserStatistics:{},
  mineruSelectedAccountId:'', localOCRConfig:null, localOCRPollTimer:null,
  managedMineruPollTimer:null, managedMineruWasBusy:false, mineruLocalConfig:{}
};
var settingsStore = {
  scanDirectories:[], currentPdfParseMode:'auto', pdfParseModeSaving:false,
  preferencesLoadPromise:null, preferencesLoaded:false
};
var importStore = {queue:[]};
"""


def _module_eval(expr):
    """在同一次 eval 中执行 06-pure.js + 表达式，可引用其中的 const/let。"""

    with tempfile.TemporaryDirectory() as tmp:
        harness = Path(tmp) / "module_eval_harness.js"
        exprfile = Path(tmp) / "expr.js"
        harness.write_text(_MODULE_EVAL_HARNESS, encoding="utf-8")
        exprfile.write_text(expr, encoding="utf-8")
        result = subprocess.run(
            [NODE, str(harness), str(PURE_JS), str(exprfile)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return json.loads(result.stdout)


def _config_call(config_name, method, *args):
    """调 40-bibliography.js 里某个 *_LOOKUP 配置对象的回调（describe/validate/…）。

    这些回调承载三套联网补全的全部差异（请求字段、校验文案、三条状态文案、catch
    文案、CNKI 的 query_notice/open_url）。runLookup 骨架只是把它们按固定顺序串起来，
    所以逐一验证回调即覆盖 Phase 4 步骤4 的全部行为测试点。配置对象定义在
    40-bibliography.js，需连同 06-pure.js 一起进同一 eval。"""

    bib = ROOT / "src" / "me_finder" / "static" / "js" / "40-bibliography.js"
    call = "module.exports.lookupConfigs.%s.%s(%s)" % (
        config_name, method, ",".join(json.dumps(a) for a in args)
    )
    expr = "(function(){%s\n%s\nreturn %s;})()" % (
        _FRONTEND_STORE_STUB,
        bib.read_text(encoding="utf-8"),
        call,
    )
    return _module_eval(expr)


def _bib_eval(tail):
    """在 06-pure.js + 40-bibliography.js 同一 eval 里跑 tail（可含语句与 return）。

    _config_call 只能调单个回调；当用例需要改写内部桩（如把 collectBibliographicForm
    换成返回固定表单）或读取内部 let（cnkiLookupState）时，用本函数注入任意尾巴。
    CNKI 的 resetState 会经 cnkiSearchUrlFromForm 读表单、saveErrorState 直接写
    cnkiLookupState，两者都要靠这条通道验证。"""

    bib = ROOT / "src" / "me_finder" / "static" / "js" / "40-bibliography.js"
    expr = "(function(){%s\n%s\n%s})()" % (
        _FRONTEND_STORE_STUB,
        bib.read_text(encoding="utf-8"),
        tail,
    )
    return _module_eval(expr)


# 最小 DOM 桩：只实现候选卡构造用到的接口，并按插入顺序序列化为 HTML，
# 以便 C5 的节点构造与 C4 golden 字符串逐字比对。
_FAKE_DOM = r"""
function __escText(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
function __escAttr(s) { return __escText(s).replace(/"/g, '&quot;'); }
function __element(tag) {
  var attrs = [];
  var node = {tag: tag, children: [], dataset: {},
    setAttribute: function(name, value) {
      attrs = attrs.filter(function(pair) { return pair[0] !== name; });
      attrs.push([name, String(value)]);
    },
    appendChild: function(child) {
      if (child && child.fragment) child.children.forEach(function(c) { node.children.push(c); });
      else node.children.push(child);
      return child;
    },
    get outerHTML() {
      var parts = [];
      if (this.className) parts.push('class="' + __escAttr(this.className) + '"');
      if (this.type) parts.push('type="' + __escAttr(this.type) + '"');
      attrs.forEach(function(pair) { parts.push(pair[0] + '="' + __escAttr(pair[1]) + '"'); });
      Object.keys(this.dataset).forEach(function(key) {
        parts.push('data-' + key.replace(/[A-Z]/g, function(c) { return '-' + c.toLowerCase(); })
          + '="' + __escAttr(node.dataset[key]) + '"');
      });
      var inner = this.children.map(function(c) { return c.text != null ? __escText(c.text) : c.outerHTML; }).join('');
      if (this.textContent != null && !this.children.length) inner = __escText(this.textContent);
      else if (this.textContent != null) inner = __escText(this.textContent) + inner;
      return '<' + tag + (parts.length ? ' ' + parts.join(' ') : '') + '>' + inner + '</' + tag + '>';
    }};
  return node;
}
var document = {
  createElement: __element,
  createElementNS: function(_ns, tag) { return __element(tag); },
  createTextNode: function(text) { return {text: String(text)}; },
  createDocumentFragment: function() {
    var fragment = {fragment: true, children: [], appendChild: function(c) { this.children.push(c); return c; }};
    return fragment;
  },
  querySelectorAll: function() { return []; },
  getElementById: function() { return null; }
};
function __fragmentHTML(fragment) { return fragment.children.map(function(c) { return c.outerHTML; }).join(''); }
"""


@unittest.skipUnless(NODE, "node 不可用，跳过候选卡 DOM golden 测试")
class CandidateCardDomGoldenTests(unittest.TestCase):
    """C5 把候选卡改为节点构造后，渲染结果仍须与 C4 golden 逐字一致。

    覆盖 high/medium/low/无级别、有无 score/reasons/conflicts、ISBN/DOI 后缀、
    标题与详情兜底，以及知网三按钮与图书/Crossref 单按钮的差异。
    """

    FIXTURE = ROOT / "tests" / "fixtures" / "candidate_cards_golden.json"

    def test_cards_match_pre_refactor_golden(self):
        fixture = json.loads(self.FIXTURE.read_text(encoding="utf-8"))
        tail = _FAKE_DOM + (
            "var sid = %s; var cs = %s; var out = {};"
            "var configs = module.exports.lookupConfigs;"
            "[['cnki', configs.CNKI_LOOKUP], ['book', configs.BOOK_LOOKUP],"
            " ['crossref', configs.CROSSREF_LOOKUP]].forEach(function(pair) {"
            "  pair[1].stateMap[sid] = {candidates: cs};"
            "  out[pair[0]] = __fragmentHTML(pair[1].listNode(sid));"
            "});"
            "return out;"
        ) % (json.dumps(fixture["sourceId"]), json.dumps(fixture["candidates"]))
        got = _bib_eval(tail)
        for key in ("cnki", "book", "crossref"):
            self.assertEqual(got[key], fixture["expected"][key],
                             f"{key} 候选卡 DOM 渲染与 C4 golden 不一致")

    def test_candidate_text_is_not_parsed_as_html(self):
        tail = _FAKE_DOM + (
            "var cfg = module.exports.lookupConfigs.CNKI_LOOKUP;"
            "cfg.stateMap['s'] = {candidates: [{metadata: {title: '<img src=x>&'}, match: {}}]};"
            "var card = cfg.listNode('s').children[0];"
            "return card.children[0].children[0].textContent;"
        )
        self.assertEqual(_bib_eval(tail), "<img src=x>&")


@unittest.skipUnless(NODE, "node 不可用，跳过书目菜单事件测试")
class BibMenuDelegationTests(unittest.TestCase):
    def test_paste_action_receives_event_and_opens_panel(self):
        result = _bib_eval("""
var panel = {hidden: true};
var stopped = 0;
var document = {
  querySelectorAll: function() { return []; },
  getElementById: function(id) { return id === 'bib-citation-panel' ? panel : null; }
};
MEFinderActions.actions.bibMenuAction(
  {stopPropagation: function() { stopped++; }},
  {dataset: {menuAction: 'paste', sourceId: "a'\\\"<b>&"}}
);
return {panelOpen: !panel.hidden, stopped: stopped};
""")
        self.assertEqual(result, {"panelOpen": True, "stopped": 1})


@unittest.skipUnless(NODE, "node 不可用，跳过书目详情事件测试")
class BibliographicDetailDelegationTests(unittest.TestCase):
    def test_detail_actions_are_registered(self):
        names = _bib_eval("return Object.keys(MEFinderActions.actions);")
        for name in ("enterBibEdit", "exitBibEdit", "bibEditAndRun", "bibRunLookup",
                     "setBibliographicType", "lookupGoogleBooks",
                     "detectBibliographicMetadata", "saveBibliographicMetadata",
                     "pickBibLanguage", "openBibLanguageSelect", "bibToggleMenu",
                     "parseCnkiCitationText"):
            self.assertIn(name, names)

    def test_special_source_id_is_data_in_read_and_edit_views(self):
        source = (ROOT / "src/me_finder/static/js/40-bibliography.js").read_text(encoding="utf-8")
        self.assertIn("node.dataset.sourceId = sid", source)
        self.assertIn("button.dataset.sourceId = sid", source)
        self.assertIn("host.appendChild(bibEditMode[src.source_file_id] ? bibliographicEditorNode(src) : bibliographicReadNode(src))", source)
        self.assertNotIn("innerHTML", source)

    def test_language_selection_marks_clicked_option(self):
        result = _bib_eval("""
var hidden = {value: ''};
var label = {textContent: ''};
var selected = [];
var menu = {querySelectorAll: function() { return selected; }};
var button = {dataset: {code: 'fr', label: 'Français'},
  classList: {add: function(name) { selected.push(name); }}};
var stopped = 0;
var document = {
  getElementById: function(id) {
    return id === 'bib-language' ? hidden : (id === 'bib-language-value' ? label : null);
  },
  querySelector: function() { return menu; }
};
MEFinderActions.actions.pickBibLanguage(
  {stopPropagation: function() { stopped++; }}, button);
return {code: hidden.value, label: label.textContent,
  selected: selected, stopped: stopped};
""")
        self.assertEqual(result, {"code": "fr", "label": "Français",
                                  "selected": ["is-selected"], "stopped": 1})

    def test_menu_triggers_forward_event_and_id(self):
        result = _bib_eval("""
var calls = [];
var openVersionSelect = function(event, id) { calls.push(['language', event.tag, id]); };
var document = {getElementById: function(id) {
  calls.push(['lookup', id]);
  return null;
}};
MEFinderActions.actions.openBibLanguageSelect(
  {tag: 'click'}, {dataset: {selectId: 'bib-language-select'}});
MEFinderActions.actions.bibToggleMenu(
  {stopPropagation: function() { calls.push(['stop']); }},
  {dataset: {menuId: 'bib-source-menu'}});
return calls;
""")
        self.assertEqual(result, [["language", "click", "bib-language-select"],
                                  ["stop"], ["lookup", "bib-source-menu"]])


# 在 _FAKE_DOM 之上补一层“活” DOM：按 id 查找、replaceWith、类型按钮选择器，
# 让 setBibliographicType 能在 Node 里真实地收集表单、重建编辑器、回填字段。
_LIVE_BIB_DOM = r"""
var __root = {children: []};
function __walk(node, visit) {
  if (!node || !node.children) return null;
  for (var i = 0; i < node.children.length; i++) {
    var child = node.children[i];
    if (visit(child, node, i)) return child;
    var hit = __walk(child, visit);
    if (hit) return hit;
  }
  return null;
}
var __baseElement = __element;
__element = function(tag) {
  var node = __baseElement(tag);
  node.classList = {add: function() {}, remove: function() {}};
  node.insertBefore = function(child) { node.children.unshift(child); return child; };
  node.replaceWith = function(next) {
    __walk(__root, function(child, parent, i) {
      if (child === node) { parent.children[i] = next; return true; }
      return false;
    });
  };
  return node;
};
document.createElement = __element;
document.createElementNS = function(_ns, tag) { return __element(tag); };
document.getElementById = function(id) {
  return __walk(__root, function(child) { return child.id === id; });
};
document.querySelector = function(selector) {
  if (selector !== '#bib-doctype-control .seg-btn.active') return null;
  var control = document.getElementById('bib-doctype-control');
  return control ? __walk(control, function(child) {
    return / seg-btn(?= |$)|^seg-btn(?= |$)/.test(child.className || '') && / active(?= |$)/.test(child.className || '');
  }) : null;
};
"""


@unittest.skipUnless(NODE, "node 不可用，跳过书目类型切换测试")
class BibliographicTypeSwitchTests(unittest.TestCase):
    """切换文献类型重建表单时，已编辑的字段值不得被原始元数据覆盖。"""

    def _run(self, script):
        tail = _FAKE_DOM + _LIVE_BIB_DOM + r"""
var src = {source_file_id: 's1', source_type: 'epub', bibliographic_metadata: {
  document_type: 'book', title: '原书名', author: '原作者', journal_name: '原刊名'}};
libraryStore.sources = [src];
libraryStore.selectedId = 's1';
var host = __element('div');
host.id = 'bib-host';
host.replaceChildren = function(node) { host.children = [node]; };
host.querySelector = function() { return null; };
__root.children.push(host);
MEFinderActions.actions.enterBibEdit(null, {dataset: {sourceId: 's1'}});
function setBibliographicType(sid, docType) {
  MEFinderActions.actions.setBibliographicType(null, {dataset: {sourceId: sid, doctype: docType}});
}
function val(id) { var el = document.getElementById('bib-' + id); return el ? el.value : null; }
function set(id, v) { document.getElementById('bib-' + id).value = v; }
""" + script
        return _bib_eval(tail)

    def test_edited_title_survives_type_round_trip(self):
        result = self._run(r"""
set('title', '新书名'); set('translator', '某译者');
setBibliographicType('s1', 'journal_article');
var journal = {title: val('title'), journal: val('journal-name')};
setBibliographicType('s1', 'book');
return {journal: journal, book: {title: val('title'), translator: val('translator')}};
""")
        self.assertEqual(result, {
            "journal": {"title": "新书名", "journal": "原刊名"},
            "book": {"title": "新书名", "translator": "某译者"},
        })

    def test_cleared_field_stays_cleared_after_type_switch(self):
        result = self._run(r"""
set('author', '');
setBibliographicType('s1', 'thesis');
return val('author');
""")
        self.assertEqual(result, "")


def _import_eval(tail):
    """在纯函数、任务服务与导入界面装配后执行框选助手。

    框选 marquee 生命周期助手 begin/end 触碰 document/window，无法当纯函数测；
    用 tail 注入极小 DOM 桩驱动，保留真实任务服务的装配与 configure 接线。"""

    imp = ROOT / "src" / "me_finder" / "static" / "js" / "80-import.js"
    jobs = imp.with_name("78-import-jobs.js")
    expr = "(function(){%s\nfunction showToast() {}\nasync function showAppConfirm() {}\n%s\n%s\n%s})()" % (
        _FRONTEND_STORE_STUB,
        jobs.read_text(encoding="utf-8"),
        imp.read_text(encoding="utf-8"),
        tail,
    )
    return _module_eval(expr)


def _vision_eval(tail):
    """在 70/71 视觉模块同一 eval 里跑 tail（可注入 DOM 桩与 return）。

    视觉 API 下拉的 hide/revealVisionPop 触碰 DOM，用 tail 注入极小桩驱动。
    两个 IIFE 顶层只登记函数与模块 API，不触发 DOM 读写。"""

    js_dir = ROOT / "src" / "me_finder" / "static" / "js"
    runtime = js_dir / "70-vision.js"
    providers = js_dir / "71-vision-providers.js"
    api = js_dir / "07-api.js"  # 两个模块经统一请求出口发请求
    task_state = js_dir / "14-task-state.js"  # 70-vision 的轮询与操作共用请求代次
    pure = js_dir / "06-pure.js"  # 字节数与剩余时间文案
    mineru_view = js_dir / "70-managed-mineru-view.js"  # 托管 MinerU 卡片视图（无 Vue 时只有 store）
    expr = "(function(){%s\n%s\n%s\n%s\n%s\n%s\n%s\n%s})()" % (
        _FRONTEND_STORE_STUB,
        pure.read_text(encoding="utf-8"),
        api.read_text(encoding="utf-8"),
        task_state.read_text(encoding="utf-8"),
        mineru_view.read_text(encoding="utf-8"),
        runtime.read_text(encoding="utf-8"),
        providers.read_text(encoding="utf-8"),
        tail,
    )
    return _module_eval(expr)


# 极小 DOM 元素桩：只实现两个助手用到的表面（classList/appendChild/remove/
# 指针捕获/querySelectorAll），并把关键调用录进字段供断言。
_DOM_STUB = r"""
function mkEl() {
  var cls = {};
  var self = {
    className: '', _tag: '', _appended: [], _removed: false,
    _captured: [], _released: [], _dragTargets: [], _lastSelector: null,
    classList: {
      add: function (c) { cls[c] = true; },
      remove: function (c) { delete cls[c]; },
      contains: function (c) { return !!cls[c]; }
    },
    _has: function (c) { return !!cls[c]; },
    appendChild: function (x) { self._appended.push(x); },
    setPointerCapture: function (id) { self._captured.push(id); },
    releasePointerCapture: function (id) { self._released.push(id); },
    remove: function () { self._removed = true; },
    querySelectorAll: function (sel) { self._lastSelector = sel; return self._dragTargets; }
  };
  return self;
}
"""


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class DragSelectionMarqueeLifecycleTests(unittest.TestCase):
    """框选 marquee 生命周期助手（Phase 4 步骤2 抽出）：文献库与扫描结果两套框选
    此前逐字重复的“建框/收尾”样板，抽成 begin/end 两个助手，差异只剩宿主容器与
    类名/选择器。这里用 DOM 桩验证两个助手的副作用契约。"""

    def test_begin_creates_marquee_and_enters_drag_state(self):
        tail = _DOM_STUB + r"""
        var selCleared = false;
        var appWindow = {getSelection: function () {
          return {removeAllRanges: function () { selCleared = true; }};
        }};
        var body = mkEl();
        var appDocument = {body: body, createElement: function (tag) {
          var e = mkEl(); e._tag = tag; return e;
        }};
        var container = mkEl();
        var state = {};
        module.exports.beginDragSelectionMarquee(
          state, container, 'library-selection-marquee', {pointerId: 7},
          {document: appDocument, window: appWindow}
        );
        return {
          started: state.started,
          marqueeTag: state.marquee._tag,
          marqueeClass: state.marquee.className,
          appendedToBody: body._appended.indexOf(state.marquee) >= 0,
          containerHasDragSelecting: container._has('is-drag-selecting'),
          captured: container._captured,
          selCleared: selCleared
        };
        """
        self.assertEqual(_import_eval(tail), {
            "started": True,
            "marqueeTag": "div",
            "marqueeClass": "library-selection-marquee",
            "appendedToBody": True,
            "containerHasDragSelecting": True,
            "captured": [7],
            "selCleared": True,
        })

    def test_begin_passes_through_marquee_class_verbatim(self):
        # 扫描结果那套只有类名不同，助手须原样透传，不得改写。
        tail = _DOM_STUB + r"""
        var appWindow = {getSelection: function () { return {removeAllRanges: function () {}}; }};
        var appDocument = {body: mkEl(), createElement: function (t) { var e = mkEl(); e._tag = t; return e; }};
        var state = {};
        module.exports.beginDragSelectionMarquee(
          state, mkEl(), 'scan-selection-marquee', {pointerId: 1},
          {document: appDocument, window: appWindow}
        );
        return state.marquee.className;
        """
        self.assertEqual(_import_eval(tail), "scan-selection-marquee")

    def test_end_clears_targets_and_releases(self):
        tail = _DOM_STUB + r"""
        var container = mkEl();
        container.classList.add('is-drag-selecting');
        var t1 = mkEl(); t1.classList.add('is-drag-target');
        var t2 = mkEl(); t2.classList.add('is-drag-target');
        container._dragTargets = [t1, t2];
        var marquee = mkEl();
        var state = {marquee: marquee, started: true};
        module.exports.endDragSelectionMarquee(state, container, '.scan-row', {pointerId: 3});
        return {
          usedSelector: container._lastSelector,
          containerHasDragSelecting: container._has('is-drag-selecting'),
          t1HasTarget: t1._has('is-drag-target'),
          t2HasTarget: t2._has('is-drag-target'),
          marqueeRemoved: marquee._removed,
          released: container._released
        };
        """
        self.assertEqual(_import_eval(tail), {
            "usedSelector": ".scan-row.is-drag-target",
            "containerHasDragSelecting": False,
            "t1HasTarget": False,
            "t2HasTarget": False,
            "marqueeRemoved": True,
            "released": [3],
        })

    def test_end_composes_library_selector(self):
        # 文献库那套选择器不同，助手须拼成 '<sel>.is-drag-target'。
        tail = _DOM_STUB + r"""
        var container = mkEl();
        module.exports.endDragSelectionMarquee(
          {marquee: null}, container, '.library-entry', {pointerId: 9}
        );
        return {selector: container._lastSelector, released: container._released};
        """
        # state.marquee 为 null 时不得抛错，仍照常释放指针。
        self.assertEqual(_import_eval(tail), {
            "selector": ".library-entry.is-drag-target",
            "released": [9],
        })


# 视觉下拉弹层的极小 DOM 桩：pop 需 hidden/replaceChildren/querySelector，input 需
# setAttribute，选中项需 scrollIntoView。
_VISION_POP_STUB = r"""
function mkInput() {
  var attrs = {};
  return {_attrs: attrs, setAttribute: function (k, v) { attrs[k] = v; }};
}
function mkPop(activeEl) {
  return {
    hidden: null, children: ['STALE'], _active: activeEl || null,
    replaceChildren: function () { this.children = Array.from(arguments); },
    querySelector: function (sel) { this._lastSelector = sel; return this._active; }
  };
}
function mkActive() {
  return {_scrolled: null, scrollIntoView: function (o) { this._scrolled = o; }};
}
"""


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class VisionPopVisibilityTests(unittest.TestCase):
    """视觉 API 两套下拉（base/model）的弹层可见性样板抽成 hide/revealVisionPop
    共用助手（Phase 4 步骤3）。两套 render 各自的分组、头像与 visionModelFlat
    填充保持两份不动；这里只验证抽出的可见性助手契约。"""

    def test_hide_clears_and_collapses(self):
        tail = _VISION_POP_STUB + r"""
        var pop = mkPop();
        var input = mkInput();
        module.exports.hideVisionPop(pop, input);
        return {hidden: pop.hidden, children: pop.children, aria: input._attrs['aria-expanded']};
        """
        self.assertEqual(_vision_eval(tail),
                         {"hidden": True, "children": [], "aria": "false"})

    def test_hide_tolerates_missing_input(self):
        tail = _VISION_POP_STUB + r"""
        var pop = mkPop();
        module.exports.hideVisionPop(pop, null);
        return {hidden: pop.hidden, children: pop.children};
        """
        self.assertEqual(_vision_eval(tail), {"hidden": True, "children": []})

    def test_reveal_shows_and_scrolls_active_into_view(self):
        tail = _VISION_POP_STUB + r"""
        var active = mkActive();
        var pop = mkPop(active);
        var input = mkInput();
        module.exports.revealVisionPop(pop, input);
        return {
          hidden: pop.hidden,
          aria: input._attrs['aria-expanded'],
          selector: pop._lastSelector,
          scrolled: active._scrolled
        };
        """
        self.assertEqual(_vision_eval(tail), {
            "hidden": False,
            "aria": "true",
            "selector": ".vision-model-item.active",
            "scrolled": {"block": "nearest"},
        })

    def test_reveal_without_active_does_not_throw(self):
        tail = _VISION_POP_STUB + r"""
        var pop = mkPop(null);
        module.exports.revealVisionPop(pop, null);
        return {hidden: pop.hidden, selector: pop._lastSelector};
        """
        self.assertEqual(_vision_eval(tail),
                         {"hidden": False, "selector": ".vision-model-item.active"})


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class MineruLocalDisplayTests(unittest.TestCase):
    """自行部署的服务不应被托管安装卡片误报为普通“未安装”。"""

    def test_external_deployment_is_distinguished_from_managed_runtime(self):
        tail = r"""
        function el() { return {textContent:'', className:'', hidden:false, disabled:false}; }
        var elements = {};
        [
          'managed-mineru-hardware', 'managed-mineru-pipeline-state',
          'managed-mineru-pipeline-install', 'managed-mineru-pipeline-start',
          'managed-mineru-pipeline-stop', 'managed-mineru-pipeline-uninstall',
          'managed-mineru-pipeline-cancel', 'managed-mineru-auto-install',
          'managed-mineru-hint'
        ].forEach(function(id) { elements[id] = el(); });
        var vlmSection = {hidden:false};
        globalThis.document = {
          getElementById:function(id) { return elements[id] || null; },
          querySelector:function(selector) { return selector.indexOf('vlm') >= 0 ? vlmSection : null; }
        };
        parserStore.mineruLocalConfig = {enabled:true, managed:false, endpoint:'http://127.0.0.1:8000'};
        module.exports.renderManagedMineru({
          supported:true,
          hardware:{name:'CPU', recommended_profile:'pipeline'},
          service:{running:false},
          profiles:[{profile:'pipeline', display_name:'Pipeline', supported:true, installed:false, state:'not_installed'}]
        });
        var view = MEFinderManagedMineruView;
        return {
          state:view.profileView('pipeline').stateText,
          install:view.profileView('pipeline').install.label,
          auto:view.cardView().auto.label,
          hint:view.cardView().hint
        };
        """
        self.assertEqual(_vision_eval(tail), {
            "state": "未由 MEFinder 安装",
            "install": "改用托管安装",
            "auto": "改用推荐托管配置",
            "hint": (
                "已配置自部署服务 http://127.0.0.1:8000；无需重复下载。"
                "下方托管运行时为可选方案"
            ),
        })

    def test_managed_summary_stops_reporting_running_after_service_stops(self):
        tail = r"""
        function el() { return {textContent:'', className:'', hidden:false, disabled:false}; }
        var elements = {};
        [
          'mineru-local-status', 'managed-mineru-hardware',
          'managed-mineru-pipeline-state',
          'managed-mineru-pipeline-install', 'managed-mineru-pipeline-start',
          'managed-mineru-pipeline-stop', 'managed-mineru-pipeline-uninstall',
          'managed-mineru-pipeline-cancel', 'managed-mineru-auto-install',
          'managed-mineru-pipeline-progress', 'managed-mineru-hint'
        ].forEach(function(id) { elements[id] = el(); });
        globalThis.document = {
          getElementById:function(id) { return elements[id] || null; },
          querySelector:function() { return {hidden:false}; }
        };
        parserStore.mineruLocalConfig = {enabled:true, managed:true};
        var profile = {profile:'pipeline', display_name:'Pipeline', supported:true, installed:true, state:'installed'};
        module.exports.renderManagedMineru({
          supported:true,
          hardware:{name:'CPU', recommended_profile:'pipeline'},
          service:{running:true, profile:'pipeline', endpoint:'http://127.0.0.1:8000'},
          profiles:[profile]
        });
        var view = MEFinderManagedMineruView;
        var whileRunning = elements['mineru-local-status'].textContent;
        var runningEndpoint = view.profileView('pipeline').progressHint.text;
        var runningEndpointHidden = !view.profileView('pipeline').progressHint.visible;
        var hardware = view.cardView().hardware;
        var autoInstall = view.cardView().auto.label;
        var runningHint = view.cardView().hint;
        var whileVlmRunning = module.exports.managedMineruSummaryLabel(
          {enabled:true, managed:true, managed_profile:'vlm'},
          {service:{running:true, profile:'vlm'}}
        );
        // 网盘共用数据目录：配置写着托管 Pipeline，但本机（另一个系统）没装
        var missingHere = module.exports.managedMineruSummaryLabel(
          {enabled:true, managed:true, managed_profile:'pipeline'},
          {service:{running:false}, profiles:[{profile:'pipeline', supported:true, installed:false}]}
        );
        module.exports.renderManagedMineru({
          supported:true,
          hardware:{name:'CPU', recommended_profile:'pipeline'},
          service:{running:false},
          profiles:[profile]
        });
        return {
          whileRunning:whileRunning,
          runningEndpoint:runningEndpoint,
          runningEndpointHidden:runningEndpointHidden,
          hardware:hardware,
          autoInstall:autoInstall,
          runningHint:runningHint,
          whileVlmRunning:whileVlmRunning,
          missingHere:missingHere,
          afterStop:elements['mineru-local-status'].textContent,
          state:view.profileView('pipeline').stateText,
          startHidden:!view.profileView('pipeline').start.visible,
          stopHidden:!view.profileView('pipeline').stop.visible
        };
        """
        self.assertEqual(_vision_eval(tail), {
            "whileRunning": "Pipeline 运行中",
            "runningEndpoint": "运行于 http://127.0.0.1:8000",
            "runningEndpointHidden": False,
            "hardware": "当前设备：CPU · 推荐 Pipeline",
            "autoInstall": "已安装",
            "runningHint": "",
            "whileVlmRunning": "VLM 运行中",
            "missingHere": "本机未安装",
            "afterStop": "已配置，未启动",
            "state": "已安装",
            "startHidden": False,
            "stopHidden": True,
        })

    def test_shared_endpoint_name_does_not_include_its_vision_model(self):
        tail = r"""
        var fields = {
          'vision-provider-id':{value:''},
          'vision-provider-name':{value:''},
          'vision-api-base':{value:'https://dashscope.aliyuncs.com/compatible-mode/v1'},
          'vision-model':{value:'qwen-vl-ocr'},
          'vision-text-model':{value:''},
          'vision-api-key':{value:'secret'},
          'vision-save-hint':{textContent:''},
          'vision-editor-card':{inert:false, hidden:false, contains:function() { return false; }}
        };
        globalThis.document = {
          getElementById:function(id) { return fields[id] || null; }
        };
        var savedNames = [];
        globalThis.fetch = function(url, options) {
          savedNames.push(JSON.parse(options.body).provider.name);
          return Promise.resolve({ok:false, json:async function() { return {error:'save refused'}; }});
        };
        globalThis.showToast = function() {};
        return (async function() {
          await saveVisionProvider();
          fields['vision-provider-name'].value = '通义千问';
          module.exports.setVisionNameAutoValue('通义千问');
          await saveVisionProvider();
          return savedNames;
        })();
        """
        self.assertEqual(
            _vision_eval(tail),
            ["通义千问", "通义千问"],
        )

    def test_vlm_option_is_hidden_only_when_hardware_is_not_qualified(self):
        tail = r"""
        globalThis.document = {getElementById:function() { return null; }};
        module.exports.renderManagedMineru({hardware:{vlm_supported:false}, profiles:[], service:{}});
        var cpuOnly = MEFinderManagedMineruView.cardView().vlmHidden;
        module.exports.renderManagedMineru({hardware:{vlm_supported:true}, profiles:[], service:{}});
        return {cpuOnly:cpuOnly, gpuCapable:MEFinderManagedMineruView.cardView().vlmHidden};
        """
        self.assertEqual(_vision_eval(tail), {
            "cpuOnly": True,
            "gpuCapable": False,
        })

    def test_transfer_summary_uses_gigabytes_speed_and_estimated_total(self):
        tail = r"""
        return MEFinderManagedMineruView.transferSummary({
          downloaded_bytes:1073741824,
          total_bytes:2147483648,
          total_is_estimate:true,
          download_speed_bps:10485760,
          eta_seconds:103
        });
        """
        self.assertEqual(
            _vision_eval(tail),
            "已下载 1.00 GB / 约 2.00 GB · 10.0 MB/s · 预计剩余约 2 分钟",
        )

    def test_transfer_summary_marks_paused_payload_as_network_or_processing(self):
        tail = r"""
        return MEFinderManagedMineruView.transferSummary({
          downloaded_bytes:686817280,
          total_bytes:2328028720,
          total_is_estimate:true,
          download_speed_bps:0,
          eta_seconds:null
        });
        """
        self.assertEqual(
            _vision_eval(tail),
            "已下载 655.0 MB / 约 2.17 GB · 网络波动或正在处理分片…",
        )

    def test_proxy_failure_is_presented_as_concise_chinese(self):
        tail = r"""
        return MEFinderManagedMineruView.errorText(
          'MinerU 安装子进程退出 2：Failed to fetch: `https://pypi.org/simple/mineru/` Caused by: tunnel error: unsuccessful'
        );
        """
        self.assertEqual(
            _vision_eval(tail),
            "无法连接 PyPI，请检查网络或代理后重试",
        )

    def test_huggingface_failure_is_presented_as_concise_chinese(self):
        tail = r"""
        return MEFinderManagedMineruView.errorText(
          'huggingface_hub/file_download.py xet_get OSError: I/O error: error decoding response body'
        );
        """
        self.assertEqual(
            _vision_eval(tail),
            "模型下载网络中断，请检查网络或代理后重试",
        )


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class CrossrefLookupConfigTests(unittest.TestCase):
    """Crossref 走 runLookup 工厂后，CROSSREF_LOOKUP 回调须复现原 lookupCrossref 行为。"""

    def test_build_request_keeps_only_crossref_fields(self):
        form = {"title": "T", "author": "A", "publish_year": "2020",
                "doi": "D", "isbn": "X", "journal_name": "J", "issn": "S"}
        self.assertEqual(
            _config_call("CROSSREF_LOOKUP", "buildRequest", form),
            {"title": "T", "author": "A", "publish_year": "2020", "doi": "D"},
        )

    def test_validate_requires_doi_or_title(self):
        self.assertEqual(_config_call("CROSSREF_LOOKUP", "validate", {}),
                         "请先填写 DOI 或篇名")
        self.assertIsNone(_config_call("CROSSREF_LOOKUP", "validate", {"title": "T"}))
        self.assertIsNone(_config_call("CROSSREF_LOOKUP", "validate", {"doi": "D"}))

    def test_describe_three_branches(self):
        self.assertEqual(
            _config_call("CROSSREF_LOOKUP", "describe", {"candidates": []}),
            {"message": "Crossref 未找到匹配文献，可核对 DOI/篇名或手动填写", "warning": True})
        self.assertEqual(
            _config_call("CROSSREF_LOOKUP", "describe",
                         {"candidates": [{"match": {"level": "high"}}]}),
            {"message": "找到 1 条高匹配文献，请核对后补全", "warning": False})
        self.assertEqual(
            _config_call("CROSSREF_LOOKUP", "describe", {"candidates": [{}, {}]}),
            {"message": "找到 2 条候选，请选择正确的文献", "warning": True})

    def test_on_error_passes_message_through(self):
        self.assertEqual(
            _config_call("CROSSREF_LOOKUP", "onError", {"message": "boom"}),
            {"message": "boom", "warning": True})


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class BookLookupConfigTests(unittest.TestCase):
    """Books 走 runLookup 工厂后，BOOK_LOOKUP 回调须复现原 lookupGoogleBooks 行为。"""

    def test_build_request_keeps_only_book_fields(self):
        form = {"title": "T", "author": "A", "publish_year": "2020",
                "isbn": "978", "doi": "D", "journal_name": "J"}
        self.assertEqual(
            _config_call("BOOK_LOOKUP", "buildRequest", form),
            {"title": "T", "author": "A", "publish_year": "2020", "isbn": "978"},
        )

    def test_validate_requires_isbn_or_title(self):
        self.assertEqual(_config_call("BOOK_LOOKUP", "validate", {}),
                         "请先填写 ISBN 或书名")
        self.assertIsNone(_config_call("BOOK_LOOKUP", "validate", {"title": "T"}))
        self.assertIsNone(_config_call("BOOK_LOOKUP", "validate", {"isbn": "978"}))

    def test_describe_three_branches(self):
        self.assertEqual(
            _config_call("BOOK_LOOKUP", "describe", {"candidates": []}),
            {"message": "未找到匹配图书，可核对 ISBN/书名或手动填写", "warning": True})
        self.assertEqual(
            _config_call("BOOK_LOOKUP", "describe",
                         {"candidates": [{"match": {"level": "high"}}]}),
            {"message": "找到 1 条高匹配图书，请核对后补全", "warning": False})
        self.assertEqual(
            _config_call("BOOK_LOOKUP", "describe", {"candidates": [{}, {}, {}]}),
            {"message": "找到 3 条候选，请选择正确的图书", "warning": True})

    def test_on_error_passes_message_through(self):
        self.assertEqual(
            _config_call("BOOK_LOOKUP", "onError", {"message": "boom"}),
            {"message": "boom", "warning": True})


@unittest.skipUnless(NODE, "node 不可用，跳过纯逻辑执行测试")
class CnkiLookupConfigTests(unittest.TestCase):
    """CNKI 走 runLookup 工厂后，CNKI_LOOKUP 回调须复现原 lookupCnkiMetadata 行为。

    CNKI 比 Crossref/Book 多两条独有分支：resetState 预填 open_url（cnkiSearchUrlFromForm）
    与 saveErrorState 在服务端回带 open_url 时改写状态；describe 还带 query_notice 前缀。
    这几处正是步骤4c 迁移后最易走样的地方，单列验证。"""

    def test_build_request_keeps_six_cnki_fields(self):
        form = {"title": "T", "author": "A", "publish_year": "2020",
                "journal_name": "J", "doi": "D", "issn": "S",
                "isbn": "X", "publisher": "P"}
        self.assertEqual(
            _config_call("CNKI_LOOKUP", "buildRequest", form),
            {"title": "T", "author": "A", "publish_year": "2020",
             "journal_name": "J", "doi": "D", "issn": "S"},
        )

    def test_validate_requires_title_or_doi(self):
        self.assertEqual(_config_call("CNKI_LOOKUP", "validate", {}),
                         "请先填写篇名或 DOI")
        self.assertIsNone(_config_call("CNKI_LOOKUP", "validate", {"title": "T"}))
        self.assertIsNone(_config_call("CNKI_LOOKUP", "validate", {"doi": "D"}))

    def test_describe_three_branches(self):
        self.assertEqual(
            _config_call("CNKI_LOOKUP", "describe", {"candidates": []}),
            {"message": "知网未返回候选，可打开知网检索或粘贴引用文字", "warning": True})
        self.assertEqual(
            _config_call("CNKI_LOOKUP", "describe",
                         {"candidates": [{"match": {"level": "high"}}]}),
            {"message": "找到 1 条高匹配候选，请核对后获取完整题录", "warning": False})
        self.assertEqual(
            _config_call("CNKI_LOOKUP", "describe", {"candidates": [{}, {}]}),
            {"message": "找到 2 条候选，请选择正确记录", "warning": True})

    def test_describe_single_non_high_uses_multi_branch(self):
        # 单条但非 high：走“多条”文案与 warning=true（非高匹配不给绿灯）。
        self.assertEqual(
            _config_call("CNKI_LOOKUP", "describe",
                         {"candidates": [{"match": {"level": "medium"}}]}),
            {"message": "找到 1 条候选，请选择正确记录", "warning": True})

    def test_describe_prefixes_query_notice(self):
        self.assertEqual(
            _config_call("CNKI_LOOKUP", "describe",
                         {"candidates": [], "query_notice": "仅按篇名检索"}),
            {"message": "仅按篇名检索；知网未返回候选，可打开知网检索或粘贴引用文字",
             "warning": True})
        self.assertEqual(
            _config_call("CNKI_LOOKUP", "describe",
                         {"candidates": [{"match": {"level": "high"}}],
                          "query_notice": "已用 DOI 精确匹配"}),
            {"message": "已用 DOI 精确匹配；找到 1 条高匹配候选，请核对后获取完整题录",
             "warning": False})

    def test_on_error_appends_cnki_hint(self):
        self.assertEqual(
            _config_call("CNKI_LOOKUP", "onError", {"message": "boom"}),
            {"message": "boom；可打开知网检索或粘贴引用文字", "warning": True})

    def test_reset_state_prefills_open_url_from_form(self):
        # resetState 忽略入参 form，改经 cnkiSearchUrlFromForm 现读表单预填 open_url。
        tail = (
            "var bib = module.exports;"
            "var dependencies = {collectBibliographicForm:function(){"
            "return {doi:'', title:'知网标题'};}};"
            "return {got:bib.lookupConfigs.CNKI_LOOKUP.resetState({}, dependencies),"
            " expected_url:bib.cnkiSearchUrlFromForm(dependencies)};"
        )
        result = _bib_eval(tail)
        self.assertEqual(result["got"]["candidates"], [])
        self.assertEqual(result["got"]["open_url"], result["expected_url"])
        self.assertTrue(result["got"]["open_url"].startswith(
            "https://oversea.cnki.net/"))

    def test_save_error_state_stores_open_url_when_present(self):
        tail = ("module.exports.lookupConfigs.CNKI_LOOKUP.saveErrorState({open_url:'U'}, 's1');"
                "return module.exports.cnkiLookupState;")
        self.assertEqual(_bib_eval(tail),
                         {"s1": {"candidates": [], "open_url": "U"}})

    def test_save_error_state_is_noop_without_open_url(self):
        tail = ("module.exports.lookupConfigs.CNKI_LOOKUP.saveErrorState({error:'e'}, 's1');"
                "return module.exports.cnkiLookupState;")
        self.assertEqual(_bib_eval(tail), {})


@unittest.skipUnless(NODE, "node 不可用，跳过解析设置状态回归")
class ParserSettingsStatusTests(unittest.TestCase):
    def test_parser_settings_status_contract(self):
        result = subprocess.run(
            [NODE, "--test", str(ROOT / "tests" / "parser_settings_status_regression.cjs")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
