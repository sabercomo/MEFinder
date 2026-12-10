# MEFinder 原生 PDF 乱码修复独立复审

日期：2026-12-10（北京时间）

基线：`e5bf0de67081ec2ca237d7975b6e83574a5f76a4`

状态：本地候选补丁已验证；未提交、推送或发布。

## 1. 结论

原提交的既有回归全部通过，但新增边界测试确认三个需要修补的问题：后续页残余乱码漏报、混合隐形片段被过度改写、合法私用区符号被误删或误分流。跨页引文的原文切片、偏移、矩形与页码没有在本次样本中出现回归；已标记为只能本地 OCR 的失败与取消路径也通过复审。

| 编号 | 优先级 | 已证实的问题 | 本地候选补丁 |
| --- | --- | --- | --- |
| F1 | P1 | 合法符号字体的隐形 PUA 被删除，可见 PUA 被判为正文乱码 | 依据源字体、码点与实际 glyph 保护合法符号 |
| F2 | P1 | 第 13、29 页的残余乱码漏过默认探测，两个实际导入入口仍选择 native | 保留分类采样统计，独立乱码信号检查整本文本层 |
| F3 | P2 | 纯 PUA 标记的证据扩散到混合正文 span，原文中的 PUA 被改为空格 | 候选发现与执行替换统一要求纯 PUA 隐形 span |

P1 表示应优先处理的原文可靠性问题，P2 表示有明确复现的范围错误；均不是对所有 PDF 的发生概率评估。F2 是原实现已经记载的覆盖限制，本次验证了它在实际导入入口的影响，不将其说成此提交新引入的回归。

**实测结果：**原提交运行 43 个定向测试方法，其中 8 个方法出现失败，合计 15 条失败记录（含 subtest），没有运行错误或跳过。应用候选补丁后，定向与相关回归合计 **177 个测试全部通过，0 失败、0 错误、0 跳过**；全仓 Ruff 通过。完整执行输出和 JSON 摘要位于交付包的 `logs/` 目录。

## 2. 基线与执行条件

审阅对象固定为用户指定提交，不以仓库后续 HEAD 代替。工作使用隔离 checkout；修前测试另用 `git archive` 导出的同提交副本。两个被修改源文件都逐字与 `git show HEAD:<path>` 比对后才记录基线，防止修补混入修前结果。

| 项目 | 实际值 |
| --- | --- |
| 系统 | Linux x86_64，glibc 2.41 |
| Python | 3.12.16 |
| PyMuPDF | **1.26.5**，与项目 `requirements-core.txt` 一致 |
| RapidFuzz | 3.14.6 |
| OpenCC | opencc-python-reimplemented 0.1.7 |
| Ruff | 0.17.6，项目配置的 F 规则 |
| 测试运行器 | unittest |
| 数据 | 临时合成 PDF、临时 SQLite、临时配置及本地协议脚本 |

复用原提交 `tests/test_pdf_native_scripts.py` 的 `_write_pdf_with_private_use`，扩展为多页 PDF，并保留真实 `/ToUnicode`、渲染模式、字体和字形信息。测试不是只拼接 Python 文本，也不是只模拟 `detect_pdf_type` 的返回值。

未访问或修改用户真实文献库；所有 OCR 远程入口均为 mock。没有上传 PDF、修改远程仓库、创建 PR、构建安装包或发版。此次不运行 FTS 性能专项，也不使用完整测试发现命令触发真实语料测试。

## 3. F1：合法私用区符号的删除与分流误报

### 3.1 原因

原实现以“隐形、纯 PUA、跨三行重复”决定可删除候选；残余判定以 PUA 频次、正文行数与比例决定是否只能走本地 OCR。两处都没有验证该 PUA 是否对应一个合法符号字形。

源位置：[清理候选](https://github.com/sabercomo/MEFinder/blob/e5bf0de67081ec2ca237d7975b6e83574a5f76a4/src/me_finder/pdf/pymupdf_text.py#L26)、[残余正文判定](https://github.com/sabercomo/MEFinder/blob/e5bf0de67081ec2ca237d7975b6e83574a5f76a4/src/me_finder/pdf/pymupdf_text.py#L65)。

### 3.2 两种独立的真实字体样本

**ZapfDingbats 圆点：**标准字体编码 `0x6c` 实际绘制圆点，测试把其 Unicode 表示设为 `U+F0B7`；每页追加五行，每行八个符号以及正常文字。实际 trace 的 glyph id 为 77，与该字体的 `U+25CF BLACK CIRCLE` glyph 77 一致。

- 可见版：40 个符号保留，却误判为 `broken_text` 且 `native_text_needs_local_ocr=True`；全局乱码率仅 **0.1165**，未达到既有 22% 阈值。
- 隐形版：新增的 40 个合法符号被删除；包含原模板另一字体中的一个 PUA 后，整页 `U+F0B7` 数量由 **41 变为 1**。

**真正嵌入的 Symbol 私用区：**直接嵌入 `fitz.Font("symbol").buffer` 并插入 `U+F8E5`，完全不修改该字体的 `/ToUnicode`。实际提取出的字体有 16,196 字节，字体自身将此 PUA 映射到 glyph 65，trace 的实际 glyph 同样为 65。

- 可见版：40 个合法 `U+F8E5` 同样触发 local-only，乱码率 **0.1165**。
- 隐形版：40 个合法 `U+F8E5` 全部被删除。

后一个样本排除了“测试只是把普通字母硬映射成 PUA，不能代表合法私用字”的解释。

### 3.3 修补与防止过度豁免

候选补丁只在能把实际 trace 绑定到唯一源字体时提供豁免，满足以下任一字形证据：字体自身的 PUA cmap 与实际非零 glyph 一致；或实际 glyph 在该源字体中对应已分配的符号／标点字符。保护键是 `(font, char)`，不是全页的 Unicode 字符。

读取字体时同时收集根与 descendant 的真实字体名称，使用 `fallback=False`，保留不同 xref 的歧义，不通过猜测名称来绑定。对全部同组 trace 验证 glyph，并要求其数量覆盖布局中的出现数量。不可读取、名称不唯一或证据不足时，不建立豁免。无嵌入字体的 Base14 回退仅允许 `Type1`。

已加入以下反例，避免为了消除误报而放过真实坏映射：

- 同一 PUA 在合法 Symbol 与错误 Helvetica 映射中共存，后者仍触发本地 OCR。
- 嵌入字体虽然支持该 PUA，但当前字形实际是 Greek Alpha glyph 34，而不是正确的 glyph 65，仍判为损坏。
- Type3 自绘字体只借用了 `Symbol` 名称，不能借用标准 Symbol 的字形身份。此项是对候选补丁的第二次审查发现并修正的保护边界，不计为目标提交原有的第四个缺陷。

合法符号在真实提取正文中保留原码点。只有探测用评分视图在布局与正文完整一致时，把这些已验证符号按一字符换一字符的方式视为中性标点，以免继续被旧的全局乱码统计误伤；此评分视图不会写入页正文或数据库。

API 依据见 [PyMuPDF Font.has_glyph](https://pymupdf.readthedocs.io/en/latest/classes/font.html#Font.has_glyph) 与 [Page.get_texttrace](https://pymupdf.readthedocs.io/en/latest/functions.html#Page.get_texttrace)。具体 glyph 数值以上述 1.26.5 实测为准。

## 4. F2：第 12 页之后的残余乱码漏报

原 `pymupdf_probe` 只迭代 `range(min(len(doc), sample_pages))`，默认 `sample_pages=12`。提取函数会清理所有页，却不会把后续页的残余异常反馈到导入分流。

源位置：[采样循环](https://github.com/sabercomo/MEFinder/blob/e5bf0de67081ec2ca237d7975b6e83574a5f76a4/src/me_finder/pdf/native.py#L134)。

用同一模板拼成 13 页与 29 页文档，仅最后一页设为 `broken_body=True`。原提交默认检测都返回 `native_text`，没有 `native_text_needs_local_ocr`；将采样页数设为全页则能检出。随后让 13 页样本实际经过 `DocumentImportCoordinator.import_stream` 与 `import_local`，两种入口均选择 native，而非受保护的本地 OCR 路径。

补丁将两个范围分开：分类文本、图像数、页标状态仍只统计前 N 页；独立残余信号逐页检查全文。发现异常后，仍完成既定分类样本；样本完成且信号已确定时才早停。逐页处理，不累计全文。

额外以 14 页 PDF 验证 `sample_pages=-1、0、1、12、14、99`，乱码分别位于第 1 或第 14 页，图像只在第 14 页、页标只从第 13 页开始。共 12 组场景确认：后续信号有覆盖，分类统计不扩展、不被提前截断。

**成本：**健康文档通常需要检查全文，`detect_pdf_type` 的最坏工作量由固定采样变为随页数增长。这也影响目录扫描入口。内存主要为当前页、样本文本及按字体 xref 缓存的字形证据；未进行大文献吞吐测试，不报告速度提升。

## 5. F3：纯标记证据扩散到混合隐形正文

原代码发现候选时要求一个 span 的非空白字符全部为 PUA；执行替换时却只检查 `_is_unpainted(span)`，于是同页其他含普通文字的隐形 span 也会被改写。

源位置：[替换范围](https://github.com/sabercomo/MEFinder/blob/e5bf0de67081ec2ca237d7975b6e83574a5f76a4/src/me_finder/pdf/pymupdf_text.py#L49)。

在已有八个纯隐形标记的模板上增加三条 `Before U+E5D2 after`。原 PDF 保留这三次完整片段，原提交清理后全部变为 `Before 空格 after`。普通字母没有丢失，但原片段中的字符被无充分局部证据地改写。

补丁把“纯 PUA 隐形 span”的条件同时用于发现和实际替换。八个独立噪声标记继续移除；三条混合片段完整保留。若混合 span 内确有密集异常，已有残余判定仍生效：移除所有纯标记、只保留四行各八个异常字符时，32 个异常字符与四次可读 OCR 正文都保留，并正确转为本地 OCR。

这里说明了一个测试盲点：**块切片与文本一致，不代表原文没有被误删。**删改正文后再重算偏移，仍可满足 `raw_text[start:end] == block["text"]`。本次同时比较合成输入的确切预期正文与偏移自洽性。

## 6. 通过的原文、偏移与页码验证

13 页样本在物理第 12 页末、第 13 页首放置两段引文，引用页通过显式映射设置为 112、113；另有 PDF 页标从 101 连续起算。可见正文与正常隐形 OCR 正文都经过实际提取、临时 SQLite 入库和 `SearchEngine` 查询。

通过的断言包括：

1. 逐页原文精确等于原始 PyMuPDF 文本仅移除八个独立噪声行的结果；其他文本、合法符号与正常 OCR 文字保留。
2. 每个块的 Unicode 码点半开区间精确切回其文本；块拼接与完整页正文一致。
3. `bbox` 与归一化坐标一致，引文块矩形与 PDF 的 `search_for` 结果一致。
4. 清理前缀／后缀独立隐形 span 后，矩形从噪声覆盖范围收缩到真实正文，未留下放大的正文框。
5. 段落 source spans 能分别切回对应页原文，人工跨页分隔符不占用任何页内字符区间，页文本 hash 一致。
6. 从 SQLite 重新读出的原文、块、hash 与提取结果一致。
7. 跨页查询返回两段正确页内引文，物理页索引为 11、12，引用页为 112、113；只查其中半句时，引用页正确收窄到对应一页。

这组验证是小型正确性测试，不是 FTS 性能专项。未发现这条已覆盖链路存在偏移或页码回归，不扩大为对所有文献的保真承诺。

## 7. 本地 OCR 失败保护

对已带 `native_text_needs_local_ocr=True` 的自动导入任务，下列场景均通过：

| 场景 | 实测结果 |
| --- | --- |
| 本地 OCR 未启用 | 失败，不调用远程解析 |
| 未提供本地回调 | 失败，不调用远程解析 |
| `LocalOCRError` | 失败，不转为 MinerU 或自定义云 provider |
| 意外 `RuntimeError`／`OSError` | 失败，不自动远程重试 |
| `LocalOCRCancelled` | 转为 `ImportJobCancelled`，保持取消语义 |
| 编排层收到失败／取消 | 不进入提取、元数据处理、索引替换或整库重建 |
| 本地子进程输出坏 JSON | 正式 provider／adapter／executor 返回失败 |
| 探针成功但正式识别全页空输出 | 拒绝发布 manifest，配置字节不变 |

最后两类不是只给 executor 一个预设异常：测试实际渲染 PNG，启动临时本地 Python OCR 协议脚本，脚本确认 PNG 文件签名，并由正式解析链处理其输出。未运行真正 OCR 识别模型，因此不能据此评价识别准确率或模型适配。

显式选择 MinerU、自定义 provider 或 PaddleOCR 的语义也用 mock 验证，测试没有真正调用这些远程或模型服务。正式 `parse_pdf_with_local_ocr` 成功返回已发布结果，失败抛异常；没有把任意 mock 的 `False` 返回值当作真实产品缺陷。

## 8. 补丁范围与执行记录

生产修改仅在两个文件：`src/me_finder/pdf/native.py` 与 `src/me_finder/pdf/pymupdf_text.py`。OCR 执行器、数据库 schema、FTS 查询与发布版本均无需改动。

新增测试：

| 模块 | 方法数 | 主要作用 |
| --- | ---: | --- |
| `test_pdf_hidden_text_review` | 6 | 混合 span、符号保护、清理后矩形 |
| `test_pdf_local_ocr_review` | 8 | 13／29 页分流、实际入口、失败与取消、真实本地协议 |
| `test_pdf_quote_fidelity_review` | 3 | 跨页原文、偏移、SQLite 搜索与引用页 |
| `test_pdf_probe_scope_review` | 1 | 12 组采样范围与全页信号场景 |
| `test_pdf_symbol_glyph_review` | 5 | 真嵌入 PUA、错字体／错 glyph、Type3 防回归 |
| 合计 | **23** | 方法内部还包含多个子场景 |

| 运行 | 结果 | 耗时 |
| --- | --- | ---: |
| 原提交既有两个直接相关模块 | 20/20 通过 | 0.093 秒 |
| 原提交 + 全部定向测试 | 43 方法；8 个方法出现失败，15 条失败记录，无 error/skip | 2.714 秒 |
| 候选补丁 + 定向与相关模块 | **177/177 通过，无 error/skip** | 10.026 秒 |
| 全仓 Ruff F 规则 | 通过 | 以日志为准 |

177 包含 20 个原有直接相关测试、23 个新增测试、134 个相关回归。相关范围覆盖提取契约、模块边界、页锚点、跨页分割、数据库页锚点、导入 coordinator／orchestrator、本地 OCR provider／集成与架构守卫。它不是全仓发布测试数量。

## 9. 在项目环境复核

在干净、隔离的目标提交副本中，先检查后应用补丁：

```bash
git apply --check /path/to/mefinder-e5bf0de-pdf-review.patch
git apply /path/to/mefinder-e5bf0de-pdf-review.patch
```

使用项目 Python 3.12 环境，确认 PyMuPDF 为 1.26.5。以下 `python` 应替换成该环境解释器；Windows 按仓库指引使用 venv 的完整路径，不使用 Windows Store 桩。

```bash
python -m unittest -v \
  tests.test_pdf_native_scripts \
  tests.test_import_parser_executor \
  tests.test_pdf_hidden_text_review \
  tests.test_pdf_local_ocr_review \
  tests.test_pdf_quote_fidelity_review \
  tests.test_pdf_probe_scope_review \
  tests.test_pdf_symbol_glyph_review
python -m ruff check .
```

上述定向部分应运行 43 个方法。完整 177 项命令保存在 `logs/patched-validation.txt` 首部，机器可读模块清单在 `logs/patched-summary.json`。修前预期失败详情在 `logs/baseline-validation.txt` 与 `logs/baseline-summary.json`。

本次同时在另一份未修改的目标提交目录中检查补丁可应用性，核对应用后的文件内容。补丁是相对指定 SHA 的普通 Git diff；若应用到后续版本，需重新执行 `git apply --check` 并处理上下文差异。

## 10. 结论的适用边界

- 全页残余信号保护针对本次验证的 PyMuPDF 路径；内置简易 PDF parser 没有获得同等字形能力。
- 原有重复次数、受影响行数、5% 与 22% 数值阈值不变。未达到信号强度的稀疏异常、其他编码损坏仍可能不被识别。
- 字体无法读取、字体名绑定歧义、trace 与布局不一致时，没有足够证据证明 PUA 合法；不承诺支持所有自定义字体。
- 未用真实书库或原问题中的真实 PDF 做新一轮验证；此次证据完全来自可重复的合成样本。
- 未执行真实 OCR 模型、Windows/macOS 桌面或安装包测试，也未跑全仓发布门禁与 FTS 性能专项。
- 此补丁不会追溯修复已经入库的原文。是否重新解析具体文献，应在补丁另行采纳后由用户决定；本次没有执行。

交付包仅包含文本报告、补丁、测试源码、日志与摘要，不包含 PDF、PNG、模型或文献库。

## 真实长文献与目录扫描复测

2026-12-10：仅在 Apple M4 本机隔离环境读取 21 份真实 PDF 的临时副本，PyMuPDF 1.26.5。测试未上传原件或文献内容，也不依赖公开仓库能访问这些样本。

| 目录扫描（3 轮中位数） | 本轮耗时 | 已完成类型判定 |
| --- | ---: | ---: |
| `main` 的 `6ae4445` | 1.10 秒 | 21/21 |
| PR #34 原候选 `94ce217` | 9.14 秒 | 15/21 |
| 目录抽样、导入时核查 | 1.32 秒 | 21/21 |

目录扫描使用现有 8 秒预算；该预算在开始下一个文件前检查，不会中断正在判定的文件。长文献组覆盖 293、327、411、424、740 页的五份原生文本 PDF，以及一份 533 页、不能按原生文本导入的 PDF。原生组共 2,195 页，三个版本提取的原文、页标签、引用页码和带偏移区块的摘要一致；原生组中最长 740 页的单次导入解析耗时：基线 13.34 秒、原候选 15.43 秒、本次 14.17 秒（均不含 SQLite 写入或 OCR；单次数据不外推）。533 页样本三个版本均不发布原生页。

目录继续抽样，原生导入同一次逐页提取同时记录残余正文乱码证据；一旦发现异常，阻止原生文本入库并仅自动尝试本地 OCR，不改清理阈值或字形证据。CI 使用合成样本验证第 13 页以后的分流，不含私人文献。

另外将 740 页原样本写入临时 SQLite，在物理第 501、561、601、651、701、730 页逐页比对原文，6 条原句精确命中均能按字符区间切回原文。另做受控反例：在同一真实样本的副本末尾附上一页已知坏映射；目录预判仍取前 12 页，导入在第 741 页检出问题且未返回任何原生页或段落。该反例用于验证分流和阻止错误入库，不代表原样本有乱码，也没有运行真实 OCR 引擎。
