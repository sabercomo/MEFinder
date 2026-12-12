2026-12-12：**0.7.0 正在准备，尚未发布。** 当前正式版仍是 [0.6.9](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.9)。

## 检索与验证

- Windows 单本文献检索的专项测试已经完成。两套测试环境都使用同一组合成文献。对同一本书重新导入后，高频精确检索的中位耗时从约 24 至 25 毫秒降到约 4.4 毫秒。段落在索引中的行号分散到接近整个库时，搜索结果仍然一致，但检索速度基本没有变化。这个结果不代表 Windows 真实文献库或作品组也有同等提升。[拉取请求 #38](https://github.com/sabercomo/MEFinder/pull/38)已合入主线。它为 0.7.0 增加了 Windows 复测流程，没有改变应用的检索行为。详见[问题记录](issues/search-scoped-trigram.md)和 [Windows 测试结果](https://github.com/sabercomo/MEFinder/actions/runs/48780364904)。

## 还不能列为本版已完成的改动

- [问题 #32](https://github.com/sabercomo/MEFinder/issues/32)已有小型作品组的候选修复。分别限定两份或三份文献的扫描区间时，合成样本中的几组高频检索明显加快；区间重叠仍用原来的查询。候选修复保留命中顺序、页码和字符区间，不需要重建索引。Windows 复测尚未完成，详见[性能复测记录](../reports/performance-small-works-group-2026-12-12.md)。


- 翻译设置的两处入口都能改默认接口。[拉取请求 #36](https://github.com/sabercomo/MEFinder/pull/36)还没有覆盖两处同时保存的情况。合并前需要用合成摘录验证是否会选择错误的接口。该请求与当前主线的前端资源校验值发生冲突，合并前需要根据完整资源重新计算。
- [拉取请求 #41](https://github.com/sabercomo/MEFinder/pull/41)仍是草稿。备用模型停用后如何处理、重启应用后怎样恢复解析任务，还需要完整验证。目前模块长度和前端资源校验值的两项检查仍未通过。
