"""anim 动画场景 + tts 朗读 + 渲染层 的测试。  / Tests for anim scenes + tts narration + the rendering layer.  / Tests for anim scenes + tts narration + the rendering layer.

真材实料：TTS 真生成 WAV 并量时长，HTML 真断言内容，GIF 真渲染帧数，  / the real thing: TTS actually generates WAVs and measures durations, HTML really asserts content, GIF really renders frames,  / the real thing: TTS actually generates WAVs and measures durations, HTML really asserts content, GIF really renders frames,
帧像素真抽查（苹果落点、背景切换）。  / and frame pixels are really spot-checked (apple landing spot, background switch).  / and frame pixels are really spot-checked (apple landing spot, background switch).
"""
import json
import os
import tempfile
import unittest

from jsontool import anim, animrender, tts


def _scene(**over):
    """最小合法场景。 / A minimal valid scene. / A minimal valid scene."""
    s = {
        "kind": "anim", "version": 1,
        "stage": {"width": 400, "height": 300, "background": "#ffffff"},
        "sprites": [
            {"id": "c", "type": "circle", "x": 0, "y": 150, "r": 20,
             "fill": "#e53e3e"},
            {"id": "t", "type": "text", "text": "标题", "x": 200, "y": 40,
             "size": 24},
        ],
        "timeline": [
            {"at": 0.5, "do": "say", "target": "t", "text": "你好"},
            {"at": 1.0, "do": "move", "target": "c", "to": [200, 150],
             "dur": 1.0, "ease": "linear"},
        ],
    }
    s.update(over)
    return s


class TestSchema(unittest.TestCase):
    def test_valid_and_info(self):
        anim.validate_scene(_scene())
        info = anim.scene_info(_scene())
        self.assertEqual(info["sprites"], 2)
        self.assertEqual(info["narrations"], 1)
        self.assertGreater(info["duration_estimate"], 1.0)

    def test_bad_kind(self):
        with self.assertRaises(ValueError):
            anim.validate_scene({"kind": "nope"})

    def test_missing_sprite_fields(self):
        with self.assertRaises(ValueError):
            anim.validate_scene({"kind": "anim", "version": 1,
                                 "stage": {"width": 100, "height": 100},
                                 "sprites": [{"id": "c", "type": "circle"}]})
        with self.assertRaises(ValueError):
            anim.validate_scene({"kind": "anim", "version": 1,
                                 "stage": {"width": 100, "height": 100},
                                 "sprites": [{"id": "x", "type": "rect",
                                              "w": 10}]})

    def test_bad_target(self):
        bad = _scene()
        bad["timeline"][1]["target"] = "ghost"
        with self.assertRaises(ValueError):
            anim.validate_scene(bad)

    def test_bad_color(self):
        bad = _scene()
        bad["sprites"][0]["fill"] = "red"
        with self.assertRaises(ValueError):
            anim.validate_scene(bad)

    def test_sample(self):
        scene = anim.sample_scene("math")
        anim.validate_scene(scene)
        self.assertGreater(len(scene["timeline"]), 5)
        with self.assertRaises(ValueError):
            anim.sample_scene("nope")


class TestTracks(unittest.TestCase):
    def test_interpolation(self):
        scene = _scene()
        mid = anim.eval_at(scene, 1.5)
        c = [x for x in mid["sprites"] if x["id"] == "c"][0]
        self.assertAlmostEqual(c["x"], 100.0, places=1)  # 半程 / halfway
        end = anim.eval_at(scene, 3.0)
        c2 = [x for x in end["sprites"] if x["id"] == "c"][0]
        self.assertAlmostEqual(c2["x"], 200.0, places=1)

    def test_ease_out_faster_start(self):
        s = _scene()          # move: x 0 -> 200, dur 1.0
        s["timeline"][1]["ease"] = "out"
        v = anim.eval_at(s, 1.25)   # u=0.25
        c = [x for x in v["sprites"] if x["id"] == "c"][0]
        self.assertGreater(c["x"], 50.0)   # out 在前段跑得比 linear(50) 快 / out runs faster than linear(50) early on

    def test_bubble_window(self):
        scene = _scene()
        at1 = anim.eval_at(scene, 0.6)
        self.assertTrue(any(b["text"] == "你好" for b in at1["bubbles"]))
        at2 = anim.eval_at(scene, 30.0)
        self.assertEqual(at2["bubbles"], [])

    def test_polygon_centroid_anchor(self):
        s = _scene()
        s["sprites"].append({"id": "g", "type": "polygon",
                             "points": [[300, 220], [360, 220], [330, 180]],
                             "fill": "#38a169"})
        st = anim.eval_at(s, 0.0)
        g = [x for x in st["sprites"] if x["id"] == "g"][0]
        self.assertAlmostEqual(g["x"], 330.0, places=1)
        self.assertAlmostEqual(g["y"], 206.7, places=0)


class TestTts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_synth_beep_duration(self):
        p = os.path.join(self.tmp, "beep.wav")
        rep = tts.synth_beep(p, freq=880, duration=0.3)
        self.assertTrue(os.path.isfile(p))
        self.assertAlmostEqual(rep["duration"], 0.3)
        self.assertAlmostEqual(tts.wav_duration(p), 0.3, places=2)

    def test_synth_speech_tone(self):
        p = os.path.join(self.tmp, "tone.wav")
        rep = tts.synth_speech_tone(p, duration=1.0)
        self.assertTrue(os.path.isfile(p))
        self.assertAlmostEqual(tts.wav_duration(p), 1.0, places=2)

    def test_speak_real_or_fallback(self):
        p = os.path.join(self.tmp, "hi.wav")
        rep = tts.speak("动画测试旁白", p)
        self.assertTrue(os.path.isfile(p))
        self.assertGreater(rep["duration"], 0.3)
        self.assertIn("engine", rep)


class TestAudio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_prepare_audio(self):
        scene = anim.sample_scene("math")
        rep = anim.prepare_audio(scene, self.tmp)
        self.assertEqual(len(rep["clips"]), 3)
        for c in rep["clips"]:
            self.assertTrue(os.path.isfile(c["wav"]))
            self.assertGreater(c["duration"], 0.3)
        # 同文案缓存复用：重复跑不再新增文件  / cache reuse for identical texts: reruns add no new files  / cache reuse for identical texts: reruns add no new files
        n1 = len(os.listdir(os.path.join(self.tmp, "narration")))
        rep2 = anim.prepare_audio(scene, self.tmp)
        self.assertEqual(n1, len(os.listdir(os.path.join(self.tmp, "narration"))))
        self.assertEqual(rep["durations"], rep2["durations"])


class TestRender(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_html_content(self):
        scene = anim.sample_scene("math")
        out = os.path.join(self.tmp, "a.html")
        rep = animrender.anim_to_html(scene, out)
        html = open(out, encoding="utf-8").read()
        self.assertNotIn("__RUNTIME__", html)
        self.assertIn("<svg", html)
        self.assertIn("data:audio/wav", html)
        self.assertEqual(rep["narrations"], 3)
        self.assertGreater(rep["duration"], 8.0)
        # fx 取值必须按动作类型门控（回归：曾把 highlight 也当 shake 渲染振动）  / fx lookup must be gated by action type (regression: highlight was once rendered as a shake)  / fx lookup must be gated by action type (regression: highlight was once rendered as a shake)
        self.assertIn('kind==="hl" && do_==="highlight"', html)
        self.assertIn('kind==="sh" && do_==="shake"', html)

    def test_shake_freq_and_isolation(self):
        """shake 用 freq 控频；highlight 不产生位移。 / shake uses freq for frequency; highlight produces no displacement. / shake uses freq for frequency; highlight produces no displacement."""
        import math as m
        s = {"kind": "anim", "version": 1,
             "stage": {"width": 400, "height": 200, "background": "#fff"},
             "sprites": [{"id": "a", "type": "circle", "x": 200, "y": 100,
                          "r": 20, "fill": "#e53e3e"}],
             "timeline": [{"at": 0, "do": "shake", "target": "a",
                           "dur": 1.0, "amp": 10, "freq": 10}]}
        tracks, _, dur = anim.build_tracks(s, {})
        fx = tracks["a"]["fx"][0]
        # 统一顺序 (do, t0, t1, amp, freq)——与 JS 端解构一致  / unified order (do, t0, t1, amp, freq) — matches the JS-side destructure  / unified order (do, t0, t1, amp, freq) — matches the JS-side destructure
        self.assertEqual(fx[0], "shake")
        self.assertEqual(fx[3], 10.0)
        self.assertEqual(fx[4], 10.0)          # freq=10Hz
        # t=0.025s 时 sin(2π·10·0.025)=1 -> fx 段在窗口内  / at t=0.025s, sin(2π·10·0.025)=1 -> the fx segment is inside the window  / at t=0.025s, sin(2π·10·0.025)=1 -> the fx segment is inside the window
        st = anim.eval_at(s, 0.025, {})
        self.assertAlmostEqual(st["sprites"][0]["fx"][0][4], 10.0)
        # highlight 动作的 fx 不含位移语义（渲染端按 do_ 分流）  / highlight's fx carries no displacement semantics (renderer branches on do_)  / highlight's fx carries no displacement semantics (renderer branches on do_)
        s2 = {"kind": "anim", "version": 1,
              "stage": {"width": 400, "height": 200, "background": "#fff"},
              "sprites": [{"id": "a", "type": "circle", "x": 200, "y": 100,
                           "r": 20, "fill": "#e53e3e"}],
              "timeline": [{"at": 0, "do": "highlight", "target": "a",
                            "dur": 1.0}]}
        tracks2, _, _ = anim.build_tracks(s2, {})
        self.assertEqual(tracks2["a"]["fx"][0][0], "highlight")

    def test_frame_pixels(self):
        scene = anim.sample_scene("math")
        img = animrender.render_frame(scene, 4.2, (480, 270))
        px = img.load()
        # t=4.2 时 a2 已在 (430,300) -> 画布 (215,150)，应为红  / at t=4.2, a2 is already at (430,300) -> canvas (215,150), expected red  / at t=4.2, a2 is already at (430,300) -> canvas (215,150), expected red
        self.assertGreater(px[215, 150][0], 180)
        self.assertLess(px[215, 150][2], 120)
        # t=11 背景已切换 #fffaf0  / at t=11 the background has switched to #fffaf0  / at t=11 the background has switched to #fffaf0
        img2 = animrender.render_frame(scene, 11.0, (480, 270))
        self.assertEqual(img2.load()[10, 10], (255, 250, 240))

    def test_gif(self):
        scene = _scene()
        out = os.path.join(self.tmp, "a.gif")
        rep = animrender.render_gif(scene, out, fps=10)
        self.assertTrue(os.path.isfile(out))
        self.assertGreaterEqual(rep["frames"], 2)
        from PIL import Image
        with Image.open(out) as im:
            # Pillow 会把完全相同的连续帧合并（延长时长），帧数只会少不会丢内容  / Pillow merges identical consecutive frames (extending durations); frame count only shrinks, no content is lost  / Pillow merges identical consecutive frames (extending durations); frame count only shrinks, no content is lost
            self.assertLessEqual(getattr(im, "n_frames", 1), rep["frames"])
            self.assertGreaterEqual(getattr(im, "n_frames", 1), 2)

    def test_gif_scale(self):
        scene = anim.sample_scene("math")
        out = os.path.join(self.tmp, "half.gif")
        rep = animrender.render_gif(scene, out, fps=8, scale=0.5)
        from PIL import Image
        with Image.open(out) as im:
            self.assertEqual(im.size, (480, 270))

    def test_mp4_with_narration(self):
        """anim_to_mp4：H.264 视频 + AAC 旁白音轨（ffmpeg 管道直喂）。 / anim_to_mp4: H.264 video + AAC narration track (piped straight to ffmpeg). / anim_to_mp4: H.264 video + AAC narration track (piped straight to ffmpeg)."""
        scene = anim.sample_scene("math")
        out = os.path.join(self.tmp, "a.mp4")
        rep = animrender.anim_to_mp4(scene, out, fps=10, scale=0.25)
        self.assertTrue(os.path.isfile(out))
        self.assertEqual(rep["audio"], True)
        self.assertGreater(rep["frames"], 50)
        with open(out, "rb") as fh:
            head = fh.read(16)
        self.assertIn(b"ftyp", head)                       # 合法 MP4 容器 / valid MP4 container
        self.assertGreater(rep["size"], 20000)

    def test_mix_narration(self):
        """混轨：旁白按 at 偏移落位、时长覆盖主轨、16bit 单声道。 / Track mixing: narration offset by at, its duration covers the main track, 16-bit mono. / Track mixing: narration offset by at, its duration covers the main track, 16-bit mono."""
        import wave
        scene = anim.sample_scene("math")
        tmp = self.tmp
        audio = anim.prepare_audio(scene, tmp)
        _, _, duration = anim.build_tracks(scene, audio["durations"])
        master = os.path.join(tmp, "_master.wav")
        rep = animrender._mix_narration(scene, audio, duration, master)
        self.assertIsNotNone(rep)
        with wave.open(master, "rb") as w:
            self.assertEqual(w.getnchannels(), 1)
            self.assertEqual(w.getsampwidth(), 2)
            self.assertGreaterEqual(w.getnframes() / w.getframerate(), duration - 0.1)
            frames = w.readframes(w.getnframes())
        import array as _array
        samples = _array.array("h")
        samples.frombytes(frames)
        peak = max(abs(s) for s in samples)
        self.assertGreater(peak, 1000)                     # 真语音信号非静音 / real speech signal, not silence


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def _run(self, argv):
        from jsontool.cli import main
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_sample_anim_tts(self):
        scene = os.path.join(self.tmp, "s.json")
        code, out = self._run(["anim-sample", "math", "-o", scene])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(scene))
        html = os.path.join(self.tmp, "a.html")
        code, out = self._run(["anim", scene, "-o", html])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(html))
        wav = os.path.join(self.tmp, "w.wav")
        code, out = self._run(["tts", "朗读测试", "-o", wav])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(wav))

    def test_anim_bad_scene(self):
        bad = os.path.join(self.tmp, "bad.json")
        with open(bad, "w", encoding="utf-8") as fh:
            json.dump({"kind": "wrong"}, fh)
        code, _ = self._run(["anim", bad])
        self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
