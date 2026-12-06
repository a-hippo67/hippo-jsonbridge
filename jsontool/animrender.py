"""anim 渲染层：场景 JSON -> 自包含 HTML（带声） / GIF（无声预览）。  / anim rendering layer: scene JSON → self-contained HTML (with sound) / GIF (silent preview).

* ``anim_to_html`` —— SVG 舞台 + JS 时间轴引擎 + 旁白音频（dataURI 内嵌），  / anim_to_html — SVG stage + JS timeline engine + narration audio (dataURI embedded);
  单文件，双击就能放，浏览器里就是"百科/课堂"式讲解动画。  / single file, double-click to play, a classroom-style explainer animation in the browser.
* ``render_gif``   —— PIL 逐帧渲染（同一套 eval_at 状态机），无声预览。  / render_gif — PIL per-frame rendering (same eval_at state machine), silent preview.

两端共用 ``anim.eval_at`` 的时间轴求值，保证 HTML 和 GIF 画面一致。  / Both ends share anim.eval_at timeline evaluation so HTML and GIF look identical.
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from . import anim, tts

_FMT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml",
        ".bmp": "image/bmp",
        ".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg",
        ".m4a": "audio/mp4", ".flac": "audio/flac"}


def _b64(path: str, mime: Optional[str] = None) -> str:
    mime = mime or _FMT.get(os.path.splitext(path)[1].lower(), "application/octet-stream")
    with open(path, "rb") as fh:
        return "data:%s;base64," % mime + base64.b64encode(fh.read()).decode("ascii")


def _centroid(pts: List[List[float]]) -> Tuple[float, float]:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def _sprite_layout(sp: Dict[str, Any]) -> Dict[str, Any]:
    """把图元归一到 anchor 相对坐标 + 旋转/缩放中心。  / Normalize a primitive to anchor-relative coordinates + rotation/scale center.

    anchor 规则：text/circle/path 用 x,y；rect/image 顶左、中心=(w/2,h/2)；  / anchor rules: text/circle/path use x,y; rect/image top-left with center=(w/2,h/2);
    polygon points 绝对坐标、anchor=质心。  / polygon points are absolute, anchor = centroid.
    """
    t = sp.get("type")
    out: Dict[str, Any] = {"ax": float(sp.get("x", 0) or 0),
                           "ay": float(sp.get("y", 0) or 0)}
    if t == "rect":
        w, h = float(sp["w"]), float(sp["h"])
        out["cx"], out["cy"] = w / 2, h / 2
    elif t == "polygon":
        pts = [[float(p[0]), float(p[1])] for p in sp["points"]]
        gx, gy = _centroid(pts)
        out["ax"], out["ay"] = sp.get("x", gx), sp.get("y", gy)
        out["draw"] = {"points": [[p[0] - out["ax"], p[1] - out["ay"]] for p in pts]}
        out["cx"] = out["cy"] = 0.0
    elif t == "circle":
        out["cx"] = out["cy"] = 0.0
    elif t == "image":
        out["cx"], out["cy"] = float(sp.get("w", 64)) / 2, float(sp.get("h", 64)) / 2
    else:  # text / path
        out["cx"] = out["cy"] = 0.0
    return out


def _bg_changes(scene: Dict[str, Any]) -> List[Tuple[float, str]]:
    out = []
    for a in scene.get("timeline") or []:
        if a.get("do") == "bg" and a.get("background"):
            out.append((float(a.get("at", 0)), str(a["background"])))
    return sorted(out)


# ---------------------------------------------------------------- HTML

def anim_to_html(scene: Dict[str, Any], out_path: str, *,
                 work_dir: Optional[str] = None, use_tts: bool = True,
                 indent: int = 2) -> Dict[str, Any]:
    """渲染为单文件自包含 HTML。旁白/图片资产内嵌 dataURI。 / Render as a single self-contained HTML; narration/image assets inlined as dataURI."""
    anim.validate_scene(scene)
    base_dir = work_dir or os.path.dirname(os.path.abspath(out_path)) or "."
    audio = anim.prepare_audio(scene, base_dir, use_tts=use_tts)
    _, bubbles, duration = anim.build_tracks(scene, audio["durations"])

    # 资产解析（image sprite / sound asset）  / asset resolution (image sprite / sound asset)
    asset_uris: Dict[str, str] = {}
    from . import sidefile
    with sidefile.base_dir_context(base_dir):
        for name, a in (scene.get("assets") or {}).items():
            if a.get("$media"):
                blob = sidefile.load_media(a)
                asset_uris[name] = _b64(blob["path"], blob.get("mime"))

    # 组装运行时数据（JS 只做插值与绘制，时间轴展开在 Python 完成）  / Assemble runtime data (JS only interpolates and draws; timeline expansion done in Python)
    sprites_data = []
    for sp in scene.get("sprites") or []:
        lay = _sprite_layout(sp)
        item = dict(sp)
        if sp["type"] == "image":
            item["_href"] = asset_uris.get(sp.get("asset"), "")
        sprites_data.append({"layout": lay, "spec": item})
    tracks, _, _ = anim.build_tracks(scene, audio["durations"])

    narration = []  # (at, dataURI)
    for a in scene.get("timeline") or []:
        if a.get("do") in ("say", "tts") and str(a.get("text", "")):
            wav = next((c["wav"] for c in audio["clips"]
                        if c["text"] == str(a["text"])), None)
            if wav:
                narration.append([float(a.get("at", 0)), _b64(wav)])

    runtime = {
        "stage": scene.get("stage") or {},
        "duration": duration,
        "sprites": sprites_data,
        "tracks": {k: v for k, v in tracks.items()},
        "bubbles": bubbles,
        "narration": narration,
        "bg": _bg_changes(scene),
    }
    html = _HTML_TMPL.replace("__RUNTIME__",
                              json.dumps(runtime, ensure_ascii=False))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html)
    return {"dst": os.path.abspath(out_path), "duration": duration,
            "narrations": len(narration), "tts": audio["tts"],
            "size": os.path.getsize(out_path)}


_HTML_TMPL = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>anim 动画</title>
<style>
html,body{margin:0;height:100%;background:#1a202c;display:flex;flex-direction:column;
 align-items:center;justify-content:center;font-family:"Microsoft YaHei",sans-serif}
#wrap{position:relative}
#stage{border-radius:12px;box-shadow:0 8px 30px rgba(0,0,0,.45);display:block}
#bar{display:flex;gap:10px;align-items:center;margin-top:12px;color:#cbd5e0;
 font-size:13px;user-select:none}
button{background:#2d3748;color:#e2e8f0;border:0;border-radius:8px;padding:6px 14px;
 cursor:pointer;font-size:14px}
button:hover{background:#4a5568}
#seek{flex:1;accent-color:#4299e1}
.bubble{position:absolute;max-width:300px;background:#fff;color:#2d3748;border-radius:12px;
 padding:8px 12px;font-size:15px;line-height:1.5;box-shadow:0 3px 10px rgba(0,0,0,.25);
 transform:translate(-50%,-110%)}
.bubble:after{content:"";position:absolute;left:50%;bottom:-8px;margin-left:-6px;
 border:8px solid transparent;border-top-color:#fff;border-bottom:0}
</style></head><body>
<div id="wrap"><svg id="stage" xmlns="http://www.w3.org/2000/svg"></svg></div>
<div id="bar"><button id="play">▶ 播放</button><button id="re">⟲ 重来</button>
<input id="seek" type="range" min="0" max="1000" value="0"><span id="clock">0.0s</span></div>
<script>
const R = __RUNTIME__;
const W = R.stage.width, H = R.stage.height, D = Math.max(R.duration, 0.1);
const svg = document.getElementById("stage");
svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
svg.setAttribute("width", Math.min(1100, W)); svg.setAttribute("height", Math.min(1100*H/W, 680));

function ease(name, u){ u=Math.max(0,Math.min(1,u));
 if(name==="in")return u*u; if(name==="out")return 1-(1-u)*(1-u);
 if(name==="inout")return 3*u*u-2*u*u*u; return u; }
function propAt(segs, t, base){ let v=base;
 if(!segs) return base;
 for(const [t0,t1,v0,v1,ez] of segs){ if(t<t0) continue;
  v = (t<=t1 && t1>t0) ? v0+(v1-v0)*ease(ez,(t-t0)/(t1-t0)) : v1; }
 return v; }
function fxVal(fx, t, kind){ let out=0;
 for(const [do_,t0,t1,amp,fq] of (fx||[])){ const u=(t-t0)/Math.max(t1-t0,1e-6);
  const fade = u<0.15?u/0.15:(u>0.85?(1-u)/0.15:1);
  // 严格按动作类型取值：highlight 只出描边脉冲，shake 只出位移（两者互不串扰）
  if(kind==="hl" && do_==="highlight") out=Math.max(out,fade*3);
  if(kind==="sh" && do_==="shake") out+=Math.sin(t*2*Math.PI*(fq||7))*amp*fade; }
 return out; }

const bg0 = R.stage.background || "#fff";
function bgAt(t){ let c=bg0;
 for(const [at,col] of (R.bg||[])){ if(t>=at) c=col; } return c; }

const els = [];
for(const s of R.sprites){ const g=document.createElementNS("http://www.w3.org/2000/svg","g");
 const sp=s.spec, L=s.layout;
 let e=null;
 if(sp.type==="text"){ e=document.createElementNS(svg.namespaceURI,"text");
  e.textContent=sp.text; e.setAttribute("font-size",sp.size||24);
  e.setAttribute("fill",sp.fill||"#333"); e.setAttribute("text-anchor",sp.anchor||"start");
  if(sp.weight)e.setAttribute("font-weight",sp.weight);
  if(sp.font)e.setAttribute("font-family",sp.font); }
 else if(sp.type==="circle"){ e=document.createElementNS(svg.namespaceURI,"circle");
  e.setAttribute("r",sp.r); e.setAttribute("fill",sp.fill||"#888");
  if(sp.stroke){e.setAttribute("stroke",sp.stroke);e.setAttribute("stroke-width",sp.sw||2);} }
 else if(sp.type==="rect"){ e=document.createElementNS(svg.namespaceURI,"rect");
  e.setAttribute("width",sp.w); e.setAttribute("height",sp.h);
  e.setAttribute("rx",sp.rx||0); e.setAttribute("fill",sp.fill||"#888");
  if(sp.stroke){e.setAttribute("stroke",sp.stroke);e.setAttribute("stroke-width",sp.sw||2);} }
 else if(sp.type==="polygon"){ e=document.createElementNS(svg.namespaceURI,"polygon");
  e.setAttribute("points", L.draw.points.map(p=>p.join(",")).join(" "));
  e.setAttribute("fill",sp.fill||"#888");
  if(sp.stroke){e.setAttribute("stroke",sp.stroke);e.setAttribute("stroke-width",sp.sw||2);} }
 else if(sp.type==="path"){ e=document.createElementNS(svg.namespaceURI,"path");
  e.setAttribute("d",sp.d); e.setAttribute("fill",sp.fill||"none");
  e.setAttribute("stroke",sp.stroke||"#333"); e.setAttribute("stroke-width",sp.sw||2); }
 else if(sp.type==="image"){ e=document.createElementNS(svg.namespaceURI,"image");
  e.setAttribute("href",sp._href||""); e.setAttribute("width",sp.w||64);
  e.setAttribute("height",sp.h||64); }
 g.appendChild(e); svg.appendChild(g);
 els.push({g, e, s, bx:L.ax, by:L.ay, cx:L.cx, cy:L.cy}); }

const bub = document.createElement("div"); bub.className="bubble"; bub.style.display="none";
document.getElementById("wrap").appendChild(bub);

let audio = (R.narration||[]).map(([at,uri])=>({at, el:new Audio(uri), done:false}));
let t0 = null, playing = false, raf = null;

function paint(t){
 svg.style.background = bgAt(t);
 for(const o of els){ const tr=R.tracks[o.s.spec.id||""]||{};
  const x=propAt(tr.x,t,o.bx), y=propAt(tr.y,t,o.by);
  const rot=propAt(tr.rot,t,0), sc=propAt(tr.scale,t,1), op=propAt(tr.op,t,1),
        vis=propAt(tr.vis,t,1);
  const sh=fxVal(tr.fx,t,"sh"), hl=fxVal(tr.fx,t,"hl");
  const ox = o.s.spec.type==="rect"||o.s.spec.type==="image" ? 0 : 0;
  const C = `translate(${x+sh} ${y}) translate(${o.cx} ${o.cy}) rotate(${rot}) scale(${sc}) translate(${-o.cx} ${-o.cy})`;
  o.g.setAttribute("transform", C);
  o.g.setAttribute("opacity", vis*op);
  if(hl>0){ o.e.setAttribute("stroke","#e53e3e"); o.e.setAttribute("stroke-width",(o.s.spec.sw||2)+hl); }
  else if(o.s.spec.stroke){ o.e.setAttribute("stroke",o.s.spec.stroke);
   o.e.setAttribute("stroke-width",o.s.spec.sw||2); }
 }
 let b=null;
 for(const bb of (R.bubbles||[])){ if(t>=bb.t0 && t<=bb.t1){ b=bb; break; } }
 if(b){ const o=els.find(x=>(x.s.spec.id||"")===b.sid);
  const px = o?propAt(R.tracks[b.sid]?.x,t,o.bx):W/2;
  const py = o?propAt(R.tracks[b.sid]?.y,t,o.by):40;
  const rect = svg.getBoundingClientRect(), host=document.getElementById("wrap").getBoundingClientRect();
  bub.style.display="block"; bub.textContent=b.text;
  bub.style.left=((px/W)*rect.width + (rect.left-host.left)) + "px";
  bub.style.top =((py/H)*rect.height + (rect.top-host.top)) + "px";
 } else bub.style.display="none";
 const u=Math.min(t/D,1);
 document.getElementById("seek").value=Math.round(u*1000);
 document.getElementById("clock").textContent=t.toFixed(1)+"s";
}
function tick(now){ if(!playing) return;
 if(t0===null) t0=now;
 paint((now-t0)/1000);
 const t=(now-t0)/1000;
 for(const a of audio){ if(!a.done && t>=a.at){ a.el.currentTime=0; a.el.play().catch(()=>{}); a.done=true; } }
 if(t>=D){ paint(D); stop(); document.getElementById("play").textContent="▶ 重播"; return; }
 raf=requestAnimationFrame(tick);
}
function stop(){ playing=false; cancelAnimationFrame(raf);
 for(const a of audio){ a.el.pause(); } }
function play(){ playing=true; document.getElementById("play").textContent="⏸ 暂停";
 t0=performance.now()-curT()*1000; raf=requestAnimationFrame(tick); }
function curT(){ const v=+document.getElementById("seek").value;
 return v/1000*D; }
document.getElementById("play").onclick=()=>{ playing?stop():play(); };
document.getElementById("re").onclick=()=>{ stop(); for(const a of audio){a.done=false;}
 document.getElementById("seek").value=0; play(); };
document.getElementById("seek").oninput=()=>{ stop();
 for(const a of audio){ a.done = curT()>a.at; } paint(curT()); };
paint(0);
</script></body></html>
"""


# ---------------------------------------------------------------- GIF

def _find_font(size: int, bold: bool = False):
    from PIL import ImageFont
    cands = ["C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
             "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
             "C:/Windows/Fonts/arial.ttf"]
    for c in cands:
        if os.path.isfile(c):
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _parse_path(d: str, samples: int = 14) -> List[Tuple[float, float]]:
    """SVG path 子集（M/L/H/V/Q/C/Z 及小写相对形式）-> 折线点列。 / SVG path subset (M/L/H/V/Q/C/Z + lowercase relative) → polyline points."""
    toks = re.findall(r"[MmLlHhVvQqCcZz]|-?\d*\.?\d+(?:e[-+]?\d+)?", str(d))
    pts: List[Tuple[float, float]] = []
    i = 0
    cur = (0.0, 0.0)
    start = cur
    nums = lambda n: [float(toks[i + 1 + k]) for k in range(n)]
    while i < len(toks):
        c = toks[i]
        if c in "Zz":
            if pts:
                cur = pts[0]
            i += 1
            continue
        if c in "Mm":
            dx, dy = nums(2)
            cur = (cur[0] + dx, cur[1] + dy) if c == "m" else (dx, dy)
            start = cur
            pts.append(cur)
            i += 3
            cmd = "L" if c == "M" else "l"  # 后续坐标按 L/l 连续 / subsequent coords continue as L/l
            while i < len(toks) and re.match(r"^-?\d", toks[i]):
                dx, dy = [float(toks[i]), float(toks[i + 1])]
                cur = (cur[0] + dx, cur[1] + dy) if cmd == "l" else (dx, dy)
                pts.append(cur)
                i += 2
            continue
        if c in "Ll":
            i += 1
            while i < len(toks) and re.match(r"^-?\d", toks[i]):
                dx, dy = [float(toks[i]), float(toks[i + 1])]
                cur = (cur[0] + dx, cur[1] + dy) if c == "l" else (dx, dy)
                pts.append(cur)
                i += 2
            continue
        if c in "Hh":
            i += 1
            while i < len(toks) and re.match(r"^-?\d", toks[i]):
                x = float(toks[i])
                cur = (cur[0] + x, cur[1]) if c == "h" else (x, cur[1])
                pts.append(cur)
                i += 1
            continue
        if c in "Vv":
            i += 1
            while i < len(toks) and re.match(r"^-?\d", toks[i]):
                y = float(toks[i])
                cur = (cur[0], cur[1] + y if c == "v" else y)
                pts.append(cur)
                i += 1
            continue
        if c in "QqCcSs":
            n = 6 if c in "CcSs" else 4
            i += 1
            ctrl = [float(x) for x in toks[i:i + n]]
            i += n
            x0, y0 = cur
            if c in "Cc":
                x1, y1, x2, y2, x3, y3 = ctrl[:6]
                for k in range(1, samples + 1):
                    u = k / samples
                    mt = 1 - u
                    bx = (mt**3 * x0 + 3 * mt**2 * u * x1 + 3 * mt * u**2 * x2 + u**3 * x3)
                    by = (mt**3 * y0 + 3 * mt**2 * u * y1 + 3 * mt * u**2 * y2 + u**3 * y3)
                    pts.append((bx, by))
                cur = (x3, y3)
            else:
                x1, y1, x2, y2 = ctrl[:4]
                for k in range(1, samples + 1):
                    u = k / samples
                    mt = 1 - u
                    qx = mt**2 * x0 + 2 * mt * u * x1 + u**2 * x2
                    qy = mt**2 * y0 + 2 * mt * u * y1 + u**2 * y2
                    pts.append((qx, qy))
                cur = (x2, y2)
            continue
        i += 1  # 未知记号跳过 / skip unknown tokens
    return pts


def _rgba(hexcolor: str, alpha: float) -> Tuple[int, int, int, int]:
    h = (hexcolor or "#000").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        r = g = b = 0
    return (r, g, b, int(max(0.0, min(1.0, alpha)) * 255))


def render_frame(scene: Dict[str, Any], t: float, size: Tuple[int, int],
                 speech_durs: Optional[Dict[str, float]] = None):
    """渲染单帧 -> PIL Image（供测试与 GIF 用）。size 可与 stage 不同（按比例缩放）。 / Render one frame → PIL Image (tests & GIF). size may differ from stage (scaled)."""
    from PIL import Image, ImageDraw
    W, H = int(size[0]), int(size[1])
    stage = scene.get("stage") or {}
    k = W / float(stage.get("width") or W)  # 舞台坐标 -> 画布坐标
    bg = stage.get("background", "#ffffff")
    for at, col in _bg_changes(scene):
        if t >= at:
            bg = col
    img = Image.new("RGB", (W, H), bg)
    st_all = anim.eval_at(scene, t, speech_durs)
    for item in st_all["sprites"]:
        fx_env = []
        for (do_, t0, t1, amp, fq) in item["fx"]:
            u = (t - t0) / max(t1 - t0, 1e-6)
            env = min(1.0, u / 0.15) if u < 0.15 else \
                (min(1.0, (1 - u) / 0.15) if u > 0.85 else 1.0)
            fx_env.append((do_, max(0.0, env), amp, fq or 7.0))
        item["fx_env"] = fx_env
        if item.get("op", 1) * item.get("vis", 1) <= 0.001:
            continue
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        _draw_sprite_layer(layer, item["sp"], item, k, t)
        img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    # 气泡  / bubbles
    d = ImageDraw.Draw(img)
    for b in st_all["bubbles"]:
        _draw_bubble(d, b, st_all["sprites"], k, W, H)
    return img


def _draw_sprite_layer(layer, sp, st, k: float, t: float) -> None:
    """把 sprite 按 eval_at 状态画到 RGBA layer；k 为舞台->画布缩放。 / Draw one sprite onto the RGBA layer per eval_at state; k = stage→canvas scale."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(layer)
    op = st["op"] * st["vis"]
    if op <= 0.001:
        return
    sh, hl = 0.0, 0.0
    for (do_, env, amp, fq) in st.get("fx_env", []):
        if do_ == "shake":
            sh += math.sin(t * 2 * math.pi * fq) * amp * k * env
        elif do_ == "highlight":
            hl = max(hl, env)
    x, y = st["x"] * k + sh, st["y"] * k
    t_ = sp.get("type")
    fill = _rgba(sp.get("fill", "#888888"), op)
    stroke = _rgba(sp.get("stroke"), op) if sp.get("stroke") else None
    sw = max(1, int(((sp.get("sw", 2) or 2) + hl * 4) * k))
    if t_ == "text":
        font = _find_font(max(6, int(sp.get("size", 24) * st["scale"] * k)),
                          sp.get("weight") == "bold")
        anchor_map = {"middle": "mm", "start": "lm", "end": "rm"}
        d.text((x, y), str(sp.get("text", "")), font=font, fill=fill,
               anchor=anchor_map.get(sp.get("anchor", "start"), "lm"))
    elif t_ == "circle":
        r = sp.get("r", 10) * st["scale"] * k
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill, outline=stroke, width=sw)
    elif t_ == "rect":
        w, h = sp["w"] * st["scale"] * k, sp["h"] * st["scale"] * k
        d.rounded_rectangle([x, y, x + w, y + h],
                            radius=min(sp.get("rx", 0) * st["scale"] * k, min(w, h) / 2),
                            fill=fill, outline=stroke, width=sw)
    elif t_ == "polygon":
        lay = _sprite_layout(sp)
        pts = [(x + p[0] * st["scale"] * k, y + p[1] * st["scale"] * k)
               for p in lay["draw"]["points"]]
        d.polygon(pts, fill=fill, outline=stroke, width=sw if stroke else None)
    elif t_ == "path":
        pts = _parse_path(sp.get("d", ""))
        if len(pts) >= 2:
            d.line([(x + p[0] * st["scale"] * k, y + p[1] * st["scale"] * k)
                    for p in pts],
                   fill=_rgba(sp.get("stroke", "#333333"), op), width=sw)
    elif t_ == "image":
        # GIF 预览里画占位框（真图由 HTML 承载）  / draw a placeholder box in GIF preview (the real image lives in HTML)
        w, h = sp.get("w", 64) * st["scale"] * k, sp.get("h", 64) * st["scale"] * k
        d.rectangle([x, y, x + w, y + h], outline=_rgba("#3182ce", op), width=2)


def _draw_bubble(d, b: Dict[str, Any], sprites: List[Dict[str, Any]],
                 k: float, W: int, H: int) -> None:
    """旁白气泡：白底圆角矩形 + 文本（自动换行）。有 target 贴其上方，否则底部横幅。 / Narration bubble: white rounded rect + text (auto-wrapped). With target: above it; else bottom banner."""
    text = str(b.get("text", ""))
    font = _find_font(max(10, int(18 * k)))
    lines, line = [], ""
    for ch in text:
        line += ch
        if font.getlength(line) > 260 * k:
            lines.append(line)
            line = ""
    if line:
        lines.append(line)
    if not lines:
        return
    lw = max(font.getlength(x) for x in lines)
    lh = font.size * 1.35
    bw, bh = lw + 24 * k, lh * len(lines) + 16 * k
    ax, ay = W / 2, H - bh - 12
    if b.get("sid"):
        for item in sprites:
            if item["id"] == b["sid"]:
                ax, ay = item["x"] * k, item["y"] * k
                break
    bx0 = min(max(ax - bw / 2, 8), W - bw - 8)
    by0 = min(max(ay - bh - 18, 8), H - bh - 8)
    d.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=10 * k,
                        fill=(255, 255, 255), outline=(160, 174, 192), width=1)
    ty = by0 + 8 * k
    for ln in lines:
        d.text((bx0 + 12 * k, ty + lh / 2), ln, font=font, fill=(45, 55, 72),
               anchor="lm")
        ty += lh


def render_gif(scene: Dict[str, Any], out_path: str, *, fps: int = 12,
               work_dir: Optional[str] = None, use_tts: bool = True,
               scale: float = 1.0, max_frames: int = 600) -> Dict[str, Any]:
    """时间轴 -> GIF（无声预览）。旁白时长用真 TTS 测量（或合成估算）。 / Timeline → GIF (silent preview). Narration duration measured by real TTS (or estimate)."""
    anim.validate_scene(scene)
    base_dir = work_dir or os.path.dirname(os.path.abspath(out_path)) or "."
    audio = anim.prepare_audio(scene, base_dir, use_tts=use_tts) \
        if use_tts or not tts.tts_available() else None
    durs = audio["durations"] if audio else None
    _, _, duration = anim.build_tracks(scene, durs)
    stage = scene.get("stage") or {}
    W = int(stage.get("width", 960) * scale)
    H = int(stage.get("height", 540) * scale)
    if duration <= 0:
        duration = 1.0
    n = min(max(2, int(duration * fps)), max_frames)
    step = duration / n
    frames = []
    for k in range(n):
        t = k * step
        frames.append(render_frame(scene, t, (W, H), durs))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    frames[0].save(out_path, save_all=True, append_images=frames[1:],
                   duration=int(1000 / fps), loop=0, optimize=True)
    return {"dst": os.path.abspath(out_path), "frames": n, "duration": duration,
            "size": os.path.getsize(out_path), "fps": fps}


# ---------------------------------------------------------------- MP4

def _read_wav(path: str) -> Tuple[int, "array.array"]:
    """读 WAV -> (采样率, 采样序列)。统一转 16bit 单声道。 / Read WAV → (sample rate, samples). Normalized to 16-bit mono."""
    import array as _array
    import wave as _wave
    with _wave.open(path, "rb") as w:
        nch, rate, sw, nfr = (w.getnchannels(), w.getframerate(),
                              w.getsampwidth(), w.getnframes())
        raw = w.readframes(nfr)
    if sw == 2:
        mono = _array.array("h")
        mono.frombytes(raw)
        if nch > 1:  # 多声道取平均 / average across channels
            mono = _array.array("h", [
                (mono[i * nch] + sum(mono[i * nch + 1:(i + 1) * nch])) // nch
                for i in range(nfr)])
    else:
        # 8bit unsigned / 其它位宽：粗略转 16bit  / 8-bit unsigned / other widths: rough conversion to 16-bit
        step = max(1, sw * nch)
        mono = _array.array("h")
        for i in range(nfr):
            b = raw[i * step]
            mono.append((b - 128) << 8)
    return rate, mono


def _resample(samples: "array.array", src_rate: int, dst_rate: int) -> "array.array":
    """线性插值重采样（旁白混轨用，精度足够）。 / Linear-interpolation resampling (for narration mixing; precision sufficient)."""
    import array as _array
    if src_rate == dst_rate or not samples:
        return samples
    k = dst_rate / src_rate
    n_out = max(1, int(len(samples) * k))
    out = _array.array("h")
    for i in range(n_out):
        p = i / k
        j = int(p)
        if j + 1 >= len(samples):
            out.append(samples[-1])
        else:
            frac = p - j
            out.append(int(samples[j] * (1 - frac) + samples[j + 1] * frac))
    return out


def _mix_narration(scene: Dict[str, Any], audio: Dict[str, Any],
                   duration: float, out_wav: str) -> Optional[Dict[str, Any]]:
    """把 say/tts 的 WAV 按时间轴 at 偏移混成一条主音轨（16bit 单声道）。  / Mix say/tts WAVs into one master track (16-bit mono) offset by timeline `at`.

    采样率取第一个素材的率（TTS 产出的率都一致）。返回 {"rate", "seconds"}。  / Sample rate taken from the first asset (TTS rates are uniform). Returns {"rate", "seconds"}.
    """
    import array as _array
    import wave as _wave
    wav_by_text = {c["text"]: c["wav"] for c in audio["clips"]}
    rate = None
    buf: Optional[_array.array] = None
    for a in scene.get("timeline") or []:
        if a.get("do") not in ("say", "tts") or not str(a.get("text", "")):
            continue
        wav = wav_by_text.get(str(a["text"]))
        if not wav:
            continue
        clip_rate, samples = _read_wav(wav)
        if rate is None:
            rate = clip_rate
            buf = _array.array("h", [0] * max(1, int(duration * rate)))
        if clip_rate != rate:
            samples = _resample(samples, clip_rate, rate)
        off = int(float(a.get("at", 0)) * rate)
        end = min(off + len(samples), len(buf))
        for i in range(end - off):
            v = buf[off + i] + samples[i]      # 直接叠加（旁白不重叠，无需软限幅） / direct add (narration never overlaps; no soft clipping needed)
            buf[off + i] = max(-32768, min(32767, v))
    if buf is None:
        return None
    with _wave.open(out_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(buf.tobytes())
    return {"rate": rate, "seconds": len(buf) / rate}


def anim_to_mp4(scene: Dict[str, Any], out_path: str, *, fps: int = 24,
                scale: float = 1.0, use_tts: bool = True, crf: int = 23,
                work_dir: Optional[str] = None) -> Dict[str, Any]:
    """时间轴 -> H.264 MP4（含 TTS 旁白音轨）。  / Timeline → H.264 MP4 (with TTS narration track).

    帧经 stdin 管道直喂 ffmpeg（imageio-ffmpeg 自带二进制），不落临时帧文件。  / Frames piped via stdin straight to ffmpeg (imageio-ffmpeg binary), no temp frame files.
    需要图像质量与体积平衡时调 crf（越小越清晰）。  / Tune crf to balance quality vs size (smaller = sharper).
    """
    import subprocess
    anim.validate_scene(scene)
    base_dir = work_dir or os.path.dirname(os.path.abspath(out_path)) or "."
    os.makedirs(base_dir, exist_ok=True)
    audio = anim.prepare_audio(scene, base_dir, use_tts=use_tts) \
        if use_tts or not tts.tts_available() else None
    durs = audio["durations"] if audio else None
    _, _, duration = anim.build_tracks(scene, durs)
    duration = max(duration, 1.0)
    stage = scene.get("stage") or {}
    W = int(stage.get("width", 960) * scale)
    H = int(stage.get("height", 540) * scale)
    # yuv420p 要求宽高为偶数  / yuv420p requires even width/height
    W += W % 2
    H += H % 2

    ffmpeg = _ffmpeg_exe()
    cmd = [ffmpeg, "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
           "-r", str(fps), "-i", "-"]
    wav_tmp = None
    if audio:
        wav_tmp = os.path.join(base_dir, "narration", "_master.wav")
        mixed = _mix_narration(scene, audio, duration, wav_tmp)
        if mixed:
            cmd += ["-i", wav_tmp, "-c:a", "aac", "-b:a", "128k",
                    "-ar", str(mixed["rate"])]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    n = max(2, int(duration * fps))
    try:
        for k in range(n):
            img = render_frame(scene, k / fps, (W, H), durs)
            proc.stdin.write(img.convert("RGB").tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "replace")
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg 失败: " + err[-800:])
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        proc.kill() if proc.poll() is None else None
    return {"dst": os.path.abspath(out_path), "frames": n, "fps": fps,
            "duration": round(duration, 3),
            "audio": bool(audio and wav_tmp and os.path.isfile(wav_tmp)
                          and os.path.getsize(wav_tmp) > 44),
            "size": os.path.getsize(out_path)}


def _ffmpeg_exe() -> str:
    """定位 ffmpeg：优先 imageio-ffmpeg 自带二进制，其次系统 PATH。 / Locate ffmpeg: imageio-ffmpeg's bundled binary first, then system PATH."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        pass
    import shutil as _shutil
    found = _shutil.which("ffmpeg")
    if not found:
        raise RuntimeError("没有可用的 ffmpeg：pip install imageio-ffmpeg 即可自带")
    return found
