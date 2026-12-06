# 图片 JSON 写法 / Image JSON Authoring

覆盖 png/jpeg/gif/bmp/webp/tiff/ico/cur。本篇讲清**三种构建路径**的判定顺序、每个字段的真实语义、以及像素视图怎么写。

Covers png/jpeg/gif/bmp/webp/tiff/ico/cur. This page explains the decision order of the
**three build paths**, the real semantics of every field, and how to author the pixel view.

## 1. 构建路径判定（读哪个字段、按什么顺序） / Build path decision (which field, in what order)

`kind=image` 的 build 按这个顺序取内容，命中即停：

The `kind=image` build takes content in this order, first hit wins:

1. `content.native` 存在 → 解 blob（或外接节点）取字节，**原样写出**。字节级保真，和 JSON 里其他任何字段无关。
   `content.native` present → unblob (or external node) and **write bytes as-is**.
   Byte-level fidelity, independent of every other field.
2. 否则 `content.pixels` 存在 → 从像素数组**重建**图像（Pillow 编码）。PNG/BMP 无损；JPEG/WebP 有损重编码。
   Else `content.pixels` present → **rebuild** from the pixel array (Pillow encode).
   PNG/BMP lossless; JPEG/WebP lossy re-encode.
3. 否则 ICO/CUR 走 `content.frames` 逐帧重建（自动重算 ICONDIR）。
   Else ICO/CUR rebuild frame-by-frame from `content.frames` (ICONDIR recomputed).
4. 都没有 → `BuildError`，不会猜。 None → `BuildError`, no guessing.

**推论**：改 `meta.width` 不改变产物；改 `content.pixels` 只在删了 `native` 后才生效。想改图片内容，要么改像素并删 `native`，要么直接改字节（blob）。

**Corollary**: changing `meta.width` never changes the output; changing `content.pixels`
only matters once `native` is removed. To alter image content, either change pixels and
drop `native`, or change the bytes directly (blob).

## 2. 字节级形态（推荐，默认） / Byte-level form (recommended, default)

AI 只需给出 `native`（原文件 base64），构建时 **100% 还原**：

An AI only needs `native` (the original file's base64) — the build is **100% faithful**:

```jsonc
{
  "schema": 1,
  "kind": "image",
  "format": "png",
  "lossless": true,
  "meta": {
    "width": 8, "height": 5, "mode": "RGB", "pil_format": "PNG",
    "animated": false, "frames": 1,
    "size": 77, "sha256": "…"
  },
  "content": {
    "native": {"encoding": "base64", "data": "iVBORw0KGgo…", "size": 77}
  }
}
```

`content.pixels` 是可选的**像素视图**（`width/height/mode/data`），不写也能构建；写了只是给人/工具看。删掉 `native` 才会走像素重建（JPEG 等有损格式会降级）。

`content.pixels` is an optional **pixel view** (`width/height/mode/data`) — the build works
without it; it exists for humans/tools. Pixel rebuild kicks in only when `native` is
removed (lossy formats like JPEG will degrade).

## 3. 像素视图的完整语义（手写重建时用） / Pixel view semantics (for hand-written rebuilds)

```jsonc
"content": {
  "pixels": {
    "width": 3,
    "height": 2,
    "mode": "RGB",                  // Pillow 模式名 Pillow mode name
    "data": [                       // 行优先展平，长度 = w*h*通道数 row-major, len = w*h*channels
      [255,0,0], [0,255,0], [0,0,255],
      [0,0,0],   [128,128,128], [255,255,255]
    ]
  }
}
```

| 字段 Field | 类型 Type | 语义 Semantics |
|---|---|---|
| `width` / `height` | int > 0 | 像素尺寸；缺一即报错 pixel size; error if either missing |
| `mode` | str | `RGB`/`RGBA`/`L`/`P`（P 模式须带 `palette` P needs `palette`）；默认 default `RGB` |
| `data` | 数组 array | 每元素一个像素的通道值列表（0–255）；长度必须 = w×h，通道数由 mode 推 per-pixel channel values; len must equal w×h |
| `palette` | 数组 array | 仅 `mode="P"` 时：索引调色板，每项 `[r,g,b]` only for `P`: index palette, each `[r,g,b]` |

`data` 每项也可以是整数（灰度，仅 `L` 模式）。**不会**自动补齐：长度差 1 都报错。

Each `data` item may also be an int (grayscale, `L` mode only). **No** auto-padding: even a
length off by 1 is an error.

## 4. 外接文件形态（媒体不在 JSON 里） / External file form (media outside the JSON)

```jsonc
{
  "kind": "image", "format": "png", "lossless": true,
  "content": {
    "native": {"path": "files/photo.png", "type": "web",
               "data": "https://example.com/photo.jpg", "add": "jpg-png"}
  }
}
```

细节见 `sidefile.md`。`add="jpg-png"` 会把下载的 jpg 转成 png；`path` 写**目标扩展名**。

Details in `sidefile.md`. `add="jpg-png"` converts the downloaded jpg to png; write the
**target extension** in `path`.

## 5. 多帧：GIF 与 ICO/CUR / Multi-frame: GIF and ICO/CUR

**GIF**：整体走 `image` 路径 1（`native` 原样字节）；帧信息在 `meta`：

**GIF**: the whole file takes image path 1 (`native` bytes as-is); frame info in `meta`:

| 字段 Field | 语义 Semantics |
|---|---|
| `meta.animated` | 是否动图 animated or not |
| `meta.frames` | 帧数 frame count |
| `meta.durations` | 每帧毫秒列表（有则记）per-frame milliseconds if known |

**ICO/CUR**（`content.frames[]`，每帧一个条目） / ICO/CUR (`content.frames[]`, one entry per frame):

```jsonc
"content": {
  "frames": [
    {"width": 32, "height": 32, "bitcount": 32, "planes": 1,
     "data": {"encoding": "base64", "data": "…", "size": 4096}}
  ]
}
```

| 字段 Field | 语义 Semantics | 缺失行为 If missing |
|---|---|---|
| `width` / `height` | 帧尺寸；256 写 0 frame size; 256 written as 0 | 必填（决定 ICONDIR 条目）required |
| `bitcount` | 色深（1/4/8/24/32）bit depth | 默认 default 32 |
| `planes` / `hotspot` | ico planes；cur 热点 [x,y] cur hotspot | 默认 default 0 |
| `data` | 该帧 PNG 字节（blob 或外接节点）frame PNG bytes (blob or external node) | 必填 required |

build 会**重算目录项偏移与总大小**，所以只管改帧内容，不用手动对齐 offsets。

The build **recomputes directory offsets and total size**, so just edit frame content —
no manual offset alignment.

## 6. 支持格式与 kind / Supported formats & kinds

| 格式 Format | kind | 备注 Notes |
|---|---|---|
| png/jpeg/gif/bmp/webp/tiff/tif | `image` | Pillow 像素；gif 多帧看 `meta.frames` Pillow pixels; gif frames in `meta.frames` |
| ico/cur | `image`（帧表 frame table） | 见第 5 节 see §5 |
| svg | `markup` | 元素树在 `meta`，原文在 `content.text` element tree in `meta` |
| psd/dpx | `binary` | 无解码器时 base64 透传（有 Pillow 插件则可解）passthrough unless a plugin decodes |

`format` 用规范名：`jpg → jpeg`、`tif → tiff`、`htm → html`。
`format` uses canonical names: `jpg → jpeg`, `tif → tiff`, `htm → html`.

## 7. 字段容忍度 / Field tolerance

| 字段 Field | 缺失/写错 Missing/wrong |
|---|---|
| `kind` | **必填**，缺失直接 BuildError required, missing → BuildError |
| `content.native` | 缺失 → 走 `content.pixels` 重建；两者都无 → 报错 falls back to pixels; neither → error |
| `meta.width/height/mode` | 缺失不报错，只影响预览摘要 optional, preview summary only |
| `pixels.data` 长度不符 wrong length | **严格报错** strict error (rebuild path) |
| `lossless` | 只影响报告口径，不参与构建 report wording only |
| 未知字段 unknown fields | 保留在对象里，构建时忽略 kept, ignored at build |

## 8. 常见错误 / Common mistakes

- **把 `data` 写成对象但没 `encoding`** → 用标准 blob 三件套 `{encoding, data, size}`。
  `data` as an object without `encoding` → use the standard blob `{encoding, data, size}`.
- **base64 里带 `data:` 前缀** → 解 blob 会失败；前缀属于外接协议 `type=b64`，别混用。
  A `data:` prefix inside base64 breaks the blob; that belongs to the external protocol
  (`type=b64`) — don't mix them.
- **ico 多帧改了尺寸没同步 meta** → 以 `content.frames[].width/height` 为准，build 读它。
  ICO multi-frame sizes changed but meta not synced → the build reads
  `content.frames[].width/height`, which is authoritative.
- **像素重建想保留透明** → `mode` 必须 `RGBA`（RGB 会被 Pillow 填黑底），JPEG 目标不支持 alpha。
  To keep transparency on rebuild, `mode` must be `RGBA` (RGB gets a black background);
  JPEG targets don't support alpha.

## 9. 构建 / Build

```bash
python -m jsontool tran photo.json -o photo.png
python -m fileobj roundtrip photo.png
```

GUI：图片工具 → 图片转换 / 压缩 / 还原 / 长图切分 / 百宝箱。
GUI: Image tools → conversion / compression / restore / long-image split / toolbox.
