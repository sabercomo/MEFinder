# AGENTS.md — MEFinder 代理工作规范

本文件约束 AI 代理(以及人类协作者)在本仓库中执行迭代的方式。
目标:任何一次会话开始时,代理读完本文件即可无损接手工作,不依赖对话历史;历史工作状态由 `project-save-load` 技能维护的 `.project-memory/` 归档承载(见 §4)。

> Claude Code 用户:本文件通过仓库根目录的 `CLAUDE.md` 以 `@AGENTS.md` 引入,两处内容一致。

---

## 0. 项目速览与不可违反的原则

MEFinder 是本地优先(local-first)的 PDF / Word / EPUB 文献原句检索、页码定位与引文辅助工具。

- **技术栈**:Python 3.12 + SQLite(FTS5 trigram)/ pywebview 桌面壳 / PyInstaller 打包 / 原生 JS + CSS(无框架)。
- **架构**:src 布局(`src/me_finder/`),`persistence/` 分层,DB schema 以 `PRAGMA user_version` 版本化(以代码中实际值为准,勿在文档里写死数字)。领域代码按子包归属:`alignment/`(对齐)、`bibliographic/`(书目)、`components/`(可选组件与安装器)、`export/`(导出)、`parsers/`(MinerU / OCR / 视觉解析器)、`pdf/`(PDF 提取与页码映射)、`search/`(检索),另有 `application/`、`persistence/`、`tasks/`、`large_document/`;顶层只放入口(`__main__`、`mcp_server`、`web`)、controller、`*_assembly` 装配、web/桌面壳与尚未归类的文献库模块。新模块放进所属子包。
- **三格式入口统一**:导入、扫描、删除、查询四处白名单必须同步为 `{".pdf", ".docx", ".epub"}`(见 `web_http.py` / `document_file_store.py` / `document_query_service.py` / `document_deletion.py`)。
- **核心原则(违反即返工)**:
  1. 本地优先:数据不离开用户机器;任何新功能不得引入必须联网的路径。
  2. 不重解析:下游模块(如 `export/markdown.py`)只读已入库数据,不重新解析源文件、不 OCR。
  3. 引用可定位:一切检索/对齐结果必须携带页码锚点与字符区间,丢失定位信息的"优化"一律不接受。
  4. 存量兼容:DB 迁移走 `persistence/migrations.py` + `schema_installers.py`,`persistence/` 内禁止 `from ..` 上行 import(有边界测试钉死)。
  5. 证据优先:涉及质量结论(阈值、对齐准确率)的改动必须引用 `reports/` 实证报告,不得凭感觉调参。
  6. 页码不虚构:EPUB 只用出版方页码,见 §3.5。

---

## 1. 文档管理标准

### 1.1 目录职责(单一归属,不放错地方)

| 位置 | 职责 | 更新时机 |
|---|---|---|
| `README.md` | 功能总览、MCP 工具数量/分组说明 | 功能集合变化时 |
| `docs/RELEASE_NOTES.md` | 正式发布版说明(测试数、构建产物、SHA-256) | 每次正式发版 |
| `docs/release-notes-X.Y.Z.md` | 单版本说明,顶部必须带日期行与当前结论 | 该版本迭代期间 |
| `docs/contracts/` | 版本化契约(`vX.Y.Z-http-api.json` 等),文件名含版本号 | API/接口变化时 |
| `docs/issues/` | 议题与实验记录,一个问题一个文件(如 `note-layout-alignment-conflicts.md`) | 问题发现/有新证据时追加,不删除旧结论 |
| `reports/` | 实证报告(阈值扫描、全库重跑等),`docs/issues/` 引用它们 | 实验完成时 |
| `.project-memory/` | 会话交接归档(状态、TODO、决策、技术笔记、注意事项、handover),由 `project-save-load` 技能维护 | 每次迭代收尾"存档",见 §4 |
| `MCP_CLIENT_SETUP.md` | MCP 客户端接入步骤 | 工具清单变化时 |

### 1.2 写作规则

- 文档正文用中文;代码标识符、命令、文件名保留英文原文。
- `docs/issues/` 记录必须区分**事实**(带报告引用)与**推断**(显式标注"推断"),后续补充证据时以日期行追加,不覆写旧结论。
- 数量类断言(如"13 个 MCP 工具")改动后必须全仓库 grep 同步,历史教训:MCP 工具从 9 个变 13 个时 README 三处没更新。
- release notes 顶部格式:`YYYY-MM-DD:一行结论`,先说"能不能用",再列变更。

---

## 2. Git 管理标准

### 2.1 提交信息

格式:`type(scope): 中文标题`,正文用中文 bullet 列出要点,代理参与生成时附 `Co-Authored-By: <模型名> <noreply@...>`。

type 取值:`feat` / `fix` / `docs` / `test` / `refactor` / `polish`(视觉与交互微调,本仓库特有)/ `chore`。

示例(取自本仓库真实提交):

```
feat(alignment): 模型选择持久化、正文区域参数化、DB v6

- 拆出 embedding_models.py(模型注册表与阈值)和
  managed_embedding_models.py(下载管理,managed-component 合约)
- DB schema v5→v6:alignment_links 加 confidence 与 anchor_key 列
- 补 docs/issues/d-bertalign-body-corridor-experiment.md
```

### 2.2 提交粒度与分支

- 一个迭代主题一次提交;测试基线同步、指纹更新可并入同一次提交,但必须在正文说明。
- 日常开发直接在 `main` 上按主题推进(当前仓库惯例);涉及大面积重构或实验性方案时开 `feat/*` 分支,验证后合入。
- 禁止 force push `main`;禁止提交构建产物以外的临时文件(`release/` 下按版本命名并附 SHA-256 的除外)。
- 提交前必须:全量测试(unittest)全绿 + ruff(pyflakes F)无新告警 + 前端相关守卫通过。**具体命令见 §3.6**。

### 2.3 版本与发布

- 版本号格式 `vX.Y.Z`;`docs/contracts/` 与 `docs/release-notes-X.Y.Z.md` 随版本走。
- 发布门禁:全量测试通过、Windows/macOS 构建冒烟(workflow)、安装包与便携包 SHA-256 落入 RELEASE_NOTES.md。
- 质量未达标的实验特性(如 E5 对齐)不得设为默认,必须在 release notes 显式标注"实验档"并写明门禁状态。

---

## 3. 代码管理标准

### 3.1 Python

- src 布局,模块职责单一:注册表类配置(如 `alignment/embedding_models.py`)与运行时管理(如 `components/embedding_models.py`)分文件。
- 跨模块共用的函数/常量用公开名,并从定义它的模块直接导入,不经旧模块转手;下划线名只在本模块内使用(`test_modules_do_not_import_each_others_private_names` 钉死)。
- 给用户看的预期错误抛 `errors.UserFacingError`;`MinerUError` 只用于 MinerU 解析相关模块(白名单守卫)。
- 移动模块时同步改所有导入、`mock.patch` 目标、`-m` 启动参数与守卫里的路径,不留旧路径转发模块(转发会让 patch 打到错误对象)。
- 带类型注解;公共函数写 docstring(英文即可)。
- 禁止为绕过架构边界引入函数内 import 环(参照 `docs/refactor-v0.5.0.md` 的分层原则)。
- ruff 配置仅承载 lint(`["F"]` pyflakes),当前为零告警并阻塞回归。

### 3.2 前端(原生 JS/CSS)

硬性守卫(有测试钉死,改动后必须同步基线):

- `reader.js` 禁止 `innerHTML`;DOM 构造走已有辅助函数。
- CSS 禁止裸 hex 颜色,全部落在 `00-themes.css` 主题 token(圆角已收敛为 `--radius-xs/sm/md/lg/xl/pill`)。
- 每个组件 CSS 头部保留 Hallmark 注释(`component / genre / pre-emit critique / 检查编号`),新组件必须补齐并通过 contrast/slop/chrome/tokens/responsive 各项检查。
- 全局命令预算:每个 JS 文件的全局符号数有基线(如 `30-library.js` 当前 47),新增全局函数必须更新对应测试断言。
- 装配指纹基线:静态资源改动后同步 `test_frontend_assets.py` 指纹,更新命令见 §3.6。

### 3.3 测试

- 新功能必须带测试;涉及偏好的功能要同步 `test_theme_system.py` 的全量偏好快照断言(历史教训:`reader_line_mode` 加了偏好但快照没更新)。
- 测试命名 `test_<模块>_<场景>.py`;实验验证类测试(如 `test_bertalign_corridor_experiment.py`)允许存在,但须注明是实验路径。
- **测试与其驱动同进退**:入库的测试不得依赖未入库的模块。实验驱动脚本(`scripts/` 下的 `bertalign_corridor_experiment.py` 等)要么随实验分支一并入库,要么显式写进 `.gitignore` 并让对应测试在缺失时 `skipUnless` 跳过——不允许再出现"测试入库、驱动既未入库也未忽略"的悬空(clean checkout / CI 上直接 `ModuleNotFoundError`,历史教训见合并入 #19 的 `test_bertalign_corridor_experiment` 修复)。
- 修 bug 先写复现测试,再修,提交正文引用测试名。
- **测关停/取消的假 worker 不许自解**:写 `cancel_event.wait(5)` 这种带超时的假线程,5 秒后它自己就结束了,于是"忘了发取消信号"这个退化也能让 join 成功——断言变成空断言。用无超时的 `wait()` 并以 `addCleanup` 收尾(2026-10-31 实测:第一版就是这么漏的,变异检查才抓出来)。
- **断言"某东西已删除"要双向**:既查该没的不在,也查同目录该在的还在,否则路径/名字写错会得到假阳性的"已删除"。
- **测试运行器是 `unittest`(与 CI 一致),不是 pytest**;命令见 §3.6。

### 3.4 数据库

- schema 变更走 `user_version` 递增 + `migrations.py` + `schema_installers.py`,禁止在业务代码里裸 `ALTER TABLE`。
- 向量/嵌入类数据必须携带 `model_id`,禁止跨模型混用向量空间(向量漂移)。
- **检索只有 SQLite 一条路**。`data/index.json` 自 0.6.1 起是纯导出格式(`build-index --export-json` 才写),`SearchEngine` 拿到非 SQLite 后缀会抛 `UserFacingError`。不要再为"另一个后端"保留分支,也不要拿它当测试里的第二套实现做对照——产品不跑的那一侧会自己漂,漂了也没人发现。
- **SQL 棘轮分两张表**(`tests/test_architecture_boundaries.py`):`SQL_EXECUTE_OUTSIDE_PERSISTENCE` 是待收进 persistence 仓储的散落 SQL;`SQL_EXECUTE_REVIEWED_STORES` 是已核实例外——"一个模块独占一个自带 schema 的数据库",当前只有 `large_document/job_ledger.py`(`data/parser_jobs.sqlite3`)。两表都只许减不许增;登记例外必须同时满足单一 SQL 执行者、单一 schema 所有者、外部只读走 persistence 三条守卫。索引库的业务 SQL 不走这个口子。

### 3.5 EPUB 处理与检索标准

EPUB 与 DOCX 共用文本语料通道(`corpus/raw_docx/`),不经 MinerU / PDF 视觉解析管线;`import_orchestrator.index_text_document` 单本解析发布,不重建全库。

- **提取**:`extractors.py` 按 `EPUB_TEXT_BLOCKS` 白名单(p / h1-h6 / blockquote / li / pre / dd / dt / figcaption / address)决定段落边界;命名空间 `EPUB_NS`(idpf 2007/ops);`source_id` 形如 `epub-<hash>`。新增可提取块类型必须同时考虑检索与对齐两侧的影响,不得只改一边。
- **页码原则(EPUB 最高守则)**:**只采用出版方提供的 page-list / pagebreak,绝不按屏幕重排生成页码**。映射方法枚举固定为 `epub_page_list`(EPUB页码表)与 `epub_pagebreak`(EPUB分页标记),前端查表 `06-pure.js` 的 `mappingMethodLabel`。无出版方页码时如实标注 `uncalibrated`,不猜、不补、不推算——这是引用定位可信度的根基。
- **检索**:全文检索走与 PDF/Word 相同的 `searchable_paragraphs` + FTS5 trigram;`source_type` 取值固定 `{all, word, epub, pdf}`,后端在 `search/engine.py` 归一,前端 `20-search.js` / `30-library.js` 的 facet 判定与之保持一致(EPUB 在 DB 里可能挂在 `source_type == "word"` 下,靠 `source_format == "epub"` 区分,两侧判定逻辑必须同步改)。
- **元数据**:导入时从 OPF 填好(来源显示"EPUB 元数据");「自动识别 / 重新识别」读 PDF 页面,仅 `source_type === 'pdf'` 显示;EPUB 走「查图书信息」+ 手动。书目信息面板对 PDF 与 EPUB 共用,UI 门不得再写成 `source_type==='pdf'` 独占。
- **对齐**:EPUB 是自动对齐的一等公民(`alignment/generation.py`:"自动对齐只支持 PDF 和 EPUB 文献");对照阅读、作品组成员均含 EPUB。
- **导出**:EPUB 导出(`export/epub.py`)与 Markdown 导出共享 `export/normalize.py` 规范化层与同一 `PageMarker`;渲染分叉只在各自 renderer 里(Markdown 渲染成 `<!-- printed_page: N -->` 注释,EPUB 渲染成 EPUB 3 `pagebreak` 锚 + page-list nav)。页码模式默认 `printed`(`preferences.py` 的 `DEFAULT_PAGE_MARKER_MODE`)。改页码策略时两格式必须同步验证。

### 3.6 运行 / 测试 / lint 命令(权威)

> 本机 PATH 上的 `python` 是 Windows Store 桩(不可用),`py -3` 太旧(3.8)。**一律用项目 venv 的解释器**:`D:\ME_Finder\.venv-windows\Scripts\python.exe`(Python 3.12)或 `py` 启动器。以下命令在**仓库根目录**执行;测试用 `-t .` 从根发现,源码经 `from src.me_finder ...` 导入,**无需设置 `PYTHONPATH`**。
>
> ⚠️ **别把裸 `python` 放进管道**。桩不仅自身不可用,放在管道末端(如 `长脚本 | python -c ...`)时它会立即报错退出(exit 49),经 SIGPIPE 把**上游正在运行的命令一并打断**——曾导致一次生产库 force 重跑跑到第 1 个 run 就半途中断、库处于半迁移状态(靠事先备份才安全补齐)。管道各段一律用 venv 全路径解释器,或先 tee 到文件、再用 venv 解释器单独解析。**碰生产库的长命令尤其不要串裸 `python` 管道。**

**全量测试(发布门禁,与 CI 一致):**

```bash
.venv-windows/Scripts/python.exe -m unittest discover -t . -s tests
```

**全量并行测试(可选,本地开发提速,不替代 CI / 发布串行门禁):** 多进程隔离 `os.chdir`,首次按文件体积估算分桶并将各模块耗时缓存到系统临时目录(不污染仓库),后续自动 LPT 均衡调度;支持 `-j N`、`--seed N`(乱序查顺序依赖)与指定模块列表:

```bash
.venv-macos312-arm64/bin/python scripts/run_tests_parallel.py
.venv-windows/Scripts/python.exe scripts/run_tests_parallel.py
```

**跑单个模块 / 单个用例(快速迭代):**

```bash
.venv-windows/Scripts/python.exe -m unittest tests.test_alignment_anchor_gates
.venv-windows/Scripts/python.exe -m unittest tests.test_alignment_anchor_gates.ClassName.test_method
```

**真实浏览器回归(CI 门禁;本机可选):** 需先 `pip install -r requirements-browser-tests.txt`,并装有 Google Chrome;默认跳过,`MEFINDER_BROWSER_TESTS=1` 开启:

```bash
MEFINDER_BROWSER_TESTS=1 .venv-windows/Scripts/python.exe -m unittest tests.test_browser_regression
```

**Lint(pyflakes,门禁):** CI 用 `pipx run ruff check .`。venv 内默认未装 ruff/pipx;本机跑需先 `.venv-windows/Scripts/python.exe -m pip install ruff` 后 `.venv-windows/Scripts/python.exe -m ruff check .`,或直接依赖 CI 的 lint job。规则集仅 `["F"]`,须零新增告警。

**启动无头 Web 服务(浏览器里看真实数据):**

```bash
$env:PYTHONPATH="D:\ME_Finder\src"; & D:\ME_Finder\.venv-windows\Scripts\python.exe -m me_finder serve --host 127.0.0.1 --port 8765
```

默认库是 `DEFAULT_DATABASE_PATH`(较小的开发库,非用户真实库)。SQLite 会被占用,验证完停掉进程释放端口/DB。web.py 在 import 时一次性拼装 HTML,改模板后浏览器要**重启 serve 进程**才生效(reload 不够)。

**更新前端装配指纹基线**(改 index.html / static 下 CSS·JS 后 `test_frontend_assets.py` 会失败,取新值填回 `BASELINE_BYTES` + `BASELINE_SHA256`):

```bash
PYTHONPATH=src .venv-windows/Scripts/python.exe -c "import tests.test_frontend_assets as t,hashlib;p=t.HTML.encode('utf-8');print(len(p),hashlib.sha256(p).hexdigest())"
```

**Windows 打包(本机环境实录):**

> **本机打包反复失败的三个固定原因(按构建阶段先后),照下面预处理即可一次过:**

- **① 门禁测试(最先跑)—— GBK locale 坑**:两脚本打包前都跑全量 unittest。本机默认 GBK(cp936),部分用例用 `Path.read_text()` 无编码读 UTF-8 golden 文件会 `UnicodeDecodeError`(CI 在 UTF-8 下不复现,故 release notes 里"2277 全过")。**打包/跑门禁前设 `$env:PYTHONUTF8="1"`** 复刻 CI 行为即全绿。
- **② PyInstaller `--clean`(测试后)—— sidecar 文件锁坑**:桌面开发版 onedir 的 MCP sidecar(MCP 客户端连着的 `dist\MEFinder\MEFinderMCP.exe` 活实例,常有 1~2 个)会锁住文件,`--clean` 删不掉报 `PermissionError: [WinError 5] 拒绝访问`。**打包前先 `Get-Process | ? { $_.Path -like 'D:\ME_Finder\dist\MEFinder\*' }` 查出并 `Stop-Process -Force`**(会中断活动 MCP 会话,下次调用自动重起)。
- **③ Inno 编译(最后一步)—— 必须用 Inno 7 而非 6**:`installer\MEFinder.iss` 引用 `compiler:Languages\ChineseSimplified.isl`,而 **Inno Setup 6 不带简体中文语言文件,只有 Inno 7 带**(`ChineseSimplified.isl` / `ChineseTraditional.isl`)。用 6 会报 `Couldn't open include file ... ChineseSimplified.isl`。**务必 `-ISCCPath "C:\Users\xfx\AppData\Local\Programs\Inno Setup 7\ISCC.exe"`。**
- **Inno Setup 位置(本机 per-user 安装,不在 `Program Files`)**:6.7.3 在 `C:\Users\xfx\AppData\Local\Programs\Inno Setup 6\ISCC.exe`,7.0.2 在 `C:\Users\xfx\AppData\Local\Programs\Inno Setup 7\ISCC.exe`。`Find-InnoCompiler` 自动定位时 **7 优先于 6**,不显式传 `-ISCCPath` 也会选 7;手动排查别只看 `Program Files (x86)`。
- **解释器**:两脚本默认 `py -3`(本机是 3.8,不可用)。**必须**传 `-PythonExe`/`-PackagerPythonExe` 指向 venv:`D:\ME_Finder\.venv-windows\Scripts\python.exe`(3.12 x64,已装 PyInstaller 6.21)。
- **正式安装包**:`$env:PYTHONUTF8="1"; powershell -ExecutionPolicy Bypass -File .\build_windows_installer.ps1 -PythonExe <venv> -PackagerPythonExe <venv> -ISCCPath "…\Inno Setup 7\ISCC.exe"` → 产 `release\MEFinder-v<ver>-windows-setup.exe` + `.sha256.txt`。若测试与 payload 已在本轮构建校验通过、只差 Inno 一步,可直接 `& "…\Inno Setup 7\ISCC.exe" "/DAppVersion=<ver>" "installer\MEFinder.iss"` 复用现成 payload 出包(输出名/输出目录由 .iss 的 `OutputBaseFilename`/`OutputDir` 决定),再手写 sha256 sidecar。
- **便携版 ZIP**:`build_portable_release.ps1`(同样传 `-PythonExe`/`-PackagerPythonExe`,不需 Inno Setup)→ 产 `release\MEFinder-v<ver>-windows-portable.zip` + `.sha256.txt`;两脚本都会 `--clean` 重建 `dist\MEFinder`,便携脚本结尾会把 `dist\MEFinder\data_root.txt` 还原指向 `dist\MEFinderData` 开发库。

---

## 4. 迭代收尾流程(已授权的仓库实施迭代强制执行)

本节适用于已授权的仓库实施迭代。只读审阅、答疑和待审批方案不执行写入、提交、推送或存档。实施迭代保留 §2.2 的提交门禁与 §2.3 的发布门禁,完成以下五项后才算结束;存档与提交的顺序取决于现有归档策略,不自动改变该策略:

1. **同步测试基线**:全量测试(§3.6 的 unittest 命令);若改了前端/偏好/schema,更新对应指纹、快照、预算断言。
2. **更新文档**:按 §1.1 的"更新时机"列逐项检查——release notes、contracts、README、issues 记录、reports(有实验的话)。检查数量类断言是否全仓一致。
3. **提交仓库**:按 §2.1 格式写提交信息,推送到远端;一次迭代一个主题提交。
4. **压缩上下文(存档)**:执行 `project-save-load` 技能的 **`存档`** 流程。它把本次迭代结论固化进 `.project-memory/`(state / session-summary / todo / decisions / technical-notes / cautions / handover / logs),带脚本校验、去重与脱敏。归档若纳入版本控制,在第 3 项最终提交前完成存档及校验;归档若保持本地忽略,可在提交后存档。完成后在本会话内声明"上下文已交接,新会话可从 `.project-memory/` 恢复(读档)"。**不再手写 `docs/agent/SESSION.md`**——该单文件交接机制已被 `project-save-load` 归档取代。
5. **自检**:确认本次应提交改动无遗漏、`.project-memory/` 校验通过(`validate` 无致命告警)、无 `待核实` 之外的模板占位符残留。既有用户修改、未跟踪文件及本地忽略归档不要求清空,不得为达成工作区干净而提交或删除它们。

遇到外部阻塞时,完成其余可执行工作,明确报告已完成项、未通过门禁及恢复条件;不得声称整体完成,也不得绕过门禁提交或发布。

> 交接载体的唯一真相是 `.project-memory/`(由 `project-save-load` 维护)。存/读档的具体文件结构、读取顺序、冲突处理规则以该技能的 `SKILL.md` 与 `references/schema.md` 为准,本文件不重复描述。

---

## 5. 会话启动清单

新会话的第一组动作:

1. 读本文件(或经 `CLAUDE.md` 的 `@AGENTS.md` 自动加载)。
2. 执行 `project-save-load` 技能的只读 **`读档`** 流程,从现有 `.project-memory/` 恢复工作状态(handover → state → todo → cautions → decisions → technical-notes → 最新 log)。自动读档仅恢复背景,不构成停止点,也不授权执行旧 TODO;不初始化或修订归档。
3. 用 `git log --oneline -15` 与当前工作区校对归档;本地日志不能证明远端状态,涉及推送结论时另行核验远端。归档缺失或过时,在当前回复中说明,以已核实的工作区证据为准继续可开展的任务;初始化、修订及冲突记录写入留到已授权的存档流程。
4. 存在当前用户任务时,读档后继续当前任务。仅用户单独要求“读档”时报告状态后停止;只有用户要求继续项目工作时,才从归档“未完成 / 下一步”选择任务。
