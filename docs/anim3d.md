# 3D 视频场景 JSON 写法（kind=anim3d） / 3D Video Scene JSON (kind=anim3d)

`anim3d` 是**描述物体形状、移动、旋转和相机视角/位移动 → 渲染成视频**的场景 schema，
与 2D 的 `anim`（见 audio-video.md）并存、互不影响。入口：

`anim3d` is a scene schema that **describes object shapes, motion, rotation and camera
view/dolly → rendered into video**. It coexists with the 2D `anim` (see audio-video.md)
without interference. Entry points:

```bash
python -m jsontool anim3d-sample solar -o s3.json          # 导出示例场景 export sample scene
python -m jsontool anim3d s3.json --mp4 s3.mp4 --gif s3.gif -o s3.html --fps 24
```

Web：`POST /api/doc/<id>/anim3d?fmt=mp4|gif|html`；GUI：视频音频工具 → 3D 视频生成。
Web: `POST /api/doc/<id>/anim3d?fmt=mp4|gif|html`; GUI: AV tools → 3D video generator.

## 1. 顶层骨架 / Top-level skeleton

```jsonc
{
  "kind": "anim3d",              // 必填，固定 anim3d required, fixed
  "version": 1,
  "stage": {"width": 640, "height": 360, "background": "#0b1020"},
  "camera": {"position": [0, 3, 9], "target": [0, 0, 0], "up": [0, 1, 0], "fov": 50},
  "objects": [ … ],              // 必填，非空 required, non-empty
  "timeline": [ … ]              // 可选 optional
}
```

## 2. stage（画布） / stage (canvas)

| 字段 Field | 类型 Type | 语义 Semantics | 默认 Default |
|---|---|---|---|
| `width` / `height` | int ≥ 32 | 输出像素尺寸（MP4 会取偶数对齐）output pixels (evened for MP4) | 640×360 |
| `background` | `#RGB`/`#RRGGBB` | 背景色 background color | `#0b1020` |

## 3. camera（视角与位移动画的锚点） / camera (anchor of view & dolly animation)

| 字段 Field | 类型 Type | 语义 Semantics | 默认 Default |
|---|---|---|---|
| `position` | `[x,y,z]` | 相机世界坐标 camera world position | `[0,3,9]` |
| `target` | `[x,y,z]` | 注视点 look-at point | 原点 origin |
| `up` | `[x,y,z]` | 上方向 up vector | `[0,1,0]` |
| `fov` | number | 垂直视场角（度）vertical FOV (degrees) | 50 |

坐标系：**Y-up**（和 glTF 一致）。相机可以被 timeline 里的 `camera_move` / `camera_orbit` 驱动，本节是 t=0 的初值。

Coordinate system: **Y-up** (same as glTF). The camera can be driven by `camera_move` /
`camera_orbit` in the timeline; this section is the t=0 initial state.

## 4. objects（物体形状与初始状态） / objects (shapes & initial state)

```jsonc
{"id": "ball", "shape": "sphere", "position": [0, 0.2, 0],
 "rotation": [0, 0, 0], "scale": [1.1, 1.1, 1.1], "color": "#4299e1", "detail": 12}
```

| 字段 Field | 类型 Type | 语义 Semantics | 默认 Default |
|---|---|---|---|
| `id` | str | **必填且唯一**（timeline 的 target）required & unique (timeline target) | — |
| `shape` | str | `box / sphere / cylinder / cone / pyramid / torus / plane` 之一 one of | 必填 required |
| `position` | `[x,y,z]` | 初始位置 initial position | 原点 origin |
| `rotation` | `[rx,ry,rz]` | 初始欧拉角（度，XYZ 序）initial Euler angles (deg, XYZ order) | `[0,0,0]` |
| `scale` | `[sx,sy,sz]` | 三轴缩放 per-axis scale | `[1,1,1]` |
| `color` | `#RGB`/`#RRGGBB` | 材质基色 base color | `#888888` |
| `detail` | int | 细分度（sphere/cylinder/cone/torus 段数；12–24 视觉平滑）subdivision segments (12–24 looks smooth) | 12 |
| `visible` | bool | 初始可见性 initial visibility | true |

形状语义：`box` 单位立方体；`sphere` UV 球；`cylinder` 上下盖齐全；`cone` 底面+侧面；`pyramid` 四棱锥；`torus` 圆环（主半径 1、管半径 0.4）；`plane` XZ 平面单位平板（当地面用，配 scale 拉伸）。

Shape semantics: `box` unit cube; `sphere` UV sphere; `cylinder` capped both ends; `cone`
base + side; `pyramid` square pyramid; `torus` ring (major radius 1, tube radius 0.4);
`plane` unit XZ slab (use as ground, stretch with `scale`).

渲染：纯 numpy+Pillow 软件光栅化（透视投影 + 画家算法 + 头灯 Lambert 光照 + 边缘线），不需要 OpenGL/GPU。

Rendering: pure numpy+Pillow software rasterization (perspective projection + painter's
algorithm + headlight Lambert shading + edge lines) — no OpenGL/GPU needed.

## 5. timeline（动作表） / timeline (action table)

每项 `{"at": 起始秒, "do": 动作, …}`。按 `at` 自动排序。**target 指向不存在的 id 会严格报错**（这点比 2D 严）。

Each item is `{"at": start-second, "do": action, …}`, auto-sorted by `at`. **A `target`
pointing to a nonexistent id is a strict error** (stricter than 2D).

### 5.1 物体动作 / Object actions

| do | 字段 Fields | 语义 Semantics |
|---|---|---|
| `move` | `target`, `to:[x,y,z]`, `dur`, `ease` | 世界坐标平移 world-space translation |
| `rotate` | `target`, `to:[rx,ry,rz]`, `dur`, `ease` | 旋转到目标欧拉角（度）rotate to target Euler (deg) |
| `scale` | `target`, `to:[sx,sy,sz]`, `dur` | 三轴缩放 per-axis scale |
| `color` | `target`, `to:"#hex"`, `dur` | 基色渐变 color fade |
| `show` / `hide` | `target` | 显隐切换 visibility toggle |

### 5.2 相机动作（视角与位移动画的入口） / Camera actions (view & dolly)

| do | 字段 Fields | 语义 Semantics |
|---|---|---|
| `camera_move` | `to:[x,y,z]`, `dur`, `ease` | 相机位置从当前值平移到 `to`（注视点不变）camera translates to `to`, look-at fixed |
| `camera_orbit` | `radius`, `height`, `speed`(度/秒 deg/s), `focus:[x,y,z]`, `dur` | 绕 focus 轨道旋转；height 是轨道平面高度；从 `at` 时刻的相机位置起算初始方位角 orbit around focus; height sets the orbit plane; initial azimuth from camera position at `at` |

### 5.3 旁白 / Narration

| do | 字段 Fields | 语义 Semantics |
|---|---|---|
| `say` / `tts` | `text`（无 target no target） | TTS 旁白，混进 MP4 音轨；多个 say 按 `at` 排布 mixed into MP4 audio; ordered by `at` |

### 5.4 ease

`linear / in / out / inout`，与 2D 相同。 Same as 2D.

## 6. 完整示例（即内置 solar 场景） / Full example (the built-in solar scene)

```jsonc
{
  "kind": "anim3d", "version": 1,
  "stage": {"width": 640, "height": 360, "background": "#0b1020"},
  "camera": {"position": [0, 3, 9], "target": [0, 0, 0],
             "up": [0, 1, 0], "fov": 50},
  "objects": [
    {"id": "cube", "shape": "box", "position": [-2.4, 0, 0],
     "rotation": [10, 25, 0], "color": "#e53e3e"},
    {"id": "ball", "shape": "sphere", "position": [0, 0.2, 0],
     "scale": [1.1, 1.1, 1.1], "color": "#4299e1"},
    {"id": "cone", "shape": "cone", "position": [2.5, -0.2, 0], "color": "#48bb78"},
    {"id": "floor", "shape": "plane", "position": [0, -1.6, 0],
     "scale": [5, 1, 5], "color": "#2d3748"}
  ],
  "timeline": [
    {"at": 0.2, "do": "say", "text": "这是一个 3D 场景示例。"},
    {"at": 0.5, "do": "rotate", "target": "cube", "to": [70, 200, 30],
     "dur": 5.5, "ease": "linear"},
    {"at": 0.5, "do": "move", "target": "ball", "to": [0, 1.6, 0],
     "dur": 2.2, "ease": "inout"},
    {"at": 2.8, "do": "move", "target": "ball", "to": [0, 0.2, 0],
     "dur": 2.0, "ease": "inout"},
    {"at": 0.5, "do": "color", "target": "cone", "to": "#f6ad55", "dur": 3.0},
    {"at": 0.5, "do": "camera_orbit", "radius": 9, "height": 3,
     "speed": 22, "focus": [0, 0, 0], "dur": 5.5}
  ]
}
```

时长 = 最后一个动作的 `at + dur`（无 timeline 或最长动作前，默认至少 1s）。

Duration = last action's `at + dur` (minimum 1s without a timeline).

## 7. 输出形态 / Output forms

| 目标 Target | 内容 Content |
|---|---|
| MP4 | H.264 视频 + AAC 音轨（有 say 时）；ffmpeg 管道直喂原始帧 video + AAC when narrated; raw frames piped to ffmpeg |
| GIF | 每帧调色板化 palette-quantized frames |
| HTML | 自包含单文件：预渲染帧 base64 + JS 时间轴播放 + 音轨（若有） self-contained: base64 frames + JS player + audio if any |

## 8. 校验规则（严格级） / Validation rules (strict)

| 情况 Case | 行为 Behavior |
|---|---|
| `kind` 不是 `anim3d` not `anim3d` | 报错（2D 请用 `anim`）error (use `anim` for 2D) |
| `objects` 空 / `id` 缺失或重复 empty / missing or duplicate `id` | 报错 error |
| `shape` 不认识 unknown shape | 报错并列出全部可用形状 error listing all shapes |
| `color` 不是 `#RGB`/`#RRGGBB` invalid color | 报错 error |
| `position/rotation/scale` 不是三元数组 not 3-arrays | 报错 error |
| 动作 target 不存在 / `move.rotate.scale` 的 `to` 不是三元 bad target / `to` | 报错 error |
| `stage.width/height` < 32 | 报错 error |

**AI 生成建议**：形状用默认 `detail=12` 就够；相机动画优先 `camera_orbit`（一步到位的环绕展示）；教学旁白用 `say`，不需要 target。

**Advice for AIs**: default `detail=12` is enough; prefer `camera_orbit` for camera moves
(one-step showcase); use `say` for narration — no target needed.
