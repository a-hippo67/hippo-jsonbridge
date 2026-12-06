# Office（docx/xlsx/pptx）JSON 写法 / Office (docx/xlsx/pptx) JSON Authoring

三种形态，判定顺序：**语义包 → 完整包 → ooxml-package**。
写 AI 手写的 JSON 用语义包；机器导出（`to-json`）拿到的是完整包。

Three forms, decision order: **semantic package → full package → ooxml-package**.
AI-authored JSON uses semantic packages; machine export (`to-json`) yields full packages.

| 形态 Form | kind | 用途 Purpose | 保真 Fidelity |
|---|---|---|---|
| 语义包 semantic | `word`/`excel`/`ppt`（或 or `docx`/`xlsx`/`pptx`） | AI 从零生成文档 generate from scratch | rebuilt（全新文件 brand-new file） |
| 完整包 full | `ooxml-package` | 原样往返已有文件 roundtrip existing files | native 在 → byte-identical |
| 语义视图 semantic view | `word` 等由 `load` 产生 from `load` | 人读/预览 human reading / preview | 视图，不参与构建 view only |

## 1. 语义包 Word（`kind=word` 或 `docx`） / Semantic Word (`kind=word` or `docx`)

`blocks` 必填 / `blocks` required:

```jsonc
{
  "kind": "word",
  "title": "演示文档",
  "blocks": [
    {"type": "paragraph", "text": "一级标题", "style": "Heading1"},
    {"type": "paragraph", "text": "正文一段，支持中文。"},
    {"type": "table", "rows": [["列1", "列2"], ["a", "b"]]},
    {"type": "picture", "asset": "files/photo.png",
     "data": {"encoding": "base64", "data": "iVBORw0…", "size": 77}},
    {"type": "math", "expr": "E = mc^2"}
  ]
}
```

**块类型只认四种**，写别的（如 `heading`）直接抛 `JsonSchemaError: 不认识的块类型`：

**Only four block types**; anything else (e.g. `heading`) throws
`JsonSchemaError: unknown block type`:

| `type` | 字段 Fields | 说明 Notes |
|---|---|---|
| `paragraph`（或不写 or omitted） | `text`, `style` | `style` 用 Word 样式名如 `Heading1`、`Title`；未知样式名 → 报错 Word style name; unknown → error |
| `table` | `rows` | 二维数组；行长度可以不齐；单元格可写 `{"text":"…"}` 2-D array, ragged rows OK |
| `picture` / `image` | `data` 或 or `asset` | 图片字节用 blob 或外接节点；两者都给时 `asset` 优先 blob or external node; `asset` wins if both |
| `math` / `formula` | `expr` 或 or `text` | 生成 OMML 公式 produces OMML formula |

`title` 写进 core properties，可省略。
`blocks` 缺失或不是数组 → 严格报错。

`title` goes into core properties, optional. Missing/non-array `blocks` → strict error.

## 2. 语义包 Excel（`kind=sheet` / `xlsx` / `workbook`） / Semantic Excel

`sheets` 必填 / `sheets` required:

```jsonc
{
  "kind": "sheet",
  "title": "成绩表",
  "sheets": [
    {"name": "Sheet1", "rows": [
      ["姓名", "分数", "评价"],
      ["张三", 92, "=IF(B2>90,\"优\",\"良\")"],
      ["李四", 78, null]
    ]}
  ]
}
```

**单元格类型判定**（按 JSON 值本身） / **Cell type decision** (by the JSON value itself):

| JSON 值 Value | 写入结果 Written as |
|---|---|
| int / float | 数值 number |
| bool | 布尔 boolean |
| str 以 `=` 开头 starting with `=` | **公式 formula**（去掉 `=` 存 `<f>`，Excel 打开时计算 stored as `<f>`） |
| str 其他 other strings | 文本 text |
| null / 省略 omitted | 跳过（留空单元格）skipped (empty cell) |
| `{"value":…}` 包装 wrapped | 按 value 类型同样判定 decided by value |

行也可以是 `{"cells":[{"value":"…"}]}`。行长度不齐允许——就是 ragged 表。`sheets[].name` 缺省自动 `Sheet1/2/3…`。

Rows may also be `{"cells":[{"value":"…"}]}`. Ragged rows are allowed. `sheets[].name`
defaults to `Sheet1/2/3…`.

## 3. 语义包 PowerPoint（`kind=slide` / `pptx`） / Semantic PowerPoint

语义生成走 `ooxml_bridge.docgen.build_slide`，字段以 `slides[]` / `shapes[]` 为主。pptx 的语义约束最严：写错布局类型会抛诚实错误，不会静默生成坏文件。**建议先跑 `python -m fileobj roundtrip b.pptx` 验证**。

Semantic generation goes through `ooxml_bridge.docgen.build_slide`, driven mainly by
`slides[]` / `shapes[]`. pptx has the strictest semantic constraints: wrong layout types
throw honest errors instead of silently producing bad files. **Run
`python -m fileobj roundtrip b.pptx` to verify.**

## 4. 合成与切割（页级，GUI/CLI/Web 都有） / Merge & split (page level; GUI/CLI/Web)

- **合成**：两个同类文件语义串接。docx 拼接 blocks、xlsx 纵向拼 sheets 行、pptx 追加 slides；`--package` 模式改走 OPC 包级合并（保留主题/样式，语义冲突时以第一个文件为准）。
  **Merge**: semantic concatenation of same-type files — docx joins blocks, xlsx stacks
  sheet rows, pptx appends slides; `--package` switches to OPC package-level merge
  (themes/styles kept; first file wins on conflicts).
- **切割**：按语义单元拆多文件——docx 按 block、xlsx 按 sheet、pptx 按 slide，每个单元一个独立文件。
  **Split**: into semantic units — docx by block, xlsx by sheet, pptx by slide, one file
  per unit.

AI 生成 JSON 不直接用这层；它是文件级工具（GUI：Office 合成/切割节点；Web：`/api/doc/<id>/merge|split`）。

AI-authored JSON doesn't use this layer directly; it's a file-level tool
(GUI: Office merge/split nodes; Web: `/api/doc/<id>/merge|split`).

## 5. 完整包（`kind=ooxml-package`，原样往返） / Full package (`kind=ooxml-package`, faithful roundtrip)

文件用 `python -m jsontool to-json a.docx -o a.json` 导出时得到：

Exporting with `python -m jsontool to-json a.docx -o a.json` yields:

```jsonc
{
  "kind": "ooxml-package",
  "format": "docx",
  "lossless": "content",
  "meta": {"part_count": 12, "size": 3284, "sha256": "…"},
  "content": {
    "entries": [
      {"path": "/word/document.xml", "content_type": "…",
       "data": {"encoding": "base64", "data": "…", "size": 1234}},
      {"path": "/word/media/image1.png", "data": {"path": "files/image1.png",
       "type": "file", "data": "media/image1.png"}}
    ],
    "native": {"encoding": "base64", "data": "整个 docx 的 base64 whole-docx base64", "size": 3284}
  }
}
```

- 只要 `native` 在，往返 **字节级**还原（尽管声明是 `content`）。
  With `native` present, the roundtrip is **byte-identical** (even though declared
  `content`).
- 删掉 `native` 后按 `entries` 逐 part 重建，**内容级**：part 数据一致，zip 头/时间戳不保证。
  Without `native`, rebuilt per part from `entries` — **content-level**: part data
  matches, zip headers/timestamps not guaranteed.
- `entries[].path` 以 `/` 开头的 part 全路径；`content_type` 是 OPC 内容类型，重建时用它注册 part。
  `entries[].path` is the full part path starting with `/`; `content_type` is the OPC
  content type used to register parts on rebuild.
- 加 `--media` 导出后，二进制 part 变成外接 `file` 节点，JSON 主体瘦身；构建时用 `tran` 会按 JSON 所在目录解析回字节。
  With `--media`, binary parts become external `file` nodes and the JSON slims down; `tran`
  resolves them relative to the JSON folder at build time.

## 6. kind 与扩展名的对应 / kind ↔ extension mapping

| JSON kind | 目标扩展名 Target extension |
|---|---|
| `word` / `docx` | .docx |
| `sheet` / `xlsx` / `workbook` / `excel` | .xlsx |
| `slide` / `pptx` / `ppt` | .pptx |

`tran` 按输出扩展名选 handler，所以 `kind: "word"` 输出 `-o a.xlsx` 会报错（诚实失败，不猜）。

`tran` picks the handler by output extension, so `kind: "word"` with `-o a.xlsx` errors
(honest failure, no guessing).

## 7. 容错与常见坑 / Fault tolerance & pitfalls

| 情况 Case | 结果 Result |
|---|---|
| `blocks` / `sheets` 缺失 missing | 严格报错 strict error |
| 块 `type` 不认识 unknown block type | 严格报错（不会当段落处理）strict error, not treated as paragraph |
| `kind: "word"` 但塞了 `sheets` with `sheets` | 忽略 `sheets`，只按 `blocks` 生成 `sheets` ignored |
| 图片 blob 损坏 corrupt image blob | 构建失败（Pillow 打不开）build fails |
| 公式字符串缺 `=` formula without `=` | 当普通文本写入 written as plain text |
| 多余的 `_` 前缀字段 `_`-prefixed fields | 保留但被忽略，可当注释 kept, ignored, usable as comments |

**AI 生成建议**：优先用语义包，`kind` + `blocks`/`sheets` 就够；需要保留复杂格式（页眉页脚、批注、域）时改用完整包 + `native`。

**Advice for AIs**: prefer semantic packages — `kind` + `blocks`/`sheets` suffices; for
complex formatting (headers/footers, comments, fields) use the full package + `native`.
