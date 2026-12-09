# Zotero 已导入但文献库仍显示旧列表

## 2026-10-03 — 复现与修复

### 事实

- `20-search.js` 的 `fetchLibraryCatalog()` 缓存会话内文献库摘要；`invalidateLibraryCatalog()` 清空摘要、在途请求引用及列表加载标记。`10-shell.js` 进入文献库时仅在 `libraryStore.loaded` 为 false 时加载。
- 修前 `62-zotero.js` 的 `loadStatus()` 只更新设置页，不调用缓存失效入口，且只在设置页激活且任务忙碌时继续轮询。启动入口也没有启动 Zotero 状态观察。
- `/api/zotero/status` 已返回全库 `documents.linked` 及 `last_success_at`、`finished_at`；`rows` 仅含最近一趟同步，不能用于判断所有后台补交任务是否完成。
- 在临时目录读取 `6ae8107` 的原始 JS，执行 `test_import_after_leaving_settings_invalidates_existing_catalog`，失败于文献库重载次数为 0（期望 1）；同一用例对修复后源码通过。测试执行真实 Zotero 和摘要缓存 JS，模拟 API 与计时器。
- 用户提供的旧会话记录包含真实库及接口数量；本轮未重新核验这些历史计数，不将其作为当前数据结论。

### 修复

- 已导入数量或同步完成时间变化时失效共享摘要缓存。首次观察若已有导入/完成状态也失效，覆盖启动同步在首次观察前已完成的情况；数量不变的替换、题录更新和部分失败同步由完成时间变化通知。
- 文献库可见时自动重载；隐藏时标记未加载，下次进入重拉。无变化时保留缓存，不重复读取摘要。
- 首屏摘要请求结束后启动观察。设置页可见且忙碌时使用原有 1.2/3 秒间隔，其余时每 10 秒观察，覆盖离开设置页、明细没有全部 pending 任务、启动同步稍后才开始及每 30 分钟自动同步。
- 复用 `MEFinderTaskState.createLatest()`，旧响应不得回滚新观察结果或覆盖手动同步。请求失败提示错误并安排下一次观察，不清空上一次成功状态。

### 验证

`tests/test_zotero_settings_frontend.py` 覆盖新增/移除、同数量同步完成、后台补交（无 busy 明细）、首次已完成状态、稍后自动同步、设置页离开、状态请求失败、请求乱序、手动同步与启动装配入口。专项 28 项通过；Python 3.12 全量 unittest 2738 项通过（24 项环境跳过，276.083 秒），跟踪 Python 文件 Ruff(F) 零告警，两份改动 JS 的 Node 语法检查通过，前端装配指纹基线为 1516242 字节 / `1a7b6be0f3bbac086c0dad865ec99ac73847ca60c51d2ca85d866aa16c222bef`。

### 推断与限制

- 推断：旧会话中接口已含新增文献而界面仍旧的现象，与已复现的缓存遗漏一致。本轮验证了代码因果，未重跑真实 Zotero 导入操作。
- 后台刷新最长需一个 10 秒观察间隔再加本机接口及渲染耗时；暂停/失败的解析任务仍按既有导入流程处理。

## 2026-12-09：文献可检索，但索引条数未更新

- **实测**：在已安装的 `v0.6.8 (d34d861)` 上，真实库同步后，新文献已能精确检索；同一实例的 `/api/index-meta` 返回 `eligible_paragraph_count: 180184`，检索页仍显示 `179,857`，切页再回来也不变。
- **原因与修复**：Zotero 状态变化原本只刷新文献库摘要，没刷新索引计数。现在复用直接导入的 `loadMeta()` 读取可检索段落数；仍只在同步完成时间或已关联数量变化时刷新，不改索引，也不额外轮询计数。
- **回归**：`test_background_completion_refreshes_library_and_index_count_only_on_change` 检查后台补交与无变化轮询；`test_zotero_refreshes_search_library_and_versions_across_page_changes` 用隔离库和模拟 Zotero 状态，在 Chrome 中复现计数从 `179,857` 到 `180,184` 且切页不回退。两个用例在修正前均失败；安装包原生复测另计。

## 2026-12-09：提交解析被显示成新增入库

- **实测**：原生桌面端同步摘要显示「新增 34，排队等待 186」。同次同步明细有 34 条解析失败、186 条因队列已满未提交；摘要没有反映实际结果。解析失败的底层原因不在本项结论内。
- **修复**：摘要改为「提交新增解析」「提交重新解析」「尚未入队」。最近一轮明细仍在时，从对应任务状态显示实际入库数及失败等结果，不拿全库计数代替本轮结果。重启后仍可读到旧摘要的正确措辞；不推测已经不在内存中的本轮任务结果，不改原历史记录或 API 计数字段。
- **回归**：`test_sync_summary_distinguishes_submitted_jobs_from_finished_imports`、`test_existing_sync_history_is_read_with_honest_submission_labels` 修前均失败，分别覆盖在途任务到成功／失败，以及重启后旧历史的显示。未用修复后的安装包重新执行真实同步。
