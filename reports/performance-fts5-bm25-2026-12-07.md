# FTS5 BM25 检索提速与哈希去重实证报告（2026-12-07）

- **分支**：`feat/search-speed-and-slim`（基于 `main` `d0547b8`）
- **环境**：macOS arm64（10 核 Apple Silicon），Python 3.12.10（`.venv-macos312-arm64`）
- **测试语料**：工作区本地既有快照 `.codex-tmp/real-library-20260911/index.sqlite3`（`3,310.52 MB`，65 本书，63,994 段，其中 1,265 段 `eligible_for_search != 1`，28,185 页 `pdf_pages`，656,325 条 `alignment_links`，23 个 FTS5 段；原文 `paragraphs.text_raw` 合计 `161.29 MB`，5 份文本列合计 `914.18 MB`，其中 `payload_json` `315.03 MB`，`freelist_count = 216,627` 页 ≈ `846.20 MB`）。所有写入实验均在 `/tmp` APFS `cp -c` 临时副本完成，原快照未改动，实验结束后临时目录已清理。

## 1. 根因定位

`paragraphs_fts` 原定义（`v0.3.0` `166beb1`）为 `detail='none', columnsize=0`。在同一条 `"马克思" OR "黑格尔"` 查询上：

- `SELECT COUNT(*)`（不算 `bm25`）：**`0.35 ms`**
- `SELECT rowid ... LIMIT 701`（不算 `bm25`）：**`0.16 ms`**
- `SELECT rowid, bm25(paragraphs_fts) ... ORDER BY bm25 LIMIT 701`：**`418.62 ms`**（慢 **1,196 倍**）

原因：省略位置/词频（`detail='none'`）和文档长度表（`columnsize=0`）后，SQLite FTS5 的 `bm25()` 需回 `3.31 GB` 主表读取并重分词每一条命中段落的 `plain_text`（数千至 11,065 行）。同时 `persistence/passage_reads.py` 的 `read_bm25_passage_rows` 在 `ORDER BY bm25` 阶段即拉取完整 `PARAGRAPH_SELECT_COLUMNS`（含 `payload_json`）。

## 2. FTS5 建表参数对比（`/tmp` 副本，5 次中位数）

所有 4 组与基线的 top-701 `paragraph_id` 顺序均 **701/701 完全一致**。

| 配置 | 重建耗时 | FTS 载荷体积 | `2-term OR` (`fts_bm25`) | `黑格尔哲学批判导言` | `马克思 黑格尔 国家 异化` | `en political economy` |
|---|---:|---:|---:|---:|---:|---:|
| 基线 `detail=none, columnsize=0`（23 段） | — | `94.71 MB` | `457.65 ms` | `250.20 ms` | `516.11 ms` | `946.67 ms` |
| 仅 `optimize`（1 段） | `2.18 s` | `86.23 MB` | `410.87 ms` | `208.47 ms` | `491.75 ms` | `928.85 ms` |
| `detail=none, columnsize=1` | `16.86 s` | `92.15 MB` | `259.77 ms` | `155.44 ms` | `323.01 ms` | `799.76 ms` |
| `detail=column, columnsize=1` | `19.04 s` | `174.49 MB` | `255.49 ms` | `138.84 ms` | `329.60 ms` | `792.63 ms` |
| **`detail=full, columnsize=1`（采用）** | **`21.36 s`** | **`237.09 MB`** | **`5.52 ms`（82.9×）** | **`3.70 ms`（67.6×）** | **`7.45 ms`（69.3×）** | **`23.55 ms`（40.2×）** |

- 另测一次 `VACUUM`：`3,310.5 MB → 2,485.7 MB`（回收 **`824.8 MB`**，耗时 `52.99 s`）。因 `VACUUM` 不可在事务内执行且需等量临时磁盘空间，未放入自动启动迁移。

## 3. 最终落地改动

1. **DB v13 → v14（`PARAGRAPH_FTS_VERSION` 1 → 2）**：`persistence/fts_index.py` 改为 `detail='full', columnsize=1`；`persistence/migrations.py` 注册幂等迁移 `upgrade_fts5_search_index`（跳过重复重建短 gram 索引）。
2. **精确 top-K 探针 + 窄列读取**：新增 `persistence/bm25_topk.py`（无过滤全库查询先在 FTS5 内取 `limit + max(64, limit // 2)` 条，仅在已穷尽或第 `limit` 条严格优于截断边界分值时返回，否则回退完整 `JOIN`，保证平分边界数学等价）；`search/recall.py` `_sql_fuzzy_pass` 改为先读 `RANK_COLUMNS`，截断 64 条后再批量按 `rowid` 取完整行。
3. **`plain_spans()` 字符缓存**：`normalization.py` 增加 `unicodedata.is_normalized("NFKC", raw)` 守卫与有界字典缓存（上限 32,768 字符），64 段真文本（94,803 字，逐位一致）从 `15.78 ms → 7.03 ms`（**2.2×**）。
4. **`sha256_file` 去重与摘要透传**：Apple Silicon 硬件加速下 200.3 MB 热文件 `sha256_file(1MB)` 为 `97.59 ms`（`2,052 MB/s`，快于 `blake2b` 的 `181.29 ms`）。将全仓 6 份重复实现统一收口到 `import_resume.sha256_file`（删除 `extractors.py`、`pdf/extractors.py`、`large_document/io_utils.py`、`parsers/mineru_local_v1.py`、`update_service.py` 中 5 份副本），并在 `extract_pdf_source`、`register_pdf`、`original_file_descriptor` 三处透传已有摘要避免重复全盘读文件。

## 4. 端到端真实书库对照（`/tmp` 副本，5 次中位数）

`migrate_index_database()`（`v7 → v14`，含 short-gram 与 FTS5 重建）耗时 **`23.08 s`**，二次幂等重跑 **`1.07 ms`**。除 `index_metadata` 版本号外，**14 / 14 组查询完整响应逐字段 `IDENTICAL`（0 差异）**：

| 入口 / 模式 | 查询词 | 改前 | 改后 | 提速 | 逐字段一致 |
|---|---|---:|---:|---:|:---:|
| `search_passages` | `political economy labor value` | `1,201.77 ms` | **`56.29 ms`** | **21.4×** | IDENTICAL |
| `search_passages` | `马克思 黑格尔 国家 异化` | `533.55 ms` | **`27.50 ms`** | **19.4×** | IDENTICAL |
| `search` / `auto` | `马克思 黑格尔 国家 异化` | `680.15 ms` | **`61.10 ms`** | **11.1×** | IDENTICAL |
| `search_passages` | `黑格尔哲学批判导言` | `260.76 ms` | **`27.46 ms`** | **9.5×** | IDENTICAL |
| `search` / `auto` | `黑格尔哲学批判导言` | `389.11 ms` | **`89.48 ms`** | **4.3×** | IDENTICAL |
| `search` / `fuzzy` | `商品拜物教与价值形式` | `122.97 ms` | **`31.63 ms`** | **3.9×** | IDENTICAL |
| `search` / `auto` | `商品拜物教的秘密究竟何在` | `146.39 ms` | **`43.98 ms`** | **3.3×** | IDENTICAL |
| `search` / `fuzzy` | `黑格尔法哲学批判` | `2,697.23 ms` | `2,404.25 ms` | `1.1×` | IDENTICAL |
| `search` / `auto` | `马克思` / `历史唯物` / `异化` / `political economy` | `20.6–140.8 ms` | `21.8–141.1 ms` | `~1.0×` | IDENTICAL |
| `search` / `auto` | `物象化` / `市民社会与国家的关系` | `0.28–0.60 ms` | `0.34–0.48 ms` | `~1.0×` | IDENTICAL |

> 说明：`search("黑格尔法哲学批判", mode="fuzzy")` 仍约 `2.4 s`，耗时不在 FTS5 `bm25()`，属于单独的模糊窗口评分/二元扫描路径，未在本轮范围内改动。
