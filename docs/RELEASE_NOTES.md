2026-12-12：**v0.6.9 正式发布。** 解析接口、模型服务池、文本翻译与本地引擎设置改版已进入 macOS Apple Silicon／Intel 和 Windows 安装版／便携版。[下载 v0.6.9](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.9) · [详细说明](release-notes-0.6.9.md)。

发布源码为 main 的合并提交 `91998ec89c0b707bde1912441d4de545f5918a98`（PR #42）；Windows 包由 `8290a60` 构建，产品代码相同。适用于 Apple 芯片的版本需要 macOS 14 或更新版本，适用于 Intel 芯片的版本需要 macOS 12 或更新版本。两个 macOS 版本都提供磁盘镜像和压缩包。Windows 提供安装版和便携版。

两个 macOS 版本都运行了 3,149 项单元测试。Apple 芯片版跳过了 94 项，Intel 版跳过了 99 项，其余测试均通过。两个版本的磁盘镜像挂载和应用签名检查均已通过。Intel 版本是在 Apple 芯片的 Mac 上通过 Rosetta 构建和验证的，还没有在 Intel 真机上安装。两个 macOS 版本都使用临时签名，未经过 Apple 公证。

[Windows 构建验证](https://github.com/sabercomo/MEFinder/actions/runs/48944550825)确认了从 v0.4.9 升级到 v0.6.9 后仍然保留用户数据，并自动上传到草稿。安装版和便携版随附的模型上下文协议服务都已通过启动检查，安装版也通过了卸载清理检查。Windows 安装包未做代码签名。

| 文件 | 字节数 | SHA-256 校验值 |
| --- | ---: | --- |
| `MEFinder-v0.6.9-macos-arm64.dmg` | 104,441,256 | `fd9456e7e061dd01a37c45eac44c9fa0a3e5d55909c22fede5079b9f3c3b80de` |
| `MEFinder-v0.6.9-macos-arm64.zip` | 96,844,195 | `2d2748ed1118c42e3c52d04d9b7697a510b119154ae85214fb39278c3944bbfe` |
| `MEFinder-v0.6.9-macos-x86_64.dmg` | 112,571,487 | `f53929ebd87a8c46aa2861e9d7c953ef013c3ab647ba26c95bf69977537c89e7` |
| `MEFinder-v0.6.9-macos-x86_64.zip` | 103,384,310 | `d92cc4074320584edefda03518f5164be668df600b7b58209654bd5050fea798` |
| `MEFinder-v0.6.9-windows-setup.exe` | 83,052,390 | `17adde7552ed36847b1f0f8e71e60e9ce8aa176c70f86d84550c5d0ce3fdee3b` |
| `MEFinder-v0.6.9-windows-portable.zip` | 97,352,894 | `7dc11a87ca922d1b7a415337e3b4a5a9cd92e67d57a5a4de3c949e452a8ad43c` |

每个包都附有一份同名的校验文件。六个包和六份校验文件已随正式发布公开。

2026-12-09：**v0.6.8 正式发布。** 解析接口台账、FTS5 检索提速、页码/Zotero 状态与导入稳定性修复已进入 macOS Apple Silicon／Intel 和 Windows 安装版／便携版。[下载 v0.6.8](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.8) · [详细说明](release-notes-0.6.8.md)。

发布应用源码 `bac9d11`。macOS arm64 全量 unittest 3,106 项（87 项跳过）、x86_64 3,106 项（92 项跳过），均无失败；两架构 DMG 可挂载、应用签名与 MCP 冒烟通过。Windows 安装版与便携版各 3,107 项通过（89 项跳过），真实 Chrome 回归 64 项通过。macOS 为临时签名、未公证，Intel 经 Rosetta 构建，未在 Intel 真机验收；Windows 包未签名，安装、升级、卸载未人工验收。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.6.8-macos-arm64.dmg` | 104,776,952 | `81cb5577ac4d96850b38432e05cb6f8386037778a7b8c3aac2f8f6a9d75c6142` |
| `MEFinder-v0.6.8-macos-arm64.zip` | 96,686,787 | `afa4adf6eff26676d50ff9df0ed45c4d1b3ca36ac7c931805cc745d2d5f6cdf2` |
| `MEFinder-v0.6.8-macos-x86_64.dmg` | 109,256,757 | `96d9411867777ccba4e7660a144a6fdc15a03044081d004a90f307a87bbecd54` |
| `MEFinder-v0.6.8-macos-x86_64.zip` | 103,223,922 | `bb988920d9544f0e93a3a33ab5e8b46f15df3dddd70c8bec6bfc7300ea3e3bce` |
| `MEFinder-v0.6.8-windows-setup.exe` | 82,541,087 | `ee406799d6d8980dd294fe5178c0c2dbfd4f57055b6c6d3b0f175d0823747401` |
| `MEFinder-v0.6.8-windows-portable.zip` | 98,335,856 | `646a8119f64c433bb6093c1a0370473a65b26b621a672d2b75ed12bd4f50bef6` |

每个包均附同名 `.sha256.txt`，共 12 个附件。

2026-12-07：**v0.6.7 正式发布。** 自定义 API 与摘录翻译、素材库操作及可选 ChatGPT MCP 隧道已进入 macOS Apple Silicon／Intel 和 Windows 安装版／便携版。[下载 v0.6.7](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.7) · [详细说明](release-notes-0.6.7.md)。

发布提交 `ae75328`，产品源码与试装提交 `d0547b8` 一致。macOS arm64 全量 unittest 2,990 项（74 项跳过）、x86_64 2,990 项（79 项跳过），均无失败；两架构 DMG 可挂载、应用签名与 MCP 冒烟通过。[CI](https://github.com/sabercomo/MEFinder/actions/runs/47772843075) 与 [Windows 安装、升级、卸载、便携和 MCP 冒烟](https://github.com/sabercomo/MEFinder/actions/runs/47771117300)通过。macOS 为临时签名、未公证，Intel 经 Rosetta 构建，未在 Intel 真机验收；Windows 包未签名。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.6.7-macos-arm64.dmg` | 104,401,091 | `b9a0226065eae648e73812e7d77c3dcd23b984dea3f93d37d30f7d65d8e2f18d` |
| `MEFinder-v0.6.7-macos-arm64.zip` | 96,656,938 | `7fb1fbfe128ffdd8a7a7947d362069fd6525654f9155a2e3174ccccea91a73e8` |
| `MEFinder-v0.6.7-macos-x86_64.dmg` | 110,019,672 | `860c7eceb97c41f4da4adc7df5c5ccc1a2f9eb5344167acab58287b7ddd88082` |
| `MEFinder-v0.6.7-macos-x86_64.zip` | 103,196,368 | `c8d17da2a9e74856e8e6c1371466c971c6946c566e97a6215e862415fe636585` |
| `MEFinder-v0.6.7-windows-setup.exe` | 82,856,338 | `cefb5300b2893f2f75f752edb4f08cb1a0f838f933bc5b71d50ba2ad06b72b3b` |
| `MEFinder-v0.6.7-windows-portable.zip` | 97,183,510 | `09590ce6b99ec9215432ad5d32053301d08a919a6ac4b247abfe96a8245532b8` |

每个包均附同名 `.sha256.txt`。

2026-11-25：**v0.6.6 正式发布。** 公式纯文本复制、可选本地 PaddleOCR、素材读取和桌面首屏修复已进入 macOS Apple Silicon / Intel 与 Windows 安装版、便携版。[下载 v0.6.6](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.6) · [详细说明](release-notes-0.6.6.md)。

发布源码 `a5636be`。全量 unittest 2,943 项：macOS arm64 跳过 58 项、x86_64 跳过 63 项、Windows 双包各跳过 57 项，均无失败；macOS 冻结侧车与安装镜像校验、[Windows 已上传附件冒烟](https://github.com/sabercomo/MEFinder/actions/runs/45640009415)通过。Windows Word 与 Intel 真机未实测。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.6.6-macos-arm64.dmg` | 103,753,401 | `7616f306908b631cc117d327f43e7335db1504ad0a1d36888c4ce22bda716c69` |
| `MEFinder-v0.6.6-macos-arm64.zip` | 96,593,970 | `9444d2c4b699497ca63ac02ec3da97be9c0d2da506f4bf700fab19a734bad1a5` |
| `MEFinder-v0.6.6-macos-x86_64.dmg` | 109,644,871 | `13b90cbe131cdfc0e8e6924fc3e18198ae02fc4acceebb3b320a6ef30dd66b0f` |
| `MEFinder-v0.6.6-macos-x86_64.zip` | 103,131,377 | `f4e8343d7e25c52adcbd5e3208a36ecd1732a24f83acbe5c658a3be1b3bfbb5e` |
| `MEFinder-v0.6.6-windows-portable.zip` | 98,347,570 | `4bf4e563e022bed8b841758d934eac57e0c3e222f92654b74e4a91db2d49d04b` |
| `MEFinder-v0.6.6-windows-setup.exe` | 82,470,320 | `7517132f55c4cda892587b99159b99293585fdf09ebd378a665781e90a9fa0a1` |

每个二进制文件均附同名 `.sha256.txt`，共 12 个附件。

2026-11-23：**v0.6.5 正式发布。** 科学单位上下标入库、多行公式与波浪号纯文本复制、译本对照首帧修复已进入包内；macOS Apple Silicon / Intel 与 Windows 安装版、便携版及各自 SHA-256 共 12 个附件均已公开。下载见 [GitHub Release v0.6.5](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.5)。详见 [0.6.5 说明](release-notes-0.6.5.md)。

发布源码 `8699dc9`。macOS arm64 全量 unittest 2,927 项通过（57 跳过），x86_64 2,927 项通过（62 跳过）；本机浏览器回归 33 项与 CI tests、browser-regression、lint、windows-tests 全部通过。Windows 安装版与便携版在本机 Windows 10 x64 构建，各 2,927 项通过（56 跳过）；未签名，安装、升级、卸载与冻结 GUI 未人工验收。数据库仍为 v13；macOS 为 ad-hoc 签名、未公证，Intel 包经 Rosetta 构建，未在 Intel 真机验收。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.6.5-macos-arm64.dmg` | 104,475,475 | `7d8535c88c94dc50529acf631b3117148b8ee96a441f07548dddc088a280e407` |
| `MEFinder-v0.6.5-macos-arm64.zip` | 96,549,294 | `cfe188426dfc7c4eb17f98f0447c7ef45a4e0e5f45d291a5ea04089ed070092c` |
| `MEFinder-v0.6.5-macos-x86_64.dmg` | 109,574,324 | `1c124a56eb5d227c0472116b04620cfb953b23ed223af9807f45736ce36d6623` |
| `MEFinder-v0.6.5-macos-x86_64.zip` | 103,085,275 | `db03adff58d40f25764a73ac7de1f877bb0c489159f60fe97b8a38578063a893` |
| `MEFinder-v0.6.5-windows-setup.exe` | 82,433,894 | `844115afdd2680be20956d7dff890509c62a5705e029288def15aeedf7ceb711` |
| `MEFinder-v0.6.5-windows-portable.zip` | 98,303,564 | `d352de842fc83a1c0ae1420491c07c2f93a8a4a57316d778ce6d1bc1e728532b` |

每个二进制文件均附同名 `.sha256.txt`。

2026-11-22：**v0.6.4 正式发布。** 素材库图片、设置内搜索、解析 API 改版与其他解析 API 连接错误提示已进入包内；macOS Apple Silicon / Intel 与 Windows 安装版、便携版及各自 SHA-256 共 12 个附件均已公开。下载见 [GitHub Release v0.6.4](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.4)。详见 [0.6.4 说明](release-notes-0.6.4.md)。

发布源码 `3b1379e`。macOS arm64 全量 unittest 2,917 项通过（52 跳过），x86_64 2,917 项通过（57 跳过）；Windows 安装版与便携版各 2,917 项通过（66 跳过），安装、从 v0.4.9 升级、MCP 会话、卸载保留用户数据与便携版移动通过。CI tests、browser-regression、lint、windows-tests 全部通过。数据库升级至 v13；macOS 为 ad-hoc 签名、未公证，Intel 包经 Rosetta 构建，未在 Intel 真机验收；Windows 包未签名。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.6.4-macos-arm64.dmg` | 104,663,139 | `ac9f16f7b757445243328fda47ddc937f7636428b6b48e55e2b6e28f0f4775b0` |
| `MEFinder-v0.6.4-macos-arm64.zip` | 96,538,150 | `2b3100bcf391cbdad210be14cc10f042e4acabce55bb93b80177bed32a59d4bc` |
| `MEFinder-v0.6.4-macos-x86_64.dmg` | 109,574,124 | `b8968a1515ca9d78d555fe2fa27388113c7430548ce52c66950999ce855c7608` |
| `MEFinder-v0.6.4-macos-x86_64.zip` | 103,073,377 | `5e8910a6322d67587030197832dff721b12866a7bc4b880b466744259366fae4` |
| `MEFinder-v0.6.4-windows-setup.exe` | 82,256,976 | `164bf721c4ebcec76b86a8dc3752a98411f53e221bbed580a816415322a5d1bb` |
| `MEFinder-v0.6.4-windows-portable.zip` | 96,702,847 | `0208d25564759fb84ab752132cf8aedaa53c963fc5b9c3a61237ae1b505a0ff5` |

每个二进制文件均附同名 `.sha256.txt`。

2026-11-20：**v0.6.3 正式发布并设为 Latest。** Windows 安装版、便携版与 macOS Apple Silicon / Intel 的 DMG、ZIP 及各自 SHA-256 共 12 个附件均已公开，状态与远端 digest 核对通过。下载见 [GitHub Release v0.6.3](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.3)。

本版集成主窗口导航、MinerU 完整任务地址与带编号独立公式修复、文字素材库检索划选与一步加标签，以及 Zotero PDF 原位读取。详细功能与兼容性见 [0.6.3 版本记录](release-notes-0.6.3.md)。

发布 tag `v0.6.3` 指向 `2811546`（产品源码 `9fffa1b`，Windows 工作流提交 `9719cfc`；这些提交的产品源码相同，后续只含 CI、测试和文档）。Mac arm64 构建内全量 unittest 2,902 项通过（44 跳过），Intel 2,902 项通过（49 跳过）；Windows 安装版与便携版各 2,903 项通过（58 跳过），安装、从 v0.4.9 升级、MCP 会话、卸载保留用户数据与便携版移动通过。Ruff、JavaScript、前端守卫、冻结 MCP、签名与安装镜像校验通过。macOS 为 ad-hoc 签名、未公证；Intel 经 Rosetta 构建，未在 Intel 真机人工验收；Windows 包未签名。Homebrew 独立 tap 已更新到 0.6.3，arm/intel digest 与本页一致。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.6.3-macos-arm64.dmg` | 104,347,400 | `dce0676029256317fedcbaba47f7bc745b29a854c9398ba35e26557885c96c01` |
| `MEFinder-v0.6.3-macos-arm64.zip` | 96,479,965 | `4446806e4bb2464da7f849e014e4606dbf6b040ffa998c7331aab646eb8f9b7d` |
| `MEFinder-v0.6.3-macos-x86_64.dmg` | 109,207,851 | `a80603b5495399ea39131df22d6d5c7b55c7ad77acd6104dce80db60bb3139e6` |
| `MEFinder-v0.6.3-macos-x86_64.zip` | 103,016,250 | `9ac464a947f4de17a4bac2b867746fe5e57818788b855deafc04e7db09731155` |
| `MEFinder-v0.6.3-windows-setup.exe` | 82,222,320 | `ce4b959cacca366df0b5d54b08b62be96920b5974b18926cb8b205aa2100d4ae` |
| `MEFinder-v0.6.3-windows-portable.zip` | 96,648,854 | `1191275545f3c1e3ae495e2440d023172052ff9bf37bd3070e2a5ffdbb732e25` |

每个二进制文件均附同名 `.sha256.txt`。

2026-11-17：**v0.6.2 正式发布。** Windows 安装版、便携版与 macOS Apple Silicon 共四个二进制及各自 SHA-256 已上传，八个附件状态与远端 digest 核对通过。下载见 [GitHub Release v0.6.2](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.2)。

2026-11-19 核查补充：#24 截图中的完整 MinerU 接口地址仍会在 0.6.2 中重复拼接请求路径。补修已生成 [0.6.3 版本记录](release-notes-0.6.3.md)，并已于 2026-11-20 随 v0.6.3 正式发布；范围及复现证据见 [连接核查报告](../reports/issue-24-connection-validation-2026-11-19.md)。

macOS Intel 包已完成构建与核验（2,878 项通过、45 跳过；桌面程序与 MCP 侧车均为纯 x86_64、最低 macOS 12.0），因本机上行带宽不足暂未上传，补传后更新本页与 Release。2026-11-20：v0.6.3 的 Intel 包已随本版正式发布。

本版修复 [#24](https://github.com/sabercomo/MEFinder/issues/24)：打包版对 MinerU 与在线 API 的 HTTPS 请求因冻结包缺少构建机解释器要求的 SSL 证书拒绝列表而全部失败。同时让 MinerU 检索结果在本机排版化学式、上下标和角度（已有文献无需重解析，框选单段仍复制原始公式文本），并在测试在线账号时显示对端断开、连接重置或响应截断的具体网络错误。

构建源码 `9f3705b41e2fae00f6964489304cd3d100423bd2`（Windows 检出 `1f8b5d1`，差异仅在发布文档）。门禁：macOS arm64 2,878 项通过（40 跳过，245 秒内），macOS x86_64 2,878 项通过（45 跳过），Windows 安装版与便携版各 2,878 项通过（53 跳过）；公式浏览器回归、Ruff(F)、JavaScript 语法、冻结 MCP 侧车、签名与安装镜像验证通过。Windows 安装 / 升级 / 卸载与两平台冻结 GUI 人工验收未执行；Intel 包经 Rosetta 构建，未在 Intel 真机验收。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.6.2-macos-arm64.dmg` | 104,291,268 | `7dd7e868f4e2c8073fe46fdf3e32908698e935f748474cb059d53cfb3ea2ec20` |
| `MEFinder-v0.6.2-macos-arm64.zip` | 96,390,388 | `f31899024dafe7e297c7c930a2d834278efc8eeaafbae5eafdb5a3b3dbc2aa5f` |
| `MEFinder-v0.6.2-windows-setup.exe` | 82,317,088 | `f95a127c95bdd20a08ebc4171499bd01b4be8afcfa99d5e5a8c0b8510a0783e4` |
| `MEFinder-v0.6.2-windows-portable.zip` | 98,143,299 | `4d5f1e46ea4302e97786a473c04455fbb2df4b2bafa0d198adf48c7d866cd247` |

每个二进制文件均附同名 `.sha256.txt`。

2026-11-06：**v0.6.1 正式发布。** Windows 安装版、便携版及两份 SHA-256 已补齐，与 macOS 双架构共 12 个附件均已上传并核对远端 digest。下载见 [GitHub Release v0.6.1](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.1)。

本版修复期刊 PDF 页脚数字反序存储造成的刊印页码识别错误，并显示 MinerU 失败页段、Token 无效等具体原因；永久失败不再误报可续传，终态历史分片不再阻挡删除空闲账号。内部模块整理保持数据库与接口兼容。

Windows 构建源码 `7cd470fadf87a47ee8bd177ce9e10177d85210d6`；与 Mac 构建源码 `55f6def` 的 `src/` 逐文件相同，后续差异只有工作流、测试和发布文档。installer-build：2,875 项通过（52 跳过，221.724 秒）；portable-build：2,875 项通过（52 跳过，219.422 秒）；browser-tests：16 项通过（0 跳过，52.218 秒）。Ruff(F)、JavaScript 语法、前端守卫、冻结代码与源码比对、空库 / FTS5、MCP STDIO、隐私与许可证检查均通过。Mac 官方构建与冒烟详见 [Mac 报告](../reports/macos-release-2026-11-06.md)。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.6.1-macos-arm64.dmg` | 103,456,572 | `c2a31f55ae59dd0896f4a18a6d9883426817caa8b10c3e440eccd0976538c6d9` |
| `MEFinder-v0.6.1-macos-arm64.zip` | 96,310,860 | `271af67cd9c60f749fec468fe8829df2986f2616a855a95db24c4422eb413dff` |
| `MEFinder-v0.6.1-macos-x86_64.dmg` | 108,843,061 | `9ff2033d02cf6996d034d667e50fb8e1458dd2a3e48f440062c7a152f6b01087` |
| `MEFinder-v0.6.1-macos-x86_64.zip` | 102,845,652 | `902a7777bcc7f8557705d5a1bcbec11a5ce017121796f30f347e8f2f39d9b4a4` |
| `MEFinder-v0.6.1-windows-portable.zip` | 98,300,339 | `273718be1785bb2f50fe05edd39d96cc570b028a40f0a6867169e1e5a530d8c5` |
| `MEFinder-v0.6.1-windows-setup.exe` | 82,506,344 | `93e9b40a3d1a54bb0cc217b0253b9e136f7d03ef85c1273ecc2ddff10ee42574` |

各文件均附同名 `.sha256.txt`。Windows 两个程序均为 x64 / 0.6.1，ZIP CRC、81 个界面资源、241 份交付 Python 源码及主程序 / MCP 的全部冻结应用模块与构建源码一致。macOS 为 ad-hoc 签名、未公证；Intel 经 Rosetta 构建，未在 Intel 真机验证。Windows 安装 / 升级 / 卸载及冻结 GUI 人工验收本轮未执行。本机运行中的旧程序与文献库未替换。

2026-10-23：**v0.6.0 正式发布。** GitHub Release [`v0.6.0`](https://github.com/sabercomo/MEFinder/releases/tag/v0.6.0) 已转为发布，tag 指向 `49241fc`（产品源码 `2371f60`）。12 个附件状态均为 uploaded，六个二进制的远端 digest 与本地 SHA-256 一致。本版修复 MinerU 跨页合并造成的部分 PDF 原句定位页码错位，并完成「关于与更新」设置页美化；已有文献需按下方升级说明从缓存刷新后应用页码修复。

发布门禁：Windows 安装版与便携版各通过全量 2,825 项 unittest（52 项环境跳过）；macOS arm64 通过 2,825 项（39 项跳过），macOS x86_64 通过 2,825 项（44 项跳过）。Windows Chrome 回归 16 项、about 页 3 项，Ruff(F)、JavaScript 语法、MCP STDIO、签名和制品核验通过。Windows 安装 / 升级 / 卸载冒烟与两平台冻结 GUI 人工验收仍未执行；x86_64 包通过 Rosetta 构建，未在 Intel 真机验证。详细验证见 [v0.6.0 版本记录](release-notes-0.6.0.md)。

| 文件 | 字节数 | SHA-256 |
|---|---:|---|
| `MEFinder-v0.6.0-windows-setup.exe` | 82,513,410 | `052fd6d57ce7259fd9552d2b627d36941218e11024f03cc2dab0feaf917a27db` |
| `MEFinder-v0.6.0-windows-portable.zip` | 98,284,307 | `557ffc04205c3f92c12a28adb25d7020c9ba55b3b9c9a55deabfe5b783fca334` |
| `MEFinder-v0.6.0-macos-arm64.dmg` | 104,330,119 | `9a505a443c23304720f6da96587b4f8836a11cabafb8808147568b47ca6d073d` |
| `MEFinder-v0.6.0-macos-arm64.zip` | 96,291,408 | `0c26ecba3d375acb3d7acc9c5bdb5fb143b089afa026fbec97a157fe976fcf01` |
| `MEFinder-v0.6.0-macos-x86_64.dmg` | 108,662,028 | `b168c654ce28a1d1bbdb2796261bf59a9aec14f7f86ef99a38a9af34cffe43bc` |
| `MEFinder-v0.6.0-macos-x86_64.zip` | 102,826,401 | `723ea5b41281070c2e05344414e996c97d554ca9f94ecd16852b346a216634df` |

每个二进制文件均附同名 `.sha256.txt`。

2026-10-20：**v0.5.9 正式发布。** GitHub Release [`v0.5.9`](https://github.com/sabercomo/MEFinder/releases/tag/v0.5.9) 已由草稿转为发布，tag 指向 `19fa89e`（产品源码 `9fe9b03`，两者 `src/` 逐文件相同，差异只有测试入口修复与文档）；12 个资产（四平台制品加六个 SHA-256 校验文件）状态均为 uploaded，digest 与本地实算一致。发布文案见下方 v0.5.9 条目。Windows 安装 / 升级 / 卸载的自动冒烟与安装后人工验收、反馈用户实机验收仍未进行；远端 CI 在 `9fe9b03` 上因 Windows 测试入口的命令行长度限制报一处 error（已由 `19fa89e` 修掉），在 `19fa89e` 上浏览器回归一项失败，而该产品源码在 `9fe9b03` 的 CI 浏览器回归为通过，正在复跑确认是否为时序抖动。

2026-10-20：已按 `9fe9b03` 重新构建包含本地 OCR Windows 448 修复的安装版与便携版，替换 [v0.5.9 GitHub 草稿](https://github.com/sabercomo/MEFinder/releases/tag/untagged-65703827561537269ea3) 中四个 Windows 文件；两次官方构建各通过全量 2,790 项 unittest，制品与远端 SHA-256 核验通过，草稿保持未发布。反馈用户实机仍待验收。

构建源码：`9fe9b0305a87d519f92954e856fadeb3ebf72dce`，版本 0.5.9，包含已下载 Python 因版本目录链接错误 448 而安装失败的恢复修复。

- 安装版官方脚本全量 unittest 2,790 项通过（49 项环境跳过，216.682 秒）。
- 便携版官方脚本全量 unittest 2,790 项通过（49 项环境跳过，215.594 秒）。
- 全部跟踪 Python 的 Ruff(F)、前端守卫、逐文件 Node 语法、主程序与 MCP 打包、空库 / FTS5、MCP STDIO 冒烟、隐私与许可证门禁通过。
- ZIP CRC 通过；解包后 81 个界面资源与 225 份 Python 源文件逐文件相同；桌面程序 219 个、MCP 92 个冻结应用模块与源码编译结果一致，两程序均为 x64 / 0.5.9。安装版 payload 与便携版中的 OCR 冻结模块均核对通过。
- 四个远端资产状态均为 uploaded，字节数与 GitHub digest 和本地 SHA-256 一致；草稿 target 指向构建源码，draft=true、published_at=null。

本轮同时纳入最新合并的导入任务轮询整理与只读查询重构。新合入的 `test_import_and_zotero_refresh_version_metadata_on_visible_and_hidden_pages` 在 Windows 因 Node `-e` 脚本超出命令行长度报 `WinError 206`；已改用 UTF-8 标准输入执行同一脚本，相关 27 项通过，Chrome 13 项通过（43.896 秒）。构建检出中只补入同一测试入口修复，产品源码固定为上述提交。

| 文件（`release/`） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.5.9-windows-setup.exe` | 82,477,784 | `dff98d985772a08ae55bef983c9e330e6b014f274a81f5434b1341d598dc47c6` |
| `MEFinder-v0.5.9-windows-portable.zip` | 98,217,930 | `3e11ba2ee61468a97482a0001963d86fb58ce9a38b82353d9a25fef6bbc98692` |

两个同名 `.sha256.txt` 文件同目录。旧四文件备份在 `.codex-tmp/latest-release-0.5.9-20261020/previous-artifacts/`；构建、制品和远端核验记录在同一任务目录。构建使用完整独立检出和本机 Python 3.12.14 / PyInstaller 6.21 / Inno 7，原 `dist/MEFinder/` 和真实文献库未修改。未启动额外云端构建。草稿中 macOS arm64 / x86_64 的八个资产及原构建说明已保留，字节数与 digest 未变；Mac 说明记录同为 `9fe9b03`，本轮未在 Windows 上重复核验 Mac 构建。Windows 安装 / 升级 / 卸载与反馈用户实机验收仍待完成，未正式发布。

以下为此前交付记录；同名 Windows 文件的当前哈希以上表为准。

2026-10-20：v0.5.9 macOS arm64 / x86_64 的 DMG、ZIP 及四个 SHA-256 校验文件已上传 [GitHub 草稿](https://github.com/sabercomo/MEFinder/releases/tag/untagged-c88f9533375e8073107e)，保持未发布。两种架构同源于 `9fe9b03`，各通过全量 2,790 项 unittest、官方构建及制品核验；Chrome 13 项、Ruff 通过。Windows 资产在本轮期间由并行发布流程更新为 `e51af5b` 构建，已保留最新资产与说明。

| 当前 GitHub 草稿文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.5.9-macos-arm64.dmg` | 104,634,836 | `6273e47f96917177acc013aec6417c67958f7e5482f45d6b6ec74d6db2111d02` |
| `MEFinder-v0.5.9-macos-arm64.zip` | 96,224,144 | `31ca0c89e4c11055e7c62d32e3b2534813b94d816b2d95d45df2a55d9552f478` |
| `MEFinder-v0.5.9-macos-x86_64.dmg` | 108,623,817 | `ec35a731f97f84e1c6e0023f41e21e2458d6c8583e3b243f41ac093ebc836a53` |
| `MEFinder-v0.5.9-macos-x86_64.zip` | 102,759,767 | `4db29659539c3e1d219c12da9824024212bc4b94bdeb644d4ee375623d8c5e17` |
| `MEFinder-v0.5.9-windows-setup.exe`（并行流程上传） | 82,463,284 | `d816abcab19bd0a40f3b43d0efb265a25cf0a649704b7b422e94765d2d9260ea` |
| `MEFinder-v0.5.9-windows-portable.zip`（并行流程上传） | 98,215,580 | `3630e12b86b2e0762f4717017f08a22aebb47d0a4f02ffa3fb1b961a24a3d294` |

各文件均附同名校验文件；macOS 包的源码、最低系统和签名状态详见 [0.5.9 说明](release-notes-0.5.9.md)。Windows 安装/升级/卸载与安装后人工验收仍待完成。以下为历史交付记录，同名资产以本节为准。

2026-10-20：v0.5.9 Windows 安装版与便携版已按最新功能提交 `75fbeba` 重建，并连同两个 SHA-256 校验文件上传 [GitHub 草稿](https://github.com/sabercomo/MEFinder/releases/tag/untagged-ce1309a4173f2cfcd647)；两次官方构建各通过全量 2,773 项 unittest（48 项环境跳过），Chrome 12 项、Ruff 与制品核验通过。macOS 本轮最新包尚未上传；Windows 安装 / 升级 / 卸载与安装后人工验收仍待完成，尚未正式发布。

构建源码：`75fbeba53f6978128cbf30ca8a04fb5b057d8170`，应用版本 0.5.9。安装脚本全量 2,773 项通过（48 跳过，217.439 秒）；便携脚本全量 2,773 项通过（48 跳过，214.715 秒）。Chrome 12 项通过（39.321 秒），全部跟踪 Python 的 Ruff(F)、逐文件 JS 语法、打包后 MCP STDIO 冒烟、空库 / FTS5 与隐私边界检查通过。

便携 ZIP CRC 通过，解包后 80 个界面资源与 225 份 Python 源文件逐文件相同；本版本变更的 15 个冻结模块字节码与源码编译结果一致，包内版本为 0.5.9。四个上传文件的远端 SHA-256 digest 与本地实算一致，资产状态均为 uploaded，草稿保持 draft=true。

| 文件（`release/`） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.5.9-windows-setup.exe` | 82,465,866 | `f180bd0093a09e580dfb544aa5fd0c4edb80d9062f6667b2a5345af5660eb243` |
| `MEFinder-v0.5.9-windows-portable.zip` | 98,215,243 | `1d71d90471348357a5d168478a333a7e5e7f819afa8ecfe921043f6314ed3204` |

两个同名 `.sha256.txt` 文件同目录。旧的 10-07 Windows 包已备份至本地 `.codex-tmp/release-0.5.9-20261020/previous-artifacts/`；构建、浏览器与制品核验日志在该任务目录。本轮在完整独立检出中构建，原 `dist/MEFinder/` 与用户文献库未改动。现有 macOS arm64 包仍为 10-12 的 `2e6ded1` 构建，不含之后的修复，未混入本次草稿；Intel 最新包同样待补。未启动额外云端构建，未正式发布。

以下为历史交付记录；同名文件的当前 Windows 哈希以上表为准。

2026-10-12：v0.5.9 macOS arm64 安装包已按 `2e6ded1` 重建，可本机试用，未正式发布。包含重复导入复用原任务与取消状态保留、作品弹窗修复、对齐阶段百分比与剩余时间、导入后的版本信息刷新，以及此前的 `.mefinder` 文档包后缀修复。官方构建全量 unittest 2,758 项通过（37 项环境跳过），真实 Chrome 回归 9 项、Ruff、Node、签名、五阶段 MCP 与 ZIP / DMG 完整性核验通过；包内交付源码与静态资源和 `2e6ded1` 工作树逐文件相同。本机 `/Applications/MEFinder.app` 已与本次构建制品逐文件一致并启动冒烟通过（写入者未核实，本轮未执行覆盖动作，见 0.5.9 说明）。下表 macOS arm64 为本次更新包；Windows 双包仍为 10-07 构建，不含 10-10 之后的新功能与修复。Windows 安装 / 升级 / 卸载自动冒烟、安装后的人工验收、macOS Intel（x86_64）0.5.9 包尚未进行。详见 [0.5.9 说明](release-notes-0.5.9.md)。

2026-10-13：v0.5.9 macOS arm64 DMG / ZIP 已按 `42462d1` 重建，可本机试用，未正式发布。包含三项架构整理及最新的 MinerU 取消任务释放修复。官方构建全量 unittest 2,777 项通过（39 项环境跳过，190.439 秒），Ruff、Node、签名、五阶段 MCP 与 ZIP / DMG 校验通过；306 份交付源码、静态资源和模板与该提交逐文件一致。本轮仅打包，未安装到本机应用。Windows release 双包仍为此前制品，macOS Intel 0.5.9 包未重建；跨平台发布与安装后人工验收待进行。详见 [0.5.9 说明](release-notes-0.5.9.md)。

| 本机文件（`release/`） | SHA-256 |
| --- | --- |
| `MEFinder-v0.5.9-windows-setup.exe` | `f42c9c53ed60ffbf36597a45ee4d82e90a4d67b3ba7d0c528c404b20f74a496b` |
| `MEFinder-v0.5.9-windows-portable.zip` | `d6d5a98a119ba9d6c5b0cf8f47dff2e36261ab4a9f7fe3fc2f8a13def6a8cf2d` |
| `MEFinder-v0.5.9-macos-arm64.zip` | `000dc20a0ccb25894d62204f3bcf2a456d999ae9c99ddd202dfb58f0551f28de` |
| `MEFinder-v0.5.9-macos-arm64.dmg` | `a2b441a7cb356cbd8de38326f0f895d0a21807eb96d9f3278d9d630f252dd6f7` |

> **2026-10-20：v0.5.9 正式发布。** 本版本没有新的功能方向，全部是 0.5.8 之后实际用起来才暴露出来的问题修复；数据库结构、MCP 工具与文档包内部格式不变，0.5.8 建的库可直接打开。Windows 安装 / 升级 / 卸载自动冒烟与安装后人工验收仍待进行。

# 文献原句定位器 v0.5.9

## 导入不再卡死，也不会误报失败

- 修复取消掉的导入一直占着 MinerU 账号、后续导入永远停在「等待可用的 MinerU 账号」的问题。现在取消或移除导入时，会同步取消它的解析任务并把账号并发还回去；软件启动时还会清扫那些已经没有对应导入任务的残留解析任务。
- 修复本机进度查询临时断开时，导入被显示成失败、进度不再刷新，而后台其实还在继续跑的问题。现在断开期间保留原任务状态继续查询，连上后接着显示真实进度和最终结果。你主动取消、以及后台真正解析失败，仍各自如实显示。
- 重复上传同一个 PDF 不再当成新任务误报：现在跟踪已有的那次导入，沿用原来的解析方式，队列里多出来的重复行合并掉。
- 点「取消」后任务行不再提前消失。后台清理期间会持续显示「正在停止」，清理完成才移除，之后可以重新导入。

## 文献库与译本对照刷新

- 导入完成、Zotero 同步完成后，文献库不再停留在旧列表；迟到的旧摘要响应也不会把新目录盖回去。两处现在共用同一个刷新入口。
- 修复导入完成后译本对照页的版本信息没跟上：新版本的语言显示「未识别」、书名退化成内部 ID、出版与页码信息为空。现在随导入完成一起刷新，不需要重新导入，也不需要重新生成对齐。
- 打开软件时文献列表出得更快。以前默认首页的对齐总览会抢在文献摘要前面占用，文献列表只能排队；现在先取摘要，再预取总览。

## 作品弹窗与对齐

- 新建作品搜文献时，中文输入法不再被打断，在句子中间编辑时光标也不会跳到末尾；「加入作品」的下拉菜单宽度恢复到跟按钮一样宽。
- 对齐计算组件在启动探测阶段就没有应答时，现在提示你在设置里重新安装计算组件，不再只留一个说不清的失败。
- 生成对齐时显示当前阶段的百分比、进度条和预计剩余时间。样本不足时显示正在估算，刷新页面后进度能接上。剩余时间只指当前阶段，不代表整本书还剩多少。这一条是本版唯一新增的界面信息。

## 文档包与 U 盘

- 导出的文档包统一改用 `.mefinder` 后缀，修复文档包拷到 U 盘再插 Windows 时反复弹窗的问题：Windows 会按 ZIP 自动浏览它，Mac 在同目录生成的 `._` 辅助文件也一样中招。包内部仍是原来的数据和页码信息，不重新解析、原 PDF 不变。
- 导入页的文件选择、拖入与包恢复支持 `.mefinder`，旧的 `.mefinder.zip` 继续可用，Mac 的 `._` 辅助文件自动忽略。
- 0.5.8 及更早版本选不了新后缀。需要把文档包传回旧版时，把真正的文档包改名为 `.mefinder.zip`；`._` 开头的文件不是文档包。

## 本地 OCR 安装

- 修复 Windows 上安装本地 OCR 组件时，Python 已经下载好、却因版本目录链接受限报 error 448 而整次安装失败的问题。现在复用已下载的 Python 自动恢复一次，不重新下载，恢复后继续跑依赖与样图验证。其他错误码仍按原流程报错回滚，不会把失败藏起来。

## 技术与兼容

- 数据库结构沿用 v11，本版本没有迁移；MCP 仍是 17 个工具，接口契约不变。
- 导入任务的状态与轮询收进独立前端模块，顺带修掉重复监听、旧响应覆盖新任务的隐患；目录与搜索页记录的读取收进持久化层。这两项是使用方式不变的内部整理。

## 下载

正式下载地址与 SHA-256 见 [GitHub Release v0.5.9](https://github.com/sabercomo/MEFinder/releases/tag/v0.5.9)；构建产物哈希与本地 `release/` 记录一致：

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `MEFinder-v0.5.9-windows-setup.exe` | 82,477,784 | `dff98d985772a08ae55bef983c9e330e6b014f274a81f5434b1341d598dc47c6` |
| `MEFinder-v0.5.9-windows-portable.zip` | 98,217,930 | `3e11ba2ee61468a97482a0001963d86fb58ce9a38b82353d9a25fef6bbc98692` |
| `MEFinder-v0.5.9-macos-arm64.dmg` | 104,634,836 | `6273e47f96917177acc013aec6417c67958f7e5482f45d6b6ec74d6db2111d02` |
| `MEFinder-v0.5.9-macos-arm64.zip` | 96,224,144 | `31ca0c89e4c11055e7c62d32e3b2534813b94d816b2d95d45df2a55d9552f478` |
| `MEFinder-v0.5.9-macos-x86_64.dmg` | 108,623,817 | `ec35a731f97f84e1c6e0023f41e21e2458d6c8583e3b243f41ac093ebc836a53` |
| `MEFinder-v0.5.9-macos-x86_64.zip` | 102,759,767 | `4db29659539c3e1d219c12da9824024212bc4b94bdeb644d4ee375623d8c5e17` |

Apple Silicon 包要求 macOS 14 及以上，Intel 包要求 macOS 12 及以上；macOS 为 ad-hoc 签名、未公证，Windows 安装包未做数字签名。

## 构建验证

- Windows：安装版与便携版各按官方脚本独立构建，全量 `unittest` 各 2,790 项通过（49 项环境跳过）；真实 Chrome 回归 13 项、Ruff(F)、逐文件 JS 语法、前端守卫、打包后 MCP STDIO 冒烟、空库 / FTS5、隐私与许可证检查通过。便携 ZIP 校验通过，解包后 81 个界面资源、225 份 Python 源文件与源码逐文件相同，两份程序均为 x64 / 0.5.9。
- macOS：arm64 官方构建全量 2,790 项通过（41 项跳过）；x86_64 经 Rosetta 构建全量 2,790 项通过（46 项跳过）；五阶段 MCP STDIO、严格签名、ZIP 解包、DMG 挂载与拖出副本检查通过；两包各 307 份交付文件与构建前逐文件一致，主应用与侧车均为纯目标架构。
- 本地 OCR 的目录链接恢复另经真实 uv 0.12.1 / Python 3.11.15 离线验证。
- 以上均为自动化验证，不替代安装与升级的实机验收；Rosetta 构建不替代 Intel 真机验收。

> **2026-10-03：v0.5.8 正式发布。Windows x64 与 macOS arm64 / x86_64 安装文件已上传 GitHub Release，构建与测试门禁通过；Windows 安装 / 升级 / 卸载自动冒烟及安装后的人工验收仍待进行。**

# 文献原句定位器 v0.5.8

## 搜索更快，记错字也能找回原句

- 搜两个字的短词（如「社会」「麒麟」）明显变快：以前开着繁简联合要等几秒，现在基本即时出结果。升级后软件会在后台给已有文献补建索引，补完之前搜索照常可用，只是暂时按原来的速度。
- 模糊搜索整体提速，常见短词快了几倍，搜索结果不变。
- 记错一两个字也更容易找回原句：4～8 个字的短句即使处处被错字打断，现在也能搜到；长句里有漏字、多字或 OCR 识别错字时，高亮能更准确地框住原句。这部分改动会让一些搜索结果与以前不同。
- 引文页码更准：PDF 里一段文字跨了两页、而你要的那句话只在其中一页时，显示和复制的引文只写那一页（如「463」，不再是「463–464」）；句子本身跨页时仍写两页。
- 修复 MCP 按主题检索两个字的词时，什么也搜不到的问题。

## MCP 更新

- AI 可以直接查到一本书哪些页码能用于正式引用，以及 PDF 页与书上印刷页码怎么对应，不必一页页去试。
- AI 可以按章节读书；核对引文时会告诉你命中的句子在哪一章，方便发现「字对上了、出处却不对」的情况。
- AI 列出文献时，能看到同一作品的其他版本，以及是否已有译本对照。
- **书目补全**：AI 可以从版权页等处读出出版年、出版社、译者等，提议补进书目信息。每一项都附原书依据，**必须经你明确同意才会写入**，并且只填空着的项，已有内容不会被改掉。写入由桌面端完成，桌面端没开时，会在下次启动后写入。
- MCP 工具从 13 个增加到 17 个。升级后请在 AI 客户端里重新连接 MEFinder。

## 导入与 Zotero

- 修复 Zotero 同步完成后，文献库仍显示旧列表的问题；现在不打开设置页、或在启动时自动同步，文献库也会自动更新。
- 修复软件中途关闭后，没导完的 Zotero 文献一直卡着、不再处理的问题；这些文献现在会标为失败，手动同步一次即可重新导入。
- 导入页现在能看到 Zotero 同步交给后台的文献，也可以在这里停止和移除。
- MinerU 云端排队较久时，进度会如实显示「MinerU 云端排队中：已等待 N 分钟」，不再一直写「解析中」。

## 本地 MinerU

- 本地 MinerU 的设置改为每台电脑各存一份。数据目录放在网盘里、Mac 和 Windows 共用时，两台电脑不会再互相覆盖设置，也不会出现显示「已配置」却连不上的情况。MinerU 账号仍随数据目录同步。
- 托管 MinerU 组件按系统分开存放，另一台电脑装的组件不会再被当成「未安装」而被覆盖重装。
- 修复本地 MinerU 推荐配置漏装一个依赖、导致解析整批失败的问题。
- 设置页：本机没装托管组件时显示黄色「本机未安装」；「检查新版本 / 安装推荐配置」按钮恢复横排；Apple Silicon 电脑的设备名不再显示成「arm」。

## 技术与架构

- 数据库升级到 **v11**，新增书目补全记录和短词搜索索引。新数据库无法由 0.5.7 及更早版本打开。若需要保留退回旧版的可能，请先退出软件，再完整备份数据目录；设置中的「导出备份」不包含原文文件和索引库。
- 短词索引会让文献库文件略微变大（约 6.4 万段的库增加约 90 MB）。
- 模糊搜索改用 RapidFuzz 计算相似度，在本机运行，不联网。
- 搜索与阅读器的数据库查询继续集中到持久化层，方便后续维护；使用方式不变。

## 下载

### Windows（64 位 Windows 10 / 11）

| 使用方式 | 下载文件 | SHA-256 |
| --- | --- | --- |
| 安装版（推荐） | **MEFinder-v0.5.8-windows-setup.exe** | `385b880420228e44e9ee8b5bd387d7206ef9901969418dd70db7f628544744b6` |
| 便携版 | **MEFinder-v0.5.8-windows-portable.zip** | `1303be2cd920059404c6ed3fde876378428c22891a7cfe9f9ff6dd2132999b3a` |

### macOS

| 使用方式 | 下载文件 | SHA-256 |
| --- | --- | --- |
| Apple Silicon DMG（推荐） | **MEFinder-v0.5.8-macos-arm64.dmg** | `18b30799babc85a74b5aef5b94263d34786003152a0011f9f92ab6535ee7a4d4` |
| Apple Silicon ZIP（备用） | **MEFinder-v0.5.8-macos-arm64.zip** | `58927d6b67b5bd57a33598946069f40fc36cf9b8722546a21bac11ec320380af` |
| Intel（x86_64）DMG（推荐） | **MEFinder-v0.5.8-macos-x86_64.dmg** | `29d43c3cc7abf3e1eabf0441996a4ac634ece4b1aa2bdce686412132e5c55309` |
| Intel（x86_64）ZIP（备用） | **MEFinder-v0.5.8-macos-x86_64.zip** | `993f0eaff7112516a457eefb83778cd365c4c7803ea5147ad36dc216b34b06c6` |

- Apple Silicon 包要求 macOS 14 及以上；Intel 包要求 macOS 12 及以上。
- 每个发布文件都附带同名 `.sha256.txt` 校验文件；SHA-256 只能证明文件下载完整，不等同于代码签名。Windows 安装包未做数字签名；macOS 应用未经公证，首次打开可能需要在访达中右键应用选「打开」。
- Homebrew cask 在正式发布后自动同步。

## 构建验证

- Windows 安装版与便携版的构建脚本各自通过全量 `unittest`（2738 项，42 项按条件跳过）；MCP 组件冒烟、便携包解包校验通过。
- macOS 双架构包经官方构建流程：arm64 直接构建，全量 `unittest` 2738 项通过（34 项按条件跳过）；x86_64 经 Rosetta 构建，全量 2738 项通过（39 项按条件跳过），反查主应用与 MCP 组件均为纯 x86_64、最低系统 macOS 12.0。严格签名校验、MCP 组件冒烟、ZIP 解包、DMG 挂载与复制校验通过。
- 三个包的代码均与源码 `84a0fc1` 一致。Windows 安装 / 升级 / 卸载的自动冒烟因测试环境编码设置失败、尚未跑通，留待后续补做。
- 以上为自动化验证，不替代安装与升级的实机验收。

---

> **2026-09-28：v0.5.7 正式发布。Windows x64 与 macOS arm64 / x86_64 安装文件已上传 GitHub Release，自动化门禁全部通过；安装后的完整人工验收仍待进行。**

# 文献原句定位器 v0.5.7

## Zotero 文献库同步

- 在「设置 → 来源 → Zotero」选择分类后，可手动同步、启动时同步，或在软件运行期间每 30 分钟同步。页面会显示连接状态、进度和每篇文献的处理结果。
- MEFinder 会导入所选分类中的 PDF、EPUB 附件及题录。Zotero 中新增文献会继续导入；只改题录时，不会重新解析文件。茉莉花插件写入 Zotero 的知网、万方期刊题录也能同步。
- 从 Zotero 删除条目、移出所选分类，或取消勾选分类后，MEFinder 会在下次同步时移除相应的 Zotero 来源文献；原本就存在于 MEFinder 的文献只解除关联。取消勾选前会提示可能移除的数量。Zotero 未运行或列表读取不完整时，同步会暂停，避免误删。

同步使用 Zotero 自带的本机只读接口，无须安装额外插件，也不会修改 Zotero 数据库。目前支持「我的文库」，暂不支持群组文库。

## 其他更新

- 文献库首屏无须等整份译本对照总览加载；同一构建中的正文范围核对结果可复用缓存。
- Zotero 设置页重新整理了连接状态、分类、同步选项和结果明细；设置目录换用了更容易辨认的图标。
- 设置目录与内容区的滚动条改为鼠标停留时才显示；最大化后，设置目录末尾的选项也能完整显示。
- 主窗口改为首个页面加载完成后再显示，减少启动时一两秒的整窗底色（Windows 与 macOS）。

## 技术与架构

- 数据库升级到 **v8**，用于保存 Zotero 条目、附件和同步状态。新数据库无法由旧版软件打开。若需要保留退回旧版的可能，请先退出软件，再完整备份数据目录；设置中的「导出备份」不包含原文文件和索引库。
- 阅读器和前端页面按职责拆分，数据库查询集中到持久化层，后台任务的关闭流程也作了统一。这些调整方便后续维护；检索、阅读和页码定位的使用方式不变。
- 设置页的「译本对齐模型」和「托管 MinerU」两张卡片改由随包附带的 Vue 3 渲染（试点，运行时不联网），显示与操作不变；主页面体积约增加 13%。

## Bug 修复

- 修复 Zotero 大批量同步时，导入队列满后留下未完成条目，并将排队误报为解析失败的问题。
- 修复切换资料库位置后，MCP 组件仍可能读取旧文献库的问题。
- 修复书目信息中切换文献类型后，已编辑的书名、作者等字段被改回原值的问题。
- 修复不支持 VLM 的电脑上仍显示托管 MinerU 的 VLM 选项的问题。
- 修复 Windows 重新对齐及托管 MinerU 硬件检测时弹出终端窗口、本地 OCR 更新或对齐组件卸载时偶发的文件占用错误，以及设置页旧请求覆盖新任务状态的问题。
- 修复 Windows 主窗口边缘拉不动、没有缩放光标的问题；现在四条边和四个角都可拖动缩放。
- 修复 Windows 主窗口启动后，最小化按钮带着蓝色焦点框的问题。

## 下载

### Windows（64 位 Windows 10 / 11）

| 使用方式 | 下载文件 | SHA-256 |
| --- | --- | --- |
| 安装版（推荐） | **MEFinder-v0.5.7-windows-setup.exe** | `5bf3080113dfd6b7707b2b177a87c258fc57de4f1539a72b5c7b18ec25da1434` |
| 便携版 | **MEFinder-v0.5.7-windows-portable.zip** | `4c126ead57685251d97bb0cb168bd725f8180f86297464280731788737b44432` |

### macOS

| 使用方式 | 下载文件 | SHA-256 |
| --- | --- | --- |
| Apple Silicon DMG（推荐） | **MEFinder-v0.5.7-macos-arm64.dmg** | `1655ccef1b641ab8b33436bd63975e2537757a0e410c4d7621cafaa334c440c9` |
| Apple Silicon ZIP（备用） | **MEFinder-v0.5.7-macos-arm64.zip** | `7ca80c22ddfae786c8d085f9ce936d7aa903c346bc4a618e88faab93613ec915` |
| Intel（x86_64）DMG（推荐） | **MEFinder-v0.5.7-macos-x86_64.dmg** | `1e1605b03be794263a29eb23707674395c8961cb151a9c399075581aca5b021c` |
| Intel（x86_64）ZIP（备用） | **MEFinder-v0.5.7-macos-x86_64.zip** | `c3a86ea2aa3519cb9792342c0fb0cfad4bc8fe4b229770fa36a85e925dc41e26` |

- Apple Silicon 包要求 macOS 14 及以上；Intel 包要求 macOS 12 及以上。
- 每个发布文件都附带同名 `.sha256.txt` 校验文件；SHA-256 只能证明文件下载完整，不等同于代码签名。Windows 安装包未做数字签名；macOS 应用未经公证，首次打开可能需要在访达中右键应用选「打开」。
- Homebrew cask 在正式发布后自动同步。

## 构建验证

- Windows 安装版与便携版的构建脚本各自通过全量 `unittest`（2611 项，36 项按条件跳过）。
- macOS 双架构包经官方构建流程：arm64 直接构建，全量 2613 项通过（28 项按条件跳过）；x86_64 经 Rosetta 同源构建，全量 2613 项通过（33 项按条件跳过），反查主应用与 MCP 组件均为纯 x86_64、最低系统 macOS 12.0。严格签名校验、MCP 组件冒烟、ZIP 解包、DMG 挂载与复制校验通过。
- macOS 包于 2026-09-28 发布当天覆盖重传，补入启动整窗底色修复；Windows 包未变。
- 以上为自动化验证，不替代安装与升级的实机验收。

---

# 文献原句定位器 v0.5.4

> **2026-09-13：macOS 双架构包第四次重建（源码 `965a427`，各 2277 项测试通过），解析统计占比构成条与对齐模型状态判定修复入包；尚未正式发布本轮修订。**

迁移逻辑跳过运行中的 `runtime/webview-data` 缓存，避免文件锁定或缓存变化导致复制失败。下方 Windows 构建记录来自远端 `adb810f`，不代表已包含其后的 Mac 与本轮新增功能。

## Windows 下载（64 位 Windows 10 / 11）

| 使用方式 | 下载文件 | SHA-256 |
| --- | --- | --- |
| 安装版（推荐） | **MEFinder-v0.5.4-windows-setup.exe** | `06d12f965421b35e184444ce15f908c6dd36b7b910301a5f1ed4e67a25bafb81` |
| 绿色免安装版 | **MEFinder-v0.5.4-windows-portable.zip** | `8e28a2f9037d7ad44ede43e6de16befdbd276b70ab1aa6d24fad0273d6aacba0` |

两个发布文件都附带同名 `.sha256.txt` 校验文件。SHA-256 只能证明文件下载完整，不等同于代码签名。

## macOS arm64 本轮测试修订

2026-09-13 第四次重建（源码 `965a427`，合入 main 两个设置更新）：解析统计占比改 100% 构成条 + 图例（`ff9aca2`）、对齐模型以磁盘文件为准判状态并补「校验中」阶段（`d551a7d`）。arm64 2277 项 unittest 通过（22 skip）；x86_64 同源 Rosetta 构建，2277 项（27 skip）通过，反查纯 x86_64、最低系统 12.0。取代同日第三次重建四件套（`2288cc00…`/`d023f5f8…`/`372f4f6f…`/`cf7a99fa…`）。

| 本地测试文件 | SHA-256 |
|---|---|
| `MEFinder-v0.5.4-macos-arm64.dmg` | `e6012a0fface38cca4bfdc25487856d17cd3d8bb32b18fb5ef239c1debb2122b` |
| `MEFinder-v0.5.4-macos-arm64.zip` | `0012beb995a2f9da29bf20ebc2929e749405e2a8a534acef509126466aca60af` |
| `MEFinder-v0.5.4-macos-x86_64.dmg` | `f697671f9164dc552b018ceb797a800335183503ac498b0a7c639ba13343878e` |
| `MEFinder-v0.5.4-macos-x86_64.zip` | `e9a176265fe607b852de2e23c69d965f59a6d657b8dbca8867cb2f10df3c882d` |

2026-09-13 第三次重建（源码 `c71d308`）：新增设置页讨论稿定稿系列（阅读与检索去重复与文案统一、滑杆自绘与已选区间填充、MinerU 账号与其他解析 API 行式布局、解析统计「占比」列与条形、数据备份「上次导出」、界面文案句末去句号）、对齐模型可删除（替代「管理本地文件」）、MCP sidecar `_MEI` 临时目录清扫移植与 macOS 活实例锁保护。2275 项 unittest 通过（22 skip），Ruff、Node、严格签名、MCP 冒烟与 ZIP/DMG 校验通过；取代同日第二次重建（`bf371e27…`/`f372872e…`）。

2026-09-13 第二次重建（源码 `005ab65`）：新增组件运行时位置修复——切换 OneDrive/同步书库后，本地 OCR 与对齐模型统一使用本机稳定目录，复用已下载组件，不再误报未安装；并包含设置界面五主题（自绘下拉、行式布局、MinerU 账号状态与本地 OCR 六态如实呈现）、macOS 外观模式卡塌陷修复、对齐期间搜索保持可用（503 修复）。2229 项 unittest 通过（22 skip），Ruff、Node、严格签名、MCP 冒烟与 ZIP/DMG 校验通过。

本节为本地候选，不表示已上传或发布；Windows 上方旧产物未包含这些新增功能。

## 升级建议

- **从 v0.5.3 升级**: 强烈推荐，修复数据迁移功能
- **从 v0.5.2 及更早版本升级**: 推荐，获得作品组、语义对齐等新功能

详细说明见 [release-notes-0.5.4.md](release-notes-0.5.4.md)。

---

# 文献原句定位器 v0.5.2

> 这个版本主要做了一件事：让译本对照更靠谱。自动对齐偶尔会把字面相同、含义不同的段落错当成对应译文，这次在生成对照的前后加了几道质量把关，把这类错配拦下来。默认对齐模型仍是 MiniLM；E5 模型还在实验阶段，不作为默认。

## 译本对齐

- 设置里的相关入口统一叫“译本对齐”，模型选择、下载提示和报错信息都用同一个名字，不再几个叫法混用。
- 下载对齐模型（MiniLM 或 E5 Large）时会显示已下载大小、总大小和百分比；中途断开再下，会接着上次的进度继续。

### 三道新的质量把关（本次重新发布的重点）

对齐的核心算法没有改动，只是在结果生成前后加了检查，结构锚点不受影响：

- **同一个词、不同的意思**：原文和译文里字面相同但含义不同的词，以前可能被当成锚点、把不相干的段落连在一起；现在相似度不够的这类锚点会被直接丢弃。
- **每章重新编号的脚注**：有些书每章注释都从 1 重新数，纯数字编号以前会被误认成对应点；现在小于 100 的裸数字不再用作锚点，跨度明显不合理的锚点也会被拒收。
- **信息量太低的段落**：整段对照如果只靠没什么内容的段落撑着（比如只有 ①②③ 圈号的脚注块），会降级处理，不再当成可靠对应；正文里正常的 `$^{②}$` 上标引用不受影响。

需要注意：升级到本版后，以前生成过的对照会失效，要重新生成一次。模型不用重新下载，已算好的向量缓存会复用，重新生成只是花点时间。

### 对齐质量，如实汇报

- 从全部文献里随机抽了 100 条对照结果人工核对（抽样固定、可以复现）：60 条完全正确、29 条基本对应、错配约 11%（统计误差范围约 6%–19%）。以前出过问题的两个案例——《消费社会》的同词异义错配、《战斗美少女》的跨章注号错配——重新生成后都确认消失。
- 还有没解决的已知问题，如实列出：① 长段落密集的地方，约一成的链接会偏到相邻段落，后续在 #18 跟进；② 《战斗美少女》(R9) 可用锚点太少，对照覆盖率偏低，后续在 #17 跟进。

## Windows 下载（64 位 Windows 10 / 11）

| 使用方式 | 下载文件 | SHA-256 |
| --- | --- | --- |
| 安装版（推荐） | **MEFinder-v0.5.2-windows-setup.exe** | `82984616b2bfd4a3e522fe5cdf5a892416e4a00036377345362808b1ce695167` |
| 绿色免安装版 | **MEFinder-v0.5.2-windows-portable.zip** | `b9bced7faa2a64f8edc8ec714cd7b098bf525c160711699505cb1326e4c1c401` |

两个发布文件都附带同名 `.sha256.txt` 校验文件。SHA-256 只能证明文件下载完整，不等同于代码签名。

## macOS Apple Silicon 下载

| 使用方式 | 下载文件 | SHA-256 |
| --- | --- | --- |
| DMG（推荐） | **MEFinder-v0.5.2-macos-arm64.dmg** | `64d15638401983beac512f8c5896c3046c240c24c178ec7193c0993fc23337c3` |
| ZIP（备用） | **MEFinder-v0.5.2-macos-arm64.zip** | `6b09cecb6a1f3ffa4a3b00ed7d2405d07e7ab9e027c853b6522163d76c194b86` |

macOS 包目前为 ad-hoc 签名、尚未公证；首次打开可能需要在访达里右键应用选“打开”。构建时 1990 项测试全部通过，应用和内置 MCP 组件均确认为 arm64 原生。

## macOS Intel（x86_64）下载

| 使用方式 | 下载文件 | SHA-256 |
| --- | --- | --- |
| DMG（推荐） | **MEFinder-v0.5.2-macos-x86_64.dmg** | 待补充 |
| ZIP（备用） | **MEFinder-v0.5.2-macos-x86_64.zip** | 待补充 |

适用于 macOS 12 或更高版本，签名情况与 arm64 包相同（ad-hoc 签名、尚未公证）。

> 发布前待办：x86_64 包尚未构建上传。在 Intel / Rosetta 环境完成构建后，把上表两个「待补充」换成实际 SHA-256，并连同安装包和同名 `.sha256.txt` 校验文件一起上传。

## 作品组管理 / 对照阅读器

- “管理作品组”弹窗重做：成员格式标识更清楚，打开时会自动刷新到最新状态。
- 双栏对照阅读器：头部改成两行布局，版本选择换成真正的下拉框；默认按流式排版阅读，想保留原书断行的可以切回“复刻断行”。

---

# 文献原句定位器 v0.5.1

> 本版本扩展了 MCP 文献核对能力，新增通用自托管模型解析选项，并改进结构化阅读器、作品组操作和内部架构边界。Windows 安装版与绿色版已在本机完成独立构建验证。

## MCP 文献核对

- 新增 `find_parallel_passages` Agent 校准模式：输入一句中文或任一版本文本，以已有对齐为中心召回英文、原文或其他译本的多个附近候选、定位和前后文；Agent 依据跨语言语义与上下文重新判断，不能唯一确定时返回歧义或证据不足。可按目标语言或具体版本收窄，不联网、不现场翻译，也不写回对齐结果。
- 新增 `verify_quotes` 与 `diff_quote`：前者批量核对引文并返回可追溯证据，后者比较引文与原文差异，避免仅凭模糊命中判断真伪。
- 新增 `read_bibliographic_pages` 与 `read_bibliographic_metadata`：可以按书目页读取正文，并提取文献题名、作者、出版信息等书目元数据。
- 新增 `search_passages` 相关性检索工具，在保留原有精确定位工具的同时，提供面向主题和问题的段落召回。
- MCP v1 工具契约更新到 0.5.0；Windows 安装版和绿色版继续内置独立 `MEFinderMCP.exe`，不要求另装 Python。

## 解析、阅读与文献库

- 新增通用自托管模型解析选项，可配置兼容 OpenAI 接口的服务地址和模型；本地无鉴权服务允许留空 API Key。
- 结构化阅读器新增页眉页脚显示切换，并完善阅读器样式与状态恢复。
- 文献导入后可以直接加入已有作品组，减少回到文献库重新勾选和分组的步骤；同时整理文献库菜单和交互细节。

## 架构与发布门禁

- Windows、macOS 四个构建入口统一改为运行完整 `tests/`，新增测试不会再因手工模块名单漏出发布门禁。
- 拆分 Web 应用装配、数据库备份与索引身份检查职责，持久化迁移不再向上依赖领域模块；新增 push/PR 持续集成与依赖边界守卫。
- 收敛六个主要前端脚本的全局作用域，仅暴露界面实际调用的公共入口。

## Windows 下载

适用于 64 位 Windows 10 / Windows 11。

| 使用方式 | 下载文件 |
| --- | --- |
| 安装版（推荐） | **MEFinder-v0.5.0-windows-setup.exe** |
| 绿色免安装版 | **MEFinder-v0.5.0-windows-portable.zip** |

- 安装版支持从 v0.4.9 覆盖升级并保留用户文献、索引和设置；对应托管升级门禁已更新为 v0.4.9 → v0.5.0，尚待在 GitHub Actions 手工执行。
- 绿色版需完整解压后运行，包内包含使用说明、许可证、空索引和独立 MCP sidecar。
- 两个发布文件均附带同名 `.sha256.txt` 校验文件，尚未做商业代码签名。

## Windows 构建验证

- Python 3.12.13 / SQLite 3.53.1 / PyInstaller 6.21.0；安装版与绿色版构建入口各自运行 1897 项测试，结果均为通过、1 项按条件跳过。
- JavaScript 语法、Windows 版本资源、FTS5 trigram 空索引、发布包数据边界、许可证材料和打包后的 MCP STDIO 冒烟均通过。
- Inno Setup 7.0.2 安装包：139,760,408 字节；SHA-256：`bb2496a9b4d6ee7d8fb413845304a49121721c3ad81104532c094dfbb09f390b`。
- 绿色版 ZIP：163,195,600 字节；SHA-256：`8d8ed39f67a1cdb48b356dad1c1bff3206755a9f042be54f1e7cd0e04551d378`。

---

# 文献原句定位器 v0.4.9

> 本版本新增译本对照功能：同一作品的原文、译本和不同版本可以自动对齐，在双栏中对照阅读并定位对应文字。支持 PDF 和 EPUB 格式，对齐全部在本地计算，文献内容不上传云端。EPUB 现在可以直接导入；已解析的 PDF 也可以导出为 EPUB，导出时会恢复有明确依据的脚注和跨页文字归属。

v0.4.8 未单独发布，本次更新覆盖 v0.4.7 以来的全部改动。

## 译本对照：两版本自动对齐与跨版本定位

- 在同一作品组中选两个版本，点击「生成对照」即可自动对齐。支持 PDF 与 EPUB 任意组合，不必先指定基准版本。
- 对齐结合跨语言语义和章节结构，支持一句对应多句等情况。单版附加内容和低置信度对应会分别统计，不会把不可靠的关系当作确定译文。
- 双栏对照阅读：滚动左栏时，右栏自动跟随定位并高亮对应文字；也可以关闭「自动跟随」，单独翻阅右栏。
- 在结构化阅读器中选中文字，或从检索命中处打开阅读器后，可以定位到另一版本的对应位置。两个非基准版本若已分别与同一基准版本完成对齐，也可以经基准版本间接定位。
- 使用本地跨语言语义模型，首次使用时按需联网下载；计算过程不调用云端推理接口，不上传文献内容。已完成且未失效的对齐结果、可复用的文本向量会保存在本机，以减少重复计算。

> 当前一次只能对照两个版本，不提供三栏对照或自动跨语言全文检索。自动对齐用于辅助定位，不能代替对原文和译文的核对。

### 建立作品组并生成对照

1. 在文献库勾选同一作品的不同版本：列表视图勾选文献前的复选框，卡片视图勾选卡片右上角的复选框。
2. 点击底部「设置作品组」，输入作品组标题并点击「新建」，再点击该组的「加入所选」。已有作品组可直接点击「加入所选」，不必退出弹窗。
3. 在该组的「生成双栏对照」区域选择两个版本，点击「生成对照」。

## EPUB 导入

- 新增 EPUB 2/3 本地导入，按书内阅读顺序提取正文和题录。整个流程不调用 OCR、MinerU 或视觉模型，不消耗云端解析额度。
- 页码处理遵循出版方提供的信息：支持 EPUB 3 Navigation Document、EPUB 2 NCX page-list 以及正文中的 `pagebreak` 标记。没有正式页码的 EPUB 仍可检索和阅读，但不会用阅读器动态页数冒充引用页码。
- EPUB 已接入文件选择、目录扫描、文献库与检索筛选、结构化阅读、引文和完整索引重建。

## 单书 EPUB 导出

- 已解析的 PDF 可以直接导出为 EPUB 3 电子书，保留可确认的章节目录层级，便于在阅读器中跳转。
- EPUB 与 Markdown 共用正文规范化、页面清理和脚注恢复逻辑，各自按格式生成目录、页码锚点和注释链接。

## EPUB / Markdown 导出：脚注恢复与跨页重建

将已解析的 PDF 导出为 EPUB 或 Markdown 时，两种格式共用以下处理。

- 新增脚注恢复，识别圈号、方括号编号及 MinerU 的 `$^{①}$` 上标写法。仅自动配对在同一物理页内唯一、阅读顺序明确的引用与注释；遇到重复标记、缺号、续注及来源不明确的内容时保留原文，不猜测裸数字或 OCR 错号。
- 已匹配的注释移至章末并按章编号；没有可信章节边界时则整篇连续编号。EPUB 提供注释链接和返回链接，能否弹窗取决于阅读器；Markdown 使用唯一脚注标识符，显示编号由阅读器决定。
- 跨页重建修正解析器把相邻两页文字合并到同一块的情况：当 MinerU 版面缓存证据完整时，将文字拆回对应页面，再按原有规则配对脚注。三页及以上合并、跨页注释正文或证据不足的内容保持原样。
- 重建过程逐字符校验拆分前后的解析文本，检测遗漏、重复和顺序变化；校验失败即停止导出。这项校验不代表 OCR 本身没有识别错误。
- 默认保留已知印刷页的隐藏页码锚点；没有印刷页时不以 PDF 物理页冒充。界面导出默认清理可见页码和可识别的重复页眉页脚；清理前会保护注释和引用标记，避免重复文献与「同上」被误删。
- 改进连续多页目录和可信标题的识别，避免重复页眉被当成章节；修复跨篇、跨部时上一章脚注输出过晚，以及标题被解析到首段之后时的导出顺序问题。
- 上述处理不回写索引正文或页码映射，也不会重新 OCR。导出响应附带脚注与重建报告，记录匹配、保留及未解决原因，便于复核。

> 暂不自动合并跨页续注、拆解同一块内的多条注释或纠正 OCR 错号。少量带标点变体的页眉仍可能残留，导出后建议抽查。技术边界见[脚注导出说明](https://github.com/sabercomo/MEFinder/blob/5cbf501/docs/FOOTNOTE_EXPORT.md)。

## 备份与对齐数据

- 轻量备份升级到 v3，在作品组信息之外保存可重新生成对齐的记录，继续兼容 v1/v2 备份。恢复备份或完整重建索引时，可重新生成适用的对齐关系。
- 文献重新解析、退出作品组或更换基准版本时，会清除相关的失效对齐，避免用旧位置定位新文本；对齐数据不改写原文，删除作品组不会删除文献。
- 轻量备份不包含原始文献、大型索引和模型文件；迁移设备时仍需另行保存原始文献，重新生成对齐时需要本地模型。

## 修复与其他改进

- 修复现代横排文献可能被误送入 NDL 古典籍 OCR-Lite 的问题。
- 重新导入同一份 PDF 或更换解析方式时，按完整文件指纹识别已有文献，保留原文献标识、已编辑题录和页码校准配置；重新解析后，旧对齐仍会按规则失效。
- 调整作品组的版本选择、生成对照入口和文献库界面细节，统一设置页文案、品牌名与标点。
- 合入原计划用于 v0.4.8 的内部架构整理，明确应用装配、HTTP、持久化和前端状态的边界，保持既有接口兼容。

## 下载

### Windows

适用于 64 位 Windows 10 / Windows 11。

| 使用方式 | 下载文件 |
| --- | --- |
| 安装版（推荐） | **MEFinder-v0.4.9-windows-setup.exe** |
| 绿色免安装版 | **MEFinder-v0.4.9-windows-portable.zip** |

- 安装版支持应用内检查更新；程序与用户文献、索引和设置分开保存，覆盖安装不会删除用户数据。
- 绿色版需完整解压后双击「文献原句定位器.exe」运行；包内 README.txt 包含 SHA-256 核验方法和常见问题说明。
- 每个文件均附带同名 `.sha256.txt` 校验文件。

> Windows 包尚未做商业代码签名，首次下载或启动可能被 SmartScreen / Defender 提示。请核对 SHA-256 后再运行，不要关闭系统防护。

## 构建验证

- Windows Python 3.12.13 全量回归：1866 项通过，1 项跳过。
- 安装版 1350 项、绿色版 1292 项构建测试通过；本次重新打包已包含作品组菜单入口精简。
- 已校验 ZIP 完整性、空索引和发布包数据边界；确认包含新功能模块及本地推理依赖，不包含文献、个人配置或模型权重。
- 打包后的 MCP 已通过真实 STDIO 冒烟测试；绿色版重新解压到另一目录后，不指定数据根也能完成初始化、工具发现和文献列表调用。
- 以上为自动化验证，不替代安装、覆盖升级和卸载的实机验收。
- `MEFinder-v0.4.9-windows-portable.zip` SHA-256：`bcead2a9b53e415f7230cd17c28ee08ad0a74c9e8438fa7db032d3386866afd6`
- `MEFinder-v0.4.9-windows-setup.exe` SHA-256：`b05773ff7dbb0449237206c834ccb851c27213341623e1161ca04ce1d0843eff`

**完整变更**：[v0.4.7 → v0.4.9](https://github.com/sabercomo/MEFinder/compare/v0.4.7...v0.4.9)

---

# 文献原句定位器 v0.4.8

> 本节为开发阶段记录，未单独发布，已合入 v0.4.9。

## 架构边界收口

- 将本地 Web 应用拆成应用装配、HTTP 传输和静态资源装配三个边界；`web.py` 保留协调器、控制器与运行时构造及既有兼容入口，HTTP 模块负责请求校验、路由分派、响应序列化和源文件流式传输；
- HTTP 传输层通过显式上下文接收应用服务和边界异常，不再直接导入数据库、解析器或本地组件实现；现有 HTTP 路径、请求格式和响应格式保持不变；
- 新增只读 SQLite repository，把文献首页、最近导入记录和语言样本查询移出 application service；`DocumentQueryService` 不再包含 SQL 或连接生命周期；
- 将 SQLite schema、连接策略和 v3 增量迁移登记移入 persistence；迁移在单一事务中执行，失败会回滚 DDL 与 `user_version`；
- 保留现有 `ParserProvider`，为本地 OCR 与托管 MinerU 冻结 `ManagedComponent` 生命周期契约，并让导入与组件进度共同输出稳定的 `TaskEvent`；
- 搜索、文献库、解析器、设置与导入队列的核心前端状态迁入五个领域 Store，交互行为保持不变；
- 新增 HTTP API 方法—路径契约和组件诊断接口；导入状态与组件条目以新增字段形式携带统一任务事件；
- 新增可执行的架构、迁移回滚和契约门禁，并继续运行原有的解析失败、磁盘替换失败、恢复失败、取消竞态和中断下载测试。

本版不改变 SQLite v3 表结构、MCP v1 契约、解析策略或前端交互；HTTP 仅增加兼容字段和诊断路由。

---

# 文献原句定位器 v0.4.7

## 外观与主题

- 新增可扩展主题引擎，支持跟随系统、浅色、深色三种外观模式，并分别记住浅色与深色主题；
- 内置主题统一改用语义色彩变量，支持自定义主题的导入、导出与即时预览；
- 修复主题偏好保存失败时没有任何提示的问题，服务端拒绝保存或网络异常现在会显示错误；
- 分离按钮操作色与正文命中高亮色，为内置和自定义主题分别保存高亮配置，并修复 Windows 深色窗口的白色边框。

## 作品组与多版本文献

- 新增作品组，可把同一作品的原文、译本或不同版本归到一起，并为成员设置版本名称和基准版本；
- 文献库和全文检索都可按作品组限定范围，统计、类型和语言计数会随作品组范围更新；
- 删除文献时会在同一数据库事务中解除作品组成员关系，删除基准版本时同步清空基准指针，不再留下悬空记录；
- 兼容曾使用实验版作品组字段的旧索引，首次升级会把已有成员关系迁入正式成员表；
- 修复作品组删除后检索页仍保留失效范围，以及服务端 404 被显示为“未找到结果”的问题。

## 本地 OCR

- 新增 NDLOCR-Lite 1.2.3 与 NDL古典籍OCR-Lite 1.4.3 的本地组件接入；两个组件使用独立 Python 环境，并在设置页分别配置、测试和启用；
- MEFinder 统一把 PDF 渲染为页图后交给 OCR，不向两个 runner 传 PDF，也不会生成 `_text.pdf` 派生副本；
- 非原生文本 PDF 在已启用组件时优先走本地 OCR，显式选择 MinerU 或其他视觉 API 时仍尊重用户选择；本地结构解析失败后沿用既有解析回退策略；
- 复用大文档任务 ledger，支持物理分片、逐页进度、取消、断点恢复与完整页覆盖校验；只有整本验证通过且至少识别出文字时才原子写入索引 attachment；
- 规范化四点 polygon、几何竖排方向和空白页，索引及解析统计保存稳定的 `ndlocr-lite` / `ndlkotenocr-lite` parser ID。

## 备份、导入与发布

- 轻量备份格式升级到 v2，新增作品组 JSON 快照但仍不打包大型 SQLite 索引；恢复时会在索引重建后恢复作品组、成员顺序和基准版本，缺失文献不会形成悬空关系；
- 继续兼容 v1 备份；恢复旧备份时保留当前作品组，不会误清空用户数据；
- PDF 导入会记住用户选择的解析方式；
- 应用版本、Windows 安装版、绿色版说明和 v0.4.5 → v0.4.7 覆盖升级门禁统一到 0.4.7。

本版不捆绑第三方 OCR 运行时、模型权重或自动下载器；本地 OCR 需自行准备上游 CLI 环境。自动翻译对齐和双栏对照阅读仍未包含。

---

# 文献原句定位器 v0.4.4

## MCP 文献核对：第一阶段

- 冻结 MCP v1 的三个只读工具：列出文献、定位原句和读取文献窗口；
- 固定输入/输出 schema、安全标注、页码术语、初始化 instructions 和错误码；
- 新增不依赖个人文献库的公共合成夹具，覆盖 PDF、Word、已校准页码、未校准页码和无结果；
- 新增现有搜索引擎与结构化阅读器的机器可读基线测试，为后续服务层和 STDIO MCP Server 提供回归标准；
- 本阶段不加入 MCP 运行时依赖，不改变搜索算法、页码算法、数据库 schema 或现有 HTTP 契约。

## MCP 文献核对：第二阶段

- 新增独立的运行时路径解析模块，统一源码版、Windows 安装版、Windows 绿色版和 macOS 应用的数据根规则；
- 桌面入口改为复用同一解析模块，保留既有初始化、迁移、WebView 数据和配置文件行为；
- 新增 `LiteratureVerificationService` 最小应用层接缝，每次使用时重新解析当前索引位置，不缓存数据根、搜索引擎或 SQLite 连接；
- 路径解析导入链不再提前加载 SQLite，服务层可以在不导入桌面、HTTP 或数据库运行时的情况下独立构造。

## MCP 文献核对：第三阶段

- 实现 `list_documents`、`locate_quote` 和 `read_document_window` 三个只读核对用例，统一复用现有目录、搜索和结构化阅读能力；
- 增加严格按 MCP v1 契约裁剪的结果对象，只返回稳定文献 ID、原文证据、阅读游标、物理页和引用页状态，不返回 HTML、绝对路径或内部页哈希；
- 为搜索与结构化阅读结果补充可直接消费的引用页字段，Word 已验证页码不再依赖解析展示字符串，PDF 未校准物理页继续明确标为 `uncalibrated`；
- 每次检索重新解析当前索引并在调用结束后关闭搜索引擎；无结果返回成功的空集合，指定文献不存在继续作为错误处理；
- 新增服务层契约测试，覆盖文献筛选、多候选确定性、PDF 已校准/未校准页、Word 已验证页、字段裁剪、输入边界及异常时资源释放；本阶段仍不引入 MCP SDK 或 STDIO Server。

## MCP 文献核对：第四阶段

- 锁定 Python `mcp==2.0.0`，新增 `python -m src.me_finder.mcp_server` 源码模式 STDIO Server，并支持 `--runtime-root` 测试覆盖；
- 注册 MCP v1 的三个只读工具，初始化返回稳定的 `mefinder` 名称、0.4.4 版本和跨工具 instructions，工具列表保留冻结的标题、描述、输入 schema、输出 schema 与安全标注；
- 成功调用同时返回简短文本和精简 `structuredContent`；已知故障映射为冻结错误码，未知异常写入 STDERR 并返回不泄露内部细节的 `internal_error`；
- 将合同根级公共 `$defs` 按依赖附入各工具对外输出 schema，使 `tools/list` 中的 schema 可独立解析和校验；
- 在 SDK 文件描述符隔离之外增加 Python 标准输出重定向，防止处理器缓冲输出在退出时污染 STDIO 协议帧；
- 新增 SDK 客户端协议测试，覆盖 `initialize`、`tools/list`、三种 `tools/call`、缺少索引仍可初始化、错误区分、启动耗时、正常退出和 STDOUT 隔离；本阶段尚不修改 Codex 配置或构建 sidecar。

## MCP 文献核对：第五阶段

- 建立公共合成质量矩阵，覆盖精确、空格、标点、NFKC、少量错字、重复候选、PDF 跨页、双开页左右侧、已校准/未校准页码、Word、来源限定、无结果及索引故障；
- 修复模糊搜索内部术语 `ngram_fuzzy` 泄漏到 MCP 输出的问题，适配层现在稳定返回契约规定的 `fuzzy`；
- 验证搜索候选可通过稳定来源 ID 和阅读游标追溯到对应 PDF 页或 Word 段落，未校准页码继续只返回物理位置；
- `tools/list` 只为每个输出 schema 附加实际引用的 `$defs` 及其传递依赖，模型可见工具上下文由 16,744 字节降至 9,215 字节，三个 schema 仍可独立校验；
- 记录三个代表性工作流的调用次数和结果体积，并将 instructions、工具元数据及结果体积冻结为自动回归基线；
- 本阶段不新增工具或字段，也不修改搜索与页码算法；真实 Codex 配置和自然语言端到端验收进入下一阶段。

## MCP 文献核对：第六阶段

- 新增源码模式 Codex 接入指南，覆盖独立虚拟环境、`codex mcp add`、`config.toml`、桌面端/IDE 设置、`codex mcp list`、`/mcp`、禁用和移除；
- 明确 0.4.4 当前只开放源码预览，Windows 安装版、绿色版和 macOS 包内 sidecar 路径仍属于下一打包阶段，不把桌面主程序误写成 MCP 命令；
- 明确隐私边界：MCP Server 本身不联网且只读，但返回给 Codex 的命中原文和上下文会进入 Codex 对话及模型上下文；
- 使用不加载用户配置、不持久化会话的一次性 Codex 配置完成真实自然语言验收，已校准页、未校准物理页、重复候选、模糊命中和无结果均按约束表述；
- 在 MEFinder Web 服务关闭与开启两种状态下核对同一合成索引，调用结束后无残留 MCP/Web 进程或数据库句柄；
- 从空白虚拟环境安装 `mcp==2.0.0` 并通过 initialize、tools/list 和三工具协议测试；新增文档契约测试，防止配置、健康检查、隐私或可逆移除说明回退。

## MCP 文献核对：第七阶段

- 新增独立 onefile `MEFinderMCP` sidecar：Windows 安装版与绿色版固定放在发布目录根部，macOS 固定放在 `MEFinder.app/Contents/MacOS/MEFinderMCP`；桌面主程序继续保持原有 onedir/.app 架构；
- Windows 构建脚本不再假设发布目录只有一个 exe，安装器通配 payload 自动包含 sidecar，绿色版 `portable.flag` 同时控制桌面程序和 sidecar 的包内数据根；
- macOS 构建在未签名应用、签名应用、ZIP 解包、DMG 挂载和 DMG 复制五个位置建立真实 MCP STDIO 会话，并严格验证 sidecar 与外层应用签名；
- 新增按 Windows/macOS 拆分的 Codex、Claude Code、WorkBuddy 发布包接入教程；三类发布路径、覆盖升级、绿色版移动和卸载后的显式命令不存在行为仍保留在 Codex 高级指南中，MEFinder 不静默修改任何客户端配置；
- 增补 MCP SDK 及其运行时依赖的许可证归属材料。macOS arm64 实物发布链已通过；Windows 与 macOS Intel 产物仍需对应系统/架构的发布实机复验。

## MCP 文献核对：第八阶段

- 新增跨进程并发测试：保持 MCP Server 运行时完成索引原子替换，下一次调用读取新快照；模拟 Windows 文件占用重试，确认短连接释放后替换成功；数据迁移在原子切换指针前后均可读取一致索引；
- 发布构建强制运行 MCP 契约、协议、质量、文档、打包和并发测试；新增禁用、移除、绿色版移动与卸载后清理说明；
- 完整发布仍以 Windows 安装/覆盖升级/卸载、Windows 绿色版移动及 macOS Developer ID/notarization 实机记录为准，不用当前 macOS ad-hoc 结果替代其他平台结论。

## MCP 写能力决策

- 0.4.4 不开放写工具。现有导入队列和 mutation gate 只协调桌面进程内线程，不能安全协调独立 MCP 进程；直接套壳会产生重复任务、桌面缓存过期和索引替换竞态；
- `import_document`、`get_import_status`、`save_bibliographic_metadata` 与 `apply_page_calibration` 保留为后续候选，必须先建立跨进程持久任务/互斥协议、明确审批与幂等边界，再逐项进入新契约版本。

---

# 文献原句定位器 v0.3.9

> 本条目以 v0.3.8 为基线。

## 前端架构重构

- 将原单体 `app.js` 按状态、纯逻辑、应用壳层、搜索、提示、文献库、书目、页码校准、设置、视觉接口、导入和初始化拆为 12 个按序装配的模块；
- 将原单体 `app.css` 按主题、基础壳层、搜索、设置、文献库、导入、页码校准和弹窗提示拆为 8 个样式模块；
- `web.py` 统一按文件名顺序装配前端资源，并保留单文件兼容回退，避免桌面端与源码端加载路径分叉；
- 持续把不依赖 DOM、网络和模块状态的计算及 HTML 字符串构造移入 `06-pure.js`，由 Node 独立执行纯逻辑回归；
- 新增前端装配顺序、重复定义、内联处理器完整性和最终 HTML 指纹门禁，防止拆分或继续抽取时发生静默漂移。

## v0.3.8 增量整合

- 将大文件 start/chunk/finish/cancel 上传流程移植到模块化 `80-import.js`，保留 4 MB 客户端分块、8 MB 后端单块上限、600 MB 单文件上限、取消清理和真实读取进度；
- 将上传前尚未确定解析类型的队列步骤补入纯逻辑层，避免界面在分块完成前误显示“本地解析”；
- macOS、Windows 开发包、绿色版和安装版构建门禁同时覆盖分块上传与前端纯逻辑测试。

---

# 文献原句定位器 v0.3.8

> 本条目以 v0.3.7 为基线。

## 更新内容（相对 v0.3.7 新增）

### 繁体竖排古籍页码识别

- 新增中文页码识别：支持 `七四`、`二三四` 等逐位中文数字，以及 `二百三十四` 等传统中文数词，繁简写法（十/拾、百/佰、千/仟）通用；
- 自动识别单双页交替出现于左右外侧下方的竖排页码，并能合并被 OCR 拆成多个单字块的同一个页码；
- 新增竖排目录页识别：`目录`／`目錄` 独立成行时判为前言辅文，不计入正文页码序列；
- 页码候选继续使用跨页连续序列和高置信度门槛校验，不以单页 OCR 结果直接生成引用页码；
- PDF 自带页码标签、数字书签和既有横排页边数字路径保持优先兼容，普通横排文献的识别行为不变。

### 大文件导入

- 导入改为分块上传：浏览器端按 4 MB 分块读取并逐块提交，单文件上限 600 MB，导入过程显示实际读取进度百分比；
- 分块先落到私有暂存目录校验完整再原子移入文献库，中断或取消不会留下半个文档；
- 中途取消会通知后端清理暂存文件，残留的未完成上传超过 6 小时自动回收。

## Bug 修复（相对 v0.3.7）

### 页码映射

- 修复 MinerU 结构化结果采用 1000×1000 归一化坐标、而 PDF 保留物理尺寸时，页边区域判断失准导致页码漏识别的问题；改用解析器元数据判定坐标系，不再靠坐标数值大小猜测；
- 修复连续编号古籍存在缺页或重复扫描、页码偏移中途变化时，晚段偏移被错误反推覆盖全书的问题；现按局部可靠序列分段映射；
- 修复 OCR 页码序列跨目录页向前反推的问题：装订本在此处常有缺叶或重复叶，偏移不可信，不再越过目录页外推；
- 修复少量离群候选干扰主体偏移判断的问题，以反复出现的主导偏移为准；
- 修复 `无序`、`秩序`、`顺序`、`次序`、`工序` 等词被误认为「序」类前言标记的问题。

### 图书联网补全

- 修复中文图书撞进西文目录时返回极低匹配度候选（如仅凭「候选自带 ISBN」得 0.03 分）的问题；匹配分低于 0.1 的候选视同该源未命中，继续尝试下一个数据源；
- 所有数据源均无达标候选时如实返回「未找到」，不再把噪声候选当结果给出。

---

# 文献原句定位器 v0.3.7

## v0.3.7 更新内容

- 文集、全集、选集统一按丛书题名分类，不再按卷次误标为专著、手稿选编、书信集或混合；
- 个人文集、全集、选集从题名推定个人作者（如费尔巴哈、鲁迅、毛泽东、列宁、黑格尔、杜威），马克思恩格斯文集/全集/选集继续使用既有双作者特例；
- 已有作者、主编或编委会责任说明优先于题名推定；主题性文集不再把主题词误认成作者，明确无责任者或责任情况不明时允许从题名起首生成 GB/T 引文；
- 引文格式首次启动仍默认启用中文脚注与 GB/T 7714；用户启用的格式以及结果详情中当前选中的格式均跨重启保留；
- 修复 Windows 与 macOS 共用的引文格式偏好加载问题。

---

# 文献原句定位器 v0.3.6

> 本条目以最新公开版 v0.3.2 为基线，汇总 v0.3.6 新增功能与 Bug 修复。

## 更新内容（相对 v0.3.2 新增）

### 中文与外文书目补全

- 中文期刊支持知网题名/DOI 查询、候选匹配和完整题录补全；知网不可用时可直接粘贴“引用”文字补刊名、年卷期、页码、DOI 与 ISSN；
- 外文期刊使用 Crossref；外文图书按 Open Library → K10plus 图书馆目录 → 美国国会图书馆(LoC) 的顺序多源联网查询，Google Books 仅作最后兜底，中文图书继续使用本地 CIP；
- 新增“文献默认语言”（中文/外文）设置：切换后语言筛选条按主语言排在前，仅影响文献库的语言分类与展示，不改变联网数据源的选择（中文期刊始终查知网）；
- 批量联网补全按文献类型和语言自动分源；自动匹配阈值可在“书目补全”设置中调节（默认 90%），唯一候选匹配分达到或超过阈值才自动采用，低于阈值只弹出候选交人工确认；
- 联网结果只补空字段，不静默覆盖人工维护内容，并保存逐字段来源依据。

### 引文格式

- 新增 Chicago Notes-Bibliography、APA 7 和 MLA 9，与中文脚注、GB/T 7714 共同使用；
- 设置页新增“引文格式”，可决定详情下拉中显示哪些格式；默认只启用中文脚注和 GB/T 7714；
- APA/MLA 覆盖期刊、图书、译著、析出文献和学位论文，DOI 统一输出为规范链接。

### PDF 页码与文献库

- 学位论文成为独立文献类型，可从封面识别作者、篇名、学校和年份，并生成 `[D]` 引文；
- 新增双开页自动识别和左右逻辑页定位，支持左→右、右→左、中缝调整及保守置信度判断，不影响普通单页 PDF；
- 文献库顶部简化为“PDF 总数 / 页码已校准 / 页码待处理 / 书目待补全”，灰色未检测状态只在列表内保留；
- 检索详情操作栏恢复为全部展开布局，匹配度只保留在结果列表，正文可直接框选复制；
- 外观面板和主题卡片充分利用宽窗口，双开页校准采用行下整宽展开面板，方向、中缝和左右引用页实时联动。

## Bug 修复（相对 v0.3.2）

### 知网与题录可靠性

- 修复知网 DOI 查询返回默认期刊列表时，第二次查询出现大量无关候选的问题；DOI 必须由详情精确核验，必要时自动回退篇名查询；
- 修复期号 `9` 与 `09` 被误判为冲突，以及 `(5)53-61`、`66-81+125` 等页码格式解析问题；
- 修复期刊论文在刊名缺失时被误套用图书完整性规则的问题。

### 外文图书联网补全

- 修复外文著作因图书源仅依赖 Google Books、而 Google 在部分网络（如中国大陆无代理）不可达，导致联网补全报“网络不好/超时”、搜不到书的问题；现按 Open Library → K10plus → LoC → Google Books 顺序查询，可达源优先，各源独立降级；
- 各源均能触及但都无匹配时返回“未找到”，与“网络不可达”明确区分，不再把查不到误报成网络错误。

### 检索结果

- 修复快速连续检索时，较慢的旧请求返回后覆盖较新一次检索结果的竞态问题；
- 修复结果摘要按长度截断时丢失关键词高亮 `<mark>` 标签的问题。

### Windows 与界面

- 修复 Windows 构建后本地 `dist/MEFinder` 丢失数据目录指针的问题；
- installer 与便携版公开产物封装完成后，才为本地测试构建恢复指向 `dist/MEFinderData` 的 `data_root.txt`，避免把本机绝对路径带入公开安装包；
- 修复书目信息“待确认”和页码状态含义混淆的问题，页码与书目警告现在使用明确文字区分。

---

# 文献原句定位器 v0.3.2

## 更新内容

### 检索与阅读体验

- 右侧详情的上文、下文各只取最近一段真实正文，默认最多显示四行，需要时可分别展开；
- 复制原文、复制出处和打开原文等操作固定在详情底部，不再被较长上下文推到很远。

### 导入任务管理

- 中断任务新增“全部取消”，并保留每一项原有的继续入口与右上角关闭按钮；
- 批量取消会复用逐项取消流程，不会删除用户的原始文件。

### 设置与主题

- 设置页改为左侧分类导航 + 右侧居中内容的双栏布局，宽窗口不再在右侧留下大片空白；窗口较窄时分类栏自动变为顶部可横向滚动的标签条；
- 设置分区调整为 PDF 阅读、MinerU API、其他解析 API、外观、数据位置、数据备份、软件更新的顺序，一次只显示一个分区；
- 六个主题重命名为晴蓝、抹茶、暖沙、樱粉、薰衣草、午夜；宽屏时按每行三个、共两行展示；
- 樱粉与薰衣草主题的普通卡片改为带本色的浅色近白；樱粉的搜索命中高亮改为冷青绿，与暖粉背景形成更清晰的对比；
- 界面提示文案去掉多余的行尾句号，仅在多句提示之间保留分隔句号。

## Bug 修复

### macOS 窗口拖动

- 顶部标题栏新增 Cocoa 原生拖动层，不再只依赖 WebKit 与 Python 之间的 JavaScript 拖动桥；
- 修复导入失败、后台索引异常或页面脚本桥暂时不可用时，顶部标题栏可能无法移动窗口的问题；
- 原生拖动层避开左上角红黄绿窗口按钮，不影响关闭、最小化和全屏操作。

### PDF 导入配置损坏

- 修复旧版并发导入遗留的 `pdf_imports.json` 串接或残尾损坏，避免所有 PDF 一起报 `Extra data`；
- 损坏配置首次读取时会尝试恢复最后一个完整快照或滚动备份；修复前保留带时间戳的损坏原件，无法恢复时显示明确的中文提示。

### 检索结果文字选择

- 修复主窗口默认禁止文字选择、导致检索结果无法用鼠标框选或双击选中的问题；
- 保留“复制原文”“复制出处”等快捷按钮。

### PDF 保留副本重导入

- 修复只移除 PDF 索引、保留应用副本后，重新导入同一文件会生成第二份 PDF 的问题；
- 移除时会留下禁用的复用标记，同内容文件重导入时重新启用原副本，并清理本次多余复制件。

---

# 文献原句定位器 v0.3.1

## 文献库移除

- Word 文献现在可以与 PDF 一样在文献库中勾选并批量移除；
- 移除 Word 时只删除应用 `corpus/raw_docx` 内管理的语料副本，最初导入位置的外部原文件不会删除；
- Word 与 PDF 混合批量移除继续使用单次数据库事务和单次索引快照，失败时会恢复已暂存的 Word 副本。

## 界面修复

- Windows WebView 中带本地地址的原生黑色确认框已替换为跟随应用主题的确认框；
- 设置入口改用齿轮图标；
- 蔷薇雾与暮云紫主题的普通卡片恢复为白色表面，保留各自的背景、强调色和选中态。

---

# 文献原句定位器 v0.3.0

## 大型文献库检索

- SQLite 段落库新增 FTS5 trigram 全文索引，中文子串不再每次扫描全部正文；
- 有限结果检索只获取有界候选，并只为最终展示项生成引文、高亮和上下文；候选仍会用原始正文复核，保持页内偏移和精确高亮；
- 旧库会在首次检索时流式重建为新版数据库，校验成功后原子替换，并把旧库保留为可恢复备份；空间不足或运行时缺少 FTS5 时保留旧库并安全降级；
- 新版段落 `payload_json` 不再重复保存四份检索正文和句子副本。14 万段合成回归中，普通词约 0.012 秒、无结果长句约 0.001 秒；旧式重复库迁移后体积减少约 46%；
- 单文献替换、删除和正文更新会通过事务触发器同步全文索引。

## 大型文献库架构边界

- 本版继续使用单个 SQLite 文件，保持导入、删除、页码映射、备份和恢复的原子一致性；书目库与检索库的物理拆分留待独立迁移版本处理。

---

# 文献原句定位器 v0.2.2

## 原句检索可靠性

- 检索归一化会剥离软连字符、零宽空格、BOM 等 Unicode 不可见格式字符，修复排版 PDF 中原句明明存在、忽略标点检索却无法命中的问题；
- 修复只会在索引重建后作用于旧文献；下次导入文献、保存页码校准或恢复备份时会触发整库重建。

## 期刊书目识别

- 新增知网式期刊论文识别，可从文档自带的 GB/T 文章编号读取年份、期号和起止页；
- 版面没有刊名或卷号时保持为空并提示补充，不从 ISSN 或 DOI 缩写臆造书目信息。

## Windows PDF 打开

- Windows 默认阅读器为 Adobe Acrobat/Reader 时，搜索结果可继续使用 Adobe 参数跳到命中物理页；
- 默认阅读器为 WPS、Edge 或其他应用时严格尊重系统关联；Adobe 启动受阻时也会安全回退到系统默认应用。

## Windows 本地试用构建

- 仓库内的 `build_windows_dist.cmd` 会把本机试用数据固定到 `dist\MEFinderData`，重新打包后不再回退到 C 盘 `%LOCALAPPDATA%`；WebView2 的浏览缓存也跟随所选数据目录；
- 正式安装包继续由安装向导选择数据目录，绿色便携版继续把数据保存在解压目录，不会把开发者的个人索引打入公开发布包。

## 目录扫描

- PDF 文本层预检测从固定文件数量上限改为墙钟时间预算，大目录不会再因为超过 60 个文件而无故留下“未预检测”项目；
- 超出时间预算的文件仍会完整列出，不影响后续选择和导入。
- 可直接导入的新文件超过每批 50 个上限时，默认只勾选前 50 个；提交本批后自动勾选剩余文件，不再要求逐项取消勾选；
- 需要 OCR 的新文件同样默认参与勾选和自动分批；
- 扫描结果支持按住左键拖动框选；从已勾选项开始可批量取消，从未勾选项开始可批量勾选，并继续遵守每批 50 个的上限；
- 手动选择达到 50 个后会立即阻止第 51 个勾选，后端的每批上限继续保留。

---

# 文献原句定位器 v0.2.1

## 目录扫描不再触碰照片图库与音乐资料库

- 目录扫描过去把所选目录下的**全部**内容递归走一遍。若选中的是家目录一类的大目录，遍历会进入
  `照片图库.photoslibrary`、`~/Music/Music` 等媒体库包，导致 macOS 弹出「照片」「Apple Music」
  权限请求 —— 本应用既不声明也不使用这些数据，纯属遍历过宽的副作用；
- 现在扫描在读取前就跳过媒体库包（`.photoslibrary`、`.musiclibrary`、`.tvlibrary`、`.fcpbundle` 等）、
  `.app` 等包目录、以点开头的目录，以及家目录下的 `~/Library`；
- 跳过发生在进入目录之前，因此不会再触发相关权限请求，扫描大目录也快得多；
- 「选择文件夹」的起始位置由家目录改为「文稿」，避免一键就把整个家目录选成扫描目录。

若此前已经授权过，可在「系统设置 → 隐私与安全性 → 照片 / 媒体与 Apple Music」中撤回，
本应用不需要这些权限。

## 文献目录扫描：改用系统文件夹选择器

- “文献导入 → 文献目录扫描”不再要求手动输入或粘贴文件夹路径：新增“选择文件夹”按钮，直接打开
  macOS 访达 / Windows 资源管理器的原生文件夹选择框；
- “扫描目录”更名为“开始扫描”，与“选择文件夹”一起放在“文献目录扫描”标题右侧，添加目录和开始扫描不再分处两端；
- 已添加的目录改为“已添加目录”整行列表，长路径省略在行尾并保留悬停提示，移除按钮改为文字标签，不再挤在一排小标签里；
- 扫描结果新增标题行，用“新文件 24 · 已导入 16 · 冲突 1”替代原来的整句统计，“导入所选 (N)”移到该行右侧，紧邻结果本身；
- 目录列表为空时给出明确提示，不再只剩一个空白输入框；
- 源码模式用浏览器打开时没有原生对话框，仍保留粘贴路径并回车的输入框；桌面版若选择器不可用，
  也会自动回退到该输入框。

选择器由 pywebview 的原生文件夹对话框实现，macOS 与 Windows 共用同一套前后端代码，
Windows 端拉取本仓库即可获得相同行为，无需另写平台代码。

## 批量目录导入修复

- 目录扫描后一次勾选多个文件导入时，改用固定两个后台工作线程的导入队列，导入过程不再阻塞窗口关闭；
- 同一批原生文本 PDF 与 Word 文件合并为一次索引重建，不再每个文件重建一次；
- 单次批量导入上限为 50 个文件，超出时直接报错，而不是静默截断。

---

# 文献原句定位器 v0.2.0

这是 Windows 紧急修复版，建议所有 Windows 用户升级。

## 修复窗口无法拖动

- 修复 Windows 窗口按住标题栏无法移动的问题。本模块在声明原生函数签名时改动了 Python 进程内共享的 ctypes 句柄，导致 pywebview 自己调用同一个 `SetWindowPos` 移动窗口时抛出 `ArgumentError`，每次拖动都被静默丢弃；
- 现在本模块使用私有的 DLL 句柄，不再影响其他调用方；
- 该问题自 v0.1.7 引入无边框标题栏起就存在，v0.1.7、v0.1.8、v0.1.9 均受影响。

---

# 文献原句定位器 v0.1.9

## Windows 安装：可选数据存储位置

- 全新安装时，安装向导新增一步，可以选择索引、语料和设置的保存目录，默认仍是 `%LOCALAPPDATA%\MEFinder`，语料库较大时可以改到空间更充足的磁盘；
- 已安装用户（升级或应用内静默更新）不会被重新询问，继续使用原有数据位置，不会丢失或误移数据。

## 界面修复

- 设置 - 数据备份：“导入”标签错误地嵌套在“导出”控件内，现已恢复为与“导出”并列的独立行；
- 修复无边框窗口顶部露出一条系统色白缝的问题：现在客户区在标题栏下方与窗口顶边完全贴合（代价是顶部边缘不再支持拖拽调整大小，左右下边和四角仍可正常拖拽）。

---

# 文献原句定位器 v0.1.8

这是 Windows v0.1.7 的紧急修复版，建议 Windows 用户升级。

## Word 文献导入修复

- 普通 DOCX 不再要求文件名必须包含“第 N 卷”，下载后无需改名即可直接入库和搜索；
- 只有明确标记为“马恩文集/马克思恩格斯文集”的卷册才使用原有卷号模型，其他带“第 N 卷”的书籍也会作为独立文献处理；
- 独立 DOCX 使用稳定且互不冲突的文献、作品和段落标识，重复重建索引不会改变身份；
- 独立 DOCX 不会被伪造成《马克思恩格斯文集》卷次或引文；没有可靠页码时，引文会明确标记为尚未校准。

## Windows 更新可靠性

- 修复部分本地代理软件导致 Python 与 GitHub TLS 握手失败、应用内检查更新一直报错的问题；
- 仅当受信任的 GitHub HTTPS 地址发生代理 TLS 错误时尝试直连，仍保留系统证书校验、官方地址限制和 SHA-256 安装包校验。

---

# 文献原句定位器 v0.1.7

## Windows 桌面体验

- Windows 主窗口改为无原生黑/白顶栏的自绘标题栏，标题背景与正文共用主题变量，切换“深海夜”等皮肤时同一帧更新；
- 修复快速连续切换皮肤时旧请求覆盖新选择的问题，并让设置页六个一级区块都可折叠；
- 新增基于 Microsoft Edge WebView2 的应用内 PDF 阅读窗口，从搜索结果打开时直接跳到命中的 PDF 物理页；
- 设置页新增 Windows PDF 阅读方式，可在应用内阅读器与系统默认 PDF 阅读器（例如 Adobe Acrobat DC）之间切换；
- WebView2 不可用或文档无法打开时，仍会回退到 Adobe 页码跳转或系统默认阅读器。
- “其他解析 API”中的 MinerU 失败策略同步 macOS：只保留一个自动保存开关，开启后自动使用首个已启用且配置完整的接口。

## Windows 安装与更新

- 新增 Inno Setup 单文件安装程序 `MEFinder-v<版本>-windows-setup.exe`，程序目录与用户数据目录分离；
- 设置页新增“软件更新”，支持手动检查、下载、校验和一键退出安装；
- 可开启启动时自动检查并下载更新，真正安装前仍需用户确认；
- 更新器会扫描 GitHub Releases 中包含 Windows 安装包的最新正式版本，不会被只有 macOS 资产的发布误导；
- 应用内安装只接受官方 GitHub HTTPS 下载地址，并要求安装包通过配套 SHA-256 校验；
- 应用版本号、界面版本和 Windows 构建版本统一以 `src.me_finder.__version__` 为来源。

---

# 文献原句定位器 macOS v0.1.6

## macOS 同步能力

- 设置页新增轻量“检查更新”：只识别适用于当前 Mac 架构的正式 DMG，发现新版本后由用户打开 GitHub Releases 手动下载，不会后台下载或自动替换应用；
- 设置页新增可折叠“数据位置”：可把索引、语料与本机配置迁移到外接硬盘、移动固态硬盘、NAS、iCloud Drive 或 OneDrive；迁移完成后重启生效，并保留旧位置数据作为回退；
- 本版本保留 v0.1.5 的 Apple PDFKit 轻量阅读器、主题标题栏、折叠设置，以及 DMG/ZIP 两种下载方式。

---

# 文献原句定位器 v0.1.5

## macOS PDF 阅读

- 新增基于 Apple PDFKit 的应用内轻量阅读窗口；
- 从搜索结果打开 PDF 时，可直接跳到命中的 PDF 物理页，不受“预览”逻辑页码设置影响；
- 阅读窗口提供上一页、下一页、页码输入、缩放和适合窗口；
- 设置页可在“应用内阅读器（推荐）”与“macOS 预览”之间切换；
- PDFKit 窗口复用当前应用的 Cocoa 事件循环，不需要辅助功能或自动化权限；
- Mac 发布包显式收集并校验 PDFKit 桥接模块；
- 当前发布包的最低系统版本修正为 macOS 14，与内置 Python 运行库保持一致。

---

# 文献原句定位器 v0.1.4

## 本次更新

- 解析接口的「API 地址」输入框右侧新增下拉按钮，可随时展开常见服务商列表更换，不必先清空已填地址；
- 地址栏中已是某个服务商的地址时，下拉列表不再只剩这一条，其余服务商照常可选。

## macOS 补充发布

- 新增标准 DMG 安装镜像，打开后可把 `MEFinder.app` 拖入 `Applications`，之后从“应用程序”或 Launchpad 启动；
- DMG 和备用 ZIP 均在系统临时目录中从洁净应用生成，避免 iCloud File Provider 给工作区中的裸 `.app` 附加 Finder 元数据；
- 构建会验证 DMG、挂载后的应用、拖出镜像后的应用及两个发布文件的 SHA-256；
- ZIP 不再包含 `._*` AppleDouble 元数据。

---

# 文献原句定位器 v0.1.3

修复导入文献后索引不更新的问题。**建议所有用户升级。**

## 本次修复

- 修复发布版导入 PDF 时提示「当前应用包没有附带完整 Word 原始语料，无法自动重建索引」而中断的问题。发布版本来就不附带 Word 语料，只导入 PDF 属于正常使用；
- 修复即使跳过上述提示，导入的 PDF 仍可能不进入索引、搜索不到的问题。原因是程序按运行目录而非数据目录计算文件路径，两者不一致时该文献会被静默丢弃；
- 上述问题影响 v0.1.0 至 v0.1.2 的发布版：知网等来源的文字层 PDF 导入后可能始终搜索不到内容；
- 当索引中已有 Word 文献、而语料目录确实丢失时，程序会明确拒绝重建并提示，避免这些文献从索引中消失。

升级后请重新导入此前失败的 PDF。

---

## v0.1.2

本次更新加入 MinerU 之外的可选视觉解析接口，并重做了相关设置界面。

## 新增：其他解析 API

- MinerU 继续保留为独立的默认解析服务；
- 可保存多套兼容 OpenAI Chat Completions 的视觉 API 或中转接口；
- 填写 API 地址和 Key 后自动尝试读取 `/models`，模型可搜索选择；
- 不支持模型列表的接口仍可手动填写模型 ID；
- 模型列表只提示可能支持图片的候选，不会误把名称判断当成能力检测；
- MinerU 失败后默认只提示，也可显式开启自动改用备用接口重试；
- 失败任务支持改用已配置的视觉接口重试，无需重新上传 PDF；
- API 密钥只保存在本机，界面与配置摘要都不会回显完整密钥。

## 界面改进

- 点击 API 地址即可从常见服务商列表中选择，自动填好接口地址与名称；
- 内置 18 家常见服务商的品牌图标（图标来自 MIT 协议的 lobe-icons）；
- 已保存的接口以卡片呈现，可直接开关启用状态、测试连通或删除；
- 模型选择改为分组下拉，支持输入过滤与键盘选择；
- 「服务名称」改为「显示名称」并按接口地址自动生成，不再因为漏填而保存失败；
- 导入页的解析方式在窄窗口下改为纵向排列，不再挤压变形；
- 尚未配置视觉接口时，导入页直接提供跳转到设置页的入口；
- 统一了全局的字号层级与控件尺寸、圆角。

### 下载与运行

下载 `MEFinder-v0.1.2-windows-portable.zip`，校验 SHA-256 后完整解压，双击 `文献原句定位器.exe`。

发布包首次启动为空文献库，不包含项目作者的语料、索引、API 密钥或个人设置。

---

## v0.1.1

本次更新完善 PDF 解析方式选择，并提供新的 Windows 绿色免安装包。

### 本次更新

- 原生文本 PDF 默认继续使用快速本地解析；
- 导入 PDF 时可以主动选择 MinerU 在线解析；
- 文献目录扫描导入同样支持选择 MinerU 在线解析；
- 文献库中的所有 PDF 均可重新提交 MinerU 在线 OCR，不再限制为扫描版或乱码 PDF；
- 上传前显示确认提示，避免未经用户选择上传文献；
- 在线解析成功后自动重建本地索引，失败时保留原有索引结果。

### 主要功能

- 本地建立并搜索 Word / PDF 文献索引；
- 支持精确、忽略空格、忽略标点和模糊匹配；
- 返回文献信息、上下文、PDF 物理页与校准后的引用页码；
- 文献库支持来源、语言、文献类型筛选和列表 / 卡片视图；
- 支持 PDF 页码校准、书目信息维护与引文复制；
- 可选使用 MinerU 解析扫描版、乱码文本层或复杂布局 PDF。

### 下载与运行

下载 `MEFinder-v0.1.1-windows-portable.zip`，校验 SHA-256 后完整解压，双击 `文献原句定位器.exe`。

发布包首次启动为空文献库，不包含项目作者的语料、索引、API 密钥或个人设置。程序数据默认保存在解压目录，因此请将它放在当前用户有写入权限的位置。

当前可执行文件未做代码签名，Windows SmartScreen 可能显示安全提示。
