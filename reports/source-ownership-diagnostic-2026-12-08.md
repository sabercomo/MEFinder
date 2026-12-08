# 2026-12-08：PR #30 只读诊断复测

用 macOS arm64 自带 `/usr/bin/sqlite3` 3.43.2，对同一份合成 SQLite 副本运行三个脚本；65 个来源、260 个作品、64,000 段、8,035 个锚点、18,000 个 PDF 页记录（文件约 345 MiB）。每种输出都为空，运行前后文件 SHA-256 一致。未读取用户库。

| 脚本 | 耗时 | 峰值 RSS |
| --- | ---: | ---: |
| 当时的 main（`1b4fe62`） | 1.91 s | 26.9 MiB |
| PR 原版（`4bd06a2`） | 7.76 s | 522.6 MiB |
| 复审补丁 | 2.08 s | 89.9 MiB |

相对 PR 原版峰值 RSS 降约 83%，运行时间接近原 main；更全面的诊断仍有额外开销，不承诺任意库的常量内存。图若损坏且每个作品可达大量不同归属，仍须为不同的 `(work_id, owner)` 生成状态。

另用 40 份含缺失引用、归属矛盾和父作品链的固定种子小库比较，PR 原版与复审补丁的 6,517 条现有 findings 六列逐项相同。

功能侧，系统 CLI 3.43.2 的实际回归覆盖转义键/超界整数和前置、中间、多处 NUL，并验证字面反斜杠不会被当成 NUL。项目 Python 的 SQLite 3.49.1 校验完整 ID。兼容旧库未知字段、拒绝假归属、父链和循环，以及只读哈希验证见 `tests.test_source_ownership_diagnostic_json`、`tests.test_source_ownership_diagnostic_chains` 与 `tests.test_source_replace_ownership`。

## 复测

在仓库根目录，用项目 Python 的全路径替换下文 `<项目 Python>`。仅对新建临时库操作。以下脚本生成同规模的健康夹具；SQLite 文件的物理字节会随运行库版本变化。

```sh
scratch=$(mktemp -d)
db="$scratch/benchmark.sqlite3"
<项目 Python> - "$db" <<'PY'
import json, sqlite3, sys
from src.me_finder.persistence.index_schema import SCHEMA
from tests.source_ownership_diagnostic_fixtures import source, volume

with sqlite3.connect(sys.argv[1]) as c:
    c.executescript(SCHEMA)
    for n in range(65):
        sid = f"S{n:03}"
        source(c, sid)
        volume(c, sid+"-V", sid)
        for j in range(4):
            wid = f"{sid}-W{j}"
            raw = json.dumps(dict(work_id=wid, volume_id=sid+"-V", parent_work_id=sid+"-W0" if j else None))
            c.execute("INSERT INTO works (work_id,volume_id,source_type,payload_json) VALUES (?,?,'pdf',?)", (wid,sid+"-V",raw))
    line = "Synthetic paragraph used to measure ownership audit. " * 9
    for i in range(64000):
        sid, pid = f"S{i%65:03}", f"P{i:08}"
        vid, wid, page = sid+"-V", f"{sid}-W{i%4}", i//8
        raw = json.dumps(dict(source_file_id=sid,volume_id=vid,work_id=wid,paragraph_id=pid,
            paragraph_index=i,citation_page_start=str(page+1),citation_page_end=str(page+1),
            citation_page_verified=True,pdf_page_start_index=page,pdf_page_end_index=page,
            line_index=i%8,page_display=str(page+1),prefix_page_labels=[],source_type="pdf"))
        c.execute("""INSERT INTO paragraphs(paragraph_id,source_file_id,volume_id,work_id,source_type,
            paragraph_index,eligible_for_search,text_raw,normalized_text,compact_text,plain_text,payload_json)
            VALUES(?,?,?,?,'pdf',?,0,?,?,?,?,?)""", (pid,sid,vid,wid,i,line,line,line,line,raw))
        if i % (8*65) < 65:
            raw = json.dumps(dict(source_file_id=sid,start_paragraph_id=pid,end_paragraph_id=pid))
            c.execute("INSERT INTO page_anchors(paragraph_id,payload_json) VALUES(?,?)", (pid, raw))
    page_text = "synthetic OCR paragraph repeated for volume size " * 100
    for i in range(18000):
        sid, page = f"S{i%65:03}", i//65
        raw = json.dumps(dict(source_file_id=sid,pdf_page_index=page,text_raw=page_text,source_type="pdf",text_length=len(page_text)))
        c.execute("INSERT INTO pdf_pages(source_file_id,pdf_page_index,payload_json) VALUES(?,?,?)", (sid,page,raw))
PY
git show 1b4fe62:docs/issues/source-replace-ownership-readonly.sql > "$scratch/main.sql"
git show 4bd06a2:docs/issues/source-replace-ownership-readonly.sql > "$scratch/initial-pr.sql"
shasum -a 256 "$db"
for script in "$scratch/main.sql" "$scratch/initial-pr.sql" docs/issues/source-replace-ownership-readonly.sql; do
  /usr/bin/time -l /usr/bin/sqlite3 -readonly -batch -bail "$db" < "$script"
done
shasum -a 256 "$db"
```
