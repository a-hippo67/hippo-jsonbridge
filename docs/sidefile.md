# 外接文件协议 v2（path / type / data + add 端口） / External File Protocol v2 (path / type / data + add port)

**一句话**：JSON 里不装重媒体，装"取件凭证"；装配时按凭证取字节、可选转码、放到指定路径。
旧的 `$media` 节点**只读兼容**，不再作为新产出。新协议统一形态：

**In one sentence**: the JSON carries no heavy media, only "pickup tickets"; at assembly
time bytes are fetched by ticket, optionally transcoded, and written to the given path.
The old `$media` node is **read-compatible only** and no longer produced. The new protocol
shape:

```jsonc
{"path": "包内路径 in-package path", "type": "类型 type", "data": "载荷 payload", "add": "可选二次转换 optional second-stage conversion"}
```

## 1. 节点字段语义（逐字段） / Node field semantics (field by field)

| 字段 Field | 类型 Type | 语义 Semantics | 规则 Rules |
|---|---|---|---|
| `path` | str | **产物包内的最终路径**，含目标扩展名 final path inside the output, with target extension | 反斜杠归一为 `/` backslashes normalized; `../` 与盘符剥掉（防逃逸）drive letters stripped; **不会自动改名** never auto-renamed |
| `type` | str | 取字节方式，见第 2 节 how bytes are fetched, see §2 | 必填 required |
| `data` | str / 对象 object | 载荷：URL、路径、位串、base64、JSON 对象等 payload | 类型决定形态 shape depends on type |
| `add` | str | **二次转换端口**（`<src>-<dst>` 或 `json-<ext>`） second-stage conversion port | 先按 type 取字节，再过 add fetch by type, then convert; see §3 |

**求值顺序**：`type` → 字节 → （有 `add` 才）`add` → 写入 `path`。

**Evaluation order**: `type` → bytes → (`add` if present) → written to `path`.

## 2. type 全表 / The full type table

| type | data 形态 data shape | 行为 Behavior | 失败行为 On failure |
|---|---|---|---|
| `dex` | `"0110001011…"` 位串 bit string | 每 8 位一字节，尾部不足补 0 8 bits per byte, zero-padded | 非二进制字符报错 error on non-binary chars |
| `txt` / `text` | 字符串 string | UTF-8 编码成字节 UTF-8 encoded | — |
| `file` | 本地路径 local path | 读文件；相对路径按 **JSON 所在目录**解析（不是 cwd） | 文件不存在 → `ExternalError`，不静默跳过 |
| `web` | URL | 下载；100MB 上限、30s 超时；`--no-net` 可禁 download, 100MB cap, 30s timeout | 超限/超时 → `ExternalError` |
| `b64` / `base64` | base64 字符串 string | 解码为字节（兼容用；不认 `data:` 前缀）decoded | 解码失败报错 error on bad base64 |
| `json-<ext>` | **JSON 对象或 JSON 字符串** object or string | 直接构建目标格式（就是 `add="json-<ext>"` 的简写）builds target directly (shorthand for `add`) | 见第 3.3 节 see §3.3 |

## 3. add 是通用二次端口（不只 JSON） / `add` is a universal second-stage port

**先按 `type` 取字节，再过 `add` 转换**。两类端口：

**Fetch bytes by `type` first, then convert through `add`.** Two port families:

### 3.1 字节→字节端口 `<src>-<dst>` / byte→byte ports

| 端口形态 Port shape | 通道 Channel |
|---|---|
| 双方都是栅格图（png/jpg/jpeg/gif/bmp/webp/tiff/tif/ico） both raster images | Pillow 直接内存转码（RGBA→JPEG 自动铺白底）in-memory transcode |
| 其他任何 `<src>-<dst>` any other | 按源扩展名落临时文件 → `fileobj.load` → `build` 成目标扩展名 temp file → load → build |

例：`"add": "jpg-png"`（下载的 jpg → png）、`"add": "txt-md"`、`"add": "obj-stl"` 都合法。

Examples: `"add": "jpg-png"` (downloaded jpg → png), `"add": "txt-md"`, `"add": "obj-stl"`
are all valid.

### 3.2 下载后转码（典型场景） / Download + transcode (typical case)

```jsonc
{
  "path": "files/example1.png",        // 写目标扩展名 png / target extension
  "type": "web",
  "add": "jpg-png",
  "data": "https://globalimg.sucai999.com/preimg/DBC456/700/DBC456/197/dee9e892c38a36a39927dbc4e79db80.jpg"
}
```

实测：直连下载得到 700×1053 的 jpg → Pillow 转 png → 装配进 zip 的 `files/example1.png`。

Verified: direct download yields a 700×1053 jpg → Pillow converts to png → assembled into
`files/example1.png` inside the zip.

### 3.3 JSON→格式端口 `json-<ext>` / JSON→format ports

`data` 可以是 **JSON 对象**（推荐）或 **JSON 字符串**（会先 parse）。目标格式两条通道：

`data` may be a **JSON object** (recommended) or a **JSON string** (parsed first). Two
channels by target format:

| ext | 通道 Channel |
|---|---|
| `docx` / `xlsx` / `pptx` | ooxml-bridge 语义包（`kind: word/sheet/slide`） semantic packages |
| 其余全部扩展名 all other extensions | jsontool 命名空间：按 JSON 的 `kind` 反建原格式（图片/音频/文本/3D…） rebuild by `kind` |

字符串形态（`type=txt` 先变字节，`add` 再把字节当 JSON） / String form (`type=txt`
makes bytes; `add` treats the bytes as JSON):

```jsonc
{
  "path": "files/example1.docx",
  "type": "txt",
  "add": "json-docx",
  "data": "{\"kind\":\"word\",\"title\":\"t\",\"blocks\":[{\"type\":\"paragraph\",\"text\":\"hello\"}]}"
}
```

对象形态（等价简写） / Object form (equivalent shorthand):

```jsonc
{
  "path": "files/example1.docx",
  "type": "json-docx",
  "data": {"kind": "word", "title": "t",
           "blocks": [{"type": "paragraph", "text": "hello"}]}
}
```

## 4. 外接节点能出现在哪里（消费端） / Where external nodes are accepted (consumers)

同一节点形态被这些地方统一认领，所以外接节点可以出现在几乎任何 `data` 字段里：

The same node shape is accepted uniformly by all of these, so external nodes can appear in
almost any `data` field:

| 消费端 Consumer | 位置 Location |
|---|---|
| `jsontool.sidefile.load_media` | 兼容层入口 compat entry |
| `fileobj.blob.unblob` | 任何 blob 位置（`native`、wav `data`、zip 条目…） any blob slot |
| `ooxml_bridge.jsonio` | ooxml part 的 data |
| `jsontool.anim` / `anim3d` | `assets` 与 picture 块 assets and picture blocks |

## 5. 装配 / Assembly

```bash
python -m jsontool external scene.json -o bundle.zip     # zip
python -m jsontool external scene.json -o ./bundle/      # 目录 folder
python -m jsontool external scene.json -o bundle.zip --no-net
python -m jsontool -M external scene.json -o bundle.zip  # 低内存模式 low-memory
```

Python API：

```python
from jsontool import external
ef = external.resolve(node)                    # 单个节点 -> ExternalFile(path, data, source, mime) single node
files = external.export_external(obj, out_zip) # 整棵 JSON 树里所有外接节点 -> 包 all nodes in tree
raw = external.load_external_bytes(node)       # 只要字节 bytes only
```

装配输出按 `path` 落位；同路径冲突后者覆盖；zip 与目录两种产物形态结构一致。

Output lands by `path`; on path conflicts the later node wins; zip and folder outputs share
the same structure.

## 6. 容错与安全 / Fault tolerance & safety

| 情况 Case | 行为 Behavior |
|---|---|
| `path` 含 `../` / 盘符 drive letters | 自动剥掉，只保留相对路径（防目录穿越）stripped, relative only |
| `type=file` 文件不存在 missing file | `ExternalError`，不会静默跳过 never silently skipped |
| `type=web` 且 `--no-net` | `ExternalError` |
| 下载超 100MB / 超 30s over cap/timeout | 中断报错 aborted with error |
| `add` 端口不认识 unknown port | `ExternalError`，列出支持的端口 lists supported ports |
| `json-<ext>` 的 data 非法 invalid data | `ExternalError`，带原始异常信息 with original exception |
| 旧 `{"$media": "…"}` legacy | 仍可读，按 kind 猜类型；不再产出 still readable; no longer produced |

**AI 生成建议**：媒体一律用外接节点，`path` 写你想要的最终文件名（含目标扩展名）。要转码就加 `add`，不要自己下载后塞 base64——那会让 JSON 体积爆炸。

**Advice for AIs**: always use external nodes for media; write the final file name you want
in `path` (with target extension). To transcode, add `add` — do not download and inline
base64 yourself, that bloats the JSON.
