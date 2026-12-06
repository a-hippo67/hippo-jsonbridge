"""本地 HTTP 服务（标准库 http.server，零依赖）。  / Local HTTP service (stdlib http.server, zero dependencies).  / Local HTTP service (stdlib http.server, zero dependencies).

    python -m jsontool web --port 8050

所有 API 端点都只是 :class:`web.service.Service` 的薄封装——CLI / GUI / Web  / every API endpoint is a thin wrapper over :class:`web.service.Service` — CLI / GUI / Web  / every API endpoint is a thin wrapper over :class:`web.service.Service` — CLI / GUI / Web
调的是同一个门面，不会产生三套逻辑。静态页面是 spells 目录下的单文件 SPA。  / all call the same facade, so no three sets of logic. The static page is a single-file SPA under the spells directory.  / all call the same facade, so no three sets of logic. The static page is a single-file SPA under the spells directory.
"""
from __future__ import annotations

import json
import mimetypes
import os
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

from .service import Service, fail, ok

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def _json_bytes(obj: Dict[str, Any]) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "HippoJSONBridge/1.0"
    service: Service = None  # type: ignore[assignment]

    # ---------------------------------------------------------- 基础响应  / basic responses  / basic responses
    def log_message(self, fmt, *args):  # 静音，避免刷屏 / silence; avoid log spam
        pass

    def _send(self, code: int, body: bytes, ctype: str,
              extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj: Dict[str, Any], code: int = 200) -> None:
        self._send(code, _json_bytes(obj), "application/json; charset=utf-8")

    def _body(self) -> bytes:
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        return self.rfile.read(n) if n > 0 else b""

    def _json_body(self) -> Dict[str, Any]:
        try:
            return json.loads(self._body().decode("utf-8"))
        except Exception:
            return {}

    def _query(self) -> Dict[str, str]:
        return {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}

    def _temp_upload(self, filename: str, data: bytes) -> str:
        ext = os.path.splitext(os.path.basename(filename))[1] or ".bin"
        fd, path = tempfile.mkstemp(prefix="webup-", suffix=ext,
                                    dir=self.service.out_dir)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        return path

    # ---------------------------------------------------------- GET
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path.startswith("/api/"):
            return self._api_get(path[len("/api/"):])
        return self._static(path)

    def _api_get(self, route: str) -> None:
        s = self.service
        if route == "health":
            return self._json(s.health())
        if route == "groups":
            return self._json(s.groups())
        if route == "formats":
            return self._json(s.formats())
        if route == "docs":
            return self._json(s.list())
        if route.startswith("doc/") and route.endswith("/preview"):
            return self._json(s.preview_doc(route[4:-8]))
        if route.startswith("doc/"):
            return self._json(s.get(route[4:]))
        if route.startswith("file/"):
            return self._download(route[5:])
        return self._json(fail("未知 API: GET %s" % route), 404)

    def _download(self, name: str) -> None:
        name = os.path.basename(name)
        path = os.path.join(self.service.out_dir, name)
        if not os.path.isfile(path):
            return self._json(fail("文件不存在: %s" % name), 404)
        with open(path, "rb") as fh:
            body = fh.read()
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self._send(200, body, ctype,
                   {"Content-Disposition": 'attachment; filename="%s"' % name})

    def _static(self, path: str) -> None:
        if path in ("/", ""):
            path = "/index.html"
        target = os.path.normpath(os.path.join(STATIC, path.lstrip("/")))
        if not target.startswith(STATIC) or not os.path.isfile(target):
            return self._json(fail("404 Not Found"), 404)
        with open(target, "rb") as fh:
            body = fh.read()
        ctype = mimetypes.guess_type(target)[0] or "application/octet-stream"
        self._send(200, body, ctype)

    # ---------------------------------------------------------- POST/PUT/DELETE
    def do_POST(self) -> None:
        route = unquote(urlparse(self.path).path)
        if not route.startswith("/api/"):
            return self._json(fail("未知路径"), 404)
        route = route[len("/api/"):]
        q = self._query()
        s = self.service
        try:
            if route == "put":
                body = self._json_body()
                return self._json(s.put(body.get("object", body),
                                        doc_id=body.get("id") or None,
                                        name=body.get("name")))
            if route == "import":
                name = q.get("name", "upload")
                data = self._body()
                tmp = self._temp_upload(name, data)
                rep = s.to_json(tmp, depth=int(q.get("depth", "3")),
                                flat=q.get("flat") == "1", name=os.path.basename(name))
                self._json(rep)
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                return
            if route == "preview":
                name = q.get("name", "upload")
                tmp = self._temp_upload(name, self._body())
                rep = s.preview(tmp)
                self._json(rep)
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                return
            if route.startswith("doc/") and route.endswith("/export"):
                doc_id = route[4:-7]
                return self._json(s.export(doc_id, q.get("file", "out.bin"),
                                           group=q.get("group") or None,
                                           no_net=q.get("no_net") == "1"))
            if route.startswith("doc/") and route.endswith("/external"):
                doc_id = route[4:-9]
                return self._json(s.external(doc_id, q.get("target", "bundle.zip"),
                                             no_net=q.get("no_net") == "1"))
            if route.startswith("doc/") and route.endswith("/anim3d"):
                doc_id = route[4:-7]
                return self._json(s.anim3d(doc_id, fmt=q.get("fmt", "html"),
                                           fps=int(q.get("fps", "12")),
                                           scale=float(q.get("scale", "0.6")),
                                           use_tts=q.get("tts", "1") != "0"))
            if route.startswith("doc/") and route.endswith("/anim"):
                doc_id = route[4:-5]
                return self._json(s.anim(doc_id, fmt=q.get("fmt", "html"),
                                         fps=int(q.get("fps", "12")),
                                         use_tts=q.get("tts", "1") != "0"))
            if route == "roundtrip":
                tmp = self._temp_upload(q.get("name", "upload"), self._body())
                rep = s.roundtrip(tmp)
                self._json(rep)
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                return
            if route == "tts":
                body = self._json_body()
                return self._json(s.tts(body.get("text", ""), name=body.get("name"),
                                        rate=int(body.get("rate", 0)),
                                        lang=body.get("lang", "zh")))
            if route == "notes":
                tmp = self._temp_upload(q.get("name", "note"), self._body())
                rep = s.notes(tmp, q.get("target", "json-note"),
                              assume_yes=q.get("assume_yes", "1") != "0")
                self._json(rep)
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                return
            if route == "office/merge":
                body = self._json_body()
                return self._json(s.office_merge(body.get("paths", []),
                                                 body.get("out", "merged.docx"),
                                                 mode=body.get("mode", "semantic")))
            if route == "office/split":
                body = self._json_body()
                return self._json(s.office_split(body.get("path", ""),
                                                 by=body.get("by", "auto")))
            return self._json(fail("未知 API: POST %s" % route), 404)
        except Exception as exc:
            self._json(fail(exc), 500)

    def do_PUT(self) -> None:
        route = unquote(urlparse(self.path).path)
        if route.startswith("/api/doc/"):
            doc_id = route[len("/api/doc/"):]
            body = self._json_body()
            obj = body.get("object", body)
            return self._json(self.service.put(obj, doc_id=doc_id,
                                               name=body.get("name")))
        self._json(fail("未知 API: PUT %s" % route), 404)

    def do_DELETE(self) -> None:
        route = unquote(urlparse(self.path).path)
        if route.startswith("/api/doc/"):
            return self._json(self.service.delete(route[len("/api/doc/"):]))
        self._json(fail("未知 API: DELETE %s" % route), 404)


def create_server(host: str = "127.0.0.1", port: int = 8050,
                  root: Optional[str] = None) -> ThreadingHTTPServer:
    """建服务（不启动）。返回实例，调用方 .serve_forever() / .shutdown()。 / Builds the service (not started). Returns the instance; the caller runs .serve_forever() / .shutdown(). / Builds the service (not started). Returns the instance; the caller runs .serve_forever() / .shutdown()."""
    s = Service(root)
    handler = type("BoundHandler", (Handler,), {"service": s})
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.service = s  # type: ignore[attr-defined]
    return httpd


def serve(host: str = "127.0.0.1", port: int = 8050,
          root: Optional[str] = None) -> None:
    httpd = create_server(host, port, root)
    print("Web 工作台: http://%s:%d/  （共享目录 %s）" % (host, port, httpd.service.root))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="jsontool-web", description="本地 Web 工作台")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8050)
    ap.add_argument("--root", help="共享工作区目录（CLI/GUI/Web 共用）")
    args = ap.parse_args(argv)
    serve(args.host, args.port, args.root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
