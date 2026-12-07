# 单源替换时校验文献归属（#28）

## 2026-12-08

**已证实。** 替换目标 A 时，旧写入逻辑接受归属 B 的卷与 PDF 附表；随后删除 B 会误删 A 使用的卷与作品。SQLite 完整性检查并不会验证这些业务关联。证据见 [#28 的复现记录](https://github.com/sabercomo/MEFinder/issues/28) 和 `tests/test_source_replace_ownership.py`。

**写入契约。** `database.replace_source_in_database` 要求唯一的 `source_files` 记录，以该记录的 ID 为发布目标。PDF 及 Zotero 原位 PDF 走相同的解析发布入口；DOCX、EPUB 和文档包分别组装单本文献的索引记录后发布。MinerU 页文本刷新从同一来源回读保留记录，用库中 typed 列覆盖旧 JSON，再与新提取的正文一起写回。`source_files` 与 `paragraphs` 的 typed ID 由目标 ID 写入；段落 JSON 仍保留输入 ID。卷及 PDF 附表直接存输入的归属，作品经 `volume_id` 关联，目录和段落保留 `volume_id`/`work_id`，页码锚点以 `start_paragraph_id` 写入旧 schema 的 typed `paragraph_id`，其起止和归属保留在 JSON。

**修复范围。** 在打开写连接、清除旧行之前，拒绝五类直接拥有 typed 归属的附属记录，以及段落、页码锚点上显式且不匹配的 `source_file_id`。缺失、`null` 和 `""` 仍走旧写入逻辑；不改全库构建、作品主键冲突保护、工作组或删除语义。这不是对 `volume_id`、`work_id` 等间接引用的新一轮完整性约束，也不是对存量库的修复。目前没有真实用户库受损的证据。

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
