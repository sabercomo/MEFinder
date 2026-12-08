# Word / EPUB 导入取消与重建时序

## 2026-12-08 — 复现与修复

**已复现：**

- `b86ee1d` 中，PDF 校准触发整库重建。如果重建先读到了待导入 DOCX，之后用户取消任务，原件清理会等重建结束并保护已入库文件，结果是取消了任务但文献仍被入库。
- [Windows CI](https://github.com/sabercomo/MEFinder/actions/runs/48034395447) 在检查坏文件副本时失败。通过在副本清理阶段观察任务状态，确认旧实现先公布失败、后清理副本；不需要依赖 Windows 或线程调度即可复现该窗口。

**修复边界：**桌面重建以活动索引中的 Word / EPUB 为范围，导入任务才发布新的文本文献；CLI 构建仍扫描原语料目录。取消可在单本写入开始前生效，写入开始后明确拒绝取消。文本解析失败先清理未入库副本，再公布失败终态。

**回归证据：**`test_cancelling_text_import_during_full_rebuild_does_not_publish_it` 通过真实 HTTP 与 SQLite 验证任务取消后无入口、无搜索命中、用户原件仍在、两次 PDF 校准均成功。`test_text_parse_failure_is_not_visible_before_copy_cleanup` 验证副本清理前仍为处理中，清理后才为失败。
