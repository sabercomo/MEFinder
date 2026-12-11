"""前端资源装配的回归网。

`web.py` 在导入时把 templates/index.html 与 static/ 下的 CSS、JS 拼成一个单文件
HTML 字符串。本模块守住这条装配链本身：占位标记必须全部被替换、每个资源文件的
正文必须真的进入产物、拼装长度必须与各部分长度吻合。

拆分 app.js / app.css 为多个小文件时，这些断言证明"搬家"没有丢内容、没有改顺序。
"""

import hashlib
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.me_finder import __version__
from src.me_finder.web import HTML, render_html
from src.me_finder.web_assets import PACKAGE_DIR

# 装配后必须一个都不剩的占位标记。
PLACEHOLDERS = (
    "/*__APP_CSS__*/",
    "/*__READER_CSS__*/",
    "//__APP_JS__",
    "//__READER_JS__",
    "//__VUE_JS__",
    "//__KATEX_JS__",
    "__APP_VERSION__",
)

TOP_LEVEL_JS_DECLARATION = re.compile(
    r"^(?:(?:async\s+)?function\s*\*?|class|let|const|var)\s+"
    r"([A-Za-z_$][\w$]*)"
)

def _split_dir_assets(subdir, suffix):
    """某个资源目录下的拆分文件，按文件名排序 —— 顺序即加载顺序。"""

    directory = PACKAGE_DIR / subdir
    if not directory.is_dir():
        return ()
    return tuple(
        f"{subdir}/{path.name}"
        for path in sorted(directory.glob(f"*{suffix}"), key=lambda p: p.name)
    )


def _split_js_assets():
    return _split_dir_assets("static/js", ".js")


def _reader_js_assets():
    return _split_dir_assets("static/reader", ".js")


def _split_css_assets():
    return _split_dir_assets("static/css", ".css")


# 必须被装进产物的静态资源；拆分后在此追加新文件即可。
CSS_ASSETS = _split_css_assets() + ("static/reader.css",)

JS_ASSETS = _split_js_assets() + _reader_js_assets()

# 第三方随包文件：压缩代码不走自有 JS 的逐行守卫，单独钉版本与哈希。
VENDOR_JS_ASSETS = ("static/vendor/vue.global.prod.js", "static/vendor/katex.min.js")


def _read(relative):
    return (PACKAGE_DIR / relative).read_text(encoding="utf-8")


def _existing(relatives):
    return [rel for rel in relatives if (PACKAGE_DIR / rel).is_file()]


class FrontendAssetAssemblyTests(unittest.TestCase):
    def test_c4_inline_events_and_inner_html_do_not_increase(self):
        template = _read("templates/index.html")
        self.assertLessEqual(
            len(re.findall(r"\bon(?:click|change|input)\s*=", template)), 0
        )
        inner_html_baseline = {
            "20-search.js": 0, "25-toast.js": 0, "30-library.js": 0,
            "40-bibliography.js": 0, "50-calibration.js": 0,
            "60-settings.js": 0, "62-zotero.js": 0, "64-settings-model.js": 0, "70-vision.js": 0,
            "71-vision-providers.js": 0, "72-vision-stats.js": 0,
            "79-import-batch.js": 0, "80-import.js": 0,
        }
        for relative in _split_js_assets():
            name = Path(relative).name
            self.assertLessEqual(_read(relative).count("innerHTML"),
                                 inner_html_baseline.get(name, 0), name)
        inline_attribute = re.compile(
            r"(?<![.\w])on(?:click|change|input|paste|keydown|submit|cancel|dblclick)\s*="
        )
        for relative in _split_js_assets():
            self.assertNotRegex(_read(relative), inline_attribute, relative)

    def test_template_has_no_inline_events(self):
        template = _read("templates/index.html")
        self.assertNotRegex(template, r"\bon(?:click|change|input|keydown|dblclick|cancel|submit)\s*=")
        self.assertIn('data-action="', template)
        self.assertIn('data-action-change="', template)
        self.assertIn('data-action-input="', template)
        names = set(re.findall(r'data-action(?:-[a-z]+)?="(template\w+)"', template))
        registered = set(re.findall(
            r"MEFinderActions\.registerInline\('(template\w+)'",
            _read("static/js/09-template-actions.js"),
        ))
        self.assertEqual(names, registered)

    def test_generated_action_names_are_registered_once(self):
        sources = [_read(relative) for relative in _split_js_assets()]
        names = set(re.findall(
            r'data-action(?:-[a-z]+)?="([A-Za-z][A-Za-z0-9]*)"',
            "\n".join(sources),
        ))
        registered = re.findall(
            r"MEFinderActions\.register(?:Inline)?\('([A-Za-z][A-Za-z0-9]*)'",
            "\n".join(sources),
        )
        self.assertEqual(names - set(registered), set())
        self.assertEqual(len(registered), len(set(registered)))

    def test_library_entries_use_delegated_click(self):
        library = _read("static/js/30-library.js")
        self.assertIn("entry.dataset.action = 'openLibraryEntry'", library)
        self.assertNotIn('onclick="handleLibraryEntryClick(', library)
        self.assertNotIn('global.handleLibraryEntryClick =', library)

    def test_library_nested_controls_use_delegated_click(self):
        library = _read("static/js/30-library.js")
        self.assertIn("check.dataset.action = 'toggleLibraryEntrySelection'", library)
        self.assertIn("link.dataset.action = 'openLibraryWork'", library)
        self.assertNotIn('onclick="event.stopPropagation();', library)
        self.assertNotIn('global.toggleLibraryDeleteSelection =', library)

    def test_library_facets_use_delegated_click(self):
        library = _read("static/js/30-library.js")
        self.assertIn("button.dataset.action = 'setLibraryFacet'", library)
        self.assertIn("chip.dataset.action = 'removeLibraryFacet'", library)
        self.assertNotIn('onclick="setLibFacet(', library)
        self.assertNotIn('onclick="removeLibFacet(', library)
        self.assertNotIn('global.setLibFacet =', library)
        self.assertNotIn('global.removeLibFacet =', library)

    def test_pure_markup_has_no_inline_events(self):
        pure = _read("static/js/06-pure.js")
        self.assertNotRegex(pure, r"\bon(?:click|change|input)\s*=")
        self.assertIn("button.dataset.action = 'selectThemeChoice'", _read("static/js/60-settings.js"))
        self.assertIn("range.dataset.actionInput = 'updateSegmentGutter'", _read("static/js/50-calibration.js"))
        self.assertIn("checkbox.dataset.actionChange = 'handleScanCheckChange'", _read("static/js/80-import.js"))
        owners = {
            "selectThemeChoice": "60-settings.js",
            "setSegmentReadingDirection": "50-calibration.js",
            "updateSegmentGutter": "50-calibration.js",
            "setSegmentNumberStyle": "50-calibration.js",
            "setSegmentLayout": "50-calibration.js",
            "applyLibStatusFilter": "30-library.js",
            "toggleSegmentSelect": "20-search.js",
            "handleScanCheckChange": "80-import.js",
            "toggleDetailContext": "20-search.js",
        }
        for action, owner in owners.items():
            self.assertRegex(_read("static/js/" + owner),
                             rf"MEFinderActions\.register(?:Inline)?\('{action}'")

    def test_search_markup_has_no_inline_events(self):
        search = _read("static/js/20-search.js")
        self.assertNotRegex(search, r"\bon(?:click|change|input)\s*=")
        self.assertIn("searchScopeOption(group.title, count + ' 个版本', selected, 'selectSearchGroup'", search)
        self.assertIn("detailAction('打开原文', 'openSearchSource'", search)

    def test_no_placeholder_survives_assembly(self):
        for marker in PLACEHOLDERS:
            self.assertNotIn(
                marker,
                HTML,
                f"占位标记 {marker} 未被替换，说明资源装配漏掉了一步",
            )

    def test_version_is_injected(self):
        self.assertIn(f"MEFinder v{__version__}", HTML)
        self.assertIn(f"v{__version__}", HTML)

    def test_work_titles_wrap_instead_of_clipping(self):
        css = _read("static/css/45-works.css")
        match = re.search(r"\.tw-work-title \{([^}]*)\}", css)
        self.assertIsNotNone(match)
        self.assertIn("overflow-wrap: anywhere", match.group(1))
        self.assertIn("container-type: inline-size", css)

    def test_mineru_brand_asset_is_packaged(self):
        """MinerU 账号与统计页共用官方矢量标识，打包时不能漏掉。"""

        logo = PACKAGE_DIR / "static" / "brands" / "mineru.svg"
        self.assertTrue(logo.is_file())
        content = logo.read_text(encoding="utf-8")
        self.assertIn('viewBox="0 0 24 24"', content)
        self.assertIn("fill-rule=\"evenodd\"", content)

    def test_every_asset_body_reaches_the_document(self):
        """每个资源的首尾实质内容都必须出现在产物里。"""

        for relative in _existing(CSS_ASSETS + JS_ASSETS):
            text = _read(relative)
            lines = [line for line in text.splitlines() if line.strip()]
            self.assertTrue(lines, f"{relative} 是空文件")
            self.assertIn(
                lines[0],
                HTML,
                f"{relative} 的首行未进入产物",
            )
            self.assertIn(
                lines[-1],
                HTML,
                f"{relative} 的末行未进入产物",
            )

    def test_assembled_length_matches_sum_of_parts(self):
        """产物长度 = 模板 + 各资源 - 占位标记，容差为版本号替换带来的差值。"""

        template = _read("templates/index.html")
        assets = sum(
            len(_read(rel)) for rel in _existing(CSS_ASSETS + JS_ASSETS + VENDOR_JS_ASSETS)
        )
        consumed = sum(
            len(marker) for marker in PLACEHOLDERS if marker != "__APP_VERSION__"
        )
        version_delta = template.count("__APP_VERSION__") * (
            len("__APP_VERSION__") - len(__version__)
        )
        expected = len(template) + assets - consumed - version_delta
        self.assertEqual(
            len(HTML),
            expected,
            "装配长度与各部分之和不符：可能有资源被漏掉、重复拼入或顺序被改动",
        )

    def test_scripts_and_styles_are_single_blocks(self):
        """资源内联进 <style>/<script>，不引入额外的外部请求。"""

        self.assertEqual(HTML.count("<style>"), 2)
        # Vue / KaTeX / 应用脚本 / 阅读器脚本。
        self.assertEqual(HTML.count("<script>"), 4)
        self.assertNotIn('src="/static/app.js', HTML)
        self.assertNotIn('href="/static/app.css', HTML)
        self.assertNotIn("<script src=", HTML)
        self.assertNotIn('rel="stylesheet"', HTML)

    def test_material_pdf_crop_is_assembled_once_before_its_page(self):
        from src.me_finder.web_assets import READER_WINDOW_HTML

        crop_module = "// module: 31-material-pdf-crop.js"
        self.assertEqual(HTML.count(crop_module), 1)
        self.assertLess(HTML.index("// module: 22-material-tags.js"), HTML.index(crop_module))
        self.assertLess(HTML.index(crop_module), HTML.index("// module: 32-materials.js"))
        self.assertNotIn(crop_module, READER_WINDOW_HTML)

    def test_js_assets_land_inside_script_blocks(self):
        """JS 必须在 <script> 内，CSS 必须在 <style> 内，顺序不能颠倒。"""

        style_end = HTML.index("</style>")
        first_script = HTML.index("<script>", style_end)
        code_line = re.compile(
            r"^(?:async\s+function|function|let|const|var|\(function)\b"
        )
        for relative in _existing(JS_ASSETS):
            marker = next(
                line
                for line in _read(relative).splitlines()
                if code_line.match(line)
            )
            self.assertGreater(
                HTML.index(marker),
                first_script,
                f"{relative} 的内容落在 <script> 之外",
            )

    def test_reader_js_loads_after_app_js(self):
        """reader.js 依赖 app.js 的 showToast 兜底，顺序不能反。"""

        self.assertLess(
            HTML.index("function callWindowsWindow"),
            HTML.index("global.MEFinderReader"),
        )

    def test_split_js_files_load_in_filename_order(self):
        """拆分文件共享全局作用域，加载顺序必须严格等于文件名排序。"""

        split = _split_js_assets()
        self.assertGreater(len(split), 1, "static/js/ 下应有多个拆分文件")
        code_line = re.compile(
            r"^(?:async\s+function|function|let|const|var|\(function)\b"
        )
        positions = []
        for relative in split:
            marker = next(
                line
                for line in _read(relative).splitlines()
                if code_line.match(line)
            )
            positions.append((relative, HTML.index(marker)))
        self.assertEqual(
            positions,
            sorted(positions, key=lambda item: item[1]),
            f"拆分文件在产物里的先后与文件名排序不一致：{[p[0] for p in positions]}",
        )

    def test_split_css_files_load_in_filename_order(self):
        """CSS 后写的规则覆盖先写的，级联顺序必须严格等于文件名排序。"""

        split = _split_css_assets()
        self.assertGreater(len(split), 1, "static/css/ 下应有多个拆分文件")
        positions = []
        for relative in split:
            marker = next(
                line for line in _read(relative).splitlines() if line.strip()
            )
            positions.append((relative, HTML.index(marker)))
        self.assertEqual(
            positions,
            sorted(positions, key=lambda item: item[1]),
            f"拆分样式在产物里的先后与文件名排序不一致：{[p[0] for p in positions]}",
        )
        # 主题变量必须最先落地，对话框/toast 收尾。
        self.assertTrue(split[0].endswith("00-themes.css"), split[:1])
        self.assertTrue(split[-1].endswith("90-dialogs-toast.css"), split[-1:])

    def test_state_loads_first_and_init_loads_last(self):
        """00-state 定义全局变量，90-init 立即执行；两端顺序错了会直接白屏。"""

        split = _split_js_assets()
        self.assertTrue(split[0].endswith("00-state.js"), split[:1])
        self.assertTrue(split[-1].endswith("90-init.js"), split[-1:])
        self.assertLess(
            HTML.index("const searchStore = {"),
            HTML.index("async function loadMeta"),
        )

    def test_theme_injection_preserves_length(self):
        """render_html 只换 <html> 标签，不得改变其余字节。"""

        rendered = render_html("midnight")
        self.assertIn('data-theme="midnight"', rendered)
        self.assertNotIn('data-theme="frost-blue"', rendered.split(">", 1)[0])
        self.assertEqual(
            len(rendered) - len('data-theme="midnight"'),
            len(HTML) - len('data-theme="frost-blue"'),
        )

    def test_no_duplicate_top_level_js_identifiers(self):
        """共享全局作用域中的函数、类和变量均不得重名。"""

        definitions = {}
        for relative in _existing(JS_ASSETS):
            for line_number, line in enumerate(_read(relative).splitlines(), 1):
                match = TOP_LEVEL_JS_DECLARATION.match(line)
                if match:
                    definitions.setdefault(match.group(1), []).append(
                        f"{relative}:{line_number}"
                    )
        duplicates = {
            name: locations
            for name, locations in definitions.items()
            if len(locations) > 1
        }
        self.assertEqual(
            duplicates,
            {},
            f"顶层 JavaScript 标识符重名：{duplicates}",
        )

    def test_inline_handlers_have_definitions(self):
        """模板与 JS 生成的 on*= 处理器引用的函数必须真的存在。"""

        # 处理器目标既可以是顶层函数声明，也可以是 IIFE 模块（如 05-theme-engine.js）
        # 通过 `global.name =` / `window.name =` 显式挂到全局的公共符号 —— 后者在
        # 运行时同样让 onclick="name()" 可解析，所以两种都算「已定义」。
        defined = set(
            re.findall(
                r"^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(",
                HTML,
                re.MULTILINE,
            )
        )
        defined.update(
            re.findall(
                r"^\s*(?:global|window)\.([A-Za-z_$][\w$]*)\s*=",
                HTML,
                re.MULTILINE,
            )
        )
        # Namespaced commands may expose a declared function under a shorter key.
        # Only accept aliases whose implementation is actually declared above;
        # the page-export UI test also executes these handlers through the namespace.
        for alias, target in re.findall(
            r"\b([A-Za-z_$][\w$]*)\s*:\s*([A-Za-z_$][\w$]*)\s*(?=[,}])", HTML
        ):
            if target in defined:
                defined.add(alias)
        referenced = set()
        for attr in re.findall(r"\bon\w+\s*=\s*\"([^\"]*)\"", HTML):
            referenced.update(re.findall(r"\b([A-Za-z_$][\w$]*)\s*\(", attr))
        builtins = {
            "if",
            "return",
            "getElementById",
            "querySelector",
            "stopPropagation",
            "preventDefault",
            "click",
            "setTimeout",
            "void",
        }
        missing = sorted(n for n in referenced - builtins if n not in defined)
        self.assertEqual(missing, [], f"内联处理器引用了不存在的函数：{missing}")

    def test_http_requests_go_through_the_api_module(self):
        """前端请求只能经 07-api.js 发出（v0.5.7 B1 棘轮，只降不升）。

        阶段 D1 起独立阅读窗口也装配 07-api.js，reader-window.js 已清零；
        reader.js 的 configure({fetch}) 注入经 MEFinderApi.withFetch 走同一出口。
        """

        bare_fetch = re.compile(r"(?<![\w.$])fetch\(")
        allowed = {"static/js/07-api.js": 1}
        counts = {}
        for relative in sorted(
            set(_split_js_assets()) | set(_reader_js_assets()) | {"static/reader-window.js"}
        ):
            found = len(bare_fetch.findall(_read(relative)))
            if found:
                counts[relative] = found
        self.assertEqual(counts, allowed, "请改用 MEFinderApi.fetch / getJSON / postJSON")

    def test_large_domain_modules_keep_bounded_global_command_surfaces(self):
        """大型领域模块必须留在 IIFE；直接全局命令不得重新无界增长。"""

        budgets = {
            # 作品组归组命令：一键归组 / 同名合并建议 / 内嵌加入 /「加入作品组」下拉 /
            # 「生成对照」版本自定义下拉的打开与选择 / 管理弹窗手风琴的组展开与对照折叠、
            # 下拉顶部命名新建（净 45）。
            # 0.5.2 +1：管理弹窗头部「＋ 新建作品组」切换 toggleGroupCreate（净 46）。
            # 0.5.2 +1：作品组搜索框 groupSearchInputAction（净 47）。
            # 0.5.2 +1：弹窗底部一键重新对齐已有译本（净 48）。
            # 0.5.5 译本对照改版：作品组管理弹窗、范围下拉与「加入作品组」下拉移出文献库，
            # 相关 27 个直接命令删除；作品管理迁入 35-works.js 的 MEFinder.works 命名 API（净 21）。
            "static/js/30-library.js": 13,
            # 批量重新对齐队列只经 MEFinder.workQueue 命名 API 暴露。
            "static/js/34-works-queue.js": 1,
            # 译本对照页只经 MEFinder.works 命名 API 暴露，不新增直接全局命令。
            "static/js/35-works.js": 1,
            "static/js/36-works-range.js": 1,
            # +1：书目「语言」自定义下拉的选择入口 pickBibLanguage。
            "static/js/40-bibliography.js": 10,
            "static/js/60-settings.js": 26,
            "static/js/61-settings-data.js": 3,
            "static/js/63-settings-update.js": 5,
            "static/js/64-settings-model.js": 7,
            # Vue 试点：模型行视图只暴露 MEFinderAlignmentModelView 一个命名空间。
            "static/js/64-settings-model-view.js": 1,
            # Vue 试点第二块：托管 MinerU 卡片只暴露 MEFinderManagedMineruView。
            "static/js/70-managed-mineru-view.js": 1,
            # MinerU 删除改用行内委托，移除旧模板需要的全局命令。
            "static/js/70-vision.js": 21,
            "static/js/71-vision-providers.js": 8,
            "static/js/72-vision-stats.js": 4,
            "static/js/78-import-jobs.js": 1,
            "static/js/79-import-batch.js": 6,
            "static/js/80-import.js": 13,
            # 0.5.6 Zotero 来源同步：只经 MEFinder.zotero 命名 API 暴露（唯一直接赋值是
            # 命名空间 MEFinder 本身），不新增直接全局命令。
            "static/js/62-zotero.js": 1,
        }
        for relative, budget in budgets.items():
            with self.subTest(asset=relative):
                source = _read(relative)
                name = Path(relative).name
                self.assertIn(f"(function (global) {{  // module: {name}", source)
                self.assertTrue(
                    source.rstrip().endswith(
                        "}(typeof window !== 'undefined' ? window : "
                        "(typeof globalThis !== 'undefined' ? globalThis : this)));"
                    )
                )
                direct_exports = re.findall(
                    r"^\s*global\.([A-Za-z_$][\w$]*)\s*=", source, re.MULTILINE
                )
                self.assertLessEqual(
                    len(direct_exports),
                    budget,
                    f"{relative} 直接全局命令超过预算：{direct_exports}",
                )

    def test_vision_runtime_and_remote_providers_remain_separate(self):
        runtime = _read("static/js/70-vision.js")
        providers = _read("static/js/71-vision-providers.js")
        self.assertIn("global.MEFinder.parserRuntime = parserRuntimeAPI", runtime)
        self.assertNotIn("function loadVisionProviders", runtime)
        self.assertIn("global.MEFinder.visionProviders = visionProvidersAPI", providers)
        self.assertNotIn("function loadMineruConfig", providers)
        self.assertNotIn("function loadLocalOCRConfig", providers)


class FrontendAssetBaselineTests(unittest.TestCase):
    """记录基线指纹。拆分前后此值必须一致；有意改动前端时同步更新。"""

    # 0.4.7 主题修正及本地 OCR 设置、导入状态接入后同步更新。
    # 0.4.7 后续：本地 OCR 一键安装、进度、取消、重新验证和卸载入口。
    # 0.4.7 后续：稳定安装状态，补充传输估时，并对齐解析设置保存操作。
    # 0.4.7 后续：统一 MinerU 与其他解析接口的编辑表单视觉结构。
    # 0.4.7 后续：补充本地 OCR 自动路由说明，收紧未配置的视觉 API 入口。
    # 0.4.7 后续：本地 MinerU Pipeline/VLM 托管安装与组件清单更新入口。
    # 0.4.7 后续：区分自行部署 MinerU 与 MEFinder 托管安装状态。
    # 0.4.7 后续：按硬件显示托管方案，并补充 MinerU 下载进度与估时。
    # 0.4.7 后续：传递系统代理并收敛 MinerU 安装失败文案。
    # 0.4.7 后续：收敛 Hugging Face 模型下载失败文案。
    # 0.4.7 后续：区分模型分片处理与实时传输速度。
    # 0.4.7 后续：MinerU 与其他解析 API 设置页改为使用完整内容宽度。
    # 0.4.7 后续：解析接口/账号的添加编辑器改为卡片 + 标签左/控件右两栏 + 底部操作条。
    # 0.4.7 后续：收敛编辑器说明文案，MinerU Token 增加"前往获取"外链（系统浏览器）。
    # 0.4.7 后续：编辑器说明与外链统一移到输入框下方（右列），左列只留标签。
    # 0.4.7 后续：导入队列“全部取消”覆盖所有未完成任务，并仅进行一次批量确认。
    # 0.4.7 后续：MinerU 本地部署默认展开，并同步托管服务停止后的汇总状态。
    # 0.4.7 后续：MinerU 本地部署对齐本地 OCR 的扁平行式布局，自部署设置默认折叠。
    # 0.4.7 后续：MinerU 本地部署标题字号与本地 OCR 设置标题对齐。
    # 0.4.8：搜索、文献库、解析、设置和导入核心状态迁入领域 Store。
    # 0.4.9：作品组自动对齐与结构化阅读器跨版本定位。
    # 0.4.9 后续：两版本结构化阅读器双栏对照与按 Segment 自动跟随。
    # 0.4.9 后续：导入、检索与文献库界面支持 EPUB。
    # 0.4.9 后续：中英直连对照、作品组工作台、Word/EPUB 分栏与双栏阅读修正。
    # 0.4.9 后续：双栏对照阅读器与跨版本语义定位前端接线（reader.js locate 流程等）。
    # 0.4.9 后续：设置页新增“导出清理与页码锚点”（格式中立，Markdown/未来 EPUB 共用）。
    # 0.4.9 后续：单书 EPUB 3 导出作为共享规范化层的第二个 renderer 接入。
    # 0.4.9 后续：三种页码锚点合并展示，Markdown/EPUB 页面噪声固定清理。
    # 0.4.9 后续：完整页码锚点改为 Markdown/EPUB 的统一默认。
    # 0.4.9 后续：作品组操作防重复提交，确认弹窗位于父弹窗上方。
    # 0.4.9 后续：作品组下拉菜单加高，并按窗口高度限制滚动区域。
    # 0.4.9 后续：取消页码模式控件，常规 Markdown/EPUB 使用隐藏印刷页码。
    # 0.4.9 后续：作品组下拉菜单只保留管理入口，新建仍在管理弹窗内。
    # 0.5.0：结构化阅读器隐藏页眉页脚与印刷页码（保留 text_raw 偏移坐标系），
    #        并新增“显示/隐藏页眉页脚”开关；reader.js/reader.css 相应改动。
    # 0.5.0：文献库操作菜单（三点）打开时取消其 SVG 的无效 180° 旋转；
    #        40-library.css 用 id 提优先级明确取消旋转。
    # 0.5.0：#7 前端全局作用域收敛试点——05-theme-engine.js 包进 IIFE，
    #        私有 helper 不再泄漏到全局，仅 17 个公共符号显式 global.* 导出。
    # 0.5.0：#7 试点续 —— 70-vision.js 同样包进 IIFE（85 私有 helper 收敛，46 公共导出）。
    # 0.5.0：#7 续 —— 10-shell/20-search/50-calibration/60-settings 四个无 node
    #        测试依赖的文件一并包进 IIFE（约 91 个私有 helper 收敛）。
    # 0.5.0：新增「通用本地模型」——本地OCR区块末尾的自部署 OpenAI 兼容端点卡片
    #        + 导入页专属解析单选项；后端复用 vision provider 路径。
    # 0.5.0：恢复检索 IIFE 中供动态 onclick 使用的公共入口；设置页移除无控件的
    #        Markdown/EPUB 固定清理策略说明；阅读器新增页眉页脚按钮后同步为五列头部。
    # 0.5.1：30-library.js 收进 IIFE，白盒测试改用显式依赖注入与 module.exports。
    # 0.5.1：内联处理器门禁覆盖 JS 动态模板，并补齐既有 IIFE 的事件公共面。
    # 0.5.1：40-bibliography/80-import 收进 IIFE，跨模块调用收口到 MEFinder 命名 API。
    # 0.5.1：70-vision 按解析器运行时/远程视觉供应商拆成 70/71，跨文件改走命名 API。
    # 0.5.1：应用补丁版本注入从 0.5.0 更新为 0.5.1；装配字节数不变。
    # 0.5.2：应用补丁版本注入从 0.5.1 更新为 0.5.2；装配字节数不变。
    # 0.5.3：应用补丁版本注入从 0.5.2 更新为 0.5.3；装配字节数不变。
    # 作品组：书名清洗盖到主库列表与组名、「加入作品组」下拉顶部命名新建 + 齿轮管理入口、
    # 管理弹窗改手风琴（组默认收成一行、对照默认折叠、成员行降噪）、页脚改「关闭」、
    # 「生成对照」版本改自定义下拉（fixed 菜单，避免滚动容器裁切）；
    # 书目信息新增「语言」下拉（人工覆盖自动识别）；vision 刷新统计改走 MEFinder.visionProviders.render。
    # 0.5.2：管理作品组弹窗重做——新建收进头部「＋ 新建作品组」（默认收起表单）、
    # 成员行改「radio 基准锚点 + 标题基准标签 + 语言短代码 chip（JA/ZH/EN）+ hover 设为基准」、
    # 次级动作右对齐；libLangCode 新增短代码。
    # 0.5.2 续：组容器去盒化——组不再各自成卡片，改发丝线分隔（弹窗为唯一容器）；
    # 组头标题改纯文本外观的衬线书名（聚焦才显编辑框）、语言摘要改灰字、删除组降为 hover 浮出的横排文字；
    # 成员书名用衬线。
    # 0.5.2 续二：版本名改行内小灰字（聚焦才显编辑框，不再占满整行）；基准行去掉整条色带；
    # 顶部加「搜索作品组」框；「生成对照」主操作移到底部动作条（实心强调色 + 「已直接对照」状态）；
    # 计数改裸数字；groupSearchInputAction 新增；成员元信息 chip 与版本名间加「·」分隔。
    # 0.5.2 续三：「＋ 新建作品组」从右上角移到搜索工具行（搜索占宽、新建在右）；
    # 弹窗标题保持「管理作品组」+ 副标题「整理同一作品的不同版本」；
    # 组标题 input 用 field-sizing/size 贴合内容宽度，语言摘要紧贴书名不再被顶远。
    # 0.5.2 续四：组间留白改为均匀——body gap 归零，靠组头对称 padding(13px) + 单条发丝线均分，
    # 不再叠加 body gap / block margin/padding；toolbar/suggest/create 各自 margin-bottom 补位。
    # 0.5.2 阅读器 Stage1：双栏对照右栏「自动跟随」文字按钮改开关（标签+轨道）、翻页改 ‹ › 图标按钮。
    # 0.5.2 阅读器 Stage2：头部按效果图重做——两行式（正在阅读+清标题+作者行 / ⋯ ×；模式轴 + 页眉页脚开关 + 引用页 pill）；
    #   杂糅胶囊「双栏对照·英语·EPUB·英文」拆成 [阅读|双栏对照] 分段控件（语言/格式落 title 提示）；
    #   显示页眉页脚改开关；引用页改强调色 pill；事件委托改 closest 兜住按钮子元素；标题清 Z-Library 垃圾。
    # 0.5.2 阅读器 Stage3/4：对照栏内部——左栏头改版本标签、右栏头改「语言·格式 ▾」版本选择器（多版本可切换）；
    #   页码统一成 chip（源栏引用页=强调色、对照栏原书页=中性灰）；低置信对齐（precise_highlight_available=false）
    #   显式提示条「对齐可能不准 · 校正」。
    # 0.5.2 阅读器修：右侧控件（页眉页脚开关+引用页）自成一组 margin-left:auto，无对照(分段隐藏)时也贴右。
    # 0.5.2 阅读器修2：正文 white-space pre-wrap→normal，回流填满阅读列，不复刻 PDF 物理断行（偏移不变）。
    # 0.5.2 作品组修：openManageDocumentGroups 打开时强制 loadDocumentGroups 再渲染，杜绝从文献库加入后弹窗显示旧缓存。
    # 0.5.2 新设置：PDF 阅读页加「结构化文本排版」单选（流式查看默认 / 复刻 PDF 物理断行）；
    #   偏好 reader_line_mode，经根元素 data-reader-line-mode 驱动 reader.css 的 white-space 切换。
    # 0.5.2 作品组：成员行语言码后加文件格式 chip（PDF/EPUB/Word，幽灵描边区别于语言码）。
    # 0.5.2 阅读器：右栏版本选择器改真下拉（多译本列全部对齐目标供切换）；删掉无用的 ⋯ 更多按钮
    #   （解析记录移到书名 tooltip）。
    # 0.5.2 作品组修2：组标题取消 22ch 固定上限，避免较长中文标题在行内尚有空间时被裁切。
    # 0.5.2 译本对齐模型：下载区复用本地 OCR 的无外框组件分组、行内状态与进度样式。
    # 0.5.3：作品组初始化不再默认自动展开第一个作品组；toggleGroupExpand 加入 module.exports 供白盒测试。
    # 0.5.3：文献库新增「按页导出 Markdown」对话框（范围输入 + 页码模式），装配指纹随之更新。
    # 0.5.3 UI 修复：文献检索设置的繁简选项补齐图标/勾选槽（修一字一行塌缩）；
    #   按页导出对话框改分段控件（原书/物理页码）并统一间距。
    # 0.5.3 对齐可取消：对齐/重新对齐按钮在运行中翻转为「取消对齐」（.is-cancel）。
    # 0.5.3 繁简开关：文献检索设置的繁简统一检索改为独立开关（.setting-switch-*），默认开。
    # 0.5.3 按页导出改版：页码输入框为主，页码制（原书/物理）降为下方紧凑次要行。
    # 0.5.3 文档「更多操作」菜单分组：解析 / 导出为 小标题（.bib-menu-head），导出项去「导出」前缀与末尾省略号。
    # 0.5.3 通用本地模型整体改用「其他解析 API」的 .settings-editor 卡片 + 字段范式（浅色卡片、标签左对齐、整宽输入、底部分隔操作条）。
    # 0.5.3 文献库徽标只表格式：PDF 结构化解析后显示 JSON、原生文本仍显示 PDF（+.type-badge.json）；具体解析器移到详情面板「解析方式」行。
    # 0.5.3 对照默认目标记忆：reader.js 按源文献 id 用 localStorage 记住上次对照版本，默认不再固定回退英文版。
    # 0.5.3 两跳中转对照修复：reader.js/reader.css 加「经基准中转」提示 + 一键生成直接对照（轮询后台任务）。
    # 0.5.3 按页导出文案：明示单页、连续范围与组合输入，原书/PDF 页码依据说明随选项切换。
    # 0.5.4 检索详情铺满面板；同步当前集成分支的装配指纹。
    # 0.5.4 模型能力标记整体移除（后端硬编码清单追不上模型换代）：模型下拉平铺、
    #   无分组徽章，.vision-model-badge 样式删除；装配指纹随之更新。
    # 0.5.4 外观模式卡在 macOS(WKWebView) 塌成 0 高度：<button> 作 flex 容器时
    #   子项不被 stretch，.mode-preview 的 aspect-ratio 解不出高度，补 width:100%。
    # 0.5.4 设置页空间与控件规范（DESIGN.md §4/§5）：页面标题 23px 独占一行、说明
    #   换行不再 ellipsis 截断，内容留白随窗口收敛，开关行由卡片改为分隔线行，
    #   开关轨道收敛到 36×22/16，PDF 原文小节提到阅读窗口之前。
    # 0.5.4 自绘下拉补齐 listbox 语义（打开时统一补 role=option/aria-selected）
    #   与 150ms 浮层进入动效。
    # 0.5.4「打开 PDF 原文」「段落显示方式」由并列卡片改为自绘下拉行，
    #   说明随选择切换；卡片样式保留给文档传输。
    # 0.5.4 MinerU 账号状态按 DESIGN.md §6 如实呈现：未检测过不再显示"可用"，
    #   本会话检测结果就地回显，改 Token/服务地址后旧结论失效。
    # 0.5.4 本地 OCR 六态按 DESIGN.md §6 呈现：读取失败=状态未知(不按未安装处理、
    #   不允许触发安装，提供重新读取)，未安装不摆启用开关，失败态显示失败与重试。
    # 0.5.4 引文格式改为分隔线行、数据备份改为「名称+说明 / 动作」行，
    #   与设置页其余分类的行式布局统一。
    # 0.5.4「文献检索」并入「阅读与检索」(DESIGN.md §3)、滑杆自绘、阅读窗口行
    #   去掉装饰图标、译本对齐去重复强调；导航项与分类数随之变化。
    # 0.5.4 阅读与检索按讨论稿定稿：组标题不再带重复说明，选项名称与说明改用
    #   讨论稿口径，开关补「开启 / 关闭」文字，页尾补「设置变更自动保存」。
    # 0.5.4 界面文案句末不再加句号（DESIGN.md §5「界面文案」）。
    # 0.5.4 滑杆已选区间用强调色填充（--range-fill 由 JS 写入），轨道 6px、
    #   滑块 20px，否则一条灰轨道看不出当前值。
    # 0.5.4 MinerU 账号与其他解析 API 由表格改为讨论稿的行式布局，服务地址改
    #   「只读文字 + 修改」，移除账号移进编辑区；文档传输与引文格式选择点移到
    #   左侧；本地 OCR 顶部提示框改为折叠区，下载按钮降为次要。
    # 0.5.4 解析统计补「占比」列与条形（按页数，与总览同口径）。
    # 0.5.4 数据备份显示「上次导出」，记录由后端在导出成功后写入本机偏好。
    # 0.5.4 已下载的对齐模型给出「删除模型」入口（后端 delete 动作）。
    # 0.5.4 对齐模型字节齐但回执未落显示「校验中」（后端 verifying 状态），
    #   不再与「下载中 99%」混用；安装文件齐全即显示「已下载」。
    # 0.5.4 解析统计占比改为「按解析服务」顶部一根 100% 构成条 + 图例（部分-整体
    #   关系），行内细条与「占比」列移除，避免占比条被误读成加载进度。
    # 0.5.4 构成条配色改为 --chart-step-* 单色相有序色阶（档位按数据外流程度排），
    #   替换旧的 local/api 二分（api 段曾直接用 --text-primary 当数据色）。
    # 0.5.4 阶段2B：译本对齐区加「计算组件」诚实可用状态行（可用/随应用提供/
    #   独立运行时/缺依赖），不加安装卸载按钮（留 2C）。Astra 复审后状态行补
    #   incompatible detail（不兼容原因），与实际启动条件一致。
    #   0.5.5 版本号落库（__version__ 0.5.4→0.5.5，经 web_assets `__APP_VERSION__`
    #   注入装配 HTML）：字节数不变，仅指纹更新。
    # 0.5.5 译本对照改版：侧栏新增「译本对照」、35-works.js / 45-works.css 作品—版本页与管理版本抽屉、
    #   文献库去掉作品组下拉与管理弹窗改「加入作品…」、reader.js / reader.css 统一阅读器（工具栏、
    #   添加 / 关闭对照、连续段落、低置信校正弹层、阅读位置）。
    # 0.5.5 审核修复：过期对照请求、任务完成缓存刷新及搜索高亮干扰跟随。
    # 0.5.5 阅读器章节目录及一次双栏跳转；缓存加载失败可重试，在途失效补拉新快照。
    # 0.5.5 启动提速：译本对照总览移出启动关键路径（先可用性、延迟预取），
    #   works.load 加已加载门与在途去重，库删除/恢复后经 invalidate 重置；
    #   自动匹配阈值滑杆不再 dispatch 合成 input（曾触发递归写偏好风暴）。
    # 0.5.5 首屏复审：轻量状态与按需逐对统计分离，正文先于作品上下文请求。
    # 0.5.5 作品页改版：对齐状态逐对常显（去掉勾选两个 + 底部对照栏）、
    #   作品列表「全部重新对齐」队列与需重新对齐标记，管理版本抽屉移除重复的对齐列表。
    # 0.5.5 正文范围检查与修改：作品页每对版本新增「正文范围」入口，双栏对照编辑弹窗
    #   （35-works.js openBodyRangeDialog / 45-works.css .tw-range-*），两本书各自
    #   一个连续区间，一次提交两个范围并重跑当前版本对。
    # 0.5.5 校正读取统一：阅读器「!」标记改读后端 needs_review，不再自算口径。
    # 0.5.5 任务完成刷新统一：对齐任务监听收归 reader.js 一份，作品页订阅结局。
    # 0.5.5 阅读会话统一：currentReadingSession() 一份会话记录，深链带右栏，
    #   关闭阅读器把刚写出的位置交回宿主。
    # 0.5.5 本地 MinerU 接口自适应：检测连接的提示带上握手到的接口代数与版本。
    # 0.5.5 托管 MinerU：补「检查新版本」入口与安装目标版本来源说明。
    # 0.5.6 Zotero 来源同步：设置目录新增「来源 → Zotero」（index.html 分区 +
    #   62-zotero.js 分类树 / 立即同步明细 + 30-settings.css .zotero-*），
    #   书目来源标签新增「Zotero 元数据」「Zotero 元数据（茉莉花）」。
    # 0.5.7 重构 B1：新增 07-api.js 统一请求出口，105 处 fetch( 改为
    #   MEFinderApi.fetch(；35-works / 62-zotero 私有 JSON helper 改为转发。
    # 0.5.6 版本号落库（__version__ 0.5.5→0.5.6，经 web_assets `__APP_VERSION__`
    #   注入装配文档；字节数不变，仅摘要变化）。
    # 启动时译本对照预取改到文献库摘要之后、浏览器空闲时（90-init.js）。
    # 0.5.7 C5：toast 与设置页改用 DOM 构造。
    # 书目编辑器切换文献类型时，可见字段按编辑值整值回填（修书名被原值覆盖）。
    # 0.5.7 D1：07-api.js 新增 withFetch 可注入客户端；reader.js 的 JSON 请求
    #   改走统一客户端，原始状态请求默认出口改为 MEFinderApi.fetch。
    # 0.5.7 D2：对齐任务监听迁到 15-alignment-jobs.js（MEFinderAlignmentJobs），
    #   作品页直接订阅服务，阅读器保留结局处理与 alignmentJobs 兼容转发。
    # 0.5.7 D4：阅读器可变状态改由各职责模块单独写入，生命周期只调用重置入口。
    # 0.5.7 版本号落库：装配字节数不变，版本文字使摘要变化。
    # 0.5.8 版本号落库：同上，仅摘要变化。
    # 0.5.7 D4 审阅：05-dom 缩进与 destroyDom 命名，移除四个无人使用的内部注册。
    # 0.5.7 Zotero：分类默认折叠，PDF 解析方式与导入页即时同步。
    # 任务状态请求代次：新增 14-task-state.js，对齐模型/运行时、本地 OCR、
    #   托管 MinerU 的轮询与操作只采信最后发起的请求。
    # Vue 3 试点：内联 static/vendor/vue.global.prod.js（3.5.43）为独立 <script>；
    #   设置页「译本对齐模型」行改由 64-settings-model-view.js 渲染，模板两行静态标记删除。
    # Vue 试点第二块：托管 MinerU 卡片改由 70-managed-mineru-view.js 渲染；字节与剩余时间
    #   两个格式化函数移入 06-pure.js；.managed-mineru-profile[hidden] 真正收起 VLM 行。
    # Zotero 设置分栏与顶部同步摘要；设置目录内联 Lucide 图标。
    # 设置导航与内容区滚动条改为悬停才显示，导航收紧上下留白以免多余滚动。
    # 导入页启动时播种调度器提交的在途任务（/api/import-active），轮询复用现有队列行。
    # Zotero 同步后台观察导入计数及完成时间，变化时失效共享摘要缓存。
    # 0.5.9：文档包改用 .mefinder，导入兼容旧 ZIP 并忽略 macOS 辅助文件。
    # 作品弹窗搜索保留中文组合输入节点，固定定位菜单按触发器宽度显示。
    # 导入完成同时失效译本对照页缓存，刷新新版本书目与语言。
    # 重复导入复用运行任务，取消中的任务保留可见直到后台停止。
    # 导入与 Zotero 共用文献刷新入口，过期摘要请求跟随当前请求。
    # 本机导入进度查询断连时保留原状态并重试，恢复后跟踪真实终态。
    # 默认搜索页启动也先取得共享摘要，再预取持有索引锁的对齐总览。
    # 关于与更新统一项目链接、Star 入口与 Mac Homebrew 更新命令。
    # 译本对齐组件：模型下载显示速度与预计剩余，运行时安装显示第几步与已用时间。
    # 0.6.0 版本号落库：仅摘要变化。
    # 关于与更新美化：项目链接并入标题行，更新状态与标题同行，Star 区改中性底。
    # 0.6.1 开发线：版本号更新，装配字节数不变。
    # 检索界面用随包的 KaTeX 以 MathML 排版公式。
    # 0.6.2：保留公式排版资源，按版本文字重算指纹。
    # 0.6.3：主导航可在侧栏和顶栏之间切换，检索结果支持带编号的独立公式。
    # 0.6.3：检索结果按原文选区复制和收藏，标签选择器就地展开。
    # MinerU 删除入口移到账号行，确认框默认聚焦取消。
    # 0.6.4：素材库页头上移，版本文字与间距变化。
    # 0.6.5：译本对照入口首帧就位，补作品加载状态。
    # 0.6.5：素材库与检索共用公式排版与纯文本复制。
    # 素材库预览保留划选，支持带反斜杠定界符的公式。
    # 素材库引用编号去掉多余美元符号，复制保留波数单位空格及数字上标。
    # 复制保留对齐公式的行、求和范围与下括号注释。
    # 复制保留单字母上方的波浪号。
    # 0.6.6：保留电荷和前置上标；按 MathML 结构处理分组、单位和科学计数间距。
    # 矩阵和重音与其余 MathML 节点共用结构转写，遇到不支持的布局保留源公式。
    # 带填充的 OCR 行内式与无括号的续行等式仍使用同一个原文渲染/复制入口。
    # 连续美元符号不可拆成行内定界符；带空格的算式不吞掉下一笔金额。
    # 设置页增加 ChatGPT 接入教程链接。
    # 0.6.7：同步装配后的版本号。
    # 0.6.8：同步装配后的版本号。
    # feat/slim-experiment：重构精简 71-vision-providers.js（1,492→973 行，行为与 DOM 不变）。
    # 导入完成刷新索引计数，并显示已验证的文档包页码来源。
    # 07-api.js：幂等 GET/HEAD 传输层失败有界重试（Load failed 缓解）。
    # 07-api.js：取消边界、Request 语义及阅读器单层重试预算。
    # 文献库区分完整与部分自动页码校准。
    # 翻译设置只读复用接口绑定，自定义 API 通栏并上移设置分组。
    # 设置页合并 MinerU 与自定义接口为「解析接口」一页。
    # 解析接口改为设置台账：用途与模型两行、编辑器去掉启用开关、服务商图标保留。
    # 内容区快照跟随侧栏切换时的动画尺寸。
    # PR #35 + 0.6.9：解析配置草稿隔离、Hero 链路、分层模态框与文本翻译内联选型重设计。
    # 0.6.9：精简用户提示，保留操作与数据去向说明。
    # 搜索页分隔条两侧改用面板底色，消除露出应用底色的宽杠。
    # 首次打开设置默认选中首行「解析接口」。
    # 0.6.9：解析接口改为模型服务商模型池、57 家供应商目录与「本地引擎」页；
    # 服务商草稿改动显示未保存提示；翻译绑定只在顶部用途行回显。
    # 0.6.9：按确认的 HTML 恢复步骤右置选择器、OCR 状态重排和页内目录。
    # Serialize text translation settings writes and reconcile partial failures.
    BASELINE_SHA256 = (
        "f0c6dc263e9bb3c726040f5ed4105ed111d273af09bad6eb9b5b8cbb6842cf92"
    )
    BASELINE_BYTES = 2127758

    def test_assembled_document_matches_baseline(self):
        payload = HTML.encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()
        self.assertEqual(
            (len(payload), digest),
            (self.BASELINE_BYTES, self.BASELINE_SHA256),
            "装配产物与基线不一致。纯搬移时应完全相同；"
            "若确实改了前端内容，请更新本类的基线常量。",
        )


class VendorAssetTests(unittest.TestCase):
    """随包的第三方前端文件：版本与字节钉死，装配位置固定。"""

    VUE_SHA256 = "b72394052eef1eeda1752db3758ce1be6f88016903f22e5241cc732ea307478e"

    def test_vue_bytes_match_pinned_release(self):
        payload = (PACKAGE_DIR / VENDOR_JS_ASSETS[0]).read_bytes()
        self.assertTrue(payload.startswith(b"/**\n* vue v3.5.43\n"))
        self.assertEqual(
            hashlib.sha256(payload).hexdigest(),
            self.VUE_SHA256,
            "vue.global.prod.js 与钉住的 3.5.43 不一致；升级请同步 static/vendor/README.md",
        )
        self.assertTrue((PACKAGE_DIR / "static/vendor/vue.LICENSE.txt").is_file())

    def test_vue_loads_in_own_block_before_app_js(self):
        vue_at = HTML.index("* vue v3.5.43")
        self.assertLess(HTML.rindex("<script>", 0, vue_at), vue_at)
        self.assertLess(vue_at, HTML.index("// module: 64-settings-model-view.js"))
        self.assertIn("</script>", HTML[vue_at:HTML.index("(function (global) {  // module: 05-theme-engine.js")])

    def test_katex_bytes_and_assembly_match_pinned_release(self):
        path = PACKAGE_DIR / VENDOR_JS_ASSETS[1]
        payload = path.read_bytes()
        self.assertEqual(
            hashlib.sha256(payload).hexdigest(),
            "fa140498b8cfc8302cbe5e7cb1bdbc1f952bc38b3fa258ede09e73edbf9a74bc",
        )
        self.assertTrue(path.with_name("katex.LICENSE.txt").is_file())
        self.assertIn("<script>\n" + payload.decode("utf-8") + "</script>", HTML)
        passage_at = HTML.index("// module: 17-passage.js")
        self.assertLess(HTML.index(payload.decode("utf-8")), passage_at)
        self.assertLess(passage_at, HTML.index("// module: 20-search.js"))
        self.assertLess(passage_at, HTML.index("// module: 32-materials.js"))

    def test_reader_window_does_not_load_vue(self):
        from src.me_finder.web_assets import READER_WINDOW_HTML

        self.assertNotIn("vue v3.5.43", READER_WINDOW_HTML)


if __name__ == "__main__":
    unittest.main()
