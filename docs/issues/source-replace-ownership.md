# 单源替换时校验文献归属（#28）

## 2026-12-08

**已证实。** 替换目标 A 时，旧写入逻辑接受归属 B 的卷与 PDF 附表；随后删除 B 会误删 A 使用的卷与作品。SQLite 完整性检查并不会验证这些业务关联。证据见 [#28 的复现记录](https://github.com/sabercomo/MEFinder/issues/28) 和 `tests/test_source_replace_ownership.py`。

**写入契约。** `database.replace_source_in_database` 要求唯一的 `source_files` 记录，以该记录的 ID 为发布目标。PDF 及 Zotero 原位 PDF 走相同的解析发布入口；DOCX、EPUB 和文档包分别组装单本文献的索引记录后发布。MinerU 页文本刷新从同一来源回读保留记录，用库中 typed 列覆盖旧 JSON，再与新提取的正文一起写回。`source_files` 与 `paragraphs` 的 typed ID 由目标 ID 写入；段落 JSON 仍保留输入 ID。卷及 PDF 附表直接存输入的归属，作品经 `volume_id` 关联，目录和段落保留 `volume_id`/`work_id`，页码锚点以 `start_paragraph_id` 写入旧 schema 的 typed `paragraph_id`，其起止和归属保留在 JSON。

**修复范围。** 在打开写连接、清除旧行之前，拒绝五类直接拥有 typed 归属的附属记录，以及段落、页码锚点上显式且不匹配的 `source_file_id`。缺失、`null` 和 `""` 仍走旧写入逻辑；不改全库构建、作品主键冲突保护、工作组或删除语义。此提交之后的补充修复见下文；不是对存量库的自动修复。目前没有真实用户库受损的证据。

**存量库排查（如有怀疑）。** 在一致的库副本上用 `sqlite3 -readonly` 执行下面的查询，列出缺卷或段落与卷明确异源的候选。旧库空归属不会单独标为异源；查询不能排除所有异常，也不能仅凭候选自动决定归属。

```sql
SELECT p.source_file_id, p.volume_id, v.source_file_id AS volume_owner,
       COUNT(*) AS paragraphs
FROM paragraphs AS p LEFT JOIN volumes AS v ON v.volume_id = p.volume_id
WHERE p.volume_id NOT IN ('')
  AND (v.volume_id IS NULL OR
       (v.source_file_id <> '' AND v.source_file_id <> p.source_file_id))
GROUP BY p.source_file_id, p.volume_id, v.source_file_id;
```

如果查到可疑条目，先依据原件、文档包或已知完好的备份确认归属；有可靠资料后再在副本中修复或恢复相应文献，核对段落和页码锚点。不要直接在真实库里删卷、重建全库或按猜测批改归属。

## 补充：间接归属与只读诊断（#28）

在单源替换中，增加 works、toc_entries 的显式 JSON 归属检查，并在 BEGIN IMMEDIATE 后、purge 前，拒绝明确指向其他文献的卷、作品（含父作品）、段落及页码锚点起止/旧版别名引用。新输入中合法的同源记录可以互相引用；与存量主键冲突仍由普通 INSERT 回滚。查询按 500 个 ID 分批，避免旧 SQLite 参数数量上限。

缺失、null 和空字符串不代表明确异源；未解析引用保持原行为。此校验不保证所有业务引用均存在，也不能修复已损坏的关联。历史空归属卷可能在重复替换或删除时残留，应另行研究，不在本补丁中猜测或重写归属。

扩展诊断脚本：[source-replace-ownership-readonly.sql](source-replace-ownership-readonly.sql)。仅在具有核心索引表且支持 SQLite JSON 函数的一致离线副本上运行：

```sh
sqlite3 -readonly /path/to/consistent-copy.sqlite3 < docs/issues/source-replace-ownership-readonly.sql
```

脚本只查询，区分明确冲突、悬空、旧格式未知。输出是候选异常，不是自动修复指令。即使没有输出，也无法证明原件归属正确（例如 typed 与 JSON 同时指向同一个错误但确实存在的文献）。以原件或可靠备份确认后再在副本验证修复方案。

复审证据见 [#28 补充评论](https://github.com/sabercomo/MEFinder/issues/28#issuecomment-7494972505)。精简 SQLite 模型中 11 个间接异源场景被当前逻辑接受、被候选校验拦截，7 类直接异源拒绝保持，8 个诊断场景通过；这些不是完整仓库实测结果。新增仓库回归测试及全量门禁需在合并前运行。


## 2026-12-08：旧版作品归属复测

**已证实。** [PR #29](https://github.com/sabercomo/MEFinder/pull/29) 在完整仓库的 SQLite 夹具上拦截了复审所列的 11 种异源写入。但旧卷归属为空时，PR 只查卷，仍会接受对另一文献作品的引用，即使作品 JSON 明示了归属。见 `test_foreign_work_payload_owner_is_used_if_legacy_volume_owner_is_unknown`。

单源替换仍以卷的 typed 归属为先；卷归属未知时才查作品 JSON。两者都未声明归属时维持旧行为。只读诊断对作品引用采用相同规则；回归在真实索引 schema 上覆盖健康库、旧版锚点别名和异源记录，并校验查询前后库文件的 SHA-256 不变。

## 2026-12-08：二次审计与边界补齐

**已证实。** 在 PR #29 与上述旧版作品 JSON 补丁之上，进一步复现了以下遗漏：

1. 直接调用 `replace_source_rows` 时，未校验入参 `source` 及 `extracted["source_files"]` 的显式 `source_file_id`，可写入 `typed='A'`、`payload='B'` 的矛盾记录。
2. `validate_explicit_owners` / `validate_foreign_references` 使用 `str(value)`，而 SQLite `TEXT` 列会将 `bool` 绑定为 `'1'`/`'0'`、`float`（如 `1e20`）格式化为 `'1.0e+20'`，可绕过校验并触发跨源误删；此外 `incoming` 集合曾把假值主键 `0` 计入，而 `index_build.insert_remaining_index_rows` 按 `if item.get(key)` 跳过插入（不触发主键冲突），同样可绕过校验。
3. 存量行归属解析仅补了 `works.payload_json.source_file_id`，漏掉了 `volumes.payload_json.source_file_id`、`paragraphs.payload_json.source_file_id`（及其关联卷/作品）、`works.payload_json.volume_id`、沿 `parent_work_id` 向上继承的归属，以及 typed 列与 payload 归属冲突时被 `COALESCE` 遮蔽的显式异源值。
4. `replace_source_in_database(..., backup_existing=True)` 先复制并轮转备份再校验归属，非法替换会白白生成并裁剪快照。
5. `delete_page_anchors_for_source` 扫描旧版 `paragraph_id IS NULL` 锚点时未检查 `payload_json.paragraph_id` 别名（及空串 `paragraph_id = ''`）。
6. 只读诊断脚本 `source-replace-ownership-readonly.sql` 漏查 `page_anchors` 的 `volume_id`/`work_id`、`works`/`toc_entries` 的 `payload_owner` 缺失 `source_files`、`toc_entries` 中卷与无卷作品的归属冲突、卷/段/父作品链的旧版 JSON 归属，以及合法但非 JSON 对象（如 `[]`）的 `payload_json`。

**本次处理。** `source_ownership.py` 统一校验标识类型（保留 `None`/`""` 未知兼容与 `str`/`int`，拒绝 `bool`/`float` 等非标识类型），将 `incoming` 过滤条件与 `index_build.py` 的 `if item.get(key)` 对齐，纳入 `source` 与 `source_files` 校验，在 Python 侧解析被外部引用行的 `payload_json`（覆盖 typed 与 payload 冲突、旧版卷/段/作品 JSON 字段及带环保护的 `parent_work_id` 链），并新增 `validate_replacement_before_backup` 供 `replace_source_in_database` 在 `backup_existing=True` 时先拦截再备份；同步补齐 `delete_page_anchors_for_source` 的旧版别名与空串处理及 `source-replace-ownership-readonly.sql` 的诊断项（含带环保护的递归 CTE）。回归用例见 `tests/test_source_replace_ownership.py`。

## 2026-12-08：PR #30 复审修正

**已证实。** macOS 自带的 SQLite 3.43.2 在用展开后的字段名重新取值时，可能找不到以 Unicode 转义写出的键；其 JSON1 也会把解码后的文本 ID 截断在首个 NUL。修正后，诊断用原始 JSON 路径获取超界整数的精确十进制值，并在需要时重组含 NUL 的文本标识。真正的 NUL 和字面转义序列分开处理；既不猜测归属，也不修改数据库或 Python 写入校验。系统 SQLite shell 的部分输出模式可能仍会把显示的文本截断在 NUL，判断以 finding 为准，完整值可用项目 Python 的 SQLite 读取。

**诊断开销与输出。** 扫描只保留要参与关联的 ID 和仍需报告的证据，不在中间结果中缓存原始 JSON；只为有锚点引用的段落推导锚点所需的间接归属。输出为一组六列（`finding,item,ref,owner,related_owner,detail`）；如果另有按旧版多结果集解析的脚本，需适配。合成库实测、适用范围及复测命令见 [只读诊断性能复测](../../reports/source-ownership-diagnostic-2026-12-08.md)。
