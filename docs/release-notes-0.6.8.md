2026-12-07: **0.6.8 已有 macOS arm64 本地试用包，未正式发版。开发线补修导入后索引计数不刷新、文档包重导后已校准页码不能引用两处问题。**

# MEFinder 0.6.8

> 实证报告：[reports/performance-fts5-bm25-2026-12-07.md](../reports/performance-fts5-bm25-2026-12-07.md)。`0.6.7` 的最后源码提交为 `ae75328`（分支 `codex/release-v0.6.7`，DB `v13`）。

## 升级与兼容性提醒

- 本版本将索引库 schema 从 `v13` 升级到 `v14`（`PARAGRAPH_FTS_VERSION` `1 → 2`）。首次用 `0.6.8` 打开存量书库时会自动重建 `paragraphs_fts` 索引（实测 65 本书 / 63,994 段耗时约 `23.08 s`，之后启动幂等检查约 `1.07 ms`），原有文献、页码、素材与对齐记录保持不变。
- **向下兼容**：升级为 `v14` 的书库**不能**再被 `0.6.7`（`ae75328`）及更早版本的安装包打开（旧版会提示数据库版本过高并拒绝写入，以防索引不一致）。多设备（如 Mac 与 Windows）共用网盘同步同一书库时，需同步更新所有设备及外部 MCP sidecar 副本；首次升级前建议先备份 `index.sqlite3`。

## 变更内容

- **导入计数**：导入成功后自动刷新检索页的索引条数，不必重启；批量导入时旧响应不会盖过新计数。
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
- **`application/import_orchestrator.py` 单文件瘦身重构**：纯结构重构（保留全部属性/方法签名、锁顺序、`ImportJobCancelled` re-export 与 `self._parser_executor.execute` 守卫），合并 `start_native_import_batch` / `start_remote_import_batch` 为 `_start_import_batch`、合并 `resumable_import_jobs` / `active_import_jobs` 为 `_format_job_snapshots`，抽出 `_enqueue_or_fail` / `_unlink_if_unreferenced` / `_resolve_raw_pdf_path` / `_resolve_parse_route` / `_vision_providers` 与 `_NO_PROVIDER_RETRY` / `_FAILED_JOB_RESET`；文件由 `1,387` 行降至 `814` 行（净删 **573 行 / `-41.3%`**，有效代码行 `1,295 → 731` / `-43.6%`，体积 `51,494 → 42,064 B` / `-18.3%`，AST 语句 `517 → 499` / `-3.5%`，最长行 138 字符），`tests/` 零改动。
- **`structured_reader.py` 单文件瘦身重构**：纯结构重构（保留全部 10 个外部符号与中文报错文案），抽出 `_open_source`、`_normalize_anchor_span`、`_read_window_slice`、`_shared_item_fields`、`_marx_engels_text`、`_payload_map` 与 `_matching_pdf_indices`，将 `bibliographic_metadata` 并入同一合并循环，复用已解析的 `CitationPageResolution` 消除每条记录重复调用 `resolve_citation_page` 一次；文件由 `1,166` 行降至 `648` 行（净删 **518 行 / `-44.4%`**，有效代码行 `1,047 → 542` / `-48.2%`，体积 `41,167 → 31,421 B` / `-23.7%`，AST 语句 `441 → 363` / `-17.7%`，最长行 137 字符），`tests/` 零改动。`0.6.8` 累计生产代码净删 **4,831 行**。
- **可选并行测试入口与测试隔离修复（`scripts/run_tests_parallel.py`）**：修复 `test_alignment_progress.py` / `test_alignment_offline_boundary.py` 缺失 `begin_embedding_run()` 及 `test_alignment_offline_boundary.py` / `test_semantic_alignment_runtime.py` 在 `patch.dict("sys.modules", ...)` 中意外卸载 `numpy` C 扩展的两类顺序依赖；新增零依赖多进程 `unittest` 并行脚本（热缓存 10 核实测 `36.1s – 41.5s`，CI/发布仍保留原串行门禁）。
- **验证基线**：`ruff check src tests scripts` 零告警；`scripts/run_tests_parallel.py` LPT 热缓存 **3,002 项全绿**（`37.726s`，`skipped=75`；此前修复包 51 项 Chrome 用例已由 Codex 实测通过）。

## 实测数据（3.31 GB 真库副本 · 65 本书 / 63,994 段）

- 14 / 14 组端到端查询（`search` 与 `search_passages`）完整响应**逐字段 `IDENTICAL`**（0 差异）；FTS5 底层 `bm25()` 提速 **40.2× – 82.9×**，端到端检索提速 **3.3× – 21.4×**（例如 `search_passages("political economy labor value")` `1,201.77 → 56.29 ms`、`search_passages("马克思 黑格尔 国家 异化")` `533.55 → 27.50 ms`、`search("马克思 黑格尔 国家 异化", auto)` `680.15 → 61.10 ms`、`search("黑格尔哲学批判导言", auto)` `389.11 → 89.48 ms`）。
- 体积变化：FTS 索引载荷由 `94.71 MB` 增至 `237.09 MB`（`+142.4 MB`）；单独测试 `VACUUM` 可回收 `824.8 MB` 空洞（`3,310.5 → 2,485.7 MB`，`52.99 s`），因需等量临时空间且不可在事务内执行，未放入自动启动迁移。
- 已知未改项：`search("黑格尔法哲学批判", mode="fuzzy")` 仍约 `2.40 s`（改前 `2.70 s`），瓶颈位于模糊窗口/二元扫描路径而非 FTS5。
