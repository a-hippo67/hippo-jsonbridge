"""文字朗读（TTS）——anim 动画的旁白音源。  / Text-to-speech (TTS) — the narration source for anim animations.

主通道：pyttsx3（Windows 走系统 SAPI5，微软 Huihui 中文音色），离线、零网络。  / Primary channel: pyttsx3 (Windows SAPI5, Microsoft Huihui Chinese voice), offline, no network.
退化通道：没有 pyttsx3 时用纯标准库合成提示音（短促双音），保证动画永远有声音，  / Fallback: without pyttsx3, synthesize a beep with pure stdlib so animations always have
只是没人说话——并在返回信息里如实标注 ``synth=True``。  / sound (just no speech) — honestly flagged as ``synth=True`` in the result.

用法::  / Usage::

    from jsontool import tts
    tts.speak("你好", "hello.wav")# -> {"wav": ..., "duration": 1.8, ...} / "你好" (hello) -> hello.wav
    tts.tts_available()                     # True/False
    tts.synth_beep("beep.wav", freq=880)# 无 TTS 时的提示音 / beep when no TTS is available
"""
from __future__ import annotations

import math
import os
import struct
import wave
from typing import Any, Dict, Optional

Rate = 22050  # 输出采样率，与 SAPI5 输出统一（pyttsx3 可自定，这里重采样读回时长不需要一致） / output sample rate, unified with SAPI5 (pyttsx3 may differ; resampled on read-back)


def tts_available() -> bool:
    try:
        import pyttsx3  # noqa: F401
        return True
    except ImportError:
        return False


def _pick_voice(engine, lang: Optional[str]) -> None:
    """按语言挑音色：zh 优先中文（Huihui/Xiaoxiao），否则第一个匹配项。 / Pick a voice by language: zh prefers Chinese (Huihui/Xiaoxiao), else the first match."""
    voices = engine.getProperty("voices")
    if not voices:
        return
    want = (lang or "zh").lower()
    for v in voices:
        langs = [str(x).lower() for x in (getattr(v, "languages", None) or [])]
        vid = str(getattr(v, "id", "")).lower()
        vname = str(getattr(v, "name", "")).lower()
        hit = any(want in x for x in langs) or want in vid or want in vname
        if hit:
            engine.setProperty("voice", v.id)
            return
    engine.setProperty("voice", voices[0].id)


def speak(text: str, wav_path: str, *, rate: int = 0, lang: Optional[str] = "zh",
          volume: float = 1.0) -> Dict[str, Any]:
    """朗读文本并存为 WAV。返回 {"wav", "duration", "engine", "synth"}。  / Speak text and save as WAV. Returns {"wav", "duration", "engine", "synth"}.

    duration 用 wave 模块从落盘文件量出来——估算不可靠，实测才算数。  / duration measured from the file via the wave module — estimates lie, measurements count.
    """
    if not text:
        raise ValueError("朗读内容为空")
    if tts_available():
        import pyttsx3
        engine = pyttsx3.init()
        try:
            _pick_voice(engine, lang)
            engine.setProperty("rate", int(engine.getProperty("rate")) + rate)
            engine.setProperty("volume", max(0.0, min(1.0, volume)))
            engine.save_to_file(text, wav_path)
            engine.runAndWait()
        finally:
            try:
                engine.stop()
            except Exception:
                pass
        if os.path.isfile(wav_path) and os.path.getsize(wav_path) > 44:
            return {"wav": os.path.abspath(wav_path),
                    "duration": wav_duration(wav_path),
                    "engine": "pyttsx3", "synth": False}
    # 退化：合成提示音（双音"，"节奏按时长粗略对应文字量）  / fallback: synthesized beep (two tones; pacing roughly matches text length)
    dur = min(1.0 + len(text) * 0.06, 8.0)
    synth_speech_tone(wav_path, duration=dur)
    return {"wav": os.path.abspath(wav_path), "duration": dur,
            "engine": "synth", "synth": True}


def wav_duration(path: str) -> float:
    """WAV 时长（秒）。打不开/非 WAV 返回 0.0。 / WAV duration (seconds). Returns 0.0 if unreadable / not WAV."""
    try:
        with wave.open(path, "rb") as w:
            n = w.getnframes()
            rate = w.getframerate() or 1
            return round(n / float(rate), 3)
    except Exception:
        return 0.0


def synth_speech_tone(wav_path: str, duration: float = 2.0,
                      freq: int = 660, rate: int = 22050) -> Dict[str, Any]:
    """无 TTS 引擎时的退化音源：两段短音（像提示音），纯标准库生成。 / Fallback sound source without a TTS engine: two short tones, pure stdlib."""
    import array
    frames = array.array("h")
    total = int(rate * duration)
    seg = max(1, int(rate * 0.18))   # 每个音节 0.18s / 0.18s per syllable
    gap = int(rate * 0.06)
    i = 0
    while i < total:
        for _ in range(seg):
            if i >= total:
                break
            t = i / rate
            v = int(28000 * math.sin(2 * math.pi * freq * t)
                    * math.exp(-3.0 * (i % seg) / seg))
            frames.append(v)
            i += 1
        for _ in range(gap):
            if i >= total:
                break
            frames.append(0)
            i += 1
    os.makedirs(os.path.dirname(os.path.abspath(wav_path)) or ".", exist_ok=True)
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames.tobytes())
    return {"wav": os.path.abspath(wav_path), "duration": duration,
            "engine": "synth", "synth": True}


def synth_beep(wav_path: str, freq: int = 880, duration: float = 0.25) -> Dict[str, Any]:
    """单音提示音（叮）。 / Single-tone beep (ding)."""
    import array
    rate = 22050
    frames = array.array("h")
    n = int(rate * duration)
    for i in range(n):
        t = i / rate
        env = min(1.0, i / (rate * 0.01)) * math.exp(-6.0 * t / duration)
        frames.append(int(28000 * math.sin(2 * math.pi * freq * t) * env))
    os.makedirs(os.path.dirname(os.path.abspath(wav_path)) or ".", exist_ok=True)
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames.tobytes())
    return {"wav": os.path.abspath(wav_path), "duration": duration,
            "engine": "synth", "synth": True}
