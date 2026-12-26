"""单机、单项目界面。页面只能发送预定义操作，不能指定目录、执行命令或权限。"""
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import bridge, lab, reading, reader_io

WEB = Path(__file__).with_name("web")
STATIC = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/clock.js": ("clock.js", "text/javascript"),
    "/reading.js": ("reading.js", "text/javascript"),
    "/reading.css": ("reading.css", "text/css"),
    "/app.css": ("app.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
FIELDS = {
    "feedback": {"id", "receipt", "value", "previous"},
    "signals": {"id"},
    "find": {"query"},
    "journal": {"id"},
    "schedule": {"id", "due", "version"},
    "reading": {"question", "mode", "sources"},
    "reading-draft": {"question", "mode", "sources", "selected"},
    "ask": {"goal", "key"},
    "demo": {"skill"},
    "sample": {"skill"},
    "analyze": {"skill", "input"},
    "draft": {"skill", "input"},
    "plan": {"goal"},
    "add": {"goal", "key"},
    "show": {"id"},
    "run": {"id"},
    "reply": {"id", "text"},
    "change": {"id", "action"},
    "remember": {"topic", "text"},
    "forget": {"id"},
}


class Desk:
    def __init__(self, workspace, *, codex=False, submit=None):
        self.w = workspace
        self.codex = codex
        self.submit = submit
        self.w.recover()

    def state(self):
        routes = {name: {"title": item["title"], "step": item["step"]}
                  for name, item in self.w.catalog.routes.items()}
        return {
            "project": self.w.project.name or "项目",
            "codex": self.codex,
            "skills": routes,
            "tools": lab.TOOLS,
            "pdf": reader_io.pdf_available(),
            "jobs": self.w.cards(),
            "lessons": self.w.lessons(),
        }

    def handle(self, action, data):
        if action not in FIELDS or not isinstance(data, dict):
            raise ValueError("不支持的操作")
        fields = FIELDS[action]
        if action == "feedback":
            if data.keys() != fields:
                raise ValueError("反馈字段错误")
            return {
                "feedback": self.w.feedback(data["id"], data["value"], data["receipt"], data["previous"])
            }
        if action == "signals":
            if not fields <= data.keys() or data.keys() - fields - {"offset"}:
                raise ValueError("来源字段错误")
            return self.w.signals(data["id"], data.get("offset", 0))
        if action == "schedule":
            if data.keys() != fields:
                raise ValueError("请提供任务、时间和版本")
            return self.w.schedule(data["id"], data["due"], data["version"])
        if action == "find":
            if not fields <= data.keys() or data.keys() - fields - {"scope", "offset"}:
                raise ValueError("检索字段错误")
            return self.w.find(**data)
        if action == "remember" and data.keys() == fields | {"skill"}:
            if not isinstance(data["skill"], str):
                raise ValueError("技能名称须为文字")
            return self.w.remember(**data)
        if action in ("reading", "reading-draft"):
            if data.keys() != fields:
                raise ValueError("研读请求字段错误")
            return (reading.study if action == "reading" else reading.draft)(**data)
        if (not fields <= data.keys() or data.keys() - fields - ({"due"} if action in ("add","ask") else set())
                or not all(isinstance(data[key], str) for key in fields)):
            raise ValueError("请求字段错误")
        w = self.w
        if action == "demo":
            return lab.demo(data["skill"])
        if action == "sample":
            return lab.sample(data["skill"])
        if action == "analyze":
            return lab.analyze_text(data["skill"], data["input"])
        if action == "draft":
            return {"goal": lab.draft(data["skill"], data["input"])}
        if action == "plan":
            plan = w.catalog.plan(w.project, data["goal"])
            plan["memory"] = w.notes(plan["skills"])
            focus = w.focus(plan["goal"])
            if focus:
                plan["focus"] = focus
            return plan
        if action == "add":
            return w.add(data["goal"], key=data["key"], due=data.get("due"))
        if action == "remember":
            return w.remember(data["topic"], data["text"])
        if action in ("run","ask"):
            if not self.codex or not self.submit:
                raise ValueError("当前仅启用本地整理。启动时添加 --codex 才能显式调用。")
            w.recover()
            if action == "ask":
                job, lease = w.submit_once(data["goal"], key=data["key"], due=data.get("due"))
                task = job["id"]
                if not lease:
                    return w.get(task)
            else:
                task = data["id"]
                lease = w.start(task)
            try:
                self.submit(partial(bridge.execute, w, task, bridge.invoke, lease=lease))
            except RuntimeError:
                return w.fail(task, lease, "后台暂时不可用，请检查后恢复。")
            return w.get(task)
        task = data["id"]
        if action == "forget":
            w.forget(task)
            return {"removed": True}
        if action == "show":
            job = w.get(task)
            job["memory"] = w.notes(job["skills"])
            return job
        if action == "journal":
            return {"markdown": w.journal(task)}
        if action == "change":
            return w.change(task, data["action"])
        if action == "reply":
            return w.reply(task, data["text"])
        raise ValueError("不支持的操作")


def allowed(headers, port, path=""):
    host = f"127.0.0.1:{port}"
    size = headers.get("Content-Length", "")
    mime = "application/pdf" if path == "/api/pdf" else "application/json"
    limit = (
        reader_io.MAX_PDF
        if path == "/api/pdf"
        else 3145728
        if path in ("/api/reading", "/api/reading-draft")
        else 32768
    )
    return (
        headers.get("Host") == host
        and headers.get("Origin") == "http://" + host
        and headers.get("Content-Type", "").split(";")[0].strip().lower() == mime
        and not headers.get("Transfer-Encoding")
        and bool(re.fullmatch(r"[1-9][0-9]{0,7}", size))
        and int(size) <= limit
    )


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *_):
        # 路径、任务和客户端信息不落日志。
        pass

    def send(self, code, obj, mime="application/json"):
        data = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                         "object-src 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            return self.send(403, {"error": "仅限本机"})
        route = urlsplit(self.path).path
        if route == "/api/state":
            try:
                return self.send(200, self.server.desk.state())
            except sqlite3.Error:
                return self.send(503, {"error": "暂时读不到本地记录"})
        if route not in STATIC:
            return self.send(404, {"error": "未找到页面"})
        file, mime = STATIC[route]
        return self.send(200, (WEB / file).read_bytes(), mime)

    def do_POST(self):
        if not allowed(self.headers, self.server.server_port, self.path) or any(
            len(self.headers.get_all(k, [])) != 1
            for k in ("Host", "Origin", "Content-Length", "Content-Type")
        ):
            return self.send(403, {"error": "请从本机页面发起有效请求"})
        if not self.path.startswith("/api/"):
            return self.send(404, {"error": "操作不存在"})
        try:
            expected = int(self.headers["Content-Length"])
            raw = self.rfile.read(expected)
            if len(raw) != expected:
                return self.send(400, {"error": "未收到完整数据，请重试"})
            if self.path == "/api/pdf":
                return self.send(200, reader_io.extract_pdf(raw))
            req = json.loads(raw.decode("utf-8"))
            result = self.server.desk.handle(self.path[5:], req)
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            return self.send(400, {"error": "请求内容无法解析"})
        except (KeyError, ValueError) as exc:
            return self.send(400, {"error": str(exc)})
        except (sqlite3.Error, OSError):
            return self.send(503, {"error": "请核对本机存储与文件权限"})
        self.send(200, result)


def serve(workspace, port=7731, codex=False):
    if not 0 <= port <= 65535:
        raise ValueError("端口超出范围")
    with ThreadPoolExecutor(max_workers=2) as pool:
        with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
            server.desk = Desk(workspace, codex=codex, submit=pool.submit)
            print(f"Johnny 已启动 http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
