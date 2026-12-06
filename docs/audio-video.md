# 音频 / 视频 / 2D 动画 JSON 写法 / Audio / Video / 2D Animation JSON

本篇覆盖：WAV（采样级）、mp3/flac/aac/ogg（流级）、MIDI、视频容器（box 级）、以及 `kind=anim` 的 2D 动画场景。3D 视频见 `anim3d.md`。

This page covers WAV (sample level), mp3/flac/aac/ogg (stream level), MIDI, video
containers (box level), and the `kind=anim` 2D animation scene. For 3D video see
`anim3d.md`.

## 1. WAV（`kind=audio-pcm`，采样级） / WAV (`kind=audio-pcm`, sample level)

```jsonc
{
  "kind": "audio-pcm", "format": "wav", "lossless": true,
  "content": {
    "channels": 2,
    "sample_rate": 22050,
    "bits": 16,
    "codec": "pcm_s16le",
    "compression": "NONE",
    "data": {"encoding": "base64", "data": "…", "size": 4000},
    "duration_seconds": 0.045
  }
}
```

**字段语义（全部参与构建）** / **Field semantics (all build-relevant)**:

| 字段 Field | 类型 Type | 语义 Semantics | 默认 Default |
|---|---|---|---|
| `channels` | int | 声道数 channel count | 必填 required |
| `sample_rate` | int | 每声道每秒采样数 samples per second per channel | 必填 required |
| `bits` | int | 位深，只认 **8/16**（8 无符号、16 有符号小端）bit depth, only **8/16** | 16 |
| `codec` | str | 描述用 descriptive | `pcm_s16le` |
| `compression` | str | 描述用 descriptive | `NONE` |
| `data` | blob | **原始 PCM 字节（无 WAV 头）**raw PCM bytes (no WAV header)；也可为外接节点 external node allowed | 必填 required |
| `duration_seconds` | float | 描述用；build 不读，按字节量重算 descriptive; recomputed from bytes | 可省 optional |

**校验**：`data` 长度必须能被 `channels × bits/8` 整除，且 ≥ 1 帧；不一致 → 严格报错（不会自动补静音）。
**字节级保真路径**：若对象里有 `native`（WAV 整文件 base64），优先透传整个文件，上面字段只是视图。`load` 一律产生采样级视图 + `native` 双份。

**Validation**: `data` length must be divisible by `channels × bits/8` and ≥ 1 frame;
otherwise strict error (no silence padding). **Byte-faithful path**: when `native` (the
whole WAV as base64) is present, the entire file passes through and the fields above are
just a view. `load` always produces both the sample-level view and `native`.

## 2. MP3 / FLAC / AAC（`kind=audio-stream`）

| 格式 Format | kind | 内容 Content |
|---|---|---|
| mp3 | `audio-stream` | `content.data`（整文件 blob whole-file blob）+ `meta.id3v1`（title/artist/album/year/comment/genre） |
| flac/aac | `audio-stream` 或 or `binary` | tag 解析后原字节透传 raw passthrough after tag parse |

改 tag 的正确姿势：`meta.id3v1` 是**解析视图**，改它不回写；要改就改 `content.data` 的字节，或用 GUI 编码工具后重新导出。

Editing tags: `meta.id3v1` is a **parsed view** — changing it does not write back. To
change tags, edit the bytes in `content.data`, or re-export after using the GUI encoder.

## 3. Ogg 家族（`kind=ogg-pages`） / The Ogg family (`kind=ogg-pages`)

ogg/oga/opus/ogv 解析成页级对象 / ogg/oga/opus/ogv parse into page-level objects:

```jsonc
"content": {
  "pages": [
    {"seq": 0, "granule": 0, "serial": 1234567,
     "header_type": 2, "segments": [27, 255, 12], "data": "…base64…"}
  ]
}
```

| 字段 Field | 语义 Semantics |
|---|---|
| `seq` | 页序号 page sequence number |
| `granule` | 64 位 granule position（时间戳/样本位置）64-bit granule position |
| `serial` | 逻辑流序列号（同一流各页相同）logical stream serial (constant per stream) |
| `header_type` | 位标志：0x01 延续 continued、0x02 BOS、0x04 EOS bit flags |
| `segments` | 段表：每段字节数（每段 1–255）segment table: bytes per segment (1–255) |
| `data` | 页 payload（所有段拼接）page payload (all segments concatenated) |

build 会**重算每页 CRC**（poly 0x04c11db7 不反射），所以改 payload 后仍合法。注意：段表是解析时固化的，**等长**替换没问题，变长需要同时改 `segments`（每段 ≤255 字节，最后一段可以 <255）。

The build **recomputes each page's CRC** (poly 0x04c11db7, unreflected), so edited
payloads stay valid. The segment table is fixed at parse time: **equal-length** payload
replacement is fine; variable-length requires updating `segments` (≤255 bytes per segment,
the last may be shorter).

## 4. MIDI（`kind=midi`）

`content.tracks[]` 是 MThd/MTrk 块列表（每块含头与原始事件字节）；无事件级解析时 `content.data` 透传整文件。两条路径都字节级。

`content.tracks[]` is the list of MThd/MTrk chunks (each with header and raw event bytes);
without event-level parsing, `content.data` passes the whole file through. Both paths are
byte-faithful.

## 5. 视频（`kind=container-boxes`，容器 box 级） / Video (`kind=container-boxes`, box level)

```jsonc
{
  "kind": "container-boxes", "format": "mp4", "lossless": true,
  "meta": {"brand": "isom", "boxes": ["ftyp", "mdat", "moov"], "largest_box": "mdat"},
  "content": {
    "boxes": [{"type": "ftyp", "size": 24, "offset": 0, "payload": "…"}, …],
    "data": {"encoding": "base64", "data": "…", "size": 1172}
  }
}
```

mp4/mov/webm/avi/mkv/flv 都走这个形态。字段语义：

mp4/mov/webm/avi/mkv/flv all use this shape. Field semantics:

- `content.data`：**整文件字节**。存在 → 字节级还原（`boxes` 仅是视图）。
  `content.data`: the **whole file's bytes**. Present → byte-faithful restore (`boxes` is
  just a view).
- `content.boxes`：box 遍历视图。`type` 四字符码、`size` 含 8 字节头、`offset` 文件内偏移、`payload` base64。大 box 的 payload 可能截断（`truncated: true`）。
  `content.boxes`: box walk view. `type` four-char code, `size` includes the 8-byte header,
  `offset` file offset, `payload` base64 (possibly truncated for large boxes,
  `truncated: true`).
- `meta.brand`：ftyp 的 major brand。

**删掉 `content.data` 后没有重建路径**——box 视图不足以重编码视频，build 会报错或降级为描述对象。这是有意的诚实行为：视频重编码交给动画管线（anim/anim3d + ffmpeg），不做伪重建。

**Without `content.data` there is no rebuild path** — the box view cannot re-encode video;
the build errors or degrades to a descriptive object. This is intentional honesty: video
re-encoding belongs to the animation pipeline (anim/anim3d + ffmpeg), not fake rebuilds.

## 6. 2D 动画场景（`kind=anim`，jsontool 管线，非 fileobj） / 2D animation scene (`kind=anim`)

这是**另一套 schema**，直接给 `python -m jsontool anim scene.json -o demo.html` 用。顶层：

A **separate schema** consumed directly by `python -m jsontool anim scene.json -o demo.html`.
Top level:

```jsonc
{
  "kind": "anim",
  "version": 1,
  "stage": {"width": 960, "height": 540, "bg": "#ffffff"},
  "sprites": [ … ],
  "timeline": [ … ],
  "assets": { … }
}
```

### 6.1 sprites（每个对象一项） / sprites (one entry per object)

| type | 必填字段 required | 可选字段 optional | 语义 Semantics |
|---|---|---|---|
| `text` | `text` | `x,y,size,fill,anchor(start/middle/end)` | 文字精灵 text sprite |
| `circle` | `x,y,r` | `fill,stroke,sw` | 圆 circle |
| `rect` | `x,y,w,h` | `rx,fill,stroke,sw` | 圆角矩形 rounded rect |
| `path` | `d`（SVG path） | `stroke,sw,fill` | 路径 path |
| `image` | `asset`（assets 键名 assets key） | `x,y,w,h` | 位图精灵 bitmap sprite |

`id` 是 timeline 的 target；重复 id 后者覆盖前者（不报错）。

`id` is the timeline target; duplicate ids — the later wins (no error).

### 6.2 timeline（动作表） / timeline (action table)

每项：`{"at": 起始秒, "do": 动作, "target": 精灵 id, …}`。按 `at` 自动排序，乱序写没问题。

Each item: `{"at": start-second, "do": action, "target": sprite-id, …}`, auto-sorted by
`at` — order in the file doesn't matter.

| do | 专用字段 Fields | 语义 Semantics |
|---|---|---|
| `say` / `tts` | `text` | TTS 旁白（Windows SAPI5 离线合成），进音轨 narration (offline SAPI5), into audio track |
| `goto` | `to:[x,y]`, `dur` | 瞬移（dur>0 则插值）teleport (interpolated when dur>0) |
| `move` | `to:[x,y]`, `dur`, `ease` | 平移 translate |
| `rotate` | `to:deg`, `dur` | 旋转 rotate |
| `scale` | `to:factor`, `dur` | 缩放 scale |
| `fade` | `to:0..1`, `dur` | 透明度 opacity |
| `show` / `hide` | — | 显隐 visibility |
| `highlight` | `dur`, `amp` | 高亮脉冲（amp = 光圈像素）highlight pulse (amp = halo pixels) |
| `shake` | `dur`, `amp`, `freq` | 振动；amp 像素振幅，freq Hz（默认 default 7） |
| `bg` | `to:"#hex"` | 换背景 change background |
| `sound` | `asset` | 播放 assets 里的音频 play an audio asset |

`ease` 取 `linear / in / out / inout`。`at` 是场景时间轴秒。
`ease` is one of `linear / in / out / inout`. `at` is scene-timeline seconds.

**fx 元组规范顺序** `(do, t0, t1, amp, freq)`——这是 HTML 引擎内部约定；JSON 里写字段名即可，别按位置写数组。

**fx tuple canonical order** `(do, t0, t1, amp, freq)` — an internal HTML-engine convention;
in JSON use named fields, never positional arrays.

### 6.3 assets

媒体用外接节点（`path/type/data`），老 `b64/data/url` 写法兼容但推荐新协议，见 `sidefile.md`。

Media uses external nodes (`path/type/data`); the old `b64/data/url` form is compatible
but the new protocol is recommended — see `sidefile.md`.

### 6.4 导出 / Export

```bash
python -m jsontool anim scene.json -o demo.html
python -m jsontool anim scene.json --gif preview.gif --fps 12
python -m jsontool anim scene.json --mp4 demo.mp4 --fps 24   # 带 TTS 旁白音轨 with TTS narration
```

## 7. 容错 / Fault tolerance

- WAV 参数与数据长度不一致 → build 报错（不会自动补静音）。
  WAV parameters inconsistent with data length → build error (no silence padding).
- 动画 `sprites[].id` 重复 → 后一个覆盖前一个，不报错。
  Duplicate animation `sprites[].id` → later wins, no error.
- 动画动作 target 指向不存在的 id → 该动作被忽略，不报错。
  An action targeting a nonexistent id → action ignored, no error.
- `timeline` 内动作按 `at` 排序，乱序写会自动排序。
  Timeline actions are sorted by `at` automatically.
- 视频 `content.data` 缺失 → 不重建（见第 5 节）。
  Video without `content.data` → no rebuild (see §5).
