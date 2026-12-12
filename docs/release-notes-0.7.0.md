2026-12-12：**0.7.0 正在准备，尚未发布。** 当前正式版仍是 [0.6.9](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.9)。

## 检索与验证

- Windows 单本文献检索的专项测试已经完成。两套测试环境都使用同一组合成文献。对同一本书重新导入后，高频精确检索的中位耗时从约 24 至 25 毫秒降到约 4.4 毫秒。段落在索引中的行号分散到接近整个库时，搜索结果仍然一致，但检索速度基本没有变化。这个结果不代表 Windows 真实文献库或作品组也有同等提升。[拉取请求 #38](https://github.com/sabercomo/MEFinder/pull/38)已合入主线。它为 0.7.0 增加了 Windows 复测流程，没有改变应用的检索行为。详见[问题记录](issues/search-scoped-trigram.md)和 [Windows 测试结果](https://github.com/sabercomo/MEFinder/actions/runs/48780364904)。

- 两份或三份文献组成的作品组，在各份文献的段落行号区间互不重叠时，会分别检索各自的区间，减少不必要的扫描。区间重叠时仍沿用原来的查询。命中顺序、页码和引文位置不变，不需要重建索引。[Windows 云端专项测试](https://github.com/sabercomo/MEFinder/actions/runs/48954918061)使用合成文献验证了结果一致，并在部分场景测得提速。[拉取请求 #43](https://github.com/sabercomo/MEFinder/pull/43)已合入主线，[问题 #32](https://github.com/sabercomo/MEFinder/issues/32)已关闭。详见[性能复测记录](../reports/performance-small-works-group-2026-12-12.md)。

## 翻译设置

- 修复了在「文本翻译」和「解析接口」连续更换翻译模型时，较早的保存可能覆盖较晚选择的问题。两个入口现在按操作顺序保存。两次保存都成功时，翻译使用最后选择的接口和模型。[拉取请求 #36](https://github.com/sabercomo/MEFinder/pull/36)用两个本机模拟接口和合成摘录验证了两种操作顺序。

## 解析设置和导入恢复

- 停用模型后，解析、翻译和自动备用都不会调用它。原来的用途绑定会保留；指定的备用模型不可用时，自动切换会暂停，不会改发给其他接口。
- MinerU 失败后若切到指定的备用模型，导入任务会记住实际使用的接口和模型。重启后手动继续时，会重新核对模型是否启用；仍可用时，只继续解析未完成的页面。[拉取请求 #41](https://github.com/sabercomo/MEFinder/pull/41)用两页合成文献和本机模拟接口验证了这条流程。
