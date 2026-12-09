# PDF 文字层的重复私用区字符

## 2026-12-09：原生解析读入不绘制的字符

- **事实**：两份真实样本（20 页／25 页）有重复的私用区字符；例如第一页分别有 40／42 个。PyMuPDF 1.26.5 的 `get_texttrace()` 将这些字符标记为不绘制，文字块的 `char_flags=0, alpha=0`。同页正常汉字同样可能来自隐形文字层；只判断“是否可见”会删掉正文。关闭未知字符的 CID 回退后，异常字符仍不是 `U+FFFD`。
- **范围**：只在布局提取与连续正文逐字一致时清理。候选必须是不绘制的纯私用区文字块，且同一字符在至少三行出现；保留同样不绘制的正常 OCR 文字、可见符号和无充分证据的孤立私用字。正文、块范围和字符偏移一起生成。
- **只读验证**：两样本的 `U+E5D2` 和 `U+E5CF` 从 1,144／1,450 个降到零；少量没有满足重复证据的其他私用字符（9／8 个）保留。非空白、非私用字符逐字一致；每个带偏移的块切片与块正文一致；两份样本仍判为 `native_text`。
- **OCR 回退**：既有前 12 页探测窗口内，清理后的同一异常字符需在至少三条正文行中各重复一次、累计至少 8 个且占该页正文至少 5%，才为这类问题选用本地 OCR。单个符号、每行单个项目符号不触发。新信号不改既有 22% 全局阈值；缺少本地 OCR 或其失败时不自动上传，也不把疑似损坏的结果当成功。显式解析选项不变；采样之外的残留异常没有覆盖保证。
- **回归**：`test_nonpainting_repeated_private_use_noise_is_removed_before_anchoring`、`test_invisible_ocr_body_is_preserved_when_its_repeat_markers_are_removed`、`test_remaining_private_use_in_body_routes_even_below_document_threshold` 使用真实 `ToUnicode` 映射的合成 PDF，覆盖移除、保留及分流；`test_corrupt_native_body_uses_local_ocr_without_cloud_fallback` 钉死本地成功、缺失及失败路径。此修复不触及已入库数据或数据库模式。
