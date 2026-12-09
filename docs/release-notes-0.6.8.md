2026-12-09: **0.6.8 正式发布（macOS 产物随本版本发布；Windows 产物由 Windows 构建侧补充）。** 解析接口台账、FTS5 检索提速、页码/Zotero 状态与导入稳定性修复已进入 macOS Apple Silicon／Intel 和 Windows 安装版／便携版。[下载 v0.6.8](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.8)。

# MEFinder 0.6.8

> 实证报告：[reports/performance-fts5-bm25-2026-12-07.md](../reports/performance-fts5-bm25-2026-12-07.md)。`0.6.7` 的最后源码提交为 `ae75328`（分支 `codex/release-v0.6.7`，DB `v13`）。

## 升级与兼容性提醒

- 本版本将索引库 schema 从 `v13` 升级到 `v14`（`PARAGRAPH_FTS_VERSION` `1 → 2`）。首次用 `0.6.8` 打开存量书库时会自动重建 `paragraphs_fts` 索引（实测 65 本书 / 63,994 段耗时约 `23.08 s`，之后启动幂等检查约 `1.07 ms`），原有文献、页码、素材与对齐记录保持不变。
- **向下兼容**：升级为 `v14` 的书库**不能**再被 `0.6.7`（`ae75328`）及更早版本的安装包打开（旧版会提示数据库版本过高并拒绝写入，以防索引不一致）。多设备（如 Mac 与 Windows）共用网盘同步同一书库时，需同步更新所有设备及外部 MCP sidecar 副本；首次升级前建议先备份 `index.sqlite3`。

## 这次大改（0.6.7 → 0.6.8）

0.6.8 共 54 个提交（48 个非合并提交、6 个合并提交）。按用户可见影响分为六组：

1. **解析接口与翻译**：MinerU 与自定义 API 合并为「解析接口」，再重做为设置台账；自定义接口按「用途与模型」分别配置 PDF 视觉解析和文本翻译，填模型即启用、留空即不用；编辑器不再重复提供启用开关，启停只在接口行/账号行；自定义 API 检测先确认，取消不发请求；翻译只使用已绑定翻译模型的接口，默认接口在接口页设置。
2. **检索更快、更稳**：FTS5 索引升级为 `detail=full, columnsize=1`，增加精确 top-K 探针与窄列读取，真实库 BM25 提速约 40–83 倍、端到端约 3–21 倍；精确/忽略标点检索先走倒排索引；连续检索只保留最新条件，只读请求的偶发传输失败有界重试，缓解 WKWebView `Load failed`（根因仍未证实）。
3. **页码、Zotero 与文献库状态**：自动页码只覆盖实际映射页，部分覆盖明确标出；Zotero 同步区分提交、入队与实际入库；导入后自动刷新索引条数；检索后切换引文格式不再中断保存；批量导入和页码校准完成状态同步；文档包保留已验证页码；阅读器复制引文缺书目时提示补全。
4. **导入、解析与清理**：清理 PDF 文字层中反复插入的隐形异常字符并保留可见符号；坏 EPUB 在入队前拒绝；失败导入副本清理、整库重建和同名重导入受写锁/终态保护；文本取消与索引提交一致；解析失败先清理未入库副本再公布失败终态。
5. **数据归属与诊断**：单源替换拒绝异源直接/间接引用与旧库作品归属缺口；只读诊断与 Python 校验对齐，修复旧 SQLite 漏报并降低峰值内存。
6. **工程、性能重构与测试**：抽取组件安装器公共骨架，收口 SHA-256 与 persistence 重复 SQL/DDL，精简 71-vision-providers、mineru_api、bibliographic、semantic、structured_reader 等大文件；新增可选多进程测试入口，修复 Windows 临时目录与 numpy 预加载；全量 3,106 项。

完整逐条变更见下方「变更内容」；全部 54 个提交索引见文末。

## 变更内容

- **索引数据归属**：单源更新拒绝明确异源的记录及卷、作品、目录和页码锚点关联，避免后续删除文献时误删数据或留下找不到目标的关联（[#28](https://github.com/sabercomo/MEFinder/issues/28)）。保留确实未知的旧格式归属；不迁移或改写现有索引。
- **目录批量导入**：导入成功后，扫描列表立即从「正在导入」更新为「已导入」，不用重新扫描，也不会更改用户对下一批文件的勾选。
- **页码校准**：文献详情与已有检索结果同步更新页码；保留原来选中的命中，不会提交搜索框里的草稿。
- **PDF 校准覆盖**：自动映射只覆盖部分页面时，文献库显示「部分页码已校准」，可从「页码待处理」找到。已验证页码保持有效；不给未映射页补造页码，不改变人工校准。
- **Zotero 同步结果**：区分提交解析、尚未入队与当前批次实际入库；解析失败或取消不计成新增。
- **阅读器复制引文**：已验证页码但缺少书目信息时，提示补全书目，不再误报页码未验证。
- **EPUB 导入**：无效 ZIP 容器或损坏的文档包描述在进入导入队列前即拒绝；提示换用有效的 EPUB，不再建议重建索引。
- **引文格式**：修复已有检索结果时，勾选 APA 等引文格式会中断保存的问题；返回检索页可直接使用新启用的格式。
- **自定义 API**：点击「检测」先确认，确认后才向已绑定的模型发送固定测试样本；取消不会发出请求。
- **翻译设置**：模型只在「自定义 API」配置。只有一个已启用的翻译接口时直接使用，有多个在接口页设默认；已绑定接口失效后不会改用别家。文本翻译页只读显示当前接口；自定义 API 内容铺满设置区，把「已配置」和「连接未检测」分开显示。
- **解析接口设置**：把 MinerU API 与自定义 API 合并为「设置 → 解析接口」一页，按原生解析 → MinerU 云解析 → 自定义接口兜底的实际链路排列；MinerU 失败后的自动切换策略放在两类服务之间。两类配置的存储、校验与调用路径不变，原「接口」分组随之移除。
- **解析接口台账**：页面改为通用设置台账，MinerU 与自定义接口用分组小标题和细分隔线分行，不再用卡片堆叠或独立流程卡；自定义接口按「接口行 + 就地编辑器」呈现，服务商品牌图标保留在地址预设和接口行。编辑器和 MinerU 账号编辑器去掉重复的「启用」开关，账号或接口的启停只在列表中切换。自定义接口的「用途与模型」改为 PDF 视觉解析、文本翻译两行，各自填写模型即用于该用途、留空即不使用，不再用用途复选框。
- **导入计数**：直接导入和 Zotero 同步入库后自动刷新检索页的索引条数，不必切页或重启；批量导入时旧响应不会盖过新计数。Zotero 轮询发现入库状态未变化时不重复读取计数。
- **PDF 文字层**：原生提取时清掉明确不绘制、反复插入的私用区字符，同时更新正文与定位偏移；保留可见符号和正常隐形 OCR 文字。清理后采样页正文仍反复出现异常字符时走本地 OCR，不自动上传 PDF，不需要重建全库。
- **文档包页码**：新版导出的文档包会随单一印刷页码保存原库的验证状态，重新导入后仍可用于引文。旧包未保存验证状态，只保留页码候选；可从原库重导出或在目标库重新校准，不需要升级数据库结构。
- **FTS5 BM25 索引结构升级（DB `v13 → v14`）**：`persistence/fts_index.py` 将 `paragraphs_fts` 从 `detail='none', columnsize=0` 升级为 `detail='full', columnsize=1`，避免 SQLite `bm25()` 对每条命中段落回主表读取并重分词 `plain_text`；在 `persistence/migrations.py` 注册幂等迁移 `upgrade_fts5_search_index`（跳过重复重建短 gram 索引）。
- **精确 top-K 探针与窄列读取**：新增 `persistence/bm25_topk.py`，无过滤全库查询先在 FTS5 内取 `limit + max(64, limit // 2)` 条，仅在穷尽命中或第 `limit` 条严格优于边界分值时返回，遇平分边界自动回退完整 `JOIN`（数学等价）；`search/recall.py` `_sql_fuzzy_pass` 先读 `RANK_COLUMNS`，截断 64 条后再按 `rowid` 批量取完整行，避免排序阶段拖入 `payload_json`。
- **`plain_spans()` 字符缓存**：`normalization.py` 增加 `unicodedata.is_normalized("NFKC", raw)` 守卫与有界字符缓存（上限 32,768 字符），64 段真文本（94,803 字，逐位一致）由 `15.78 ms` 降至 `7.03 ms`（`2.2×`）。
- **`sha256_file` 去重与导入摘要透传**：将全仓 6 份重复实现统一收口到 `import_resume.sha256_file`（删除 `extractors.py`、`pdf/extractors.py`、`large_document/io_utils.py`、`parsers/mineru_local_v1.py`、`update_service.py` 中 5 份副本并改为直接导入），随后补齐第 7 处（`components/install.py` `verify_download` 内手写分块循环，409 → 401 行），并在 `extract_pdf_source`、`register_pdf`、`original_file_descriptor` 三处透传已算摘要，消除同一次导入的重复全盘哈希。
- **组件安装器公共骨架抽离（`components/runner.py`）**：新增 `components/runner.py`（494 行，全部公开名且 100% 跨模块复用），统一 JSON/日志/临时目录、uv 命令与环境、Windows 共享锁退避重试、原子目录切换与回滚、HTTP Range 流式下载、子进程日志轮询、操作前置检查、后台 worker 生命周期与 `ManagedSlotInstaller` 多槽位基类；精简 `alignment_runtime.py`（1,517 → 916）、`mineru.py`（1,502 → 907）与 `local_ocr_installer.py`（1,286 → 703），顺手修复 `ManagedMinerU.diagnostics()` 重复调用 `summary()` 一次的问题。三套安装器自身减少 1,779 行（`-41.3%`），计入 `runner.py` 与 `install.py` 后净删 **1,293 行（`-27.4%`）**，`tests/` 零改动。
- **`71-vision-providers.js` 单文件瘦身重构**：纯代码重构（DOM、样式、文案与交互零变化），复用 `07-api.js` 的 `MEFinderApi.postJSON` / `getJSON`，合并导入页与失败恢复页两套供应商下拉、合并重置/编辑表单为 `populateProviderForm`、合并头像渲染为 `applyAvatar`，并抽出 `el` / `svgTag` / `svgEl` / `renderProviderRow`；文件由 `1,492` 行降至 `973` 行（净删 **519 行 / `-34.8%`**，分号语句数 `939 → 616` / `-34.4%`，体积 `68,862 → 52,102 B` / `-24.3%`），同步更新 `tests/test_frontend_assets.py` 基线指纹（`BASELINE_BYTES` `2,027,491 → 2,010,731`）。
- **`parsers/mineru_api.py` 单文件瘦身重构**：纯代码重构（全部 33 个外部导入符号、旧版 CLI `MinerUAgentClient` 链路与 `mock.patch` 目标原样保留），抽出 `_BaseMinerUHTTPClient` 统一 `opener` / `_put_file` / `download_url` / `_open_json`，收拢 `_parse_bearer_token` / `_validate_http_base` / `_record_checked_status` / `_require_pdf` / `_import_fitz` / `_identity_matches`，复用 `_path_is_within` 与 `atomic_write_json`，并精简 `submit_local_pdf_segments` 重复字典写入；文件由 `1,529` 行降至 `990` 行（净删 **539 行 / `-35.3%`**，有效代码行 `1,382 → 858` / `-37.9%`，体积 `56,883 → 47,046 B` / `-17.3%`，AST 语句 `747 → 635` / `-15.0%`），`tests/` 零改动。
- **`bibliographic/metadata.py` 单文件瘦身重构**：纯代码重构（保留全部 12 个外部导入符号、显式 re-export 与证据字典键名），清理 78 行历史拆文件遗留空行、折叠竖排 `add_candidate(...)` 调用，抽出 `_filename_result` / `_record_rule` / `_reject` 与 `_THESIS_EXCLUDED_FIELDS` / `_ENGLISH_PUBLISHER_CORE` 等公共常量，合并 `pages` 二次解析并缓存 `candidate_group_score` 与循环外正则；文件由 `1,520` 行降至 `835` 行（净删 **685 行 / `-45.1%`**，有效代码行 `1,301 → 737` / `-43.4%`，体积 `59,913 → 45,671 B` / `-23.8%`，AST 语句 `610 → 541` / `-11.3%`），同步收紧 `test_architecture_boundaries.py` 行数上限 `1550 → 850`。
- **`alignment/semantic.py` 单文件瘦身重构**：纯结构重构（零阈值/公式改动，保留全部 21 个外部导入符号与延迟 `numpy` 导入），将 4 份重复 O(n²) LIS 最长单调链 DP 合为 `_longest_monotonic_chain`，3 份锚点相容性检查合为 `_anchor_compatible`，4 份零填充 `cumsum` 前缀和合为 `_vector_prefix`，清理 72 行历史拆文件遗留空行，复用 `_normalized_rows` 与 `dataclasses.replace`；文件由 `1,674` 行降至 `970` 行（净删 **704 行 / `-42.1%`**，有效代码行 `1,456 → 862` / `-40.8%`，体积 `59,844 → 44,473 B` / `-25.7%`，AST 语句 `704 → 592` / `-15.9%`），同步收紧 `test_architecture_boundaries.py` 行数上限 `1675 → 990`。
- **`structured_reader.py` 单文件瘦身重构**：纯结构重构（保留全部 10 个外部符号与中文报错文案），抽出 `_open_source`、`_normalize_anchor_span`、`_read_window_slice`、`_shared_item_fields`、`_marx_engels_text`、`_payload_map` 与 `_matching_pdf_indices`，将 `bibliographic_metadata` 并入同一合并循环，复用已解析的 `CitationPageResolution` 消除每条记录重复调用 `resolve_citation_page` 一次；文件由 `1,166` 行降至 `648` 行（净删 **518 行 / `-44.4%`**，有效代码行 `1,047 → 542` / `-48.2%`，体积 `41,167 → 31,421 B` / `-23.7%`，AST 语句 `441 → 363` / `-17.7%`，最长行 137 字符），`tests/` 零改动。
- **`persistence/` 跨文件重复收口（单源写入与 DDL 常量）**：纯结构去重（不压行、不删注释，SQLite `SCHEMA` 逐表/列/外键/索引等价）。① `persistence/index_build.py`（`263 → 264`）新增公开 `dict_rows` 与 `insert_source_files`，并为 `insert_remaining_index_rows` 增加可选 `source_id_override` 与 `replace_works` 参数；`persistence/source_replace.py`（`375 → 267`）直接复用它们消除 5 张表与 4 张附表的双份 `INSERT` 骨架，同时抽出内部 `_purge_source_rows` 与 `_refresh_metadata_totals` 收口替换/删除重复逻辑（保留 `works` `INSERT` 与不删作品组成员等既有差异）。② `persistence/index_schema.py`（`260 → 294`）沿用 `MATERIALS_SCHEMA` 范式导出 `DOCUMENT_GROUPS_TABLE_SQL`、`DOCUMENT_GROUP_MEMBERS_TABLE_SQL`、`DOCUMENT_GROUP_MEMBERS_INDEX_SQL`、`TEXT_ALIGNMENT_CORE_SCHEMA`、`TEXT_SEGMENT_PARAGRAPH_SPANS_TABLE_SQL` 与 `TEXT_SEGMENT_PARAGRAPH_SPANS_INDEX_SQL`；`persistence/schema_installers.py`（`455 → 353`）直接复用并保留全部存量 `ALTER TABLE` / 旧列迁移分支，不改动新库 `SCHEMA` 表集合。4 文件合计 `1,353 → 1,178` 行（净删 **175 行 / `-12.9%`**，有效代码行 `1,223 → 1,044`，`ruff format --line-length 100` 净删 **186 行 / `-13.7%`**，AST 节点 `4,202 → 3,512` / `-16.4%`，非空白字符 `42,903 → 36,345` / `-15.3%`，超 100 字符行 `34 → 8`，注释 `22 → 22` 全保留；两组跨文件 6 行重复窗口分别 `32 → 0` 与 `23 → 0`），同步收紧 `test_architecture_boundaries.py` 中 `persistence/source_replace.py` 行数上限 `380 → 280`。`0.6.8` 累计生产代码净删 **4,433 行**。
- **可选并行测试入口与测试隔离修复（`scripts/run_tests_parallel.py`）**：修复 `test_alignment_progress.py` / `test_alignment_offline_boundary.py` 缺失 `begin_embedding_run()` 及 `test_alignment_offline_boundary.py` / `test_semantic_alignment_runtime.py` 在 `patch.dict("sys.modules", ...)` 中意外卸载 `numpy` C 扩展的两类顺序依赖；新增零依赖多进程 `unittest` 并行脚本（热缓存 10 核实测 `33.1s – 41.5s`，CI/发布仍保留原串行门禁）。
- **导入失败清理**：Word/EPUB 解析失败先清理未入库副本，再公布失败终态；重启仍保留解析错误。正在写入单本文献索引时不再接受取消，避免任务显示已取消但实际上已入库。
- **整库重建边界**：桌面重建只重新读取已入库的 Word/EPUB，不会拾取排队中、已取消或旧版遗留的副本。CLI 整库构建仍扫描原语料目录，并记录 `word_import_failed`；已入库原件缺失或损坏时保留旧索引，不发布残缺的新库。
- **页码校准任务异常**：校准与自动页码映射的后台任务把意外异常也记为任务失败并保留原始错误信息，不再让任务停留在处理中。
- **同名重导入保护（PR #31）**：文本副本从最终落盘到导入任务注册受同一写锁保护；旧任务延迟清理不能误删新副本，删除回滚也不会被同名导入抢占。
- **PDF 检索提速**：精确匹配及忽略空白／标点先走 FTS 倒排索引，避免按格式逐段扫描；简繁合并保持开启，不改结果、排序或页码，不需要重建索引。参见[真实库基准](../reports/performance-fts5-rowid-recall-2026-12-08.md)。
- **偶发 Load failed 缓解**：统一请求出口对幂等 GET/HEAD 的传输层失败（WKWebView「Load failed」）有界重试（500ms、2s 各一次）；POST 写请求、取消与 HTTP 错误响应不重试。根因推断为 WKWebView 约 61 秒传输超时叠加 rollback-journal 锁排队，主要放大器（慢检索）已由上一条移除；是否消失仍需新包复测。参见[议题记录](issues/wkwebview-load-failed-lock-convoy.md)。
- **连续检索稳定性**：快速重复点击或切换条件不再把一串旧请求发给后端；当前请求结束后只执行最新条件。只读检索在早期传输失败时最多补试一次，不重放超时检索或写入请求。旧版已在原生桌面端复现 `Load failed`；[真实库副本复测](../reports/search-request-burst-wkwebview-2026-12-09.md)中 9 次连续提交只触发 1 次后端检索，成功返回。不把该结果当成 SQLite 写锁根因已证实。
- **验证基线**：`ruff check src tests scripts` 零告警；新增 `tests/test_api_retry_frontend.py` 7 项（修复前 3 项红）与前端守卫 32 项通过。本地串行全量 `unittest discover -t . -s tests` 共 **3,080 项通过**（`240.460s`，跳过 81、零失败）；此前一次高负载运行中 5 项对齐/OCR 时序敏感用例失败，基线 `74f118a` 干净环境复跑同样失败，判为存量环境问题、非本轮引入。
- **解析接口设置验证**：全量 `unittest discover -t . -s tests`（含真实 Chrome）**3,106 项、23 跳过、零失败**（`376.932s`）；`ruff check src tests scripts` 零告警，Node 语法与前端装配指纹通过。
- **解析接口台账验证**：全量 `unittest discover -t . -s tests` **3,106 项通过**：macOS arm64 `skipped=87`、x86_64 `skipped=92`，均零失败（未启用真实 Chrome）；解析接口定向 Chrome 回归 8 项通过；`ruff check src tests scripts`、Node 语法与前端装配指纹通过。

## 实测数据（3.31 GB 真库副本 · 65 本书 / 63,994 段）

- 14 / 14 组端到端查询（`search` 与 `search_passages`）完整响应**逐字段 `IDENTICAL`**（0 差异）；FTS5 底层 `bm25()` 提速 **40.2× – 82.9×**，端到端检索提速 **3.3× – 21.4×**（例如 `search_passages("political economy labor value")` `1,201.77 → 56.29 ms`、`search_passages("马克思 黑格尔 国家 异化")` `533.55 → 27.50 ms`、`search("马克思 黑格尔 国家 异化", auto)` `680.15 → 61.10 ms`、`search("黑格尔哲学批判导言", auto)` `389.11 → 89.48 ms`）。
- 体积变化：FTS 索引载荷由 `94.71 MB` 增至 `237.09 MB`（`+142.4 MB`）；单独测试 `VACUUM` 可回收 `824.8 MB` 空洞（`3,310.5 → 2,485.7 MB`，`52.99 s`），因需等量临时空间且不可在事务内执行，未放入自动启动迁移。
- 已知未改项：`search("黑格尔法哲学批判", mode="fuzzy")` 仍约 `2.40 s`（改前 `2.70 s`），瓶颈位于模糊窗口/二元扫描路径而非 FTS5。

## 0.6.8 提交索引（完整）

`ae75328..bac9d11` 共 54 个提交（48 个非合并提交、6 个合并提交），按时间倒序：

- `bac9d11` polish(settings): 解析接口改为设置台账与用途模型行
- `088ab22` feat(settings): 合并 MinerU 与自定义接口为解析接口页
- `28b102a` fix(settings): 翻译只配置一次并上移解析和接口
- `9b9fa6c` fix(library): 区分 Zotero 提交结果与 PDF 部分页码覆盖
- `e5bf0de` fix(pdf): 清理重复隐形异常字符并限制 OCR 回退
- `76d045c` fix(zotero): 同步后刷新检索索引条数
- `d34d861` fix(search): 合并重复检索并只保留最新待执行条件
- `d14f087` Merge pull request #33 from sabercomo/fix/api-retry-cancellation-budget
- `6bb11e8` test(import): 分别验证静默恢复与持续断线提示
- `5408d88` test(frontend): refresh assembled asset fingerprint for retry fix
- `5fbd80e` fix(api): enforce retry budget and preserve cancellation semantics
- `77d6765` fix(api): GET/HEAD 传输层失败有界重试缓解 Load failed
- `7f2a264` fix(search): 用 FTS 倒排索引驱动精确候选读取
- `74f118a` Merge pull request #31 from sabercomo/fix/text-import-registration-race
- `24a329e` fix(import): 让文本取消与失败终态和索引提交一致
- `5ba5c5e` Keep import assembly within existing architecture line cap
- `461342c` fix(import): protect text corpus copies until job registration
- `b86ee1d` fix(import): 串行化失败导入清理与索引重建
- `9889dc4` fix(import,index): 清理失败导入副本并容错整库重建
- `9e914d4` fix(ui,import,diagnostics): 补齐校准刷新、引文报错、文本解析分流与诊断边界
- `1480800` fix(ui,import): 修复校准检索、引文提示及坏 EPUB 导入
- `5ea5360` Merge pull request #30 from sabercomo/fix/ownership-diagnostic-parity
- `fe3d17d` fix(diagnostics): 修复旧 SQLite 漏报并降低归属诊断内存
- `4bd06a2` test: add test source ownership diagnostic chains
- `7b5d2a1` test: add test source ownership diagnostic json
- `f1b073b` test: add source ownership diagnostic fixtures
- `2e6b3d2` fix: align read-only ownership diagnostics with Python validation
- `1b4fe62` fix(persistence): 补齐单源替换二次审计边界
- `bfb5c8b` fix(persistence): 补齐旧库作品归属校验
- `264694d` Merge pull request #29 from sabercomo/fix/source-ownership-indirect-28
- `0094b8e` fix(persistence): reject foreign indirect source references (#28)
- `f53de5e` fix(persistence): 拒绝单源替换中的异源归属
- `8573776` fix(settings): 恢复自定义 API 检测二次确认
- `795142a` fix(ui): 同步批量导入和页码校准完成状态
- `62e8b26` Merge pull request #27 from sabercomo/fix/windows-parallel-test-temp-cwd
- `9ba9b72` fix(tests): restore cwd before Windows temporary directory cleanup
- `d6223b9` fix(settings): 修复检索后引文格式保存失败
- `f68f999` fix(settings): 取消自定义 API 检测二次确认
- `81e1026` refactor(persistence): 收口单源写入 SQL 与公共 schema DDL 重复
- `325d474` refactor(application): 回退 import_orchestrator.py 瘦身重构 (revert bd415e6)
- `ed77d60` refactor(reader): 精简 structured_reader.py 重复骨架，净减 518 行
- `bd415e6` refactor(application): 精简 import_orchestrator.py 重复骨架，净减 573 行
- `cd2c672` refactor(alignment): 精简 semantic.py 重复骨架，净减 704 行
- `ba26c1c` refactor(bibliographic): 精简 metadata.py 重复骨架，净减 685 行
- `6d918e1` fix(tests): 预加载 numpy 并让并行测试先加载后执行
- `e3b2427` test(runner): 修复对齐取消标志残留并新增可选多进程并行测试脚本
- `3b2edb9` refactor(parsers): 精简 mineru_api.py 重复骨架，净减 539 行
- `3a76e1f` fix(import,export): 导入后自动刷新索引计数并保留文档包已验证页码
- `ca3345c` merge: 合入 feat/slim-experiment（0.6.8 代码瘦身 B + C）
- `092236b` docs(release): 补充 0.6.8 安装器与前端瘦身重构记录
- `498f8dd` refactor(frontend): 重构精简 71-vision-providers.js 并同步资产指纹
- `a65cdb0` docs(release): 记录 v0.6.7 三平台正式发布
- `cac8b6c` refactor(components): 抽取安装器公共骨架 runner.py 并合并第七处 SHA-256
- `d232221` feat(search): FTS5 BM25 检索提速、哈希去重并推进至 0.6.8（DB v14）
