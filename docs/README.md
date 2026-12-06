# JSON 写法总纲（给 AI 看） / JSON Authoring Master Guide (for AI)

这份文档的对象是**生成 JSON 的 AI**，不是终端用户。终端用户看根目录 `README.md`。
每一类格式的**完整字段语义**在对应的分类手册里；本篇讲跨格式通用的规则。

This document targets **AIs that generate JSON**, not end users. End users should read the
root `README.md`. The **complete field semantics** of each format family live in its own
manual; this page covers the rules shared across all formats.

## 0. 四条铁律 / The four iron rules

1. **顶层必须有 `kind`**。`kind` 决定用哪个 handler 构建文件。写错 / 缺失 → 直接报错，不会猜。
   **The top level must have `kind`.** `kind` decides which handler builds the file. Wrong or
   missing → immediate error, no guessing.
2. **能保留 `native` 就保留**。`native` 是原文件的 base64 字节，存在时往返走字节级、100% 还原；删掉它才会从对象重建（可能降级为内容级）。
   **Keep `native` whenever possible.** `native` holds the original file's base64 bytes; when
   present, roundtrips are byte-level and 100% faithful. Removing it forces a rebuild from the
   object (possibly downgraded to content-level).
3. **`content` 里写字节和内容，`meta` 里写描述**。构建器只信 `content`；`meta` 是给人看的摘要，改 `meta` 永远不会改变产物。
   **Bytes and content go in `content`; descriptions go in `meta`.** The builder trusts only
   `content`; `meta` is a human-readable summary — changing `meta` never changes the output.
4. **不确定就先跑往返**。生成后跑 `python -m fileobj roundtrip 目标文件`，看 `verdict`。`byte-identical` 最好，`content-level` 可接受，`rebuilt` 说明细节丢了。
   **When unsure, run a roundtrip first.** After generating, run
   `python -m fileobj roundtrip <file>` and check the `verdict`: `byte-identical` is best,
   `content-level` acceptable, `rebuilt` means details were lost.

## 1. 对象的统一骨架 / The unified object skeleton

所有 fileobj 对象共享同一个骨架，理解这五层就够了：

All fileobj objects share one skeleton; these five layers are all you need:

```jsonc
{
  "schema": 1,                 // 固定 1，可省略（构建时自动补） fixed 1, optional (auto-filled)
  "kind": "text",              // 必填：决定 handler，见下表 required: picks the handler, see table
  "format": "txt",             // 规范格式名（jpg 归一为 jpeg），可省略 canonical format, optional
  "lossless": true,            // 声明的保真级别：true / "content" / false declared fidelity level
  "meta": {                    // 摘要层：构建时一般不读，可省略 summary layer, usually unread
    "size": 123, "sha256": "…", "magic": "…"
  },
  "content": { … }             // 内容层：真正的载荷，各 kind 不同 payload layer, per kind
}
```

**两层语义** / **The two-layer semantics**:

| 层 Layer | 谁读它 Who reads it | 改了会怎样 If changed |
|---|---|---|
| `meta` | 人、预览器、检查工具 humans, previewers, inspectors | 不影响构建产物 output unaffected |
| `content` | 构建器 the builder | **直接决定产物字节 directly decides output bytes** |

## 2. kind 速查表 / kind quick reference

| kind | 格式 formats | 内容位置 content location | 手册 manual |
|---|---|---|---|
| `text` | txt/md/tex/url/reg/json/mp | `content.text` | other-docs.md |
| `markup` | html/htm/xml/svg/rtf/mhtml | `content.text` + `meta` 元素树 element tree | other-docs.md |
| `binary` | 7z/rar/msi/psd/dpx/… 透传类 passthrough | `content.data`（base64 blob） | other-docs.md |
| `image` | png/jpeg/gif/bmp/webp/tiff/ico/cur | `meta` + `content.pixels` / `native` / `frames` | images.md |
| `audio-pcm` | wav | `content.channels/sample_rate/bits/data` | audio-video.md |
| `audio-stream` | mp3/flac/aac 系 family | `content.data` + tags | audio-video.md |
| `ogg-pages` | ogg/oga/opus/ogv | `content.pages[]` | audio-video.md |
| `midi` | mid/midi | `content.tracks` | audio-video.md |
| `container-boxes` | mp4/mov/webm/… | `content.boxes` + `content.data` | audio-video.md |
| `pdf` | pdf | `meta` + `content.data` | other-docs.md |
| `zip-tree` / `tar-tree` / `gzip` | zip/sb3/tar/gz/tgz | `content.entries` | other-docs.md |
| `ooxml-package` | docx/xlsx/pptx（完整包 full package） | `content.entries` + `native` | office.md |
| `word` / `excel` / `ppt` | 语义包（推荐手写）semantic (recommended) | `blocks` / `sheets` / `slides` | office.md |
| `mesh-lines` / `mesh-stl` / `mesh-ply` / `3mf-package` / `gltf-binary` | 3D | 见手册 see manual | 3d.md |
| `cellular-rle` / `registry` / `shortcut` | rle/mc/reg/lnk | 见手册 see manual | other-docs.md |
| `anim` / `anim3d` | 动画场景（jsontool，非 fileobj）animation scenes | `sprites/objects` + `timeline` | audio-video.md / anim3d.md |

## 3. base64 blob 的标准形态 / The standard blob shape

字节一律用**三件套**，全项目统一：

Bytes always use the same **three-field blob**, project-wide:

```jsonc
{"encoding": "base64", "data": "iVBORw0KGgo…", "size": 77}
```

- `size` 是**解码后**的字节数，用于校验；写错会被检查工具标出（构建不强制）。
  `size` is the **decoded** byte count, for validation; wrong values are flagged by
  inspectors (not enforced at build time).
- `data` 也可以换成**外接文件节点**（`{path,type,data}`），见 `sidefile.md`——二进制大件推荐外接，JSON 不膨胀。
  `data` may instead be an **external file node** (`{path,type,data}`), see `sidefile.md` —
  recommended for large binaries so the JSON stays small.

### 什么时候用 blob、什么时候用外接 / Blob vs external node

| 场景 Scenario | 用法 Usage |
|---|---|
| 字节 < ~100KB bytes < ~100KB | 直接 base64 blob direct base64 blob |
| 图片/音频等大媒体 large media | 外接节点 external node `{"path":"files/x.png","type":"web","data":"https://…"}` |
| 想让 JSON 保持纯文本可读 keep JSON readable | 外接节点 + `type=b64`（base64 移出去） external node + `type=b64` |

## 4. 保真级别（lossless 的真实语义） / Fidelity levels (what `lossless` really means)

| 值 Value | 承诺 Promise | roundtrip verdict |
|---|---|---|
| `true` | 字节级：JSON → 文件 → JSON 逐字节相同 byte-identical roundtrip | `byte-identical` |
| `"content"` | 内容级：语义内容相同，容器/时间戳/压缩头不保证 same content, container/timestamps/headers not guaranteed | `content-level` |
| `false` | 仅重建：对象视图 → 文件，允许有损 rebuild only, lossy allowed | `rebuilt` |

这是**声明**，构建器不强制校验，但 roundtrip 会给出真实 verdict。AI 报告里引用 verdict，不要只引用声明。

This is a **claim**; the builder does not enforce it, but roundtrip reports the real verdict.
In your report, cite the verdict — not just the claim.

## 5. 字段求值规则（写错会怎样） / Field evaluation rules (what happens when wrong)

| 等级 Level | 行为 Behavior | 例子 Examples |
|---|---|---|
| **严格 strict** | 字段缺失/类型错 → 抛错，退出码非 0 missing/wrong type → error, non-zero exit | `kind` 缺失 missing; wav `sample_rate` 非整数 non-integer; word 块类型不认识 unknown block type |
| **宽容 lenient** | 字段缺失用默认值补，能构建 defaults filled in, build proceeds | `schema` 自动补 1 auto-filled; `meta` 自动补 auto-filled; `line_endings` 默认 lf |
| **退化为透传 passthrough** | 解析不了就保留原字节（`binary`），不丢数据 unparseable → original bytes kept | 未知 3D 扩展名 unknown 3D ext; 无 handler 的容器 no-handler containers |
| **忽略 ignored** | 未知字段留在对象里，构建时不参与 unknown fields kept, unused at build | 多加的 `_comment`、`_gui_test_marker` |

**判断规则**：语义 handler 对"内容必需字段"严格（缺了就造不出文件）；对"描述字段"宽容；透传 handler 对一切都宽容（字节都在）。给 AI 的实操建议：

**The rule**: semantic handlers are strict about "content-required fields" (without them no
file can be built), lenient about descriptive fields; passthrough handlers are lenient about
everything (the bytes are all there). Practical advice for AIs:

- 只写文档里列出的字段。 Only write fields documented in the manual.
- 想加注释用 `_` 前缀（构建器忽略）。 Prefix comments with `_` (ignored by the builder).
- 不要改已有字段的类型（比如把 `blocks` 从数组写成字符串）。 Never change a field's type
  (e.g. `blocks` from array to string).

## 6. 生成 → 构建的标准流程 / The generate → build workflow

```bash
# 1) 按 category 手册生成 scene.json / generate scene.json per the category manual
# 2) 结构校验（可选） structure check (optional)
python -m fileobj tree scene.json
# 3) 按目标扩展名构建（自动选 handler） build by target extension (handler auto-picked)
python -m jsontool tran scene.json -o scene.docx
# 4) 自证 / prove it
python -m fileobj roundtrip scene.docx
```

需要外接媒体时 / with external media:

```bash
python -m jsontool external scene.json -o bundle.zip
```

低内存（大文件）加 `-M`。CLI/GUI/Web 三种入口共用同一套 handler，产物一致。

Add `-M` for low-memory mode (large files). CLI / GUI / Web share the same handlers and
produce identical output.

## 7. 分类手册 / Category manuals

- `images.md` — 图片（像素/帧/ICO） images (pixels/frames/ICO)
- `audio-video.md` — 音频 / 视频 / 2D 动画 audio / video / 2D animation
- `anim3d.md` — 3D 视频场景 3D video scenes
- `office.md` — Word / Excel / PowerPoint
- `other-docs.md` — 文本 / 标记 / 系统文件 / 归档 / PDF text / markup / system files / archives / PDF
- `3d.md` — 网格模型 mesh models
- `sidefile.md` — 外接文件协议 v2（path/type/data + add 端口） external file protocol v2
