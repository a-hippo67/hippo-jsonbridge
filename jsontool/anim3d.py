"""3D 场景动画：描述物体形状 / 运动 / 相机视角与位移动，渲染成视频。  / 3D scene animation: object shapes / motion / camera view & dolly, rendered to video.

和 :mod:`jsontool.anim`（2D 精灵动画）互补，互不改动：  / Complements jsontool.anim (2D sprites); the two never touch each other:

* 2D 用 ``kind=anim`` + sprites/timeline；这里用 ``kind=anim3d`` + objects/camera。  / 2D uses ``kind=anim`` + sprites/timeline; this uses ``kind=anim3d`` + objects/camera.
* 形状：box / sphere / cylinder / cone / pyramid / torus / plane。  / Shapes: box / sphere / cylinder / cone / pyramid / torus / plane.
* 动作：move / rotate / scale / color / show / camera_move / camera_orbit / say。  / Actions: move / rotate / scale / color / show / camera_move / camera_orbit / say.
* 输出：MP4（H.264 + 可选 TTS 旁白）/ GIF / 自包含 HTML。  / Output: MP4 (H.264 + optional TTS narration) / GIF / self-contained HTML.

渲染是纯 Python + numpy + Pillow 的画家算法：顶点变换 → 投影 → 面深度排序 →  / Rendering is pure Python + numpy + Pillow painter's algorithm: vertex transform →
多边形填充 + 方向光。不依赖 OpenGL / Qt，可无头跑。  / projection → face depth sort → polygon fill + directional light. No OpenGL / Qt; headless OK.
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import struct
import wave
from typing import Any, Dict, List, Optional, Tuple

__all__ = [
    "validate_scene", "sample_scene", "scene_info", "eval_at",
    "render_frame", "anim3d_to_mp4", "render_gif", "anim3d_to_html", "dumps",
]

SHAPES = ("box", "sphere", "cylinder", "cone", "pyramid", "torus", "plane")
ACTIONS = ("move", "rotate", "scale", "color", "show", "hide",
           "camera_move", "camera_orbit", "say")

_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


# ---------------------------------------------------------------- 校验  / validation

def validate_scene(scene: Dict[str, Any]) -> None:
    if not isinstance(scene, dict):
        raise ValueError("场景必须是对象")
    if scene.get("kind") not in ("anim3d", None):
        raise ValueError("3D 场景 kind 必须是 anim3d（2D 场景请用 anim）")
    stage = scene.get("stage") or {}
    for k in ("width", "height"):
        if stage.get(k) is not None and (not isinstance(stage[k], int) or stage[k] < 32):
            raise ValueError("stage.%s 必须是 >=32 的整数" % k)
    objs = scene.get("objects") or []
    if not isinstance(objs, list) or not objs:
        raise ValueError("objects 必须是非空数组")
    seen = set()
    for obj in objs:
        if not isinstance(obj, dict):
            raise ValueError("object 必须是对象")
        oid = obj.get("id")
        if not oid or oid in seen:
            raise ValueError("object.id 缺失或重复：%r" % oid)
        seen.add(oid)
        shape = obj.get("shape")
        if shape not in SHAPES:
            raise ValueError("object %s 的 shape 不支持：%r（可用 %s）"
                             % (oid, shape, ", ".join(SHAPES)))
        col = obj.get("color", "#888888")
        if not isinstance(col, str) or not _COLOR_RE.match(col):
            raise ValueError("object %s 的 color 不是 #RGB/#RRGGBB：%r" % (oid, col))
        for key in ("position", "rotation", "scale"):
            val = obj.get(key)
            if val is not None and (not isinstance(val, (list, tuple)) or len(val) != 3):
                raise ValueError("object %s 的 %s 必须是 [x,y,z]" % (oid, key))
    cam = scene.get("camera")
    if cam is not None:
        for key in ("position", "target", "up"):
            val = cam.get(key)
            if val is not None and (not isinstance(val, (list, tuple)) or len(val) != 3):
                raise ValueError("camera.%s 必须是 [x,y,z]" % key)
    for act in scene.get("timeline") or []:
        if not isinstance(act, dict):
            raise ValueError("timeline 项必须是对象")
        do = act.get("do")
        if do not in ACTIONS:
            raise ValueError("不支持的动作：%r（可用 %s）" % (do, ", ".join(ACTIONS)))
        if act.get("at") is None or not isinstance(act["at"], (int, float)):
            raise ValueError("动作缺少 at（秒）")
        if do in ("move", "rotate", "scale") and act.get("target") not in seen:
            raise ValueError("动作 target 不存在：%r" % act.get("target"))
        if do in ("move", "rotate", "scale"):
            val = act.get("to")
            if not isinstance(val, (list, tuple)) or len(val) != 3:
                raise ValueError("%s.to 必须是 [x,y,z]" % do)
        if do == "color" and not _COLOR_RE.match(str(act.get("to", ""))):
            raise ValueError("color.to 不是合法颜色")


# ---------------------------------------------------------------- 场景工具  / scene helpers

def _ease(name: str, u: float) -> float:
    u = max(0.0, min(1.0, u))
    if name == "in":
        return u * u
    if name == "inout":
        return u * u * (3 - 2 * u)
    if name == "out":
        return 1 - (1 - u) * (1 - u)
    return u


def _lerp3(a, b, k: float) -> List[float]:
    return [float(a[i]) + (float(b[i]) - float(a[i])) * k for i in range(3)]


def _hex(color: str) -> Tuple[int, int, int]:
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _color_lerp(a: str, b: str, k: float) -> Tuple[int, int, int]:
    ca, cb = _hex(a), _hex(b)
    return tuple(int(ca[i] + (cb[i] - ca[i]) * k) for i in range(3))  # type: ignore[return-value]


def scene_info(scene: Dict[str, Any]) -> Dict[str, Any]:
    validate_scene(scene)
    timeline = scene.get("timeline") or []
    duration = max([float(a.get("at", 0)) + float(a.get("dur", 0.6))
                    for a in timeline] or [4.0])
    narrations = sum(1 for a in timeline if a.get("do") in ("say", "tts"))
    return {"objects": len(scene["objects"]), "actions": len(timeline),
            "narrations": narrations, "duration": round(duration, 2),
            "shapes": sorted({o["shape"] for o in scene["objects"]}),
            "has_camera": bool(scene.get("camera"))}


def dumps(scene: Dict[str, Any], path: str, indent: int = 2) -> str:
    text = json.dumps(scene, ensure_ascii=False, indent=indent)
    if path:
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return text


# ---------------------------------------------------------------- 状态求值  / state evaluation

def _base_state(scene: Dict[str, Any], oid: str) -> Dict[str, Any]:
    for obj in scene["objects"]:
        if obj["id"] == oid:
            return {"position": list(obj.get("position") or [0, 0, 0]),
                    "rotation": list(obj.get("rotation") or [0, 0, 0]),
                    "scale": list(obj.get("scale") or [1, 1, 1]),
                    "color": obj.get("color", "#888888"),
                    "visible": obj.get("visible", True)}
    raise KeyError(oid)


def eval_at(scene: Dict[str, Any], t: float) -> Dict[str, Any]:
    """返回 t 时刻全部物体状态与相机状态。 / All object states and camera state at time t."""
    validate_scene(scene)
    objects = {o["id"]: _base_state(scene, o["id"]) for o in scene["objects"]}
    cam0 = scene.get("camera") or {}
    camera = {"position": list(cam0.get("position") or [0, 0, 9]),
              "target": list(cam0.get("target") or [0, 0, 0]),
              "up": list(cam0.get("up") or [0, 1, 0]),
              "fov": float(cam0.get("fov", 50))}
    acts = sorted(scene.get("timeline") or [], key=lambda a: float(a.get("at", 0)))
    for act in acts:
        at = float(act.get("at", 0))
        if t < at:
            continue
        dur = max(1e-6, float(act.get("dur", 0.45)))
        k = _ease(act.get("ease", "linear"), (t - at) / dur)
        do = act.get("do")
        if do == "move":
            objects[act["target"]]["position"] = _lerp3(
                objects[act["target"]]["position"], act["to"], k)
        elif do == "rotate":
            objects[act["target"]]["rotation"] = _lerp3(
                objects[act["target"]]["rotation"], act["to"], k)
        elif do == "scale":
            objects[act["target"]]["scale"] = _lerp3(
                objects[act["target"]]["scale"], act["to"], k)
        elif do == "color":
            base = _base_state(scene, act["target"])["color"]
            objects[act["target"]]["color"] = _color_lerp(base, act["to"], k)
        elif do == "show":
            objects[act["target"]]["visible"] = True
        elif do == "hide":
            objects[act["target"]]["visible"] = False
        elif do == "camera_move":
            camera["position"] = _lerp3(camera["position"], act["to"], k)
            if act.get("target_to"):
                camera["target"] = _lerp3(camera["target"], act["target_to"], k)
        elif do == "camera_orbit":
            radius = float(act.get("radius", 8))
            speed = float(act.get("speed", 40))  # 度/秒 / degrees/sec
            height = float(act.get("height", camera["position"][1]))
            focus = act.get("focus") or camera["target"]
            ang = math.radians(float(act.get("start", 0)) + speed * (t - at))
            camera["position"] = [focus[0] + radius * math.sin(ang),
                                  height, focus[2] + radius * math.cos(ang)]
            camera["target"] = list(focus)
    return {"objects": objects, "camera": camera}


# ---------------------------------------------------------------- 几何  / geometry

def _unit_shape(shape: str, detail: int = 12):
    """返回 (verts, faces)，面为顶点索引元组。 / Returns (verts, faces); faces are vertex-index tuples."""
    import numpy as np
    if shape == "box":
        v = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
             (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
        f = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
             (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        return np.array(v, float), f
    if shape == "plane":
        v = [(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, 1)]
        return np.array(v, float), [(0, 1, 2, 3)]
    if shape == "sphere":
        rings = max(4, detail)
        segs = max(6, detail * 2)
        v, f = [], []
        for i in range(rings + 1):
            phi = math.pi * i / rings
            for j in range(segs):
                th = 2 * math.pi * j / segs
                v.append((math.sin(phi) * math.cos(th),
                          math.cos(phi), math.sin(phi) * math.sin(th)))
        for i in range(rings):
            for j in range(segs):
                a, b = i * segs + j, i * segs + (j + 1) % segs
                c, d = (i + 1) * segs + (j + 1) % segs, (i + 1) * segs + j
                f.append((a, b, c, d))
        return np.array(v, float), f
    if shape in ("cylinder", "cone", "torus", "pyramid"):
        segs = max(6, detail)
        v, f = [], []
        if shape == "pyramid":
            for j in range(segs):
                a = 2 * math.pi * j / segs
                v.append((math.cos(a), -1, math.sin(a)))
            v.append((0, 1, 0))
            top = len(v) - 1
            for j in range(segs):
                f.append((j, (j + 1) % segs, top))
            f.append(tuple(range(segs - 1, -1, -1)))
            return np.array(v, float), f
        if shape == "torus":
            R, r = 0.75, 0.28
            ring = max(6, detail)
            tube = max(4, detail // 2)
            for i in range(ring):
                a = 2 * math.pi * i / ring
                for j in range(tube):
                    b = 2 * math.pi * j / tube
                    rr = R + r * math.cos(b)
                    v.append((rr * math.cos(a), r * math.sin(b), rr * math.sin(a)))
            for i in range(ring):
                for j in range(tube):
                    a = i * tube + j
                    b = i * tube + (j + 1) % tube
                    c = ((i + 1) % ring) * tube + (j + 1) % tube
                    d = ((i + 1) % ring) * tube + j
                    f.append((a, b, c, d))
            return np.array(v, float), f
        top_r = 0.0 if shape == "cone" else 1.0
        for j in range(segs):
            a = 2 * math.pi * j / segs
            v.append((math.cos(a), -1, math.sin(a)))
            v.append((top_r * math.cos(a), 1, top_r * math.sin(a)))
        for j in range(segs):
            a = 2 * j
            b = (2 * ((j + 1) % segs))
            f.append((a, b, b + 1, a + 1))
        if shape == "cylinder":
            f.append(tuple(range(0, 2 * segs, 2)))
            f.append(tuple(range(2 * segs - 1, 0, -2)))
        return np.array(v, float), f
    raise ValueError("未知 shape：%s" % shape)


def _rot_matrix(deg: List[float]):
    import numpy as np
    rx, ry, rz = [math.radians(float(x)) for x in deg]
    cx, sx, cy, sy, cz, sz = (math.cos(rx), math.sin(rx), math.cos(ry),
                              math.sin(ry), math.cos(rz), math.sin(rz))
    return np.array([
        [cy * cz, -cy * sz, sy],
        [cx * sz + sx * sy * cz, cx * cz - sx * sy * sz, -sx * cy],
        [sx * sz - cx * sy * cz, sx * cz + cx * sy * sz, cx * cy],
    ], float)


def _look_at(eye, target, up):
    import numpy as np
    eye, target, up = map(lambda v: np.array(v, float), (eye, target, up))
    f = target - eye
    n = np.linalg.norm(f)
    f = f / n if n else np.array([0, 0, -1.0])
    s = np.cross(f, up)
    sn = np.linalg.norm(s)
    s = s / sn if sn else np.array([1.0, 0, 0])
    u = np.cross(s, f)
    M = np.eye(4)
    M[0, :3], M[1, :3], M[2, :3] = s, u, -f
    M[:3, 3] = [-s.dot(eye), -u.dot(eye), f.dot(eye)]
    return M.astype(float)


# ---------------------------------------------------------------- 渲染  / rendering

def render_frame(scene: Dict[str, Any], t: float,
                 size: Optional[Tuple[int, int]] = None,
                 state: Optional[Dict[str, Any]] = None):
    """渲染 t 时刻一帧，返回 PIL.Image。 / Render one frame at t, returns PIL.Image."""
    from PIL import Image, ImageDraw
    import numpy as np
    validate_scene(scene)
    stage = scene.get("stage") or {}
    W, H = size or (int(stage.get("width", 640)), int(stage.get("height", 360)))
    st = state or eval_at(scene, t)
    cam = st["camera"]
    view = _look_at(cam["position"], cam["target"], cam["up"])
    fov = float(cam.get("fov", 50))
    focal = (H / 2) / math.tan(math.radians(fov) / 2)
    cx, cy = W / 2, H / 2
    bg = stage.get("background", "#0f172a")
    img = Image.new("RGB", (W, H), _hex(bg) if isinstance(bg, str) else (15, 23, 42))
    draw = ImageDraw.Draw(img)
    faces: List[Tuple[float, Tuple[int, int, int], List[Tuple[int, int]]]] = []

    for obj in scene["objects"]:
        oid = obj["id"]
        s = st["objects"][oid]
        if not s.get("visible", True):
            continue
        verts, polys = _unit_shape(obj["shape"],
                                   detail=int(obj.get("detail", 12)))
        R = _rot_matrix(s["rotation"])
        sc = np.diag([float(x) for x in s["scale"]])
        verts = verts.dot(R.T).dot(sc.T) + np.array(s["position"], float)
        hom = np.hstack([verts, np.ones((len(verts), 1))])
        camv = hom.dot(view.T)
        depth = camv[:, 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            sx = cx + camv[:, 0] * focal / np.where(depth == 0, -1e-6, -depth)
            sy = cy - camv[:, 1] * focal / np.where(depth == 0, -1e-6, -depth)
        for poly in polys:
            idx = list(poly)
            z = float(np.mean(depth[idx]))
            pts = [(float(sx[i]), float(sy[i])) for i in idx]
            if len(pts) < 3:
                continue
            # 背面剔除（屏幕空间有向面积）  / backface culling (screen-space signed area)
            area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] -
                       pts[(i + 1) % len(pts)][0] * pts[i][1]
                       for i in range(len(pts)))
            if area <= 0:
                continue
            col = s["color"]
            rgb = tuple(int(x) for x in col) if isinstance(col, (tuple, list)) else _hex(col)
            # 简单方向光：面法向与 (0.3,0.8,0.5) 的夹角  / simple directional light: angle between face normal and (0.3, 0.8, 0.5)
            p0, p1, p2 = (verts[idx[i]] for i in range(3))
            nrm = np.cross(p1 - p0, p2 - p0)
            nn = np.linalg.norm(nrm)
            light = 0.55 + 0.45 * abs(float(np.dot(
                nrm / nn, np.array([0.3, 0.8, 0.5]) / np.linalg.norm([0.3, 0.8, 0.5])
            ))) if nn else 0.7
            shaded = tuple(max(0, min(255, int(c * light))) for c in rgb)
            faces.append((z, shaded, pts))
    faces.sort(key=lambda x: x[0])  # 远处先画 / paint far faces first
    for _z, rgb, pts in faces:
        draw.polygon(pts, fill=rgb)
    return img


# ---------------------------------------------------------------- 示例  / samples

def sample_scene(name: str = "solar") -> Dict[str, Any]:
    """内置 3D 示例。solar：立方体 + 球 + 圆锥，相机绕轨。 / Built-in 3D sample. solar: cube + sphere + cone with orbiting camera."""
    if name == "solar":
        return {
            "kind": "anim3d", "version": 1,
            "stage": {"width": 640, "height": 360, "background": "#0b1020"},
            "camera": {"position": [0, 3, 9], "target": [0, 0, 0],
                       "up": [0, 1, 0], "fov": 50},
            "objects": [
                {"id": "cube", "shape": "box", "position": [-2.4, 0, 0],
                 "rotation": [10, 25, 0], "scale": [1, 1, 1], "color": "#e53e3e"},
                {"id": "ball", "shape": "sphere", "position": [0, 0.2, 0],
                 "scale": [1.1, 1.1, 1.1], "color": "#4299e1", "detail": 12},
                {"id": "cone", "shape": "cone", "position": [2.5, -0.2, 0],
                 "rotation": [0, 0, 0], "color": "#48bb78"},
                {"id": "floor", "shape": "plane", "position": [0, -1.6, 0],
                 "scale": [5, 1, 5], "color": "#2d3748"},
            ],
            "timeline": [
                {"at": 0.2, "do": "say", "text": "这是一个 3D 场景示例。"},
                {"at": 0.5, "do": "rotate", "target": "cube",
                 "to": [70, 200, 30], "dur": 5.5, "ease": "linear"},
                {"at": 0.5, "do": "move", "target": "ball",
                 "to": [0, 1.6, 0], "dur": 2.2, "ease": "inout"},
                {"at": 2.8, "do": "move", "target": "ball",
                 "to": [0, 0.2, 0], "dur": 2.0, "ease": "inout"},
                {"at": 0.5, "do": "color", "target": "cone",
                 "to": "#f6ad55", "dur": 3.0},
                {"at": 0.5, "do": "camera_orbit", "radius": 9, "height": 3,
                 "speed": 22, "focus": [0, 0, 0], "dur": 5.5},
            ],
        }
    raise ValueError("没有叫 %r 的 3D 示例（可用：solar）" % name)


# ---------------------------------------------------------------- 输出  / output

def _audio_track(scene: Dict[str, Any], out_dir: str, duration: float,
                 use_tts: bool) -> Optional[str]:
    """把 say 旁白合成 WAV（复用 2D 的 tts），返回 wav 路径或 None。 / Synthesize say narration into WAV (reuses 2D tts); returns wav path or None."""
    narrations = [a for a in (scene.get("timeline") or [])
                  if a.get("do") in ("say", "tts") and a.get("text")]
    if not narrations:
        return None
    try:
        from . import tts as _tts
        wavs = []
        os.makedirs(out_dir, exist_ok=True)
        for i, a in enumerate(narrations):
            dst = os.path.join(out_dir, "n%d.wav" % i)
            _tts.speak(a["text"], dst, use_synth=not use_tts)
            wavs.append((float(a.get("at", 0)), dst))
    except Exception:
        return None
    try:
        import numpy as np
        merged = np.zeros(int(24000 * max(duration, 1.0)), dtype=np.int16)
        for at, path in wavs:
            with wave.open(path, "rb") as fh:
                rate = fh.getframerate()
                raw = fh.readframes(fh.getnframes())
            arr = np.frombuffer(raw, dtype=np.int16).astype(float)
            if rate != 24000:
                idx = np.linspace(0, len(arr) - 1, int(len(arr) * 24000 / rate))
                arr = np.interp(idx, np.arange(len(arr)), arr)
            start = int(at * 24000)
            end = min(len(merged), start + len(arr))
            if end > start:
                merged[start:end] += arr[:end - start].astype(np.int16)
        master = os.path.join(out_dir, "_3d_master.wav")
        with wave.open(master, "wb") as fh:
            fh.setnchannels(1)
            fh.setsampwidth(2)
            fh.setframerate(24000)
            fh.writeframes(merged.astype(np.int16).tobytes())
        return master
    except Exception:
        return None


def anim3d_to_mp4(scene: Dict[str, Any], out_path: str, *, fps: int = 20,
                  scale: float = 1.0, use_tts: bool = True,
                  work_dir: Optional[str] = None) -> Dict[str, Any]:
    """3D 场景 → H.264 MP4（可选 TTS 音轨），帧经管道直喂 ffmpeg。 / 3D scene → H.264 MP4 (optional TTS track); frames piped straight to ffmpeg."""
    import subprocess
    from .animrender import _ffmpeg_exe
    validate_scene(scene)
    base = work_dir or os.path.dirname(os.path.abspath(out_path)) or "."
    os.makedirs(base, exist_ok=True)
    duration = scene_info(scene)["duration"]
    stage = scene.get("stage") or {}
    W = int(stage.get("width", 640) * scale)
    H = int(stage.get("height", 360) * scale)
    W += W % 2
    H += H % 2
    cmd = [_ffmpeg_exe(), "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
           "-r", str(fps), "-i", "-"]
    wav = _audio_track(scene, base, duration, use_tts) if use_tts else None
    if wav and os.path.getsize(wav) > 44:
        cmd += ["-i", wav, "-c:a", "aac", "-b:a", "128k", "-ar", "24000"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "22",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    n = max(2, int(duration * fps))
    try:
        for k in range(n):
            img = render_frame(scene, k / fps, (W, H))
            proc.stdin.write(img.convert("RGB").tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "replace")
        proc.stderr.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg 失败：" + err[-800:])
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.stderr and not proc.stderr.closed:
            proc.stderr.close()
        if proc.poll() is None:
            proc.kill()
    return {"dst": os.path.abspath(out_path), "frames": n, "fps": fps,
            "duration": round(duration, 3), "audio": bool(wav),
            "size": os.path.getsize(out_path)}


def render_gif(scene: Dict[str, Any], out_path: str, *, fps: int = 12,
               scale: float = 0.6) -> Dict[str, Any]:
    duration = scene_info(scene)["duration"]
    stage = scene.get("stage") or {}
    W = max(32, int(stage.get("width", 640) * scale))
    H = max(32, int(stage.get("height", 360) * scale))
    frames = [render_frame(scene, k / fps, (W, H))
              for k in range(max(2, int(duration * fps)))]
    frames[0].save(out_path, save_all=True, append_images=frames[1:],
                   duration=int(1000 / fps), loop=0, optimize=True)
    return {"dst": os.path.abspath(out_path), "frames": len(frames),
            "fps": fps, "size": os.path.getsize(out_path)}


def anim3d_to_html(scene: Dict[str, Any], out_path: str, *, fps: int = 12,
                   scale: float = 0.6) -> Dict[str, Any]:
    """自包含 HTML：预渲染帧 base64 + JS 时间轴播放（无外部依赖）。 / Self-contained HTML: base64 pre-rendered frames + JS timeline player (no external deps)."""
    import io
    duration = scene_info(scene)["duration"]
    stage = scene.get("stage") or {}
    W = max(32, int(stage.get("width", 640) * scale))
    H = max(32, int(stage.get("height", 360) * scale))
    frames = []
    for k in range(max(2, int(duration * fps))):
        buf = io.BytesIO()
        render_frame(scene, k / fps, (W, H)).save(buf, "PNG")
        frames.append("data:image/png;base64," +
                      base64.b64encode(buf.getvalue()).decode("ascii"))
    audio = ""
    info = _audio_track(scene, os.path.dirname(os.path.abspath(out_path)) or ".",
                        duration, True)
    if info and os.path.getsize(info) > 44:
        with open(info, "rb") as fh:
            audio = "data:audio/wav;base64," + base64.b64encode(fh.read()).decode("ascii")
    html = """<!doctype html><html lang="zh"><meta charset="utf-8">
<title>3D 动画 · 砚</title>
<style>body{margin:0;background:#0b1020;color:#e2e8f0;font-family:system-ui}
#wrap{max-width:%dpx;margin:24px auto;text-align:center}canvas{width:%dpx;height:%dpx;background:#000;border-radius:10px}
.ctl{margin-top:12px}button{background:#3182ce;color:#fff;border:0;border-radius:6px;padding:8px 16px;margin:0 4px;cursor:pointer}</style>
<div id="wrap"><h2>3D 场景动画</h2><canvas id="c" width="%d" height="%d"></canvas>
<div class="ctl"><button id="play">播放 / 暂停</button><button id="restart">重播</button>
<span id="t">0.0s</span></div>
<script>
const SRC=%s, FPS=%d, AUDIO=%s;
const ctx=document.getElementById('c').getContext('2d'),img=new Image(),a=new Audio(AUDIO||undefined);
img.src=SRC[0];let i=0,timer=null;
function draw(){ctx.clearRect(0,0,ctx.width,ctx.height);img.src=SRC[i];
  document.getElementById('t').textContent=(i/FPS).toFixed(1)+'s';}
function play(){if(timer){clearInterval(timer);timer=null;a.pause();return}
  if(i>=SRC.length-1)i=0;
  timer=setInterval(()=>{i++;if(i>=SRC.length){i=0;clearInterval(timer);timer=null;
    a.currentTime=0;a.pause();}draw()},1000/FPS);
  if(AUDIO){a.currentTime=0;a.play().catch(()=>{});}}
document.getElementById('play').onclick=play;
document.getElementById('restart').onclick=()=>{i=0;draw();if(timer){clearInterval(timer);timer=null;play()}};
draw();
</script></html>""" % (W, W, H, W, H, json.dumps(frames), fps,
                       json.dumps(audio))
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return {"dst": os.path.abspath(out_path), "frames": len(frames),
            "fps": fps, "audio": bool(audio), "size": os.path.getsize(out_path)}
