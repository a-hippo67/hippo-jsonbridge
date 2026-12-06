"""anim —— 百科/课堂风格的动画场景描述（JSON 语义层）。  / anim — encyclopedia/classroom-style animation scene description (JSON semantic layer).

定位：像 SVG 之于位图、jsontool 语义 JSON 之于 Office 文档，  / Positioning: like SVG to bitmaps, anim is the semantic description of animation:
anim 是**动画的语义描述**：矢量图元（circle/rect/path/text/image/polygon）  / vector primitives (circle/rect/path/text/image/polygon)
+ Scratch 式时间轴动作（goto/move/rotate/scale/fade/say/highlight…）  / + Scratch-style timeline actions (goto/move/rotate/scale/fade/say/highlight...)
+ 旁白与音效轨。一份 JSON，两种成品：  / + narration & sound track. One JSON, two deliverables:

* ``anim_to_html`` —— 自包含 HTML，浏览器里放：SVG 舞台 + JS 时间轴 + 朗读声音  / anim_to_html — self-contained HTML: SVG stage + JS timeline + speech in browser
* ``render_gif``   —— PIL 逐帧渲染成 GIF（无声预览）  / render_gif — PIL per-frame GIF (silent preview)

场景结构::  / Scene structure::

    {
      "kind": "anim", "version": 1,
      "stage": {"width": 960, "height": 540, "background": "#f7f9fc"},
      "assets": {"apple": {"$media": "apple.png", "kind": "local"}},
      "sprites": [
        {"id": "t", "type": "text",  "text": "1+2=?", "x": 480, "y": 80, "size": 36},
        {"id": "a", "type": "circle","x": 200, "y": 300, "r": 40, "fill": "#e74c3c"},
        {"id": "b", "type": "rect",  "x": ..., "y": ..., "w": ..., "h": ..., "rx": 8},
        {"id": "p", "type": "polygon","points": [[0,0],[50,0],[25,40]]},
        {"id": "s", "type": "path",  "d": "M 10 80 L 180 80", "stroke": "#333", "sw": 3},
        {"id": "i", "type": "image", "asset": "apple", "x": ..., "y": ..., "w": 64, "h": 64}
      ],
      "timeline": [
        {"at": 0.0, "do": "say", "target": "t", "text": "同学们好！"},  # "Hello, class!" (demo line)  # "Hello, class!" (demo line)
        {"at": 1.0, "do": "move", "target": "a", "to": [400, 300], "dur": 1.2, "ease": "inout"},
        {"at": 2.5, "do": "highlight", "target": "a", "dur": 0.8},
        {"at": 3.0, "do": "tts", "text": "一个苹果加两个苹果是三个。"}  # "One apple plus two apples is three." (demo line)  # "One apple plus two apples is three." (demo line)
      ]
    }

时间轴动作：say（气泡+朗读）/ tts（纯朗读）/ goto / move / rotate / scale / fade / show / hide / highlight（描边脉冲）/ shake（抖动，amp 振幅 px、freq 频率 Hz，如 {"at":1,"do":"shake","target":"a","dur":1,"amp":10,"freq":10}）/ bg（换背景）/ sound（asset 音效或 beep）。
Timeline actions: say (bubble+speech) / tts (speech only) / goto / move / rotate / scale / fade / show / hide / highlight (outline pulse) / shake (amp px, freq Hz, e.g. {"at":1,"do":"shake","target":"a","dur":1,"amp":10,"freq":10}) / bg (change background) / sound (asset or beep).
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from . import tts

SCHEMA_VERSION = 1

SPRITE_TYPES = ("text", "circle", "rect", "polygon", "path", "image")
ACTIONS = ("say", "tts", "goto", "move", "rotate", "scale", "fade",
           "show", "hide", "highlight", "shake", "bg", "sound")
EASES = ("linear", "in", "out", "inout")

_HEX = re.compile(r"^#[0-9a-fA-F]{3,8}$")


# ---------------------------------------------------------------- 校验  / validation

def validate_scene(scene: Dict[str, Any]) -> None:
    """结构校验。错误信息带字段路径，能直接对着改 JSON。 / Structural validation. Errors carry field paths, directly actionable on the JSON."""
    if not isinstance(scene, dict):
        raise ValueError("场景必须是 JSON 对象")
    if scene.get("kind") != "anim":
        raise ValueError('kind 必须是 "anim"（收到 %r）' % scene.get("kind"))
    if int(scene.get("version", 0)) > SCHEMA_VERSION:
        raise ValueError("场景版本 %s 比本工具新（支持 <=%d）"
                         % (scene.get("version"), SCHEMA_VERSION))
    stage = scene.get("stage") or {}
    if not isinstance(stage, dict):
        raise ValueError("stage 必须是对象")
    for k in ("width", "height"):
        v = stage.get(k)
        if not isinstance(v, (int, float)) or v <= 0:
            raise ValueError("stage.%s 必须是正数" % k)
    ids: List[str] = []
    for i, sp in enumerate(scene.get("sprites") or []):
        where = "sprites[%d]" % i
        if not isinstance(sp, dict):
            raise ValueError(where + " 必须是对象")
        t = sp.get("type")
        if t not in SPRITE_TYPES:
            raise ValueError(where + ".type 必须是 " + "/".join(SPRITE_TYPES))
        sid = sp.get("id") or where
        ids.append(sid)
        if t == "text" and not str(sp.get("text", "")):
            raise ValueError(where + '.type=text 缺少 "text"')
        if t == "circle" and not isinstance(sp.get("r"), (int, float)):
            raise ValueError(where + '.type=circle 缺少 "r"')
        if t == "rect" and not (isinstance(sp.get("w"), (int, float))
                                and isinstance(sp.get("h"), (int, float))):
            raise ValueError(where + '.type=rect 缺少 "w"/"h"')
        if t == "polygon" and not (isinstance(sp.get("points"), list) and len(sp["points"]) >= 3):
            raise ValueError(where + '.type=polygon 需要 >=3 个 points')
        if t == "path" and not str(sp.get("d", "")):
            raise ValueError(where + '.type=path 缺少 "d"（SVG path）')
        if t == "image" and not sp.get("asset"):
            raise ValueError(where + '.type=image 缺少 "asset"（须在 assets 中定义）')
        for c in (sp.get("fill"), sp.get("stroke")):
            if c is not None and not (_HEX.match(str(c)) or str(c) == "none"):
                raise ValueError(where + ' 颜色须是 #RRGGBB 或 "none"（收到 %r）' % c)
    seen = set()
    for a in scene.get("timeline") or []:
        if not isinstance(a, dict) or a.get("do") not in ACTIONS:
            raise ValueError("timeline 里每项都要有合法 do（" + "/".join(ACTIONS) + "）")
        if a["do"] in ("say", "tts") and not str(a.get("text", "")):
            raise ValueError("do=%s 缺少 text" % a["do"])
        tgt = a.get("target")
        if tgt is not None and tgt not in ids:
            raise ValueError("do=%s 的 target=%r 不在 sprites 中" % (a["do"], tgt))
        if a["do"] == "sound" and not (a.get("asset") or a.get("freq")):
            raise ValueError('do=sound 需要 "asset" 或 "freq"')
        at = a.get("at", 0.0)
        if not isinstance(at, (int, float)) or at < 0:
            raise ValueError("at 必须是 >=0 的数字")
        key = (a["do"], tgt, a.get("text"), at)
        if key in seen:
            pass  # 完全重复的动作放行，只是没意义 / identical repeat action passes, just pointless
        seen.add(key)
    for name, a in (scene.get("assets") or {}).items():
        if not isinstance(a, dict) or not (a.get("$media") or a.get("data") or a.get("url")):
            raise ValueError('assets[%r] 需要外接节点或 data/url（external 协议）' % name)


# ---------------------------------------------------------------- 取值与轨道  / state & tracks

def _ease(name: str, u: float) -> float:
    if name == "in":
        return u * u
    if name == "out":
        return 1.0 - (1.0 - u) * (1.0 - u)
    if name == "inout":
        return 3 * u * u - 2 * u * u * u  # smoothstep
    return u


def _est_speech(text: str) -> float:
    """没生成音频时的朗读时长估算：中文按字、英文按词。 / Speech duration estimate without generated audio: CJK per char, English per word."""
    zh = len(re.findall(r"[\u4e00-\u9fff，。！？、：；（）]", text))
    other = max(0, len(text) - zh)
    return round(0.6 + zh * 0.18 + other * 0.055, 3)


def build_tracks(scene: Dict[str, Any],
                 speech_durs: Optional[Dict[str, float]] = None
                 ) -> Tuple[Dict[str, Dict[str, List[Tuple]]], List[Dict[str, Any]], float]:
    """把 timeline 展开成逐属性关键段，供渲染共用。  / Expand the timeline into per-property segments, shared by both renderers.

    返回 (tracks, bubbles, duration)：  / Returns (tracks, bubbles, duration):
    * tracks[sid]["x"] = [(t0, t1, v0, v1, ease), ...]，其他属性 rot/scale/op/vis 同构  / tracks[sid]["x"] = [(t0, t1, v0, v1, ease), ...]; rot/scale/op/vis share the shape
    * bubbles = [{"t0","t1","text","sid"}]  朗读气泡窗口  / bubbles = [{"t0","t1","text","sid"}] — narration bubble windows
    * duration = 场景总时长（秒）  / duration = total scene duration (seconds)
    """
    speech_durs = speech_durs or {}
    stage = scene.get("stage") or {}
    tracks: Dict[str, Dict[str, List[Tuple]]] = {}
    bubbles: List[Dict[str, Any]] = []
    end = 0.0
    cur = {}  # sid -> 当前属性值（跟随时间走） / sid -> current property values (tracked over time)

    def st(sid: str) -> Dict[str, Any]:
        return cur.setdefault(sid, {"rot": 0.0, "scale": 1.0, "op": 1.0, "vis": 1.0})

    def seg(sid: str, prop: str, t0: float, t1: float, v0: float, v1: float, ease: str):
        tracks.setdefault(sid, {}).setdefault(prop, []).append(
            (t0, t1, float(v0), float(v1), ease))

    for a in scene.get("timeline") or []:
        at = float(a.get("at", 0.0))
        do = a["do"]
        dur = max(0.0, float(a.get("dur", 0.0)))
        ease = a.get("ease", "linear")
        if ease not in EASES:
            ease = "linear"
        sid = a.get("target")
        if do in ("say", "tts"):
            d = speech_durs.get(str(a.get("text")), _est_speech(str(a.get("text"))))
            t1 = at + d
            end = max(end, t1)
            if do == "say":
                bubbles.append({"t0": at, "t1": t1, "text": str(a.get("text")),
                                "sid": sid})
            continue
        if do == "bg":
            end = max(end, at)
            continue
        if do == "sound":
            end = max(end, at + float(a.get("dur", 0.4)))
            continue
        if do in ("show", "hide"):
            s = st(sid)
            v = 1.0 if do == "show" else 0.0
            seg(sid, "vis", at, at, s["vis"], v, "linear")
            s["vis"] = v
            end = max(end, at)
            continue
        if do == "goto":
            to = a.get("to") or [0, 0]
            s = st(sid)
            seg(sid, "x", at, at, s.get("x", _base_x(scene, sid)), to[0], "linear")
            seg(sid, "y", at, at, s.get("y", _base_y(scene, sid)), to[1], "linear")
            s["x"], s["y"] = float(to[0]), float(to[1])
            end = max(end, at)
            continue
        if do == "move":
            to = a.get("to") or [0, 0]
            t1 = at + dur
            s = st(sid)
            x0 = s.get("x", _base_x(scene, sid))
            y0 = s.get("y", _base_y(scene, sid))
            seg(sid, "x", at, t1, x0, to[0], ease)
            seg(sid, "y", at, t1, y0, to[1], ease)
            s["x"], s["y"] = float(to[0]), float(to[1])
            end = max(end, t1)
            continue
        if do == "rotate":
            s = st(sid)
            v1 = s["rot"] + float(a.get("angle", 0))
            t1 = at + dur
            seg(sid, "rot", at, t1 if dur else at, s["rot"], v1, ease)
            s["rot"] = v1
            end = max(end, t1)
            continue
        if do == "scale":
            s = st(sid)
            t1 = at + dur
            seg(sid, "scale", at, t1 if dur else at, s["scale"], float(a.get("to", 1.0)), ease)
            s["scale"] = float(a.get("to", 1.0))
            end = max(end, t1)
            continue
        if do == "fade":
            s = st(sid)
            t1 = at + dur
            seg(sid, "op", at, t1 if dur else at, s["op"], float(a.get("to", 1.0)), ease)
            s["op"] = float(a.get("to", 1.0))
            end = max(end, t1)
            continue
        if do in ("highlight", "shake"):
            t1 = at + dur
            # 特效段单独记录，不改变基线状态。统一存 (do, t0, t1, amp, freq)——  / fx segments recorded separately, not changing baseline state. Stored as (do, t0, t1, amp, freq) —
            # freq 仅 shake 用（Hz），amp 为振幅 px。顺序即 JS 端解构顺序，勿改。  / freq only used by shake (Hz), amp is amplitude px. Order = JS destructure order, do not change.
            tracks.setdefault(sid or "", {}).setdefault("fx", []).append(
                (do, at, t1, float(a.get("amp", 6.0)), float(a.get("freq", 7.0))))
            end = max(end, t1)
            continue
    return tracks, bubbles, round(max(end, 0.0), 3)


def _base(scene: Dict[str, Any], sid: str, key: str) -> float:
    for sp in scene.get("sprites") or []:
        if (sp.get("id") or "") == sid:
            if sp.get(key) is not None:
                return float(sp[key])
            if sp.get("type") == "polygon" and sp.get("points"):
                pts = sp["points"]          # polygon 缺省 anchor = 质心 / polygon default anchor = centroid
                if key == "x":
                    return sum(float(p[0]) for p in pts) / len(pts)
                if key == "y":
                    return sum(float(p[1]) for p in pts) / len(pts)
            return 0.0
    return 0.0


def _base_x(scene, sid):
    return _base(scene, sid, "x")


def _base_y(scene, sid):
    return _base(scene, sid, "y")


def _prop_at(segs: List[Tuple], t: float, base: float) -> float:
    """按段求 t 时刻属性值（后面的段覆盖前面的）。 / Evaluate property value at t across segments (later segments override earlier)."""
    v = base
    for t0, t1, v0, v1, ease in segs:
        if t < t0:
            continue
        if t <= t1:
            if t1 <= t0:
                v = v1
            else:
                v = v0 + (v1 - v0) * _ease(ease, (t - t0) / (t1 - t0))
        else:
            v = v1
    return v


def eval_at(scene: Dict[str, Any], t: float,
            speech_durs: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """t 时刻的整帧状态：每个 sprite 的几何+特效+可见气泡。 / Full frame state at t: each sprite's geometry + fx + visible bubbles."""
    tracks, bubbles, _ = build_tracks(scene, speech_durs)
    out: Dict[str, Any] = {"sprites": [], "bubbles": []}
    for sp in scene.get("sprites") or []:
        sid = sp.get("id") or ""
        tr = tracks.get(sid) or {}
        st = {
            "x": _prop_at(tr.get("x", []), t, _base_x(scene, sid)),
            "y": _prop_at(tr.get("y", []), t, _base_y(scene, sid)),
            "rot": _prop_at(tr.get("rot", []), t, 0.0),
            "scale": _prop_at(tr.get("scale", []), t, 1.0),
            "op": _prop_at(tr.get("op", []), t, 1.0),
            "vis": _prop_at(tr.get("vis", []), t, 1.0),
            "fx": [tuple(fx) for fx in (tr.get("fx") or [])
                   if fx[1] <= t <= fx[2]],           # (do, t0, t1, amp, freq)
        }
        out["sprites"].append({"id": sid, "sp": sp, **st})
    out["bubbles"] = [b for b in bubbles if b["t0"] <= t <= b["t1"]]
    return out


# ---------------------------------------------------------------- 音频  / audio

def prepare_audio(scene: Dict[str, Any], out_dir: str, *,
                  use_tts: bool = True) -> Dict[str, Any]:
    """把 say/tts 文案全部转成 WAV（同文案缓存复用），返回时长表与素材列表。  / Convert all say/tts texts to WAV (cached per text); returns durations and asset list.

    WAV 落在 ``out_dir/narration/``，文件名是文案的稳定哈希。  / WAVs land in ``out_dir/narration/``, named by a stable hash of the text.
    """
    os.makedirs(out_dir, exist_ok=True)
    narr_dir = os.path.join(out_dir, "narration")
    os.makedirs(narr_dir, exist_ok=True)
    texts: List[str] = []
    for a in scene.get("timeline") or []:
        if a.get("do") in ("say", "tts") and str(a.get("text", "")):
            texts.append(str(a["text"]))
    durs: Dict[str, float] = {}
    clips: List[Dict[str, Any]] = []
    for text in dict.fromkeys(texts):  # 去重保序 / dedupe, keep order
        h = __import__("hashlib").sha1(text.encode("utf-8")).hexdigest()[:16]
        wav = os.path.join(narr_dir, h + ".wav")
        if not (os.path.isfile(wav) and os.path.getsize(wav) > 44):
            if use_tts:
                tts.speak(text, wav)
            else:
                tts.synth_speech_tone(wav, duration=_est_speech(text))
        durs[text] = tts.wav_duration(wav) or _est_speech(text)
        clips.append({"text": text, "wav": os.path.abspath(wav),
                      "duration": durs[text], "synth": not tts.tts_available()})
    _, _, duration = build_tracks(scene, durs)
    return {"clips": clips, "durations": durs, "duration": duration,
            "tts": tts.tts_available() and use_tts}


# ---------------------------------------------------------------- 信息与示例  / info & samples

def scene_info(scene: Dict[str, Any]) -> Dict[str, Any]:
    """概览：时长（估算）、元素统计、动作统计、朗读条数。 / Overview: duration (estimated), element stats, action stats, narration count."""
    validate_scene(scene)
    _, _, duration = build_tracks(scene)
    acts: Dict[str, int] = {}
    narr = 0
    for a in scene.get("timeline") or []:
        acts[a["do"]] = acts.get(a["do"], 0) + 1
        if a["do"] in ("say", "tts"):
            narr += 1
    return {"kind": "anim", "version": scene.get("version", 1),
            "stage": scene.get("stage") or {},
            "sprites": len(scene.get("sprites") or []),
            "actions": len(scene.get("timeline") or []),
            "narrations": narr,
            "action_stats": acts,
            "duration_estimate": duration,
            "tts_available": tts.tts_available()}


def sample_scene(name: str = "math") -> Dict[str, Any]:
    """内置示例。``math``：乐乐课堂式的 1+2 加法演示（苹果飞入+旁白+高亮）。 / Built-in sample. ``math``: classroom-style 1+2 demo (flying apples + narration + highlight)."""
    if name == "math":
        scene = {
            "kind": "anim", "version": 1,
            "stage": {"width": 960, "height": 540, "background": "#f4f7fb"},
            "sprites": [
                {"id": "title", "type": "text", "text": "加法初体验：1 + 2 = ?",
                 "x": 480, "y": 70, "size": 34, "fill": "#2d3748",
                 "anchor": "middle", "weight": "bold"},
                {"id": "a1", "type": "circle", "x": -80, "y": 300, "r": 42,
                 "fill": "#e53e3e", "stroke": "#9b2c2c", "sw": 3},
                {"id": "a2", "type": "circle", "x": -80, "y": 300, "r": 42,
                 "fill": "#e53e3e", "stroke": "#9b2c2c", "sw": 3},
                {"id": "a3", "type": "circle", "x": -80, "y": 300, "r": 42,
                 "fill": "#e53e3e", "stroke": "#9b2c2c", "sw": 3},
                {"id": "plus", "type": "text", "text": "+", "x": 380, "y": 300,
                 "size": 44, "fill": "#2d3748", "anchor": "middle"},
                {"id": "eq", "type": "text", "text": "=", "x": 610, "y": 300,
                 "size": 44, "fill": "#2d3748", "anchor": "middle"},
                {"id": "ans", "type": "text", "text": "?", "x": 720, "y": 300,
                 "size": 44, "fill": "#3182ce", "anchor": "middle"},
                {"id": "bar", "type": "rect", "x": 300, "y": 430, "w": 360, "h": 56,
                 "rx": 14, "fill": "#ebf8ff", "stroke": "#3182ce", "sw": 2},
                {"id": "cap", "type": "text", "text": "数一数：一共几个苹果？",
                 "x": 480, "y": 468, "size": 22, "fill": "#2b6cb0",
                 "anchor": "middle"}
            ],
            "timeline": [
                {"at": 0.2, "do": "say", "target": "title",
                 "text": "同学们好！今天我们来学习加法。"},
                {"at": 1.6, "do": "move", "target": "a1", "to": [300, 300],
                 "dur": 0.9, "ease": "out"},
                {"at": 2.6, "do": "move", "target": "a2", "to": [430, 300],
                 "dur": 0.9, "ease": "out"},
                {"at": 3.6, "do": "move", "target": "a3", "to": [530, 300],
                 "dur": 0.9, "ease": "out"},
                {"at": 4.7, "do": "say", "target": "cap",
                 "text": "先飞来一个苹果，又飞来两个，数一数一共几个？"},
                {"at": 6.4, "do": "highlight", "target": "a1", "dur": 0.7},
                {"at": 7.1, "do": "highlight", "target": "a2", "dur": 0.7},
                {"at": 7.8, "do": "highlight", "target": "a3", "dur": 0.7},
                {"at": 8.6, "do": "fade", "target": "ans", "to": 0.0, "dur": 0.1},
                {"at": 8.8, "do": "fade", "target": "ans", "to": 1.0, "dur": 0.3},
                {"at": 9.2, "do": "tts", "text": "一个加两个，等于三！"},
                {"at": 10.2, "do": "scale", "target": "ans", "to": 1.5,
                 "dur": 0.5, "ease": "out"},
                {"at": 10.8, "do": "bg", "background": "#fffaf0"}
            ]
        }
        return scene
    raise ValueError("没有叫 %r 的示例（可用：math）" % name)


def dumps(scene: Dict[str, Any], path: str, indent: int = 2) -> str:
    text = json.dumps(scene, ensure_ascii=False, indent=indent)
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")
    return text
