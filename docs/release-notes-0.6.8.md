2026-12-07: **0.6.8 源码开发线已完成 FTS5 BM25 检索提速（DB v13 → v14）与 `sha256_file` 去重透传；尚未打包，亦未正式发版。**

# MEFinder 0.6.8

> 实证报告：[reports/performance-fts5-bm25-2026-12-07.md](../reports/performance-fts5-bm25-2026-12-07.md)。`0.6.7` 的最后源码提交为 `ae75328`（分支 `codex/release-v0.6.7`，DB `v13`）。

## 升级与兼容性提醒

- 本版本将索引库 schema 从 `v13` 升级到 `v14`（`PARAGRAPH_FTS_VERSION` `1 → 2`）。首次用 `0.6.8` 打开存量书库时会自动重建 `paragraphs_fts` 索引（实测 65 本书 / 63,994 段耗时约 `23.08 s`，之后启动幂等检查约 `1.07 ms`），原有文献、页码、素材与对齐记录保持不变。
- **向下兼容**：升级为 `v14` 的书库**不能**再被 `0.6.7`（`ae75328`）及更早版本的安装包打开（旧版会提示数据库版本过高并拒绝写入，以防索引不一致）。多设备（如 Mac 与 Windows）共用网盘同步同一书库时，需同步更新所有设备及外部 MCP sidecar 副本；首次升级前建议先备份 `index.sqlite3`。

## 变更内容

- **FTS5 BM25 索引结构升级（DB `v13 → v14`）**：`persistence/fts_index.py` 将 `paragraphs_fts` 从 `detail='none', columnsize=0` 升级为 `detail='full', columnsize=1`，避免 SQLite `bm25()` 对每条命中段落回主表读取并重分词 `plain_text`；在 `persistence/migrations.py` 注册幂等迁移 `upgrade_fts5_search_index`（跳过重复重建短 gram 索引）。
- **精确 top-K 探针与窄列读取**：新增 `persistence/bm25_topk.py`，无过滤全库查询先在 FTS5 内取 `limit + max(64, limit // 2)` 条，仅在穷尽命中或第 `limit` 条严格优于边界分值时返回，遇平分边界自动回退完整 `JOIN`（数学等价）；`search/recall.py` `_sql_fuzzy_pass` 先读 `RANK_COLUMNS`，截断 64 条后再按 `rowid` 批量取完整行，避免排序阶段拖入 `payload_json`。
- **`plain_spans()` 字符缓存**：`normalization.py` 增加 `unicodedata.is_normalized("NFKC", raw)` 守卫与有界字符缓存（上限 32,768 字符），64 段真文本（94,803 字，逐位一致）由 `15.78 ms` 降至 `7.03 ms`（`2.2×`）。
- **`sha256_file` 去重与导入摘要透传**：将全仓 6 份重复实现统一收口到 `import_resume.sha256_file`（删除 `extractors.py`、`pdf/extractors.py`、`large_document/io_utils.py`、`parsers/mineru_local_v1.py`、`update_service.py` 中 5 份副本并改为直接导入），在 `extract_pdf_source`、`register_pdf`、`original_file_descriptor` 三处透传已算摘要，消除同一次导入的重复全盘哈希。

## 实测数据（3.31 GB 真库副本 · 65 本书 / 63,994 段）

- 14 / 14 组端到端查询（`search` 与 `search_passages`）完整响应**逐字段 `IDENTICAL`**（0 差异）；FTS5 底层 `bm25()` 提速 **40.2× – 82.9×**，端到端检索提速 **3.3× – 21.4×**（例如 `search_passages("political economy labor value")` `1,201.77 → 56.29 ms`、`search_passages("马克思 黑格尔 国家 异化")` `533.55 → 27.50 ms`、`search("马克思 黑格尔 国家 异化", auto)` `680.15 → 61.10 ms`、`search("黑格尔哲学批判导言", auto)` `389.11 → 89.48 ms`）。
- 体积变化：FTS 索引载荷由 `94.71 MB` 增至 `237.09 MB`（`+142.4 MB`）；单独测试 `VACUUM` 可回收 `824.8 MB` 空洞（`3,310.5 → 2,485.7 MB`，`52.99 s`），因需等量临时空间且不可在事务内执行，未放入自动启动迁移。
- 已知未改项：`search("黑格尔法哲学批判", mode="fuzzy")` 仍约 `2.40 s`（改前 `2.70 s`），瓶颈位于模糊窗口/二元扫描路径而非 FTS5。
