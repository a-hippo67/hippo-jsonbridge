"""深度文件检查引擎（纯 Python，无 Qt 依赖，可无头单测）。  / Deep file inspection engine (pure Python, no Qt dependency, headless-testable).

每一种文件类型都返回统一结构::  / every file type returns the same unified structure::

    {
      "kind", "label", "summary",
      "sections": [(标题, 文本), ...],   # 详细分层报告  / "sections": [(title, text), ...],   # detailed layered report
      "images":   [(标题, PNG bytes), ...],  # 可视化（直方图/波形/频谱/多帧/线框）  / "images":   [(title, PNG bytes), ...],  # visualizations (histogram/waveform/spectrum/frames/wireframe)
      "text": 可编辑正文 or None, "editable": bool, "encoding": str,  / "text": editable body or None, "editable": bool, "encoding": str,
      "meta": fileobj 结构化摘要,  / "meta": fileobj structured summary,
    }

设计原则：流式读大文件，任何单点失败只降级对应 section，不炸整份报告。  / design principle: stream large files; any single-point failure degrades only its section, never the whole report.
"""
from __future__ import annotations
from .i18n import tr  # noqa: E402

import collections
import io
import math
import os
import re
import struct
import wave
import zipfile
from typing import Any, Dict, List, Optional, Tuple

__all__ = ["inspect_file", "image_deep", "text_deep", "audio_deep",
           "video_deep", "mesh_deep", "archive_deep", "office_deep",
           "binary_deep", "detect_encoding", "read_text_preserving",
           "write_text_preserving"]

IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico", ".tif",
           ".tiff", ".psd", ".dpx", ".svg")
TXT_EXT = (".txt", ".md", ".json", ".xml", ".html", ".htm", ".svg", ".tex",
           ".url", ".reg", ".rtf", ".csv", ".py", ".js", ".css", ".log",
           ".yaml", ".yml", ".ini", ".cfg", ".srt", ".vtt", ".mhtml", ".mht")
AUD_EXT = (".wav", ".mp3", ".flac", ".aac", ".ogg", ".oga", ".opus", ".mid", ".midi")
VID_EXT = (".mp4", ".webm", ".mov", ".avi", ".mkv", ".flv", ".ogv", ".wmv")
MESH_EXT = (".obj", ".stl", ".ply", ".off", ".3mf", ".glb", ".gltf")
ARC_EXT = (".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".sb3")
OFFICE_EXT = (".docx", ".xlsx", ".pptx", ".doc", ".xls", ".ppt")


def _file_meta(path: str) -> Dict[str, Any]:
    try:
        from fileobj import load
        obj = load(path)
        meta = obj.get("meta") or {}
        return {"kind": obj.get("kind"), "format": obj.get("format"),
                "lossless": obj.get("lossless"),
                "size": meta.get("size"), "sha256": meta.get("sha256"),
                "extra": {k: v for k, v in meta.items()
                          if k not in ("size", "sha256", "magic")
                          and isinstance(v, (str, int, float, bool))}}
    except Exception as exc:
        return {"kind": "binary", "format": os.path.splitext(path)[1].lstrip("."),
                "size": os.path.getsize(path), "extra": {tr("解析"): str(exc)[:80]}}


def _safe(fn, fallback=tr("(不可用)")):
    try:
        return fn()
    except Exception as exc:
        return "%s: %s" % (fallback, str(exc)[:120])


# ------------------------------------------------------------- 文本编码  / text encoding

def detect_encoding(path: str, sample: int = 256 * 1024) -> Tuple[str, bool]:
    """探测文本编码，返回 (codec, has_bom)。按顺序 UTF-8 BOM/UTF-16 BOM/UTF-8/GBK/Big5/latin-1。 / Detects text encoding, returns (codec, has_bom). Order: UTF-8 BOM/UTF-16 BOM/UTF-8/GBK/Big5/latin-1."""
    with open(path, "rb") as fh:
        raw = fh.read(sample)
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig", True
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16", True
    for codec in ("utf-8", "gb18030", "big5"):
        try:
            raw.decode(codec)
            return codec, False
        except UnicodeDecodeError:
            pass
    return "latin-1", False


def read_text_preserving(path: str, limit: Optional[int] = None) -> Tuple[str, str, bool]:
    """读文本，返回 (文本, 编码, 有BOM)。limit 只截分析用，回写请用无 limit 版本。 / Reads text, returns (text, encoding, has_bom). limit truncates for analysis only; use the unlimited version for writeback."""
    enc, bom = detect_encoding(path)
    with open(path, "rb") as fh:
        raw = fh.read(limit) if limit else fh.read()
    if enc == "utf-16":
        return raw.decode("utf-16", "replace"), enc, bom
    return raw.decode(enc, "replace"), enc, bom


def write_text_preserving(path: str, text: str, encoding: str, bom: bool) -> None:
    """按原编码 + 原 BOM 回写，避免把 GBK 文件写成 UTF-8 造成乱码。 / Writes back with the original encoding + BOM, avoiding mojibake from saving a GBK file as UTF-8."""
    if encoding == "utf-16":
        data = text.encode("utf-16")
    elif encoding == "utf-8-sig" or (encoding == "utf-8" and bom):
        data = b"\xef\xbb\xbf" + text.encode("utf-8")
    else:
        data = text.encode(encoding, "replace")
    with open(path, "wb") as fh:
        fh.write(data)


# ------------------------------------------------------------- 图像  / images

def _hist_png(im, title: str = tr("颜色直方图")) -> Optional[bytes]:
    import numpy as np
    from PIL import Image, ImageDraw
    work = im.convert("RGB")
    if work.width * work.height > 4096 * 4096:
        work.thumbnail((4096, 4096))
    arr = np.asarray(work).reshape(-1, 3)
    W, H, PAD = 512, 180, 28
    canvas = Image.new("RGB", (W, H), (250, 250, 252))
    d = ImageDraw.Draw(canvas)
    colors = [(220, 60, 60), (60, 170, 80), (60, 110, 220)]
    for ch in range(3):
        hist = np.bincount(arr[:, ch], minlength=256).astype(float)
        peak = hist.max() or 1.0
        pts = [(PAD + i * (W - PAD - 8) / 255,
                H - 12 - (hist[i] / peak) * (H - 32)) for i in range(256)]
        d.line(pts, fill=colors[ch], width=1)
    d.text((6, 6), title, fill=(40, 40, 48))
    d.line([(PAD, H - 12), (W - 8, H - 12)], fill=(170, 170, 180))
    buf = io.BytesIO()
    canvas.save(buf, "PNG")
    return buf.getvalue()


def image_deep(path: str) -> Dict[str, Any]:
    """逐像素统计：尺寸/模式/通道极值/均值方差/直方图/主色/透明度/EXIF/动画帧。 / Per-pixel stats: size/mode/channel extrema/mean+variance/histogram/dominant colors/transparency/EXIF/animation frames."""
    from PIL import Image, ImageSequence
    import numpy as np
    sec: List[Tuple[str, str]] = []
    images: List[Tuple[str, bytes]] = []
    with Image.open(path) as im:
        im.load()
        lines = [tr("格式: %s") % im.format, tr("尺寸: %d x %d px (%d 像素)")
                 % (im.width, im.height, im.width * im.height),
                 tr("模式: %s | 波段: %s") % (im.mode, " ".join(im.getbands())),
                 "DPI: %s" % (im.info.get("dpi", tr("未标注")),)]
        sec.append((tr("基本参数"), "\n".join(lines)))

        # 超大图统计降采样到 ~16M 像素，避免整图 RGBA 数组爆内存  / huge images are downsampled to ~16M pixels for stats, so the full RGBA array never blows memory
        stat_im = im.convert("RGBA")
        cap = 16 * 1024 * 1024
        if stat_im.width * stat_im.height > cap:
            k = math.sqrt(float(cap) / (stat_im.width * stat_im.height))
            stat_im = stat_im.resize((max(1, int(stat_im.width * k)),
                                      max(1, int(stat_im.height * k))))
            sampled = True
        else:
            sampled = False
        arr = np.asarray(stat_im)
        ch_lines = []
        if sampled:
            ch_lines.append(tr("（原图 %dx%d，逐像素统计基于降采样 %dx%d）")
                            % (im.width, im.height, stat_im.width, stat_im.height))
        bands = ["R", "G", "B", "A"]
        for i, name in enumerate(bands):
            col = arr[:, :, i].astype(float)
            ch_lines.append(tr("%s  最小=%d 最大=%d 均值=%.1f 标准差=%.1f 唯一值=%d")
                            % (name, col.min(), col.max(), col.mean(), col.std(),
                               len(np.unique(col))))
        sec.append((tr("逐通道像素统计"), "\n".join(ch_lines)))

        alpha = arr[:, :, 3]
        total = alpha.size
        opaque = int((alpha == 255).sum())
        transparent = int((alpha == 0).sum())
        semi = total - opaque - transparent
        sec.append((tr("透明度"), "\n".join([
            tr("全不透明: %d (%.2f%%)") % (opaque, opaque * 100.0 / total),
            tr("全透明:   %d (%.2f%%)") % (transparent, transparent * 100.0 / total),
            tr("半透明:   %d (%.2f%%)") % (semi, semi * 100.0 / total)])))

        # 主色：缩到 64x64 后量化取前 8 色  / dominant colors: shrink to 64x64, quantize, take the top 8
        small = im.convert("RGB").resize((64, 64))
        q = small.quantize(colors=8, method=Image.Quantize.MEDIANCUT).convert("RGB")
        counter = collections.Counter(q.get_flattened_data())
        dom = ["#%02x%02x%02x  %d px (%.1f%%)" % (r, g, b, n, n * 100.0 / 4096)
               for (r, g, b), n in counter.most_common(8)]
        sec.append((tr("主色调（8 色量化）"), "\n".join(dom)))

        exif = im.getexif()
        if exif:
            names = {271: tr("相机厂商"), 272: tr("型号"), 306: tr("修改时间"), 274: tr("方向"),
                     33437: tr("光圈"), 33434: tr("曝光"), 34855: "ISO", 37386: tr("焦距")}
            ev = ["%s: %s" % (names.get(k, str(k)), str(v)[:80])
                  for k, v in exif.items() if k in names]
            if ev:
                sec.append(("EXIF", "\n".join(ev)))
        icc = im.info.get("icc_profile")
        if icc:
            sec.append((tr("色彩配置"), tr("ICC profile %d 字节") % len(icc)))

        frames = getattr(im, "n_frames", 1)
        if frames > 1:
            delays = []
            for fr in ImageSequence.Iterator(im):
                delays.append(fr.info.get("duration", 0))
            sec.append((tr("动画"), tr("%d 帧 | 帧延迟: %s") %
                        (frames, ", ".join(str(x) for x in delays[:12]))))

        png = _hist_png(im)
        if png:
            images.append((tr("颜色直方图"), png))
        # 缩略图（宽度 <= 640）——大图避免整块塞进预览  / thumbnail (width <= 640) — big images avoid being crammed whole into the preview
        thumb = im.convert("RGBA")
        thumb.thumbnail((640, 480))
        buf = io.BytesIO()
        thumb.save(buf, "PNG")
        images.append((tr("缩略图"), buf.getvalue()))

    return {"kind": "image", "label": tr("图像"), "summary": "%dx%d %s"
            % (thumb.width, thumb.height, os.path.basename(path)),
            "sections": sec, "images": images}


# ------------------------------------------------------------- 文本  / text

def _structure_summary(text: str) -> str:
    stripped = text.lstrip()
    if stripped.startswith(("{", "[")):
        import json
        try:
            obj = json.loads(text)
            def shape(o, depth=0):
                if isinstance(o, dict):
                    return tr("对象(%d 键): %s") % (len(o), ", ".join(list(o)[:10]))
                if isinstance(o, list):
                    return tr("数组(%d 项)%s") % (len(o),
                        tr(" 元素类型: ") + type(o[0]).__name__ if o else "")
                return type(o).__name__ + ": " + str(o)[:60]
            return tr("JSON 有效\n") + shape(obj)
        except Exception as exc:
            return tr("JSON 解析失败: %s") % str(exc)[:80]
    if stripped.startswith("<"):
        import xml.etree.ElementTree as ET
        try:
            root = ET.fromstring(text)
            tags = collections.Counter(e.tag.split("}")[-1] for e in root.iter())
            return tr("XML 根: %s\n节点总数: %d\n标签分布: %s") % (
                root.tag, sum(tags.values()),
                ", ".join("%s x%d" % (t, n) for t, n in tags.most_common(10)))
        except Exception as exc:
            return tr("XML 解析失败: %s") % str(exc)[:80]
    if "," in text and "\n" in text:
        head = text.splitlines()[0]
        return tr("疑似 CSV/TSV，首行 %d 列: %s") % (len(head.split(",")), head[:120])
    return tr("未识别结构化格式，按纯文本展示")


def text_deep(path: str, text_limit: int = 512 * 1024) -> Dict[str, Any]:
    text, enc, bom = read_text_preserving(path, text_limit)
    with open(path, "rb") as fh:
        head = fh.read(256 * 1024)
    crlf = head.count(b"\r\n")
    lf = head.count(b"\n") - crlf
    lines = text.splitlines()
    han = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z]+", text))
    digits = len(re.findall(r"\d+", text))
    sec = [
        (tr("编码与格式"), tr("编码: %s%s\n换行: CRLF %d / LF %d\n文件大小: %d 字节")
         % (enc, tr(" (含 BOM)") if bom else "", crlf, lf, os.path.getsize(path))),
        (tr("内容统计"), tr("行数: %d\n字符数: %d\n汉字: %d\n英文词: %d\n数字串: %d\n非空行: %d")
         % (len(lines), len(text), han, words, digits,
            len([l for l in lines if l.strip()]))),
        (tr("结构识别"), _structure_summary(text)),
    ]
    # 行号预览（前 40 行）  / line-numbered preview (first 40 lines)
    numbered = "\n".join("%4d | %s" % (i + 1, l) for i, l in enumerate(lines[:40]))
    if len(lines) > 40:
        numbered += tr("\n... 共 %d 行（编辑区显示全文）") % len(lines)
    sec.append((tr("带行号预览"), numbered))
    return {"kind": "text", "label": tr("文本"), "summary": tr("%s · %d 行 · %s")
            % (os.path.basename(path), len(lines), enc),
            "sections": sec, "images": [], "text": text,
            "editable": True, "encoding": enc, "bom": bom}


# ------------------------------------------------------------- 音频  / audio

def _spectrum_png(samples: List[int], rate: int, title: str = tr("频谱")) -> Optional[bytes]:
    import numpy as np
    from PIL import Image, ImageDraw
    try:
        n = 1 << (int(math.log2(min(len(samples), 65536))) - 1)
        if n < 256:
            return None
        a = np.asarray(samples[:n], dtype=float)
        win = np.hanning(n)
        spec = np.abs(np.fft.rfft(a * win))
        mag = 20 * np.log10(spec + 1e-6)
        W, H, PAD = 512, 180, 30
        im = Image.new("RGB", (W, H), (250, 250, 252))
        d = ImageDraw.Draw(im)
        peak = max(mag.max(), 1.0)
        pts = [(PAD + i * (W - PAD - 8) / (len(mag) - 1),
                H - 12 - (max(0.0, float(v)) / peak) * (H - 32))
               for i, v in enumerate(mag)]
        d.line(pts, fill=(150, 70, 190), width=1)
        d.text((6, 6), "%s (0 - %d Hz)" % (title, rate // 2), fill=(40, 40, 48))
        d.line([(PAD, H - 12), (W - 8, H - 12)], fill=(170, 170, 180))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        return None


def audio_deep(path: str) -> Dict[str, Any]:
    """WAV：逐声道波形 + RMS/峰值/DC/削波 + 静音段 + 频谱；其他格式尽力走 ffmpeg。 / WAV: per-channel waveform + RMS/peak/DC/clipping + silence spans + spectrum; other formats best-effort via ffmpeg."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".wav":
        return _wav_deep(path)
    # 非 WAV：ffmpeg 元信息 + 解码成临时 PCM WAV，复用 _wav_deep 的波形/频谱/声道统计  / non-WAV: ffmpeg metadata + decode to a temp PCM WAV, reusing _wav_deep's waveform/spectrum/channel stats
    sec: List[Tuple[str, str]] = []
    images: List[Tuple[str, bytes]] = []
    tmp = None
    try:
        import imageio_ffmpeg
        import subprocess
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        p = subprocess.run([exe, "-hide_banner", "-i", path],
                           capture_output=True, text=True, timeout=20)
        meta_lines = [l.strip() for l in p.stderr.splitlines()
                      if "Duration:" in l or "Stream #" in l or "Metadata:" in l
                      or "major_brand" in l]
        if meta_lines:
            sec.append((tr("流信息"), "\n".join(meta_lines[:20])))
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".wav", prefix="inspect-audio-")
        os.close(fd)
        # 限制解码 60 秒 / 16kHz 单声道，避免大文件爆内存  / decode capped at 60 s / 16 kHz mono to keep big files from blowing memory
        subprocess.run([exe, "-v", "error", "-y", "-t", "60", "-i", path,
                        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", tmp],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        if os.path.getsize(tmp) > 44:
            deep = _wav_deep(tmp)
            sec.extend(deep["sections"])
            images.extend(deep["images"])
        else:
            sec.append((tr("提示"), tr("音频解码无有效数据（源文件可能是占位/损坏）")))
    except Exception as exc:
        sec.append(("ffmpeg", tr("探测失败: %s") % str(exc)[:100]))
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
    return {"kind": "audio", "label": tr("音频"), "summary": os.path.basename(path),
            "sections": sec, "images": images}


def _wav_deep(path: str) -> Dict[str, Any]:
    import numpy as np
    from PIL import Image, ImageDraw
    with wave.open(path, "rb") as wf:
        n, ch, rate, sw = (wf.getnframes(), wf.getnchannels(),
                           wf.getframerate(), wf.getsampwidth())
        raw = wf.readframes(min(n, rate * 60))  # 最多 60 秒 / up to 60 seconds
    sec = [(tr("格式"), tr("采样率: %d Hz\n声道: %d\n位深: %d bit\n帧数: %d\n时长: %.3f 秒")
            % (rate, ch, sw * 8, n, n / float(rate) if rate else 0))]
    if sw != 2 or not raw:
        sec.append((tr("采样"), tr("位深非 16bit 或空数据，跳过逐样本统计")))
        return {"kind": "audio", "label": tr("音频"), "summary": os.path.basename(path),
                "sections": sec, "images": []}
    arr = np.frombuffer(raw, dtype="<i2").astype(float)
    if ch > 1:
        arr = arr[:len(arr) // ch * ch].reshape(-1, ch)
    else:
        arr = arr.reshape(-1, 1)
    stats = []
    for i in range(ch):
        col = arr[:, i]
        peak = int(np.abs(col).max()) if col.size else 0
        rms = float(np.sqrt(np.mean(col ** 2))) if col.size else 0.0
        dc = float(col.mean()) if col.size else 0.0
        clip = int((np.abs(col) >= 32767).sum())
        stats.append(tr("声道 %d: 峰值=%d (%.1f dBFS) RMS=%.1f DC偏移=%.1f 削波=%d")
                     % (i + 1, peak, 20 * math.log10(max(1, peak) / 32768.0),
                        rms, dc, clip))
    sec.append((tr("逐声道统计"), "\n".join(stats)))
    # 静音段（RMS 窗口低于 -50 dBFS 且连续 > 0.2 秒）  / silence spans (RMS window below -50 dBFS and continuous for > 0.2 s)
    win = max(1, rate // 10)
    mono = arr.mean(axis=1)
    windows = [float(np.sqrt(np.mean(mono[i:i + win] ** 2)))
               for i in range(0, len(mono), win)]
    quiet = [j for j, v in enumerate(windows) if v < 32768 * 10 ** (-50 / 20.0)]
    segs = []
    if quiet:
        start = prev = quiet[0]
        for j in quiet[1:]:
            if j > prev + 1:
                if prev - start >= 2:
                    segs.append("%.2f-%.2fs" % (start * 0.1, (prev + 1) * 0.1))
                start = j
            prev = j
        if prev - start >= 2:
            segs.append("%.2f-%.2fs" % (start * 0.1, (prev + 1) * 0.1))
    sec.append((tr("静音段"), ", ".join(segs[:20]) if segs else tr("未检出 >0.2s 的静音段")))

    # 多声道波形图：每声道一条带  / multi-channel waveform: one band per channel
    W, PH, PAD = 640, 110, 8
    canvas = Image.new("RGB", (W, PH * ch), (250, 250, 252))
    d = ImageDraw.Draw(canvas)
    step = max(1, arr.shape[0] // W)
    for i in range(ch):
        y0 = i * PH
        d.line([(PAD, y0 + PH // 2), (W - PAD, y0 + PH // 2)], fill=(210, 210, 220))
        col = arr[:, i]
        for x in range(W):
            seg = col[x * step:(x + 1) * step]
            if not len(seg):
                break
            hi, lo = float(seg.max()), float(seg.min())
            y1 = y0 + PH // 2 - hi / 32768.0 * (PH // 2 - 8)
            y2 = y0 + PH // 2 - lo / 32768.0 * (PH // 2 - 8)
            d.line([(PAD + x, max(y0, y1)), (PAD + x, min(y0 + PH - 1, y2))],
                   fill=(43, 108, 176))
        d.text((4, y0 + 2), tr("声道 %d") % (i + 1), fill=(40, 40, 48))
    buf = io.BytesIO()
    canvas.save(buf, "PNG")
    images: List[Tuple[str, bytes]] = [(tr("波形"), buf.getvalue())]
    sp = _spectrum_png(mono.astype(int).tolist(), rate)
    if sp:
        images.append((tr("频谱"), sp))
    return {"kind": "audio", "label": tr("音频"),
            "summary": tr("%s · %d 声道 · %d Hz · %.2fs")
            % (os.path.basename(path), ch, rate, n / float(rate) if rate else 0),
            "sections": sec, "images": images}


# ------------------------------------------------------------- 视频  / video

def _ffmpeg() -> Optional[str]:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _video_meta(path: str) -> List[Tuple[str, str]]:
    exe = _ffmpeg()
    if not exe:
        return [(tr("提示"), tr("未安装 imageio-ffmpeg，无法读取流元数据"))]
    import subprocess
    p = subprocess.run([exe, "-hide_banner", "-i", path],
                       capture_output=True, text=True, timeout=20)
    out = []
    for line in p.stderr.splitlines():
        s = line.strip()
        if s.startswith(("Input #", "Duration:", "Stream #")) or "Metadata:" in s:
            out.append(s)
        elif "major_brand" in s or "compatible_brands" in s:
            out.append("  " + s)
    sec = []
    if out:
        sec.append((tr("流元数据"), "\n".join(out[:24])))
        # 结构化解析：分辨率 / 帧率 / 编码 / 码率 / 音频流  / structured parsing: resolution / frame rate / codec / bitrate / audio stream
        joined = "\n".join(out)
        def grab(pat):
            m = re.search(pat, joined)
            return m.group(1) if m else tr("未知")
        vm = re.search(r"(\d{2,5})x(\d{2,5})", joined)
        fps = grab(r"([\d.]+)\s*fps")
        dur = grab(r"Duration:\s*([\d:.]+)")
        vcodec = grab(r"Video:\s*([\w]+)")
        acodec = grab(r"Audio:\s*([\w]+)")
        rate = grab(r"Audio:.*?([\d]+)\s*Hz")
        fields = [tr("分辨率: %s") % ("%sx%s" % vm.groups() if vm else tr("未知")),
                  tr("帧率: %s fps") % fps, tr("时长: %s") % dur,
                  tr("视频编码: %s") % vcodec, tr("音频编码: %s") % acodec,
                  tr("音频采样率: %s Hz") % rate]
        sec.insert(0, (tr("关键参数"), "\n".join(fields)))
    else:
        sec.append((tr("提示"), tr("无法解析流信息")))
    return sec


def _extract_frames(path: str, count: int = 4) -> Optional[bytes]:
    """均匀抽 count 帧，拼成一张缩略图带（首/1/3/2/3/末）。 / Samples count frames evenly into one thumbnail strip (first/1/3/2/3/last)."""
    from PIL import Image, ImageDraw
    exe = _ffmpeg()
    if not exe:
        return None
    import subprocess
    thumbs = []
    for i in range(count):
        p = subprocess.run(
            [exe, "-v", "error", "-ss", str(i), "-i", path, "-frames:v", "1",
             "-vf", "scale=240:-1", "-f", "image2pipe", "-vcodec", "png", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=25)
        if not p.stdout:
            break
        try:
            im = Image.open(io.BytesIO(p.stdout)).convert("RGB")
            im.thumbnail((240, 160))
            thumbs.append(im)
        except Exception:
            break
    if not thumbs:
        return None
    W = max(t.width for t in thumbs)
    H = max(t.height for t in thumbs) + 22
    canvas = Image.new("RGB", (W * len(thumbs), H), (248, 248, 250))
    d = ImageDraw.Draw(canvas)
    for i, t in enumerate(thumbs):
        canvas.paste(t, (i * W + (W - t.width) // 2, 22))
        d.text((i * W + 6, 5), "t=%ds" % i, fill=(40, 40, 48))
        if i:
            d.line([(i * W, 0), (i * W, H)], fill=(200, 200, 210))
    buf = io.BytesIO()
    canvas.save(buf, "PNG")
    return buf.getvalue()


def video_deep(path: str) -> Dict[str, Any]:
    sec = _video_meta(path)
    images: List[Tuple[str, bytes]] = []
    strip = _extract_frames(path)
    if strip:
        images.append((tr("多帧缩略图 (0/1/2/3 秒)"), strip))
    else:
        sec.append((tr("抽帧"), tr("首帧抽取失败（文件可能损坏或编码不支持）")))
    return {"kind": "video", "label": tr("视频"), "summary": os.path.basename(path),
            "sections": sec, "images": images}


# ------------------------------------------------------------- 3D

def mesh_deep(path: str) -> Dict[str, Any]:
    from .tools import read_model
    m = read_model(path)
    xs = [v[0] for v in m.vertices]
    ys = [v[1] for v in m.vertices]
    zs = [v[2] for v in m.vertices]
    dims = (round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4),
            round(max(zs) - min(zs), 4)) if xs else (0, 0, 0)
    # 边集 / 欧拉特征 / 连通分量  / edge set / Euler characteristic / connected components
    edges = set()
    for a, b, c in m.faces:
        for u, v in ((a, b), (b, c), (c, a)):
            edges.add((min(u, v), max(u, v)))
    V, E, F = len(m.vertices), len(edges), len(m.faces)
    adj: Dict[int, List[int]] = {}
    for u, v in edges:
        adj.setdefault(u, []).append(v)
        adj.setdefault(v, []).append(u)
    seen = set()
    comps = 0
    for s in adj:
        if s in seen:
            continue
        comps += 1
        stack = [s]
        seen.add(s)
        while stack:
            u = stack.pop()
            for v in adj.get(u, ()):
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
    # 面积 / 体积（散度定理）  / area / volume (divergence theorem)
    area = 0.0
    volume = 0.0
    degenerate = 0
    for a, b, c in m.faces:
        if max(a, b, c) >= V:
            degenerate += 1
            continue
        p, q, r = m.vertices[a], m.vertices[b], m.vertices[c]
        ux, uy, uz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
        wx, wy, wz = r[0] - p[0], r[1] - p[1], r[2] - p[2]
        nx, ny, nz = uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx
        area += 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)
        volume += (p[0] * nx + p[1] * ny + p[2] * nz) / 6.0
    sec = [
        (tr("拓扑"), tr("顶点: %d\n三角面: %d\n边: %d\n欧拉特征 V-E+F: %d\n连通分量: %d\n退化面: %d")
         % (V, F, E, V - E + F, comps, degenerate)),
        (tr("几何"), tr("包围盒: [%s, %s, %s] - [%s, %s, %s]\n尺寸: %.4f x %.4f x %.4f\n表面积: %.6f\n有向体积: %.6f")
         % (round(min(xs), 4) if xs else 0, round(min(ys), 4) if ys else 0,
            round(min(zs), 4) if zs else 0,
            round(max(xs), 4) if xs else 0, round(max(ys), 4) if ys else 0,
            round(max(zs), 4) if zs else 0,
            dims[0], dims[1], dims[2], area, volume)),
        (tr("属性"), tr("顶点色: %s\n模型名: %s")
         % (tr("有 (%d 组)") % len(m.colors) if m.colors else tr("无"), m.name)),
        (tr("顶点样本"), "\n".join("v%d: (%.4f, %.4f, %.4f)%s"
                            % (i, v[0], v[1], v[2],
                               "  color=%s" % (m.colors[i],) if m.colors and i < len(m.colors) else "")
                            for i, v in enumerate(m.vertices[:8]))),
        (tr("面样本"), "\n".join("f%d: (%d, %d, %d)" % (i, *f)
                          for i, f in enumerate(m.faces[:8]))),
    ]
    # 线框投影 PNG（简单正交投影 + 画家算法）  / wireframe projection PNG (simple orthographic projection + painter's algorithm)
    img = _mesh_wireframe(m)
    images = [(tr("线框投影"), img)] if img else []
    return {"kind": "mesh", "label": tr("3D 模型"),
            "summary": tr("%s · %d 顶点 / %d 面") % (os.path.basename(path), V, F),
            "sections": sec, "images": images}


def _mesh_wireframe(m) -> Optional[bytes]:
    if not m.vertices or not m.faces:
        return None
    from PIL import Image, ImageDraw
    W, H = 640, 480
    info = m.info()
    (x0, y0, _), (x1, y1, _) = info["bbox"]
    sx = (W - 40) / max(x1 - x0, 1e-9)
    sy = (H - 40) / max(y1 - y0, 1e-9)
    s = min(sx, sy)
    def proj(v):
        return (20 + (v[0] - x0) * s, H - 20 - (v[1] - y0) * s)
    im = Image.new("RGB", (W, H), (250, 250, 252))
    d = ImageDraw.Draw(im)
    order = sorted(m.faces, key=lambda f: sum(m.vertices[i][2] for i in f) / 3.0)
    for f in order:
        if max(f) >= len(m.vertices):
            continue
        pts = [proj(m.vertices[i]) for i in f]
        d.polygon(pts, outline=(60, 90, 150), fill=(225, 235, 248))
    return _png(im)


def _png(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


# ------------------------------------------------------------- 归档  / archives

def archive_deep(path: str) -> Dict[str, Any]:
    sec: List[Tuple[str, str]] = []
    ext = os.path.splitext(path)[1].lower()
    if ext in (".zip", ".sb3", ".3mf"):
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            rows = ["%s | %d B / %d B | %s | CRC %08x | %s" %
                    (i.filename, i.file_size, i.compress_size,
                     "ZIP" if i.compress_type == zipfile.ZIP_DEFLATED else "STORE",
                     i.CRC, "%04d-%02d-%02d %02d:%02d" % i.date_time[:5])
                    for i in infos]
            total_raw = sum(i.file_size for i in infos)
            total_z = sum(i.compress_size for i in infos)
            sec.append((tr("归档概况"), tr("条目: %d\n原始合计: %d B\n压缩合计: %d B\n压缩率: %.1f%%\n格式: ZIP")
                        % (len(infos), total_raw, total_z,
                           (1 - total_z / float(total_raw)) * 100 if total_raw else 0)))
            dirs = sorted(set(i.filename.rsplit("/", 1)[0] for i in infos if "/" in i.filename))
            sec.append((tr("目录树"), "\n".join(dirs[:40]) or tr("(无子目录)")))
            sec.append((tr("条目明细（前 60）"), "\n".join(rows[:60]) or tr("(空)")))
            by_ext = collections.Counter(os.path.splitext(i.filename)[1].lower() or tr("(无扩展名)")
                                         for i in infos if not i.is_dir())
            sec.append((tr("类型分布"), ", ".join("%s x%d" % (k, v) for k, v in by_ext.most_common(15))))
    elif ext in (".tar", ".tgz", ".gz"):
        import tarfile
        try:
            with tarfile.open(path, "r:*") as tf:
                members = tf.getmembers()
                sec.append((tr("归档概况"), tr("格式: tar\n条目: %d") % len(members)))
                sec.append((tr("条目明细（前 60）"), "\n".join(
                    "%s | %d B | %s" % (m.name, m.size, "dir" if m.isdir() else "file")
                    for m in members[:60])))
        except tarfile.TarError:
            # 纯 gzip 单文件  / plain gzip single file
            import gzip
            with gzip.open(path, "rb") as fh:
                first = fh.read(256)
            sec.append((tr("归档概况"), tr("格式: gzip 单文件\n头部预览: %r") % first[:80]))
    else:
        sec.append((tr("提示"), tr("未内建解析器（%s），仅显示魔数识别") % ext))
    return {"kind": "archive", "label": tr("归档"), "summary": os.path.basename(path),
            "sections": sec, "images": []}


# ------------------------------------------------------------- Office

def office_deep(path: str) -> Dict[str, Any]:
    """在 office_summary 基础上深挖 OOXML 包：核心属性/样式/字体/媒体/关系/批注/修订。 / Digs deeper into OOXML packages on top of office_summary: core properties/styles/fonts/media/relationships/comments/revisions."""
    from .tools import office_summary
    base = office_summary(path)
    sec: List[Tuple[str, str]] = []
    sec.append((tr("内容摘要"), "\n".join("%s: %s" % (k, str(v)[:400])
                                  for k, v in base.items() if k != "path")))
    if os.path.splitext(path)[1].lower() in (".docx", ".xlsx", ".pptx"):
        import xml.etree.ElementTree as ET
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            sec.append((tr("包结构"), tr("部件总数: %d\n%s") %
                        (len(names), "\n".join(names[:40]))))
            # 核心属性  / core properties
            try:
                core = ET.fromstring(zf.read("docProps/core.xml"))
                props = [(e.tag.split("}")[-1], e.text) for e in core if e.text]
                sec.append((tr("核心属性"), "\n".join("%s: %s" % (k, v[:120]) for k, v in props)))
            except Exception:
                pass
            # 样式 / 字体 / 媒体 / 批注 / 修订  / styles / fonts / media / comments / revisions
            styles = [n for n in names if n.endswith("styles.xml")]
            media = [n for n in names if "/media/" in n]
            comments = [n for n in names if "comment" in n.lower()]
            embeds = [n for n in names if "/embeddings/" in n]
            sec.append((tr("资源"), tr("样式表: %d\n媒体文件: %d\n批注部件: %d\n嵌入对象: %d\n%s")
                        % (len(styles), len(media), len(comments), len(embeds),
                           "\n".join(media[:12]))))
            if styles:
                try:
                    root = ET.fromstring(zf.read(styles[0]))
                    fonts = root.findall(".//{*}font")
                    named = set()
                    for f in fonts:
                        for e in f:
                            if e.tag.endswith("name") and e.get("{*}val"):
                                named.add(e.get("{*}val"))
                    sec.append((tr("字体"), tr("定义字体数: %d\n%s")
                                % (len(fonts), ", ".join(sorted(named)[:20]))))
                except Exception:
                    pass
            # 修订标记（Word）  / revision marks (Word)
            try:
                doc = zf.read("word/document.xml")
                ins = doc.count(b"<w:ins ")
                dele = doc.count(b"<w:del ")
                sec.append((tr("修订"), tr("插入标记: %d\n删除标记: %d") % (ins, dele)))
            except Exception:
                pass
    return {"kind": "office", "label": tr("Office 文档"),
            "summary": os.path.basename(path), "sections": sec, "images": []}


# ------------------------------------------------------------- 二进制  / binary

_MAGIC = [
    (b"\x89PNG\r\n\x1a\n", tr("PNG 图像")),
    (b"\xff\xd8\xff", tr("JPEG 图像")),
    (b"GIF87a", tr("GIF 图像")), (b"GIF89a", tr("GIF 图像")),
    (b"BM", tr("BMP 图像")), (b"RIFF", tr("RIFF 容器 (WAV/AVI/WebP)")),
    (b"PK\x03\x04", tr("ZIP/Office/3MF 包")), (b"%PDF-", tr("PDF 文档")),
    (b"\x7fELF", tr("ELF 可执行文件")), (b"MZ", tr("Windows PE 可执行文件")),
    (b"\x00asm", "WebAssembly"), (b"OggS", tr("Ogg 容器")),
    (b"ID3", "MP3 (ID3v2)"), (b"fLaC", tr("FLAC 音频")),
    (b"glTF", "glTF 2.0 GLB"),
]


def binary_deep(path: str, hex_limit: int = 8192) -> Dict[str, Any]:
    sec: List[Tuple[str, str]] = []
    with open(path, "rb") as fh:
        head = fh.read(hex_limit)
    magic = tr("未识别")
    for sig, name in _MAGIC:
        if head.startswith(sig):
            magic = name
            break
    sec.append((tr("魔数识别"), tr("%s\n前 16 字节: %s") %
                (magic, " ".join("%02x" % b for b in head[:16]))))
    # 字节熵（全文件流式）  / byte entropy (streamed over the whole file)
    counts = [0] * 256
    total = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            total += len(chunk)
            for b, n in collections.Counter(chunk).items():
                counts[b] += n
    entropy = -sum((c / total) * math.log2(c / total)
                   for c in counts if c) if total else 0
    sec.append((tr("信息熵"), tr("%.4f bit/byte（接近 8 说明已压缩或加密）\n总字节: %d")
                % (entropy, total)))
    # 可打印字符串（ASCII >= 4；UTF-16LE >= 4 字符）  / printable strings (ASCII >= 4; UTF-16LE >= 4 chars)
    ascii_strings = re.findall(rb"[\x20-\x7e]{4,}", head)
    u16 = re.findall(rb"(?:[\x20-\x7e]\x00){4,}", head)
    sec.append((tr("可打印字符串"), "ASCII (>=4): %s\nUTF-16LE: %s" %
                (", ".join(repr(s.decode("ascii")) for s in ascii_strings[:20]) or tr("(无)"),
                 ", ".join(repr(s.decode("utf-16le")) for s in u16[:12]) or tr("(无)"))))
    # hexdump
    lines = []
    for off in range(0, min(len(head), 4096), 16):
        block = head[off:off + 16]
        hx = " ".join("%02x" % b for b in block).ljust(47)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in block)
        lines.append("%08x  %s  |%s|" % (off, hx, asc))
    if total > 4096:
        lines.append(tr("... 仅显示前 4096 字节（共 %d）") % total)
    sec.append((tr("Hex 转储"), "\n".join(lines)))
    return {"kind": "binary", "label": tr("二进制"),
            "summary": tr("%s · %d 字节 · 熵 %.2f") % (os.path.basename(path), total, entropy),
            "sections": sec, "images": [], "text": "\n".join(l for _, l in sec),
            "editable": False}


# ------------------------------------------------------------- 统一入口  / unified entry

def inspect_file(path: str, text_limit: int = 512 * 1024) -> Dict[str, Any]:
    """按扩展名 + fileobj 探测分发到对应深度分析器，任何异常降级为二进制。 / Dispatches by extension + fileobj detection to the matching deep analyzer; any exception degrades to binary."""
    ext = os.path.splitext(path)[1].lower()
    if ext in IMG_EXT:
        fn = image_deep
    elif ext in VID_EXT:
        fn = video_deep
    elif ext in AUD_EXT:
        fn = audio_deep
    elif ext in MESH_EXT:
        fn = mesh_deep
    elif ext in ARC_EXT:
        fn = archive_deep
    elif ext in OFFICE_EXT:
        fn = office_deep
    elif ext in TXT_EXT:
        fn = lambda p: text_deep(p, text_limit)
    else:
        meta = _file_meta(path)
        if meta.get("kind") in ("text", "markup", "json", "xml", "tex"):
            fn = lambda p: text_deep(p, text_limit)
        else:
            fn = binary_deep
    try:
        result = fn(path)
    except Exception as exc:
        result = binary_deep(path)
        result["sections"].insert(0, (tr("分析降级"), "%s: %s" % (fn.__name__, str(exc)[:120])))
    result["meta"] = _file_meta(path)
    result.setdefault("text", None)
    result.setdefault("editable", False)
    result.setdefault("encoding", "")
    result["path"] = os.path.abspath(path)
    result["name"] = os.path.basename(path)
    result["size"] = os.path.getsize(path)
    result["ext"] = ext
    return result
