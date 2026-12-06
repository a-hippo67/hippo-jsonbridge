"""Web 工作台 + 三模式嵌合的无头回归。 / Headless regression for the Web workbench + three-mode integration. / Headless regression for the Web workbench + three-mode integration."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from web.server import create_server
from web.service import Service, default_root

FIX = os.path.join(ROOT, "tests", "fixtures")
PY = sys.executable


def http(url, data=None, method=None):
    req = urllib.request.Request(url, data=data, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


class TestService(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="websvc-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.s = Service(self.d)

    def test_health_groups_formats(self):
        self.assertTrue(self.s.health()["ok"])
        self.assertIn("word", self.s.groups()["data"]["groups"])
        self.assertIn("docx", self.s.formats()["data"]["formats"])

    def test_object_crud(self):
        r = self.s.put({"kind": "word", "format": "docx",
                        "content": {"blocks": []}}, name="测试文档")
        self.assertTrue(r["ok"])
        did = r["data"]["id"]
        self.assertEqual(self.s.get(did)["data"]["object"]["format"], "docx")
        self.assertIn(did, [d["id"] for d in self.s.list()["data"]["docs"]])
        # 更新  / update  / update
        obj = self.s.get(did)["data"]["object"]
        obj["title"] = "改过"
        self.assertTrue(self.s.put(obj, doc_id=did)["ok"])
        self.assertEqual(self.s.get(did)["data"]["object"]["title"], "改过")
        self.assertTrue(self.s.delete(did)["ok"])
        self.assertFalse(self.s.get(did)["ok"])
        self.assertFalse(self.s.put("bad")["ok"])

    def test_to_json_export_and_roundtrip(self):
        r = self.s.to_json(os.path.join(FIX, "sample.docx"))
        self.assertTrue(r["ok"], r["error"])
        did = r["data"]["id"]
        out = self.s.export(did, "copy.docx")
        self.assertTrue(out["ok"], out["error"])
        self.assertGreater(out["data"]["bytes"], 0)
        rt = self.s.roundtrip(os.path.join(FIX, "sample.docx"))
        self.assertTrue(rt["ok"])
        self.assertIn("verdict", rt["data"]["report"])

    def test_external_and_preview(self):
        obj = {"kind": "text", "format": "txt",
               "content": {"text": "hi", "external": [
                   {"path": "files/a.txt", "type": "txt", "data": "abc"}]}}
        did = self.s.put(obj)["data"]["id"]
        ext = self.s.external(did, "bundle.zip")
        self.assertTrue(ext["ok"], ext["error"])
        self.assertGreater(ext["data"]["bytes"], 0)
        prev = self.s.preview(os.path.join(FIX, "tone.wav"))
        self.assertTrue(prev["ok"])
        self.assertEqual(prev["data"]["kind"], "audio")
        self.assertTrue(prev["data"]["images"])

    def test_bad_paths_are_rejected(self):
        self.assertFalse(self.s.get("../escape")["ok"])
        self.assertFalse(self.s.put({}, doc_id="../escape")["ok"])


class TestHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp(prefix="webhttp-")
        cls.httpd = create_server("127.0.0.1", 0, cls.d)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%d" % cls.port
        time.sleep(0.15)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.d, True)

    def test_static_index(self):
        with urllib.request.urlopen(self.base + "/", timeout=10) as resp:
            html = resp.read().decode("utf-8")
        self.assertIn("Web 工作台", html)
        self.assertIn("call('import?", html)  # JS 走 call() 前缀 /api/ / JS goes through the call() /api/ prefix

    def test_api_flow(self):
        # 导入真文件 -> JSON  / import a real file -> JSON  / import a real file -> JSON
        with open(os.path.join(FIX, "sample.docx"), "rb") as fh:
            raw = fh.read()
        rep = http(self.base + "/api/import?name=a.docx",
                   data=raw, method="POST")
        self.assertTrue(rep["ok"], rep["error"])
        did = rep["data"]["id"]
        # 列出 + 读取  / list + read  / list + read
        docs = http(self.base + "/api/docs")["data"]["docs"]
        self.assertTrue(any(d["id"] == did for d in docs))
        obj = http(self.base + "/api/doc/" + did)["data"]["object"]
        self.assertEqual(obj["format"], "docx")
        # 编辑回写  / edit writeback  / edit writeback
        obj["title"] = "网页编辑"
        rep = http(self.base + "/api/doc/" + did,
                   data=json.dumps({"object": obj}).encode("utf-8"), method="PUT")
        self.assertTrue(rep["ok"])
        self.assertEqual(http(self.base + "/api/doc/" + did)["data"]["object"]["title"],
                         "网页编辑")
        # 导出 + 下载  / export + download  / export + download
        rep = http(self.base + "/api/doc/" + did + "/export?file=web.docx",
                   data=b"", method="POST")
        self.assertTrue(rep["ok"], rep["error"])
        with urllib.request.urlopen(self.base + "/api/file/web.docx", timeout=10) as resp:
            self.assertTrue(resp.read().startswith(b"PK"))
        # 预览报告  / preview report  / preview report
        rep = http(self.base + "/api/doc/" + did + "/preview")
        self.assertTrue(rep["ok"], rep["error"])
        self.assertIn("【", rep["data"]["report"])
        # 删除  / delete  / delete
        http(self.base + "/api/doc/" + did, method="DELETE")
        self.assertFalse(http(self.base + "/api/doc/" + did)["ok"])

    def test_groups_formats_health(self):
        self.assertIn("word", http(self.base + "/api/groups")["data"]["groups"])
        self.assertIn("docx", http(self.base + "/api/formats")["data"]["formats"])
        self.assertTrue(http(self.base + "/api/health")["ok"])

    def test_tts_and_preview_upload(self):
        rep = http(self.base + "/api/tts",
                   data=json.dumps({"text": "你好", "name": "webvoice.wav"}).encode("utf-8"),
                   method="POST")
        self.assertTrue(rep["ok"], rep["error"])
        with open(os.path.join(FIX, "solid.png"), "rb") as fh:
            raw = fh.read()
        rep = http(self.base + "/api/preview?name=solid.png",
                   data=raw, method="POST")
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["data"]["kind"], "image")
        self.assertTrue(rep["data"]["images"][0]["png_base64"])


class TestTriMode(unittest.TestCase):
    """CLI 写入 -> Web 读出 -> CLI 导出，验证三模式共享同一工作区。 / CLI write -> Web read -> CLI export, proving the three modes share one workspace. / CLI write -> Web read -> CLI export, proving the three modes share one workspace."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="trimode-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def _cli(self, *args):
        return subprocess.run([PY, "-m", "jsontool", *args], cwd=ROOT,
                              capture_output=True, text=True, timeout=60)

    def test_cli_web_cli_shared_workspace(self):
        src = os.path.join(FIX, "sample.docx")
        objpath = os.path.join(self.d, "src.json")
        self.assertEqual(self._cli("to-json", src, "-o", objpath).returncode, 0)
        # CLI put 进共享区  / CLI put into the shared area  / CLI put into the shared area
        rep = self._cli("doc", "put", "--root", self.d, "--input", objpath,
                        "--name", "共享测试")
        self.assertEqual(rep.returncode, 0, rep.stdout + rep.stderr)
        # Web Service 读出  / Web Service reads it out  / Web Service reads it out
        s = Service(self.d)
        docs = s.list()["data"]["docs"]
        self.assertEqual(len(docs), 1)
        did = docs[0]["id"]
        obj = s.get(did)["data"]["object"]
        self.assertEqual(obj["format"], "docx")
        # Web 编辑  / Web edits  / Web edits
        obj["title"] = "Web 改的"
        self.assertTrue(s.put(obj, doc_id=did)["ok"])
        # CLI 再 get 看到改动，并导出  / CLI get sees the change again, and exports  / CLI get sees the change again, and exports
        rep = self._cli("doc", "get", "--root", self.d, did)
        self.assertIn("Web 改的", rep.stdout)
        rep = self._cli("doc", "export", "--root", self.d, did,
                        "--output", os.path.join(self.d, "cli-out.docx"))
        self.assertEqual(rep.returncode, 0, rep.stdout + rep.stderr)
        # export 走共享 out/ 目录（路径安全：只取文件名）  / export goes through the shared out/ directory (path safety: basename only)  / export goes through the shared out/ directory (path safety: basename only)
        self.assertTrue(os.path.getsize(os.path.join(self.d, "out", "cli-out.docx")) > 0)
        # CLI list 看得到  / CLI list can see it  / CLI list can see it
        self.assertIn(did, self._cli("doc", "list", "--root", self.d).stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
