# ooxml-bridge：OOXML 语义包设计 / OOXML semantic package design

把 `.docx` / `.xlsx` / `.pptx` 摊成**可读写的对象**，改完再压回合法文件。双向。
Expand `.docx` / `.xlsx` / `.pptx` into **read-write objects**, then pack them back into valid files. Bidirectional.

不是又一个 `python-docx` 包装。三个库各管一摊、只能操作文件；这里给三种格式**同一套包模型**，并且做到"没碰过的东西一个字节都不动"。
Not another `python-docx` wrapper. The three mainstream libraries each handle one format and only files; this gives all three **one package model** and guarantees untouched parts stay byte-identical.

## 1. 为什么值得自己写一层 / Why this layer exists

一个 OOXML 文件本质是 **zip + 一堆 XML + 关系表**。真正的难点不在解析，在**回去的时候别把文件搞坏**：
An OOXML file is essentially **zip + XML parts + relationship tables**. The hard part is not parsing but **not breaking the file on the way back**:

- 命名空间前缀（`mc:Ignorable="w14 w15"`）一旦被序列化器丢掉，Word 直接报"内容有问题"。 / Drop namespace prefixes (`mc:Ignorable="w14 w15"`) and Word reports corrupt content.
- 没认出来的部件（缩略图、嵌入对象、自定义 XML）如果被丢弃，文件就残了。 / Discard unrecognized parts (thumbnails, embedded objects, custom XML) and the file is damaged.
- `sharedStrings` 的索引池对不上，Excel 会拒绝打开。 / Break `sharedStrings` index pool and Excel refuses to open.
- `sheetData` 里行、列没按升序，openpyxl 读出来是空的。 / Unsorted `sheetData` rows/columns make openpyxl read nothing.

这些坑逐条踩过，也逐条写进了测试。 / Each pitfall was hit and then pinned down by a test.

## 2. 三层结构 / Three layers

```
 .docx / .xlsx / .pptx
        │  zipfile
 ┌──────▼──────────────────────────────────┐
 │ OPC 层  opc.py   / OPC layer            │  部件·关系·内容类型 / Part · Relationship · ContentTypes
 │ 未改动的部件原字节透传 / untouched parts pass through byte-for-byte
 └──────┬──────────────────────────────────┘
        │  lxml
 ┌──────▼──────────────────────────────────┐
 │ DOM 层  / DOM layer                     │  命名空间感知；保留前缀·注释·空白 / namespace-aware; keeps prefixes, comments, whitespace
 └──────┬──────────────────────────────────┘
 ┌──────▼──────────────────────────────────┐
 │ 语义层  model/word.py sheet.py slide.py │  Paragraph/Run/Table · Worksheet/Cell · Shape
 └──────┬──────────────────────────────────┘
 ┌──────▼──────────────────────────────────┐
 │ 编解码  codec.py / jsonio.py / docgen.py│  文件 ⇄ JSON 对象 ⇄ 文件 / file ⇄ JSON ⇄ file
 └─────────────────────────────────────────┘
```

模型对象**持有 XML 元素引用**，不复制数据。改 `paragraph.text` 就是改 DOM，保存时只有脏部件重新序列化 —— 对象表示和文件表示永远只有一份真相。
Model objects **hold XML element references** instead of copying data. Setting `paragraph.text` edits the DOM; only dirty parts are re-serialized on save — one source of truth for object and file representations.

## 3. 两种 JSON，别混 / Two JSON channels, don't mix

| 通道 Channel | 内容 Content | 体积 Size | 用途 Purpose | 可逆性 Reversibility |
|---|---|---|---|---|
| **语义视图**（默认） / Semantic (default) | 段落/表格/单元格/形状 / paragraphs, tables, cells, shapes | 几 KB / a few KB | 给人看、给程序改、从零生成 / human view, programmatic edits, from-scratch generation | 结构可重建；图片/样式主题不含 / structure rebuildable; images/styles excluded |
| **完整包视图**（`--full`） / Full package | 所有 part 的 XML/二进制 + 关系 + 内容类型 / all parts + rels + content types | 与原文件相当 / ~original size | 搬运、备份、无损往返 / transfer, backup, lossless roundtrip | **逐部件字节一致** / byte-identical per part |

## 4. 快速开始 / Quick start

```bash
python -m ooxml_bridge inspect samples/sample.docx
python -m ooxml_bridge to-json samples/sample.docx -o doc.json          # 语义对象 / semantic
python -m ooxml_bridge to-json samples/sample.docx -o doc.full.json --full
python -m ooxml_bridge from-json doc.full.json -o restored.docx
python -m ooxml_bridge verify samples/sample.pptx
python -m ooxml_bridge parts samples/sample.xlsx
python -m ooxml_bridge extract samples/sample.docx --part /word/document.xml -o document.xml
python -m ooxml_bridge new docx -o empty.docx
python examples/demo.py                                                 # 三格式读写全流程 / full read-write demo
```

```python
from ooxml_bridge import Word, Sheet, Slide

# Word
doc = Word.open("a.docx")
doc.paragraphs[0].text = "新标题 / New title"   # 保留第一个 run 的字符格式 / keeps first run formatting
for run in doc.paragraphs[1].runs:
    if run.bold:
        run.text = "加粗改这里 / Edit bold run"
doc.add_heading("新章节 / New section", 2)
t = doc.add_table(2, 3)
t.cell(0, 0).text = "表头 / Header"
doc.save("b.docx")

# Excel
wb = Sheet.open("a.xlsx")
ws = wb.sheets[0]
print(ws["B2"], ws.cell("C2").formula)     # 值 / 公式 / value / formula
ws["D1"] = "毛利 / Margin"
ws["D2"] = "=B2*0.3"                       # 写入公式 / write formula
ws2 = wb.add_sheet("新表 / New sheet")      # 自动补 part / 关系 / 内容类型 / adds part, rel, content type
ws2["A1"] = "hello"
wb.save("b.xlsx")

# PowerPoint
prs = Slide.open("a.pptx")
prs.slides[0].shapes[0].text = "改标题 / Edit title"
page = prs.add_slide()
page.add_textbox("新文本框 / New textbox", left=914400, top=914400)   # 单位 EMU / EMU units
prs.save("b.pptx")
```

## 5. 能力矩阵 / Capability matrix

| 能力 Capability | docx | xlsx | pptx |
|---|:--:|:--:|:--:|
| 拆包/装包（字节级保真） unpack/repack (byte-faithful) | ✅ | ✅ | ✅ |
| 语义对象读写 semantic object read/write | ✅ | ✅ | ✅ |
| 编辑后回写（第三方库可读） write-back readable by 3rd-party libs | ✅ | ✅ | ✅ |
| 完整包 JSON 无损往返 full-package JSON lossless roundtrip | ✅ | ✅ | ✅ |
| 语义 JSON → 新文件 semantic JSON → new file | ✅ | ✅ | ❌（见下 / see below） |
| 新增段落/表格 add paragraphs/tables | ✅ | — | — |
| 新增工作表 add worksheets | — | ✅ | — |
| 新增幻灯片/文本框 add slides/textboxes | — | — | ✅ |

**pptx 为什么不能从语义 JSON 凭空生成**：`presentation.xml` 必须引用主题、母版、版式，缺一个 PowerPoint 就报错。造一套合法的 theme/master/layout 是另一个工程（且没有 Office 可验证，不敢写个"大概能开"的东西糊弄）。要生成 pptx，用 `Slide.open(模板).add_slide()`，或者走 `--full` 通道。
**Why pptx cannot be generated from semantic JSON**: `presentation.xml` must reference a theme, master, and layout; miss one and PowerPoint errors. Building a valid theme/master/layout is another project (and without Office to verify, no "probably opens" guesses). Use `Slide.open(template).add_slide()` or the `--full` channel.

## 6. 保真策略 / Fidelity strategy

1. **未修改的 part：原字节透传**，不重新序列化。 / Unmodified parts: pass through raw bytes, never re-serialize.
2. **修改的 part**：`lxml` 原地改，序列化时保留根节点的完整 `nsmap`（包括没用到的前缀声明）、注释、`xml:space="preserve"` 空白。 / Modified parts: edit in place with `lxml`, preserve full root `nsmap` (including unused prefixes), comments, and `xml:space="preserve"` whitespace.
3. **内容类型表**：没有增删部件就不动它，避免无意义的格式漂移。 / Content types: leave untouched when no parts were added/removed, avoiding pointless format drift.
4. **zip 时间戳固定**为 1980-01-01，同一个包重复保存字节完全一致 —— 可以拿哈希做 diff。 / Pin zip timestamps to 1980-01-01 so repeated saves are byte-identical — hash diff works.

测试里的硬指标：`docx/xlsx/pptx` 各 18/10/40 个部件，往返后**每一个的 sha256 都相同**。
Hard test metric: 18/10/40 parts respectively; **every sha256 matches** after roundtrip.

## 7. 已知边界 / Known limits

- **不解析渲染结果**：不做分页、行高、字体回退这些排版计算。 / No rendering: no pagination, line-height, or font-fallback calculations.
- **公式没有缓存值**：读 `=SUM(...)` 拿到的是公式文本，不是计算结果（文件里本来就没有缓存）。 / No formula cache: `=SUM(...)` returns formula text, not a computed value (none is stored in the file).
- **语义 JSON 不含图片二进制**：只有 `rId` 和路径引用，防止 JSON 爆掉。 / No image bytes in semantic JSON: only `rId` and path references, keeping JSON small.
- **加密文档、老二进制格式**（`.doc/.xls/.ppt`）不支持 —— 那不是 OOXML。 / No encrypted documents or legacy binary formats (`.doc/.xls/.ppt`) — those are not OOXML.
- **Word 的复杂域、内容控件、批注**原样保留但不建模，只能通过 `pkg.part(...).root` 直接操作 DOM。 / Complex Word fields, content controls, and comments are preserved but unmodeled; use `pkg.part(...).root` for direct DOM access.

## 8. 测试 / Tests

```bash
python tests/test_bridge.py        # 36 项 / 36 items
```

覆盖：包层往返保真 / 未知部件透传 / 关系增删 / Word run 级格式保留 / 表格读写 / 日期样式识别 / sharedStrings 只读无副作用 / 幻灯片增页 / 三条 JSON 通道 / CLI 全命令。
Coverage: package roundtrip fidelity, unknown-part passthrough, relationship add/remove, Word run-level formatting, table read/write, date-style detection, read-only sharedStrings, slide insertion, three JSON channels, all CLI commands.

验证方式不靠自家代码自证：编辑结果一律用 `python-docx`、`openpyxl`、`python-pptx` 读回来断言，往返保真用 sha256 逐部件比对。
Verification never self-certifies: edited results are read back with `python-docx`, `openpyxl`, `python-pptx`; roundtrip fidelity uses per-part sha256 comparison.

## 9. 目录 / Layout

```
ooxml_bridge/
  opc.py       包层：Part / Relationship / Package / OPC layer
  ns.py        命名空间、关系类型、内容类型常量 / namespaces, relationship & content type constants
  codec.py     格式识别 + 打开/保存 / format detection + open/save
  media.py     媒体部件抽取 / media part extraction
  model/
    word.py    Word / Paragraph / Run / Table / Cell
    sheet.py   Sheet / Worksheet / Cell / SharedStrings
    slide.py   Slide / SlidePage / Shape / Picture / TableFrame
  jsonio.py    JSON 表示与还原 / JSON representation & restore
  docgen.py    语义 JSON -> 新 docx/xlsx / semantic JSON -> new docx/xlsx
  cli.py       命令行 / CLI
examples/      三格式读写演示 / read-write demo for all three formats
tests/         样本生成 + 36 项回归测试 / sample generation + 36 regression tests
```
