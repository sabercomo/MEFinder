# 偶发 Load failed：WKWebView 传输超时与 rollback-journal 锁 convoy

## 2026-12-08 — 事实

- WKWebView 对本机延迟约 61 秒的 HTTP 响应抛 `TypeError: Load failed`，后台任务仍继续计算；2026-09-09 已用 70 秒延迟响应精确复现（61.006 秒），见 [alignment-webview-load-failed.md](alignment-webview-load-failed.md)。当时只把长对齐改成后台任务 + 轮询，其余同步端点未动。
- 真实库（5,409,992,704 B，DB v14）`PRAGMA journal_mode` 为 `delete`（只读核验）。项目连接策略 `PROJECT_BUSY_TIMEOUT_MS = 30000`（`persistence/connection.py`）。
- 2026-12-08 18:15:05 生产日志（`runtime/desktop.log`）：书目后台 tick 的只读连接在 30 秒 busy 超时后仍报 `sqlite3.OperationalError: database is locked`（`bibliographic_update_applier.apply_confirmed_updates → list_requests → open_readonly_index`）。说明当时有写者持锁或等锁超过 30 秒。
- 修复前真实库 PDF 精确检索单请求 8.8–13.0 秒（[performance-fts5-rowid-recall-2026-12-08.md](../../reports/performance-fts5-rowid-recall-2026-12-08.md)）；`7f2a264` 后约 17–26 毫秒。长读在 rollback-journal 模式下持续持有 SHARED 锁。
- SQLite rollback-journal 的 documented 语义：写者提交需升级 EXCLUSIVE，须等既有读者退出；写者进入 PENDING 后新读者被阻塞。连续长读可让写者饿死，写者等待又反过来阻塞新读——形成锁 convoy（机制说明，非本库实验）。

## 2026-12-08 — 推断（未直接复现）

- 偶发 `Load failed` 最可能是请求在锁 convoy 中排队超过 WKWebView 约 61 秒传输超时：慢检索（8–13 秒）是主要放大器，与 18:15 书目 tick 的 `database is locked` 互为佐证。`7f2a264` 把读窗口缩到毫秒级后，convoy 概率应大幅下降，但短词全库扫描、大 payload 读取、导出与长写事务仍可能触发。
- 本轮未在真实库上直接复现 >61 秒的请求阻塞（避免对生产库做写入实验）；该因果链在装包复测前保持「推断」状态。

## 2026-12-08 — 本轮修复与边界

- `07-api.js` 统一请求出口对**幂等 GET/HEAD** 的传输层 `TypeError`（WKWebView「Load failed」/ Chromium「Failed to fetch」）做有界重试：500ms、2s 各一次，共至多 3 次尝试。POST 等写请求、`AbortError` 取消、已 abort 的 signal、HTTP 错误响应（含 500）一律不重试。复现测试 `tests/test_api_retry_frontend.py` 7 项（修复前 3 项红）。
- 不切 WAL：既有决策钉死——`database.py` 依赖「临时库 + 原子替换文件」发布，与 `-wal/-shm` 冲突（[refactor-v0.5.7-plan.md](../refactor-v0.5.7-plan.md)）；用户库曾在 OneDrive 同步目录，WAL 附带文件同步不安全（[export-snapshot-consistency.md](export-snapshot-consistency.md)）。
- 边界：重试只缓解瞬态传输失败，不消除锁竞争本身；后端真正不可用时 GET 报错最多延后约 2.5 秒退避加两次请求耗时。**偶发 Load failed 是否消失仍需新包复测**，本记录不构成「已修复」结论。

## 2026-12-09 — 已复现的请求堆积及修复验收

- 已在 `77d6765` 原生桌面端和真实库复现：连续提交 9 次全库模糊检索，最后一次超过 105 秒仍显示检索中，随后报 `Load failed`。日志没有对应的 SQLite 锁告警，约 61 秒超时和写锁排队的组合仍是此前推断，不能据此确认为根因。
- [PR #33](https://github.com/sabercomo/MEFinder/pull/33) 收紧通用请求重试：正确识别原生 `Request` 的 method/signal，取消会停止退避，阅读器不会叠加两层预算，传输中断的响应体不会作为空成功。
- 文献检索单窗口限制为一个在途请求和一个最新待执行的条件。相同条件连续提交会归并；页码/书目刷新仍会重新执行已提交的条件。只读搜索 POST 在前 2.5 秒内出现传输错误时隔 500 毫秒最多再试一次；不重试慢失败、被更新条件取代的查询或 HTTP 错误，其他 POST 路由不受影响。
- [原生 WKWebView 复测](../../reports/search-request-burst-wkwebview-2026-12-09.md)：同一真实库副本上连续点击 9 次后端只收到 1 次搜索，返回 10 条显示结果，未出现 `Load failed`。不代表慢查询、其他窗口或生产库偶发锁竞争已一并解决。
