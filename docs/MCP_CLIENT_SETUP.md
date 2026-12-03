# MEFinder MCP 配置教程

MEFinder 提供本地 MCP 服务，可以连接到 Codex、Claude Code、WorkBuddy、ZCode 等支持 MCP 的 AI 工具。配置完成后，AI 就可以直接调用 MEFinder 的文献列表、原句定位和上下文读取功能。

Windows 与 macOS 的本地客户端配置见下文。要在浏览器的普通 Chat 中使用文献库，请看 [ChatGPT 网页聊天](#chatgpt)。

## 一、配置前准备

首先找到 MEFinder 目录中的：

```text
MEFinderMCP.exe
```

Windows 安装版通常位于：

```text
C:\Users\<你的用户名>\AppData\Local\Programs\MEFinder\MEFinderMCP.exe
```

Windows 绿色版位于解压目录，例如：

```text
D:\MEFinder\MEFinderMCP.exe
```

请以你自己电脑上的实际路径为准。绿色版可以在解压目录打开 PowerShell，用下面这条命令取得完整路径：

```powershell
(Resolve-Path ".\MEFinderMCP.exe").Path
```

需要选择的是 `MEFinderMCP.exe`，不是桌面主程序 `文献原句定位器.exe` 或 `MEFinder.exe`。

MEFinder MCP 走 **STDIO** 协议，不用手动双击运行 `MEFinderMCP.exe`，Codex、Claude Code、WorkBuddy 或 ZCode 会在需要时自动启动它。桌面版 MEFinder 可以保持关闭。

## 二、Codex 配置

Codex 支持在设置界面直接添加 STDIO 类型的 MCP 服务器（OpenAI 官方说明见文末链接），填好服务器名称、类型和启动命令即可。

### 1. 打开 MCP 设置

依次点击：

**设置 → 插件 → MCP → 添加 → 添加 MCP 服务器**

如果版本中的文字略有不同，找到“设置”里的“MCP 服务器”和“添加服务器”即可。

### 2. 填写配置

| 项目 | 填写内容 |
| --- | --- |
| 名称 | `mefinder` |
| 类型 | `STDIO` |
| 启动命令 | `MEFinderMCP.exe` 的完整路径 |
| 参数 | 留空 |
| 环境变量 | 留空 |
| 环境变量传递 | 留空 |
| 工作目录 | `MEFinderMCP.exe` 所在文件夹 |

例如，如果文件位于：

```text
D:\MEFinder\MEFinderMCP.exe
```

那么填写：

**名称**

```text
mefinder
```

**类型**

```text
STDIO
```

**启动命令**

```text
D:\MEFinder\MEFinderMCP.exe
```

**参数、环境变量、环境变量传递**

全部留空。

**工作目录**

```text
D:\MEFinder
```

填写完成后点击“保存”，再点击“重启”或重新加载 MCP。

### 3. 检查是否连接成功

回到：

**设置 → 插件 → MCP**

如果能看到 `mefinder` 且处于启用状态，说明已经添加。也可以在对话输入 `/mcp` 查看已连接的服务器。

然后测试：

```text
请只使用 mefinder 搜索这句话来自哪篇文献、哪一页。
```

或者：

```text
请查看 mefinder MCP 提供了哪些工具。
```

### 4. 也可以用 Codex CLI

习惯用命令行的话，在 PowerShell 里运行：

```powershell
codex mcp add mefinder -- "D:\MEFinder\MEFinderMCP.exe"
codex mcp list
```

## 三、Claude Code 配置

Claude Code 用一条命令完成配置，不需要手动编辑配置文件。

### 1. 确认 claude 命令可用

打开 PowerShell（按 `Win + R` 输入 `powershell` 回车），运行：

```powershell
claude --version
```

正常情况下会显示版本号，例如 `claude 1.x.x`。如果提示"找不到命令"，请确认 Claude Code 已经安装，或重新打开一个新的 PowerShell 窗口再试。

### 2. 添加 MCP 服务器

粘贴下面这条命令，把路径换成你自己的：

```powershell
claude mcp add --transport stdio --scope user mefinder -- "D:\MEFinder\MEFinderMCP.exe"
```

- `--transport stdio`：MEFinder 使用本地 STDIO MCP；
- `--scope user`：配置对当前用户的所有 Claude Code 项目生效；
- `mefinder`：服务器名称，可以自定义；
- `--` 后面是 `MEFinderMCP.exe` 的完整路径。

### 3. 确认配置已保存

```powershell
claude mcp list
```

输出里能看到 `mefinder` 就说明已经添加。

### 4. 在 Claude Code 里确认连接

重新打开 Claude Code（或新建一个会话），在对话框输入：

```text
/mcp
```

弹出的列表里能看到 `mefinder`，说明 Claude Code 已经识别到这个 MCP 服务器。

### 5. 测试

先让 Claude 列出工具：

```text
请查看 mefinder MCP 提供了哪些工具。
```

正常情况下会列出十九个工具：

```text
list_documents
locate_quote
read_document_window
list_sections
describe_page_mapping
verify_quotes
diff_quote
search_passages
find_parallel_passages
read_bibliographic_pages
read_bibliographic_metadata
propose_bibliographic_update
confirm_bibliographic_update
list_alignment_corrections
propose_alignment_correction
confirm_alignment_correction
revoke_alignment_correction
list_material_tags
read_tag_excerpts
```

再确认能读取你自己的文献库：

```text
请只使用 mefinder，列出当前已经导入的文献。
```

如果能返回 MEFinder 里已经索引的文献，说明连接完全正常。

然后可以测试原句定位：

```text
请只使用 mefinder 定位下面这句话，告诉我它来自哪篇文献、哪一页：

<把原句粘贴到这里>
```

找到命中以后继续：

```text
继续使用 mefinder，读取刚才命中位置前后的上下文。
```

这样可以依次测试 `list_documents → locate_quote → read_document_window` 三个核心工具。

### 也可以直接编辑配置文件

如果不习惯用命令行，也可以手动编辑配置文件，效果完全一样。

配置文件位于：

```text
C:\Users\<你的用户名>\.claude.json
```

用文本编辑器打开，在其中加入（或新建）`mcpServers` 字段：

```json
{
  "mcpServers": {
    "mefinder": {
      "command": "D:\\MEFinder\\MEFinderMCP.exe",
      "args": []
    }
  }
}
```

如果文件里已经有其他内容，只需把 `mcpServers` 块加进去，不要覆盖已有字段。Windows 路径中的反斜杠在 JSON 里必须写成两个：

```text
D:\MEFinder\MEFinderMCP.exe  →  D:\\MEFinder\\MEFinderMCP.exe
```

保存后重新打开 Claude Code 即可生效。

## 四、WorkBuddy 配置

WorkBuddy 当前可以从“连接器”界面进入自定义 MCP 配置。下面按三步完成配置。

> 你在网上看到的教程图通常以 **Streamable HTTP** MCP 为例。MEFinder 不使用 HTTP，而是本地 **STDIO** MCP，所以前面的入口操作完全一样，最后粘贴的配置内容换成 MEFinder 的本地启动配置即可。

### 第一步：进入自定义 MCP 配置

打开 WorkBuddy，在首页任务输入框附近点击 **连应用**，然后在弹出的应用列表底部点击 **更多连接器**。

进入“连接器”页面后，点击右上角的 **自定义连接器**，进入 **MCP 服务管理**，再点击右上角的 **配置 MCP**。

如果首页没有看到“连应用”，也可以直接从左侧导航栏进入 **连接器**。两种方式最终都会进入同一个“连接器”页面。

### 第二步：粘贴 MEFinder 配置

Windows 安装版和绿色版的配置方法完全一样，区别只有 `MEFinderMCP.exe` 的实际路径不同。没有其他 MCP 时，直接粘贴下面的配置：

```json
{
  "mcpServers": {
    "mefinder": {
      "type": "stdio",
      "command": "MEFinderMCP.exe 的完整路径",
      "args": []
    }
  }
}
```

将 `command` 的值替换成第一节找到的真实路径。例如，安装版如果位于：

```text
C:\Users\Alice\AppData\Local\Programs\MEFinder\MEFinderMCP.exe
```

则填写：

```json
{
  "mcpServers": {
    "mefinder": {
      "type": "stdio",
      "command": "C:\\Users\\Alice\\AppData\\Local\\Programs\\MEFinder\\MEFinderMCP.exe",
      "args": []
    }
  }
}
```

绿色版如果位于：

```text
D:\MEFinder\MEFinderMCP.exe
```

则填写：

```json
{
  "mcpServers": {
    "mefinder": {
      "type": "stdio",
      "command": "D:\\MEFinder\\MEFinderMCP.exe",
      "args": []
    }
  }
}
```

Windows 普通路径中的反斜杠，在 JSON 字符串中必须写成两个：

```text
D:\MEFinder\MEFinderMCP.exe  →  D:\\MEFinder\\MEFinderMCP.exe
```

如果配置编辑器中已经有其他 MCP，不要覆盖原内容，只需把 `mefinder` 与其他服务并列放在同一个 `mcpServers` 中：

```json
{
  "mcpServers": {
    "other-tool": {
      "command": "example",
      "args": []
    },
    "mefinder": {
      "type": "stdio",
      "command": "D:\\MEFinder\\MEFinderMCP.exe",
      "args": []
    }
  }
}
```

两个 MCP 条目之间要加逗号；如果没有其他 MCP，则不需要添加 `other-tool` 示例。

### 第三步：保存、启用并测试

粘贴完成后保存配置，回到 **MCP 服务管理**，在“我的 MCP”列表中找到 `mefinder`。如果右侧开关没有打开，将它切换到启用状态。

新建一个 WorkBuddy 任务，先输入：

```text
请查看 mefinder MCP 提供了哪些工具。
```

正常情况下应该能看到十九个工具：

```text
list_documents
locate_quote
read_document_window
list_sections
describe_page_mapping
verify_quotes
diff_quote
search_passages
find_parallel_passages
read_bibliographic_pages
read_bibliographic_metadata
propose_bibliographic_update
confirm_bibliographic_update
list_alignment_corrections
propose_alignment_correction
confirm_alignment_correction
revoke_alignment_correction
list_material_tags
read_tag_excerpts
```

然后测试是否能读取自己的文献库：

```text
请只使用 mefinder，列出当前已经导入的文献。
```

如果能列出 MEFinder 中已经索引的文献，说明连接成功。

接下来可以复制一段已经导入文献的原句：

```text
请只使用 mefinder 定位下面这句话，告诉我它来自哪篇文献、哪一页：

<把原句粘贴到这里>
```

找到结果后继续说：

```text
继续使用 mefinder，读取刚才命中位置前后的上下文。
```

这样可以依次测试：

```text
list_documents
→ locate_quote
→ read_document_window
```

三个工具都能正常调用，就说明 WorkBuddy 已经完整接入 MEFinder。

### 配置完成以后不用手动启动 MCP

以后使用时直接打开 WorkBuddy 即可，不需要先手动双击：

```text
MEFinderMCP.exe
```

也不需要让 MEFinder 桌面主程序一直保持打开。

WorkBuddy 在调用工具时会根据 MCP 配置自动启动 `MEFinderMCP.exe`。

如果刚刚新导入了文献但 WorkBuddy 搜不到，先回到 MEFinder 确认文献已经完成解析和索引。

## 五、ZCode 配置

ZCode 在「设置 → MCP」里管理 MCP 服务器。点击「新建 MCP 服务器」，作用域保持右上角的「用户」（对当前用户的所有工作区生效）。编辑界面右上角有「表单」和「JSON」两种填法，效果完全一样，任选其一。

### 1. 表单填法

| 项目 | 填写内容 |
| --- | --- |
| 名称 | `mefinder` |
| 作用域 | 用户 |
| 类型 | `stdio（本地命令）` |
| 超时时间 MS | `60000`（默认 30000 也能用；打包版启动偏慢，放宽更稳） |
| 协议版本 | 自动（推荐） |
| 命令 | `MEFinderMCP.exe` 的完整路径 |
| 参数（空格分隔） | 留空 |
| 环境变量（可选） | 留空 |

例如绿色版位于 `D:\MEFinder\MEFinderMCP.exe` 时，「命令」就填这个完整路径，参数与环境变量保持留空。

### 2. JSON 填法

把右上角切到「JSON」，将「完整配置」文本框整体替换为（路径换成自己的）：

```json
{
  "mefinder": {
    "type": "stdio",
    "command": "D:\\MEFinder\\MEFinderMCP.exe",
    "args": []
  }
}
```

Windows 路径中的反斜杠在 JSON 里必须写成两个。编辑器也接受 `{"mcpServers": {"mefinder": { ... }}}` 的包裹写法；如果粘贴后报错，先检查是不是把路径里的 `\\` 改成了单斜杠。

### 3. 保存并新开会话验证

点击「保存」后，ZCode 在**会话启动时**连接 MCP，所以要**新开一个会话**才生效。在新会话里输入：

```text
请查看 mefinder MCP 提供了哪些工具。
```

能列出十九个工具（清单见第九节）就说明接入成功；再用下面这句确认能读到自己的文献库：

```text
请只使用 mefinder，列出当前已经导入的文献。
```

> 以后移动绿色版目录或升级换新版本文件夹后，`MEFinderMCP.exe` 的路径会变化，回到「设置 → MCP」把「命令」更新成新路径即可。

## 六、最常见的配置错误

1. **启动程序选错。** 必须指向 `MEFinderMCP.exe`，不要填写桌面主程序。
2. **文件路径已经变化。** 移动绿色版、重新安装或更新后，需要重新确认 `MEFinderMCP.exe` 的位置。
3. **MCP 类型选错。** MEFinder 使用本地 `STDIO`，不是网上 WorkBuddy 教程中常见的 `Streamable HTTP`。入口可以照着操作，但不要照抄 HTTP 的 URL / Headers 配置。
4. **填写了不需要的内容。** 参数、环境变量和环境变量传递默认都留空。
5. **手动双击 MCP 程序。** `MEFinderMCP.exe` 是供 AI 客户端启动的服务程序，一般不需要作为普通软件运行。
6. **文献库还是空的。** 先在 MEFinder 中完成至少一篇文献的导入和索引，再测试搜索。

## 七、Windows 快速配置表

| 软件 | 配置方式 |
| --- | --- |
| Codex | 设置 → 插件 → MCP → 添加 → 添加 MCP 服务器 |
| Claude Code | `claude mcp add --transport stdio --scope user mefinder -- "MEFinderMCP.exe 的完整路径"` |
| WorkBuddy | 首页“连应用” → “更多连接器” → “自定义连接器” → “配置 MCP” → 粘贴 STDIO JSON |
| ZCode | 设置 → MCP → 新建 MCP 服务器（表单或 JSON，作用域选「用户」） |

四种客户端的核心配置相同：

```text
名称：mefinder
类型：STDIO
启动程序：MEFinderMCP.exe
参数：无
环境变量：无
```

## 八、macOS 配置

先把 `MEFinder.app` 从 DMG 拖进“应用程序”。MCP 程序位于：

```text
/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP
```

按 `Command（⌘）+ 空格`，输入“终端”或 `Terminal` 搜索并打开，再运行命令。

### Codex

在 Codex 的“设置 → 插件 → MCP → 添加”中填写：

| 项目 | 填写内容 |
| --- | --- |
| 名称 | `mefinder` |
| 类型 | `STDIO` |
| 启动命令 | `/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP` |
| 参数、环境变量 | 留空 |
| 工作目录 | `/Applications/MEFinder.app/Contents/MacOS` |

也可以在终端运行：

```bash
codex mcp add mefinder -- /Applications/MEFinder.app/Contents/MacOS/MEFinderMCP
codex mcp list
```

### Claude Code

打开终端，运行：

```bash
claude mcp add --transport stdio --scope user mefinder -- /Applications/MEFinder.app/Contents/MacOS/MEFinderMCP
claude mcp list
```

看到 `mefinder` 出现在列表里后，重新打开 Claude Code 并输入 `/mcp` 确认，然后依次测试：

```text
请查看 mefinder MCP 提供了哪些工具。
```

```text
请只使用 mefinder，列出当前已经导入的文献。
```

也可以手动编辑配置文件，效果完全一样。文件位于：

```text
~/.claude.json
```

注意这是 Claude Code 自己维护的状态文件（还包含登录会话等其他内容），只需把 `mcpServers` 字段加进去，不要改动或覆盖其他已有字段：

```json
{
  "mcpServers": {
    "mefinder": {
      "command": "/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP",
      "args": []
    }
  }
}
```

macOS 路径使用 `/`，不需要像 Windows 一样改成双反斜杠。保存后重新打开 Claude Code 即可生效。

### WorkBuddy

macOS 下 WorkBuddy 的入口和 Windows 完全一样，也是按照win教程里的三步操作：

**首页“连应用” → “更多连接器” → “自定义连接器” → “配置 MCP”**

如果首页没有看到“连应用”，也可以直接从左侧导航栏进入“连接器”。

> 网上教程图以 Streamable HTTP 为例；MEFinder 仍然使用本地 **STDIO**，所以不要填写 URL 或 Headers。

#### 1. 确认 macOS MCP 路径

MEFinder 安装到“应用程序”后，MCP 程序位于：

```text
/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP
```

可以先在终端确认：

```bash
ls -l /Applications/MEFinder.app/Contents/MacOS/MEFinderMCP
```

WorkBuddy 要启动的是 App 内部的 `MEFinderMCP`，不是整个 `MEFinder.app`。

#### 2. 打开“配置 MCP”

在 WorkBuddy 中依次点击：

**连应用 → 更多连接器 → 自定义连接器**

进入：

**MCP 服务管理**

再点击右上角：

**配置 MCP**

#### 3. 粘贴 macOS 配置

如果当前没有其他 MCP，可以直接粘贴：

```json
{
  "mcpServers": {
    "mefinder": {
      "type": "stdio",
      "command": "/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP",
      "args": []
    }
  }
}
```

macOS 路径使用 `/`，不需要像 Windows 一样改成双反斜杠。

如果已经存在其他 MCP，同样不要覆盖原配置，只把 `mefinder` 加到同一个 `mcpServers` 里。例如：

```json
{
  "mcpServers": {
    "other-tool": {
      "command": "/path/to/other-tool",
      "args": []
    },
    "mefinder": {
      "type": "stdio",
      "command": "/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP",
      "args": []
    }
  }
}
```

#### 4. 保存并启用

保存以后返回：

**MCP 服务管理**

在“我的 MCP”中找到：

```text
mefinder
```

如果右侧开关没有打开，将它切换到启用状态。

然后新建任务测试：

```text
请查看 mefinder MCP 提供了哪些工具。
```

正常情况下应该能看到：

```text
list_documents
locate_quote
read_document_window
```

再测试：

```text
请只使用 mefinder，列出当前已经导入的文献。
```

如果能正常返回 MEFinder 中已经索引的文献，就说明配置成功。

配置完成以后，不需要手动运行 `MEFinderMCP`，WorkBuddy 会在调用时自动启动它。

### ZCode

入口与 Windows 完全一样：**设置 → MCP → 新建 MCP 服务器**，作用域保持右上角的「用户」。表单和 JSON 两种填法任选其一。

#### 1. 表单填法

| 项目 | 填写内容 |
| --- | --- |
| 名称 | `mefinder` |
| 作用域 | 用户 |
| 类型 | `stdio（本地命令）` |
| 超时时间 MS | `60000`（默认 30000 也能用；打包版启动偏慢，放宽更稳） |
| 协议版本 | 自动（推荐） |
| 命令 | `/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP` |
| 参数（空格分隔） | 留空 |
| 环境变量（可选） | 留空 |

#### 2. JSON 填法

把右上角切到「JSON」，将「完整配置」文本框整体替换为：

```json
{
  "mefinder": {
    "type": "stdio",
    "command": "/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP",
    "args": []
  }
}
```

macOS 路径使用 `/`，不需要像 Windows 一样改成双反斜杠。

#### 3. 保存并验证

点击「保存」后**新开一个会话**（ZCode 在会话启动时连接 MCP，老会话不会自动接上），输入「请查看 mefinder MCP 提供了哪些工具」，能列出十九个工具就说明接入成功。

## 九、配置成功后能做什么

默认的本地 STDIO 和隧道连接提供十九个工具。只查原典和引文时，可在本地客户端的 MEFinder 配置中，将 `--read-only` 加到服务端启动参数（例如可执行文件配置用 `"args": ["--read-only"]`，源码启动则追加到脚本或模块名之后）。重启连接后，工具列表应只有下列十四个只读工具。服务端也会拒绝按旧工具名发来的修改请求。

### 只读工具（14 个）

- `list_documents`：按题名、作者或文件名筛选已导入文献，返回后续工具使用的稳定文献 ID，并标出所属作品及组内已对齐的其他版本；
- `locate_quote`：在本地索引中定位原句，返回原文、上下文、匹配方式与页码状态；支持精确、忽略空格、忽略标点、模糊等多种模式；
- `read_document_window`：从命中位置读取有界文本窗口，查看前后页或相邻段落的上下文；传入章节序号时只读该章节；
- `list_sections`：列出与阅读器目录同源的章节标题及其位置范围，方便按章通读；没有可识别标题时返回空列表；
- `describe_page_mapping`：说明一篇文献哪些位置有可引用页码、页码来源、扫描件缺了哪些印刷页，以及页内文字是否已按页核准（引用页码即书上印的页码，不做 PDF 页换算），只读已有映射、不做自动检测；
- `verify_quotes`：一次批量核对多条引文，逐条返回 verified（逐字命中）/ approximate（疑似错引）/ not_found（未找到），并给出每个命中所在的章节标题；
- `diff_quote`：把疑似抄错的引文与索引中最接近的原句逐字符对齐，标注增（added）/ 漏（missing）/ 改（changed）；
- `search_passages`：只记得大意或部分关键词时，按相关性召回可能相关的原文段落（相关性检索，非逐字命中；需要逐字核对时再用 `locate_quote`）；
- `find_parallel_passages`：输入一句中文或任一译本文本，以作品组已有对齐为中心召回其他版本的多个候选和前后文；Agent 比较跨语言语义、专名、引文结构后才确认，无法唯一确定时列出歧义或明确说明证据不足；
- `read_bibliographic_pages`：读取文献首尾的版权页和 CIP 页候选，供 AI 直接从原书文本提取题录；
- `read_bibliographic_metadata`：查看已存题录字段及缺口（标注 present / invalid / missing），配合上一个工具补全；
- `list_material_tags`：列出完整标签路径和文字摘录数；
- `read_tag_excerpts`：读取标签及其子标签下已保存的原文、说明与出处，可用 `limit` 和 `offset` 分页；
- `list_alignment_corrections`：只读列出已记录的人工对齐修正（待确认 / 已确认 / 已撤销），用于复核与审计。

### 书目补全（2 个，写操作）

AI 从原书版权页 / CIP 页读出题录后，替你把缺的字段补进去，经你确认才会写入。

- `propose_bibliographic_update`：提议补全，每个字段附原书依据原文与页码；只填空字段，已有值即使不同也不覆盖（标为冲突并保留原值）；只记录待确认请求，不改动任何题录；
- `confirm_bibliographic_update`：在你明确同意后确认；由 MEFinder 桌面端按人工保存的同一流程写入（桌面端运行中几秒内生效，未运行则下次启动时写入），写入时再次检查只填空字段。写入结果可让 AI 用 `read_bibliographic_metadata` 查看。

> **注意**：书目面板上来源会显示为「人工维护」（这是你确认过的内容；「自动识别」不会覆盖它，只有你主动点「重新识别」才会）；每个补上的字段都记录了 AI 依据的原书页码与原文。

### 译本对齐人工修正（3 个，写操作）

这三个工具用于在 `find_parallel_passages` 的自动对齐指向错误时，由 AI 辅助提议修正，经你明确确认后生效。

- `propose_alignment_correction`：记录一条"待确认"的对齐修正提议，写明源版本、目标版本、正确的目标段落 ID 及判断依据；只写入待确认记录，不改变任何查询结果；
- `confirm_alignment_correction`：在你明确同意后，用提议返回的 `override_id` 和 `confirmation_token` 使修正生效；生效后双栏阅读和 MCP 查询都会优先采用这条人工对齐；
- `revoke_alignment_correction`：撤销一条待确认或已确认的修正，该选区恢复自动对齐；操作可逆，不删除历史记录。

> **注意**：`propose` 只写入待确认记录，必须由你明确同意后 AI 才能调用 `confirm`。`revoke` 不破坏数据，可随时重新提议。

### 测试示例

原句定位与上下文：

```text
请只使用 mefinder 核对这句话出自哪篇文献、哪一页，并继续读取命中位置前后的上下文。
```

跨译本对照：

```text
请用 mefinder 查这句中文对应的英文原句，比较返回的全部候选和前后文；只有证据唯一时才确认，否则说明 ambiguous 或 unavailable。
```

批量核对：

```text
请用 mefinder 的 verify_quotes 批量核对下面这五条引文，逐条告诉我是否逐字命中。
```

对齐修正（自动对齐有误时）：

```text
刚才 find_parallel_passages 找到的英文段落不对，正确对应应该是另一段，请用 mefinder 提议修正并等我确认。
```

MEFinder MCP 本身不访问网络，但客户端调用工具后，返回的命中原文和上下文会进入对应 AI 客户端的对话及模型上下文。涉及未公开文献时请留意。

Codex 的界面与 STDIO 配置说明见 [OpenAI 官方 MCP 文档](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)。源码模式、数据位置和高级排错见 [Codex MCP 高级指南](https://github.com/sabercomo/MEFinder/blob/main/docs/CODEX_MCP.md)。

## 十、以后想解除配置怎么办

上面的配置步骤不需要运行任何“移除”命令。下面这些只在以后不想用 mefinder 时才需要执行，日常使用请忽略。

Windows（PowerShell）：

```powershell
codex mcp remove mefinder
claude mcp remove --scope user mefinder
```

macOS（终端）：

```bash
codex mcp remove mefinder
claude mcp remove --scope user mefinder
```

WorkBuddy 回到“连应用 → 更多连接器 → 自定义连接器 → 配置 MCP”，把之前加入的 `mefinder` 配置删掉即可。

ZCode 打开「设置 → MCP」，在列表里删除 `mefinder` 条目即可，Windows 与 macOS 操作相同；对应配置文件是 `~/.zcode/cli/config.json` 的 `mcp.servers`。

<a id="chatgpt"></a>

## ChatGPT 网页聊天

在存有文献库的电脑上运行 OpenAI 的 Secure MCP Tunnel，ChatGPT 就可以通过它调用 MEFinder 的本地工具。索引保存在本机，调用返回的文献标题、原文和页码会进入 ChatGPT 对话。工作区发布后，获准使用插件的成员也能查询这台电脑的库。自用时可先私下测试。

以下示例使用只读模式。先给实际使用的程序加 `--help`（源码为 `python mefinder_mcp.py --help`），确认列出了 `--read-only`。如果仅列出 `--chatgpt-tunnel`，请使用含只读选项的源码或从该源码构建的程序。

1. 在电脑浏览器里打开 ChatGPT 工作区的 **Plugins → ＋**，确认有 **Add custom MCP server**。Business 工作区需要管理员或所有者权限。
2. 打开 [Platform 隧道设置](https://platform.openai.com/settings/organization/tunnels)，创建隧道并关联上一步的 ChatGPT 工作区，复制隧道 ID。创建隧道需要组织级 Tunnels Read + Manage 权限。为运行客户端创建仅含 Tunnels Read + Use 的运行密钥。
3. 从该页面下载对应系统的官方 `tunnel-client`，解压并将可执行文件所在目录加入 PATH。新开终端运行 `tunnel-client --version`。已导入文献的 MEFinder 桌面窗口可以关闭。
4. 在同一终端运行对应平台的命令。把 `tunnel_你的ID` 换成上一步的 ID。在密钥提示处粘贴运行密钥并回车，输入时屏幕会隐藏字符。

**macOS（默认 zsh）**

```zsh
read -rs 'CONTROL_PLANE_API_KEY?隧道运行密钥：'
echo
export CONTROL_PLANE_API_KEY
/Applications/MEFinder.app/Contents/MacOS/MEFinderMCP --chatgpt-tunnel 'tunnel_你的ID' --read-only
```

**Windows（PowerShell）**

```powershell
$env:CONTROL_PLANE_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host '隧道运行密钥' -AsSecureString)).Password
& "$env:LOCALAPPDATA\Programs\MEFinder\MEFinderMCP.exe" --chatgpt-tunnel 'tunnel_你的ID' --read-only
```

绿色版将第二行的程序路径换成解压目录里的 `MEFinderMCP.exe`。源码用户可在装好 MCP 依赖的项目根目录运行 `python mefinder_mcp.py --chatgpt-tunnel tunnel_你的ID --read-only`，指定测试库时可追加 `--runtime-root "资料目录"`。手动配置 `tunnel-client` 时，将 `--read-only` 放进它启动的 MEFinderMCP 命令。省略这个参数会启用完整的十九个工具。工作区其他成员使用同一条隧道时，工具权限相同。

5. 保持电脑在线、终端运行。回到 **Plugins → ＋ → Add custom MCP server**，名称填 `MEFinder`，连接方式选 **Tunnel**，选刚才的隧道。MEFinder 的 stdio 服务本身使用 **No authentication**，隧道运行密钥只在本机终端使用。创建并安装插件后，新开普通 Chat，输入 `@` 选中 MEFinder，发送“调用 list_documents，只列一条已导入的文献”。用你认识的书名核对结果。只读连接的工具清单应有十四项，包括 `locate_quote` 和 `read_document_window`。若刚切换模式，重新启动隧道并刷新客户端的工具清单。
6. 结束时在终端按 Ctrl+C 停止连接，关闭终端以清除本次设置的环境变量。下次使用同一个插件和隧道 ID，重新执行本机启动步骤即可。

**常见卡点**　列表中找不到隧道时，核对隧道关联的工作区和账户的 Tunnels Read + Use 权限。插件能列出工具但提示 `index_not_found` 时，打开同一系统用户的 MEFinder，检查当前资料位置并先导入一篇文献。

[ChatGPT 自定义 MCP 帮助](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) · [官方 tunnel-client](https://github.com/openai/tunnel-client)
