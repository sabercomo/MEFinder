2026-12-06: **Magpie 模型选择修正版已出 Apple Silicon 本地测试包；v0.6.7 尚未正式发布。**

# MEFinder 0.6.7

- 新增可选的 ChatGPT 网页聊天接入。运行 MEFinder MCP 时可加 `--chatgpt-tunnel TUNNEL_ID`，由 OpenAI 的 `tunnel-client` 连接现有本地服务。「设置 → 关于与更新」提供[配置教程](MCP_CLIENT_SETUP.md#chatgpt)。
- 不使用隧道时，原有 STDIO 配置照常工作；隧道不改变 MCP 工具及数据库结构。隧道需主动启动，调用返回的文献标题、原文和页码会进入 ChatGPT 对话。见[启动契约](contracts/v0.6.7-mcp-tunnel-cli.md)。

## 源码补充

- MCP 新增可选 `--read-only`，适用于本地 STDIO 和 ChatGPT 隧道。启用后公布十四个读取工具，写工具的直接调用由服务端拒绝。12 月 3 日的旧试用包不包含此选项。
- 素材库可删除标签及其子标签，保留全部文字、图片和原有页码，且可收起标签目录。桌面宽度下，素材标签栏、素材详情栏、检索结果列表宽度可拖动调整，双击分隔线还原。
- 设置侧栏「阅读」下平铺「文本翻译」和「译本对齐」，翻译随窗口展开。素材库和检索详情均可在左下角翻译当前摘录。
- 「接口 → 自定义 API」统一编辑地址和 Key；同一接口可分别指定视觉模型和翻译模型。Magpie、CC Switch 预设只填地址；MinerU 故障切换只使用已开启的视觉用途。
- 添加接口在列表顶部展开，编辑既有接口在对应行下展开。Magpie 本地 Agent 只有一个入口，接入与开放模型由 Magpie 控制，两个用途的绑定留在 MEFinder。

## 12 月 6 日 A2 网关模型选择修正版

- 修复更换接口地址后，旧模型名被当作新目录搜索词，导致「获取模型」误报没有支持图像输入的模型。重新获取展示该接口的全部视觉候选；手动输入时才筛选，不会替换或保存已选模型。
- 两个包在 macOS WebKit 连接同一本机 Magpie：网关公布 26 个模型，其中 17 个声明接受图像。保留旧模型名 `qwen3.8-max` 后，旧包下拉为 0 项，新包为 17 项；文本翻译可选 26 项。只读目录，不调用推理。
- 新包：`release/0.6.7-a2-magpie-picker-fix/`，旧包仍在 `release/0.6.7-a2-gemini/`。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `MEFinder-v0.6.7-macos-arm64.dmg` | 104,368,252 | `40054545e975ad3eb5b42070e1291108cc0255783b339ea0f620f957f2b787c4` |
| `MEFinder-v0.6.7-macos-arm64.zip` | 96,652,532 | `884d015fe05769088a64cfff9e88cdb801714fa32833d814e6b55c05b7db0d80` |

## 12 月 6 日 A2 自定义 API 本地测试包

macOS 14 或更新的 Apple Silicon Mac：测试包保存在 `release/0.6.7-a2-gemini/`，不覆盖旧包。不含 Windows 新构建。可选 Magpie Agent 在同目录，安装方式见 README。

- 全量 unittest 2,972 项（64 项条件跳过），另跑真实 Chrome 40 项通过。DMG、ZIP、arm64 主程序与 MCP sidecar 签名及冒烟通过；隔离启动包内应用，核对网关预设、用途切换、翻译空态、行内编辑及窄窗布局。
- 实测本机 Magpie 模型目录：上游 26 个模型 ID 与 MEFinder 读取结果完全一致。隔离配置下，本地 Agent 安装、接入、两项授权模型的读取及断开均通过。未用真实文献或实际付费推理做验证；本机 CC Switch 默认端口未启动，只核对其预设和兼容路径。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `MEFinder-v0.6.7-macos-arm64.dmg` | 104,367,867 | `7f9815231d8466eca34f25707c24540176bd95a542b2f628e77d1bdc224ec3ef` |
| `MEFinder-v0.6.7-macos-arm64.zip` | 96,650,830 | `d54cbc426ec24ce07c3a952a0a9999bed4f2bc564dbe53cc4fbbfc5dfa18bcc0` |

## 12 月 6 日 A1 翻译设置通栏版

- 移除翻译设置的 790 px 宽度上限，两种接口模式随内容区伸缩，右缘只保留设置页内边距。其他设置、网关行为、提示词框 192 px 高度与右下角拖动保持不变。
- 全量 unittest 2,967 项（63 项跳过、无失败），Chrome 回归 40 项通过。解包隔离启动 macOS 应用，包内页面核对两种模式的右缘、窄窗无横向溢出及提示词高度。签名、架构、挂载和 SHA-256 通过。
- 新包在 release/0.6.7-a1-full-width/，保留之前测试包，不覆盖已安装应用，不提交、推送或发布。适用于 macOS 14 或更新的 Apple Silicon Mac。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `MEFinder-v0.6.7-macos-arm64.dmg` | 104,652,189 | `621c9af57480c625daf0c1af07f23fe11ad71719c96d7a8c2777d0306532b049` |
| `MEFinder-v0.6.7-macos-arm64.zip` | 96,633,516 | `eabf4a822b7d468a6adc8db43443b90a0e850cb7c96d514ca65b636b7f2e71fe` |

## 12 月 6 日 A1 系统提示词框修正版

- 翻译设置中单行控件的尺寸选择器误匹配系统提示词 textarea，导致实测只有 36 px。单行高度改为只作用于 input；提示词框默认高 192 px，保留纵向拖拽。
- 全量 unittest 2,966 项（62 项跳过、无失败），Chrome 回归 39 项通过。解包后隔离启动，包内页面复查高度及拖拽、普通输入高度和窄窗布局。签名、架构、挂载及摘要验证通过。
- 新包在 release/0.6.7-a1-prompt-editor/，保留前一版网关包，不覆盖既有安装，不提交、推送或发布。网关接入与翻译设置逻辑不变。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `MEFinder-v0.6.7-macos-arm64.dmg` | 104,337,755 | `ac3fb3f8da7c6f2ab78d415d23fbaa871ea977910adf9bb5c659fe715d25a313` |
| `MEFinder-v0.6.7-macos-arm64.zip` | 96,634,359 | `0432be263dbbb59d2e2f928c8edd4dd7d74b9a8f7b659623d3dff3daa75a7f52` |

## 12 月 6 日 A1 解析网关测试包

- 其他解析 API 和通用本地模型与翻译共用 Magpie / CC Switch 的地址预设；选择只填地址，不改动模型或输入中的 Key，不发请求。翻译可复用保存并启用的接口。
- 改地址不沿用旧地址保存的 Key。设置读取晚到时保留正在编辑的通用本地模型配置。不改 MinerU 设置或解析模型。
- 全量 unittest 2,965 项（61 项跳过、无失败）；Chrome 回归 38 项通过。解包启动隔离 macOS 应用，通过包内运行时核对两处地址预设与翻译复用，并用本机模拟服务验证复用密钥与独立翻译模型。DMG 挂载、签名、架构与 SHA-256 通过。
- 新包位于 release/0.6.7-a1-gateway/；未覆盖旧包或已安装应用，未提交、推送或发布。真实网关推理未调用。适用于 macOS 14 或更新的 Apple Silicon Mac。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `MEFinder-v0.6.7-macos-arm64.dmg` | 104,335,237 | `f0359917f5b1a74849e5f5e74f0bfbf177fbe943357c52c4687751100798a5a5` |
| `MEFinder-v0.6.7-macos-arm64.zip` | 96,634,231 | `7f36153d4b5e0f4124205f56e03ce4362c2eb976f928c9db8f9bfb7d22aac092` |

## 12 月 6 日 A1 界面统一版

- 地址预设、已保存接口、模型列表与目标语言统一为 MEFinder 自绘下拉；地址与密钥沿用解析设置的内嵌控件，模型、语言同高同字号。
- 修正版包在 release/0.6.7-a1-ui/。旧 A1 包与既有安装未覆盖，未提交、推送或发布。适用于 macOS 14 或更新的 Apple Silicon Mac。
- 全量 unittest 2,962 项（60 项跳过、无失败），Chrome 回归 37 项通过。解包后的 macOS 原生窗口复查了两种配置、复用接口和模型菜单、目标语言下拉、密钥显示，以及两个网关预设只填写地址不改模型；真实网关推理未调用。安装包通过签名、挂载和 SHA-256 核对。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `MEFinder-v0.6.7-macos-arm64.dmg` | 104,343,375 | `3e736f9da943b370fc7659f7b4d5520a85e2ef27bb803959e5a56b8174e52ba2` |
| `MEFinder-v0.6.7-macos-arm64.zip` | 96,631,390 | `da08e89bedc921ffbf2c912de7ce086e35112bbaa7e856c390a0ac9684e679c2` |

## 12 月 6 日 A1 首轮试用包（含 macOS 原生下拉）

- Apple Silicon / macOS 14 或更新版本。本地产物在 `release/0.6.7-a1/`，不覆盖原来的 0.6.7 本地试用包。
- 「设置 → 插件 → 文本翻译 → 单独配置接口」的 API 地址预设加入 Magpie 和 CC Switch；选中只填地址，模型仍由用户选择。
- 全量 unittest 2,962 项（60 项跳过、无失败），Chrome 37 项通过；解包 arm64 应用用隔离数据启动并验证两项预设。
- DMG 挂载、应用签名、MCP 侧车冒烟与 SHA-256 均通过。未调用真实翻译模型，也未修改已安装应用。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `MEFinder-v0.6.7-macos-arm64.dmg` | 104,401,663 | `ddcaa52b27c998ec947d3d83163ef5d8516d34b00351ff4d2973734c32cf74df` |
| `MEFinder-v0.6.7-macos-arm64.zip` | 96,630,238 | `52b538056e6fc3b4334e239942d5eb2f5b5f40ddf5a246b02096ba9f01bebec5` |

## 12 月 3 日 ChatGPT 隧道试用包（不含 A1）

- 本轮打包目标为 macOS Apple Silicon（macOS 14 或更新版）；不替换 GitHub 上的 v0.6.6 正式发布。
- 本机全量 unittest 2,948 项（58 项跳过，无失败），Chrome 回归 35 项和 Ruff 通过。DMG 与 ZIP 通过签名、架构及 SHA-256 校验。
- 用解包后的 MCP 侧车和本地模拟隧道，成功列出 19 个工具、读取合成文献并定位原句。真实 ChatGPT 工作区调用与 Windows 安装包未验。
