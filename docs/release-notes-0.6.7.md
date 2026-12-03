2026-12-03: **v0.6.7 是本地试用版，尚未正式发布。**

# MEFinder 0.6.7

- 新增可选的 ChatGPT 网页聊天接入。运行 MEFinder MCP 时可加 `--chatgpt-tunnel TUNNEL_ID`，由 OpenAI 的 `tunnel-client` 连接现有本地服务。「设置 → 关于与更新」提供[配置教程](MCP_CLIENT_SETUP.md#chatgpt)。
- 不使用隧道时，原有 STDIO 配置照常工作；MCP 工具、HTTP API 和数据库结构未变。隧道需主动启动，调用返回的文献标题、原文和页码会进入 ChatGPT 对话。见[启动契约](contracts/v0.6.7-mcp-tunnel-cli.md)。

## 源码补充

- MCP 新增可选 `--read-only`，适用于本地 STDIO 和 ChatGPT 隧道。启用后公布十四个读取工具，写工具的直接调用由服务端拒绝。下列本地试用包的验证记录对应加入此选项之前的构建。

## 试用范围

- 本轮打包目标为 macOS Apple Silicon（macOS 14 或更新版）；不替换 GitHub 上的 v0.6.6 正式发布。
- 本机全量 unittest 2,948 项（58 项跳过，无失败），Chrome 回归 35 项和 Ruff 通过。DMG 与 ZIP 通过签名、架构及 SHA-256 校验。
- 用解包后的 MCP 侧车和本地模拟隧道，成功列出 19 个工具、读取合成文献并定位原句。真实 ChatGPT 工作区调用与 Windows 安装包未验。
