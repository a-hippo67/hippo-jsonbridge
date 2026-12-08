# fileobj-bridge / hippo-jsonbridge

**任意文件 ⇄ JSON 对象**的双向转换框架。给它一个文件，它给你 JSON；给它 JSON，它给你真文件。覆盖 68 种扩展名（图像 / 音视频 / Office / 其他文档 / 3D / 压缩包 / 系统文件 / 元胞自动机），并诚实声明保真级别——不吹"全能无损"。

**Any file ⇄ JSON object** — a bidirectional conversion framework. Give it a file, it
gives you JSON; give it JSON, it gives you a real file back. Covers 68 extensions
(images / AV / Office / other docs / 3D / archives / system files / cellular automata),
with honest fidelity claims — no "lossless everything" marketing.

配套 `jsontool` 提供命令行、链式 API 和 PySide6 图形工作台；`docs/` 是给 AI 看的 JSON 写法手册。

`jsontool` adds a CLI, a chained API and a PySide6 GUI workbench; `docs/` is the JSON
authoring manual written for AIs.

---

## 0. 这个工具能做什么（能力总览） / What this tool can do (capability overview)

| 能力 Capability | 做什么 What | 入口 Entry |
|---|---|---|
| **文件 ⇄ JSON** | 68 种扩展名双向转换，声明 byte/content/rebuilt 保真级别 68 extensions both ways with fidelity levels | `fileobj` / `jsontool to-json|tran` |
| **图像 images** | 全格式互转、4 种压缩策略、缩放/旋转/裁切/水印/ICO/Base64、长图切分拼接、外接还原 all-format convert, 4 compression strategies, scale/rotate/crop/watermark/ICO/Base64, long-image split & stitch | GUI「图片工具 Image tools」 |
| **文档 docs** | JSON ⇄ docx/xlsx/pptx（三种各自独立 independent）、Office 合成（语义/包级 semantic/package）与切割（按 block/sheet/slide）、HTML/MD ⇄ docx/PDF/PNG、编码加密与文本工具 | GUI「文档工具 Document tools」 |
| **PDF** | 元数据/结构、多份合并、按页/范围/N 页切割、逐页渲染图片、图片转 PDF metadata/structure, merge, split, render, images→PDF | GUI「文档工具 → PDF 工具」 |
| **3D** | 七格式互转（obj/stl/ply/off/3mf/glb/gltf）、轨道查看器、拓扑与线框统计 7-format convert, orbit viewer, topology stats | GUI「3D工具」 |
| **2D 动画 2D animation** | 场景 JSON → 自包含 HTML / GIF / MP4，TTS 旁白 classroom-style narration | `jsontool anim` / GUI「动画工坊（2D）」 |
| **3D 视频 3D video** | 描述物体形状/移动/相机视角与位移动 → MP4 / GIF / HTML，纯软件光栅化无需 OpenGL shapes/motion/camera → MP4/GIF/HTML, software rasterized | `jsontool anim3d` / GUI「3D 视频生成」 |
| **笔记桥 note bridge** | 华为笔记 .hinote / GoodNotes / OneNote / JSON 互转，分层特性协商 feature negotiation per note type | GUI「笔记」/ `web notes` |
| **外接文件协议 external files** | `{path,type,data}` 节点装配成目录/zip，`add=src-dst` 转换端口、联网下载 assemble to folder/zip, convert ports, downloads | `jsontool external` / `docs/sidefile.md` |
| **深度预览/编辑 deep preview** | 图像像素/直方图/主色、文本编码与回写、音频波形+频谱、视频多帧、3D 拓扑、归档条目、Office 结构、二进制熵/hex pixels, waveforms, topologies, entropy, hex | GUI「扩展工具 → 预览/编辑」 |
| **多模式嵌合 tri-mode** | CLI / GUI / Web 共用同一 `Service` 门面与工作区，对象在三模式间实时互通 one facade, shared workspace | `jsontool web|doc` |
| **低内存 low memory** | 能写盘就不留内存：流式 hash + spill 落盘，CLI `-M` 与 GUI 开关同源 spill to disk instead of RAM | `jsontool -M` |

全部本地运行，不上传数据、不依赖云服务。
Everything runs locally — no uploads, no cloud services.

---

## 1. 安装与运行 / Install & run

需要 Python ≥ 3.9。项目本身不需要编译，**安装即"编译"**：

Needs Python ≥ 3.9. No compilation required — **installing IS the "build"**:

```bash
# 最小安装（只用 CLI） minimal (CLI only)
pip install -e .

# 完整安装（GUI + 图像/音频/视频预览与动画） full (GUI + media preview/animation)
pip install -e '.[gui,image]'
pip install pyttsx3 imageio-ffmpeg     # 朗读旁白 / MP4 导出（可选） narration / MP4 (optional)
```

没有 MySQL、没有 XAMPP、没有外部服务。全部本地运行。
No MySQL, no XAMPP, no external services. All local.

验证安装 / Verify:

```bash
python -m fileobj formats       # 列出 68 种扩展名 list 68 extensions
python -m jsontool groups       # 列出 11 个命名空间 list 11 namespaces
python -m jsontool --version
```

---

## 2. CLI 怎么用 / Using the CLI

### 2.1 底层：`fileobj`（文件 ⇄ JSON） / Low level: `fileobj`

```bash
python -m fileobj to-json photo.png -o photo.json      # 文件 -> JSON 对象 file → JSON
python -m fileobj from-json photo.json -o copy.png     # JSON -> 文件 JSON → file
python -m fileobj probe mystery.bin                    # 魔数识别格式 magic-byte ID
python -m fileobj tree a.docx --depth 3                # 打印对象树摘要 object tree summary
python -m fileobj roundtrip a.wav                      # 往返自证（报 verdict）self-check
python -m fileobj formats                              # 支持清单 supported list
```

### 2.2 常用：`jsontool`（命名空间 + 链式 + 内建工具） / Daily driver: `jsontool`

```bash
python -m jsontool to-json a.docx -o a.json            # 导出（--media 挖副文件 side files，--gzip 压缩）
python -m jsontool tran a.json -o b.docx               # JSON -> 文件（-g word 可强制命名空间 force namespace）
python -m jsontool roundtrip a.png                     # 看 verdict / byte_identical
python -m jsontool external scene.json -o bundle.zip   # 外接节点 -> 目录 / zip external nodes → folder/zip

python -m jsontool anim-sample math -o scene.json      # 导出 2D 示例动画场景 2D sample scene
python -m jsontool anim scene.json -o demo.html --mp4 demo.mp4 --fps 24
python -m jsontool anim3d-sample solar -o s3.json       # 导出 3D 示例（立方体/球/圆锥 + 相机绕轨）3D sample
python -m jsontool anim3d s3.json -o s3.html --mp4 s3.mp4 --gif s3.gif --fps 12
python -m jsontool tts "你好，这是旁白" -o voice.wav

python -m jsontool groups                              # word/excel/ppt/image/audio/video/...
```

Python API 可以链式调用 / The Python API chains:

```python
import jsontool
obj = jsontool.word.open("a.docx").edit(
    lambda o: o["content"]["blocks"].append(
        {"type": "paragraph", "text": "新增一段"})).tran("b.docx").done()
```

### 2.3 低内存模式（能写盘就不留内存） / Low-memory mode

牺牲速度换更低峰值。多一次磁盘 IO + 压缩 + `gc.collect()`，但中间对象不常驻：

Trades speed for a lower memory peak: one extra disk IO + compression + `gc.collect()`,
but intermediate objects never stay resident:

```bash
python -m jsontool -M tran a.json -o b.docx            # 全局开关（所有子命令）global switch
python -m jsontool -M roundtrip a.docx                 # 报告峰值 peak_mb
python -m jsontool tran a.json -o b.docx --low-mem     # 单命令开关 per-command switch
```

代码里：`jsontool.spill.set_low_mem(True)`，或 `with spill.low_mem_context(True):`。
底层是 `spill(obj)` 写 gzip → `del` + gc → `unspill()` 读回 → build；比对走**流式** hash，不整块读文件。

In code: `jsontool.spill.set_low_mem(True)` or
`with spill.low_mem_context(True):`. Under the hood: `spill(obj)` writes gzip → `del` + gc
→ `unspill()` reads back → build; comparison uses **streaming** hash.

### 2.4 WEB 与多模式嵌合（已实现） / Web & tri-mode (implemented)

零依赖本地 Web 工作台（Python 标准库 `http.server`，不用装任何额外东西）：

Zero-dependency local web workbench (stdlib `http.server`, nothing to install):

```bash
python -m jsontool web                    # 默认 http://127.0.0.1:8050/
python -m jsontool web --port 9000 --root D:/share
```

浏览器里可以：上传文件 → JSON（可调递归深度）、编辑 JSON 对象、导出任意格式、
装配外接包、渲染动画、文字朗读、深度预览（与 GUI 同一套 inspect 引擎）。

In the browser: upload file → JSON (recursive depth adjustable), edit JSON objects,
export any format, assemble external bundles, render animations, TTS, deep preview (same
inspect engine as the GUI).

**多模式嵌合**：CLI / GUI / Web 调用的是**同一个服务门面**（`web/service.py`），
共享同一个工作区目录（`--root`，默认 `.web-workspace/`，内含 objects/ 与 out/）。
三种模式对同一对象的操作结果完全一致：

**Tri-mode**: CLI / GUI / Web call the **same service facade** (`web/service.py`) and
share one workspace directory (`--root`, default `.web-workspace/` with objects/ and
out/). All three modes behave identically on the same object:

```bash
python -m jsontool doc put    --root D:/share a.json --name 报告   # CLI 写入 write
python -m jsontool doc list   --root D:/share                     # Web/GUI 同样可见 visible everywhere
python -m jsontool doc get    --root D:/share d0001               # 读回（可看到 Web 改过的内容）read back
python -m jsontool doc export --root D:/share d0001 --output out.docx
```

GUI 的「扩展工具 → Web 服务控制台」面板直接调同一 `Service`（不走 HTTP），并可在
**进程内**启动 / 停止 Web 服务：监听地址可选「仅本机 127.0.0.1」或「局域网 0.0.0.0」
（局域网模式手机 / 平板可直接访问，报告栏会显示实际局域网 IP）。HTTP API 一览：`/api/health`、`/api/groups`、
`/api/formats`、`/api/docs`、`POST /api/import`、`GET|PUT|DELETE /api/doc/<id>`、
`POST /api/doc/<id>/export|external|anim|anim3d|preview`、`POST /api/roundtrip|tts|notes`、
`GET /api/file/<名>`。

GUI "Extensions → Web service console" talks to the same `Service` directly (no HTTP) and
can start/stop the web service **in-process**: listen on localhost (127.0.0.1) or LAN
(0.0.0.0) — in LAN mode phones/tablets can connect, and the report pane shows the actual
LAN IP. HTTP API: `/api/health`, `/api/groups`, `/api/formats`, `/api/docs`,
`POST /api/import`, `GET|PUT|DELETE /api/doc/<id>`,
`POST /api/doc/<id>/export|external|anim|anim3d|preview`, `POST /api/roundtrip|tts|notes`,
`GET /api/file/<name>`.

---

## 3. GUI 怎么用 / Using the GUI

```bash
python -m jsontool qt          # PySide6 工作台（推荐）recommended
python -m jsontool gui         # 同上，缺 PySide6 时回退 Tkinter falls back to Tkinter
python -m jsontool gui-tk      # 强制老 Tkinter 界面 force old Tkinter UI
```

左栏是**三级工具树** / The left pane is a **3-level tool tree**:

```
图片工具 Image tools → conversion → any / →PNG / →JPG / ... / →ICO
                    → compression → by size / quality / WebP / PNG palette
                    → restore → Base64 / external file → image
                    → long image → vertical split / stitch
                    → toolbox → scale / rotate / crop / watermark / ICO / Base64
文档工具 Document tools → JSON⇄Office → JSON workbench / JSON→DOCX|XLSX|PPTX / back
                       → Office merge & split (blocks/sheets/slides)
                       → PDF tools → metadata / merge / split / render / images→PDF
                       → HTML / MD / text & encoding
3D tools       → 3D viewer / 3D converter (7 formats)
AV tools       → Animation studio (2D) / 3D video / AV preview
Notes          → note probe/summary / note converter (hinote/goodnotes/one/json)
Extensions     → preview (run) / editor / embedded CLI / web console / universal preview / external assembly
```

共 6 个一级分类、56 个三级工具。**主窗即左右分栏，没有介绍页**：启动直接进工具页；左侧是树，右侧直接切换工具页面，不弹独立窗口。左栏宽度用分隔条随意拖，窗口大小 / 左栏宽度 / 左栏是否收起都会跨会话记住；工具栏「« 隐藏左栏」（或 Ctrl+L）可收起左栏专注当前工具。工具栏的「低内存模式」开关与 CLI 的 `-M` 同源。**首次启动可选界面语言（中文 / English），工具栏随时切换。**

6 top categories, 56 leaf tools. **The main window is a split pane with no intro page**:
it opens straight onto a tool page; left pane is the tree, right pane switches tool pages,
no pop-up windows. Drag the splitter to resize the left pane; window size / pane width /
collapsed state persist across sessions. Toolbar "« Hide left pane" (Ctrl+L) collapses it.
The "low-memory mode" toggle shares state with CLI `-M`. **The UI language (中文 /
English) is chosen at first launch and switchable from the toolbar.**

**CLI 内嵌接口**：扩展工具 →「CLI 内嵌接口」可直接在 GUI 里跑任意 `jsontool` 子命令并捕获输出——不用开终端。
**Embedded CLI**: run any `jsontool` subcommand inside the GUI with captured output — no
terminal needed.

**3D 视频示例**：`jsontool anim3d-sample solar -o s3.json` 生成场景后，GUI「3D 视频生成」里可改物体形状（box/sphere/cylinder/cone/pyramid/torus/plane）、`move/rotate/scale/color` 动作与 `camera_move/camera_orbit` 相机运动，渲染成带旁白的 MP4 / GIF / 自包含 HTML。**2D 动画完全保留，两套互不干扰。**
**3D video example**: generate a scene with `anim3d-sample solar`, then in the GUI change
object shapes (box/sphere/cylinder/cone/pyramid/torus/plane), `move/rotate/scale/color`
actions and `camera_move/camera_orbit` camera motion; render narrated MP4 / GIF /
self-contained HTML. **2D animation is fully preserved; the two systems don't interfere.**

**预览与编辑**：通用预览器覆盖图像（像素）、文本（可编辑回写）、音频（WAV 波形）、视频（首帧）、3D（顶点/面统计）、归档（条目表）、Office（结构摘要）、未知二进制（hex dump）。太难的不硬做——编辑只做文本类和图形化 JSON，复杂二进制请走转换。
**Preview & edit**: the universal previewer covers images (pixels), text (editable
write-back), audio (WAV waveform), video (first frame), 3D (vert/face stats), archives
(entry table), Office (structure summary), unknown binaries (hex dump). Hard things aren't
faked — editing is text-only plus graphical JSON; complex binaries go through conversion.

JSON 工作台：图形化 ⇄ JSON ⇄ 文件三态；双击节点图叶子改值自动回写；压缩 / 还原 / 转换为格式 / 预览 / 用系统软件运行。
JSON workbench: graph ⇄ JSON ⇄ file, three-way; double-click a graph leaf to edit values
with auto write-back; compress / restore / convert / preview / open with system apps.

---

## 4. 让 AI 生成 JSON，再变成真文件 / Have an AI author JSON, then make it real

这是本项目的核心用法。**人不要手写 JSON，让 AI 按 `docs/` 里的语法写。**

This is the core workflow. **Humans shouldn't hand-write JSON — have an AI write it per
`docs/`.**

1. 把 `docs/` 下对应类别的手册（如 `docs/images.md`）丢给 AI，说"按这个语法生成场景 JSON"。
   Give the AI the relevant manual (e.g. `docs/images.md`) and ask it to generate the
   scene JSON per that syntax.
2. AI 产出一个对象，顶层必须有 `kind` 字段（决定用哪个处理器构建），例如：
   The AI produces an object whose top level must have `kind` (which handler builds it), e.g.:
   ```json
   {"kind":"word","title":"演示","blocks":[
     {"type":"paragraph","text":"你好，世界"}]}
   ```
3. 存成 `a.json`，然后 / Save as `a.json`, then:
   ```bash
   python -m jsontool tran a.json -o a.docx
   ```
4. 不确定能不能无损还原？先 `python -m fileobj roundtrip a.docx` 看 `verdict`。
   Unsure about lossless restoration? `python -m fileobj roundtrip a.docx` and read the
   `verdict`.

媒体不内联时，用**外接文件节点**（`{"path":"files/a.png","type":"web","data":"https://…"}`）；需要"下载后转格式"用 `add` 端口。完整语法见 `docs/sidefile.md`。

For non-inlined media use **external file nodes**
(`{"path":"files/a.png","type":"web","data":"https://…"}`); use the `add` port for
"download then convert". Full syntax: `docs/sidefile.md`.

---

## 5. docs/ 是干什么的 / What docs/ is for

`docs/` 面向**写 JSON 的人与 AI**（基本就是 AI），不面向终端用户。按类别讲每类 JSON 的写法、必填字段、可选字段、容忍度（哪些字段写错会退化为透传、哪些会直接报错）：

`docs/` targets **JSON authors and AIs** (mostly AIs), not end users. Per category it
documents the JSON shape, required fields, optional fields, and tolerance (which mistakes
degrade to passthrough and which throw):

| 文件 File | 内容 Content |
|---|---|
| `docs/README.md` | 总纲：通用字段、`kind` 解析规则、容错等级 master guide: shared fields, `kind` rules, tolerance levels |
| `docs/images.md` | 图片：像素 / native 双形态、base64 与外接引用 pixels / native dual form, blob & external refs |
| `docs/audio-video.md` | 音频采样级、视频 box 级、动画场景 JSON audio sample-level, video box-level, animation scenes |
| `docs/office.md` | docx/xlsx/pptx 语义包结构（block/sheet/slide） semantic package structure |
| `docs/other-docs.md` | txt/md/html/xml/tex/url/reg/lnk 等文本与系统文件 text & system files |
| `docs/3d.md` | mesh 统一模型与 7 格式互转 unified mesh model & 7-format conversion |
| `docs/sidefile.md` | 外接文件协议 v2：path/type/data + add 端口 external protocol v2 |

终端用户只看本 README 即可。
End users only need this README.

---

## 6. 保真分级（不吹全能） / Fidelity levels (no overclaiming)

| 声明 Claim | 含义 Meaning | 例子 Examples |
|---|---|---|
| `lossless: true` | 字节级往返，sha256 相同 byte-identical roundtrip | txt/md/tex/json/url/reg/xml/html、wav/mp3/midi、obj/stl/glb、png、pdf、mp4、rle、透传类 passthrough |
| `lossless: "content"` | 内容级：逐条目/逐 part 一致，容器头不保证 content matches, container headers not guaranteed | zip/tar/gz、docx/xlsx/pptx |
| `lossless: false` | 明确有损 explicitly lossy | 删掉 native 后从像素重编码 JPEG等 pixel-rebuilt JPEG after dropping native |

两条贯穿全局的规则：**原字节为真相**（native 保留时走字节级往返），**对象即真相**（删掉 native 后从对象重建）。嵌套容器用 `--depth` 控制递归层数（默认 3）。

Two global rules: **original bytes are the truth** (byte-level roundtrip while `native`
exists), **the object is the truth** (rebuild from the object once `native` is dropped).
Nested containers: `--depth` controls recursion (default 3).

---

## 7. 测试与结构 / Tests & structure

```bash
python tests/test_fileobj.py          # 31 项 items (单格式 per-format)
python tests/test_jsontool.py         # 33 项 (链式门面 chained facade)
python tests/test_external.py         # 15 项 (外接协议 external protocol)
python tests/test_anim.py             # 23 项 (动画/MP4 animation)
python tests/test_qtgui_tools.py      # 40 项 (能力层，无需 Qt capability layer)
QT_QPA_PLATFORM=offscreen python tests/test_qtgui_app.py   # 26 项 (无头 GUI headless GUI)
python tests/test_lowmem_preview.py   # 6 项 (低内存 + 预览)
python tests/test_inspect.py          # 10 项 (深度检查引擎 deep inspection)
python tests/test_web.py              # 10 项 (Web 工作台 + 三模式嵌合 tri-mode)
python tests/test_expand.py           # 12 项 (工具树/PDF/Office/笔记/3D视频 tool tree etc.)
python tests/test_bridge.py         # 36 项 (OOXML 语义包 / OOXML semantic packages)
```

合计 **242 项全绿**。56 个手工构造样本（含 UTF-16 BOM 的 reg、ID3v1.1、嵌套 docx 的 zip、多 chunk glb、手写 Ogg CRC…）逐个做 roundtrip 实测。

**242 tests, all green.** 56 hand-built samples (UTF-16 BOM reg, ID3v1.1, zip-nested docx,
multi-chunk glb, hand-written Ogg CRC…) each verified by real roundtrips.

```
fileobj/formats/   一格式一文件（54 个处理器 + 通用工具） one format per file (54 handlers + utils)
jsontool/          链式门面 / 外接协议 / 低内存落盘 / TTS / 2D 动画 / 3D 视频 / CLI chained facade, external protocol, low-mem spill, TTS, 2D/3D animation, CLI
qtgui/             三级工具树（左树右页）/ 56 工具 / 深度预览编辑 / 3D 查看器 / PDF·Office 合成切割 / 笔记桥 bilingual UI (中文/English) + tool tree, deep preview, 3D viewer, PDF/Office tools, note bridge
ooxml_bridge/      OOXML 语义包（docx/xlsx/pptx） OOXML semantic packages
docs/              AI 写 JSON 的分类手册 JSON authoring manuals for AIs (bilingual)
tests/           回归测试（数据样本在 tests/fixtures、tests/samples，缺失自动重建） regression tests (data auto-rebuilt if missing)
```

## 8. 打包发布（不需要 Python 环境） / Packaging (no Python needed on target)

```bash
python packaging/build_release.py            # exe + 发布目录 + zip + MSI
python packaging/build_release.py --skip-msi # 跳过 MSI skip MSI
```

`release/` 产物 / Artifacts:

```
jsonbridge-v<ver>/
  jsonbridge.exe      入口（PyInstaller 单文件）。**双击直接开图形界面**；带参数即 CLI
                      double-click opens the GUI; with arguments it's the CLI
                      （jsonbridge to-json xxx.png / jsonbridge web …），一文件两用 one file, both roles
  extend/             格式处理器源码（png.py / jpeg.py / docx.py …） format handler sources
  gui/                GUI 源码参考 GUI source reference
  web/                Web 服务源码参考 web service source reference
  docs/               JSON 写法手册 JSON authoring manuals
  README.md
jsonbridge-v<ver>.zip          发布目录压缩包 zip of the folder
jsonbridge-<ver>-win64.msi     MSI 安装包（写注册表 Path + 开始菜单） installer (PATH + start menu)
```

**extend/ 是活的**：exe 启动时自动加载旁边的 `extend/` 目录，同名格式处理器会覆盖内置版本——改 `extend/png.py` 立即生效，不用重新打包。MSI 由 cx_Freeze 生成（升级码固定，重复安装即升级）；带 `--add_to_path`，装完直接 `jsonbridge --help`。**GUI 首次启动可选界面语言（中文 / English），之后在工具栏随时切换。MSI 支持安装时语言：默认英文，内嵌 zh-CN 变换，按系统区域自动显示中文/英文；也可用 `msiexec /i jsonbridge-<ver>-win64.msi TRANSFORMS=:2052` 强制中文。**

**extend/ is alive**: the exe auto-loads the sibling `extend/` folder and same-named
handlers override built-ins — edit `extend/png.py` and it takes effect immediately, no
repackaging. The MSI comes from cx_Freeze (fixed upgrade code; reinstalling upgrades);
`add_to_path` makes `jsonbridge --help` work right after install. **The GUI asks for the
UI language (中文 / English) at first launch and can switch anytime from the toolbar. The
MSI is language-aware: English base with an embedded zh-CN transform, auto-selected by
system region; force Chinese with `msiexec /i jsonbridge-<ver>-win64.msi TRANSFORMS=:2052`.**

仓库地址 / Repository: https://github.com/a-hippo67/hippo-jsonbridge
