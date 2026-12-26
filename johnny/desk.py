"""单机、单项目界面。页面只能发送预定义操作，不能指定目录、执行命令或权限。"""
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import bridge, discovery, lab, reading, reader_io, tour

WEB = Path(__file__).with_name("web")
STATIC = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/insights.js": ("insights.js", "text/javascript"),
    "/studio.js": ("studio.js", "text/javascript"),
    "/facts.js": ("facts.js", "text/javascript"),
    "/trials.js": ("trials.js", "text/javascript"),
    "/studio.css": ("studio.css", "text/css"),
    "/clock.js": ("clock.js", "text/javascript"),
    "/reading.js": ("reading.js", "text/javascript"),
    "/reading.css": ("reading.css", "text/css"),
    "/app.css": ("app.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
FIELDS = {
    "probe-text": {"text"},
    "observe-text": {"text"},
    "extend-text": {"id","version","text"},
    "observation-sample": set(),
    "probe": {"dataset"},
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

LOCAL = {
    "pulse": ("pulse", "feed", set(), {"hidden"}),
    "think": ("pulse", "tick", set(), set()),
    "pulse-control": ("pulse", "control", {"paused", "epoch"}, set()),
    "react": ("pulse", "react", {"version", "action"}, set()),
    "finding-draft": ("pulse", "draft", {"version"}, set()),
    "finding-task": ("pulse", "task", {"version"}, set()),
    "follow": ("pulse", "follow", {"query"}, set()),
    "unfollow": ("pulse", "unfollow", {"id"}, set()),
    "keep": ("library", "add", {"title", "text"}, {"previous"}),
    "library": ("library", "list", set(), set()),
    "remove-source": ("library", "remove", {"version"}, set()),
    "discover": ("library", "scan", set(), set()),
    "investigate": ("library", "ask", {"query"}, set()),
    "observe": ("trials", "observe", {"dataset"}, set()),
    "extend": ("trials", "extend", {"id","version","rows"}, set()),
    "studies": ("trials", "studies", set(), {"offset"}),
    "study": ("trials", "get", {"id"}, set()),
    "remove-study": ("trials", "remove", {"id","version"}, set()),
    "replay": ("trials", "replay", {"id","version","factors"}, set()),
    "teach": ("adapt", "teach", {"query", "version"}, set()),
    "unlearn": ("adapt", "undo", {"id"}, set()),
    "evolution": ("adapt", "report", set(), set()),
    "fact": ("memory", "put", {"title", "text", "source"}, {"aliases", "expires", "share", "previous"}),
    "recall": ("memory", "search", {"query"}, {"at", "limit"}),
    "shelf": ("memory", "registry", set(), {"offset"}),
    "versions": ("memory", "history", {"version"}, set()),
    "erase-fact": ("memory", "erase", {"version"}, set()),
}


class Desk:
    def __init__(self, workspace, *, codex=False, submit=None):
        self.w = workspace
        self.demo = getattr(workspace, "demo", None)
        self.codex = codex and self.demo is None
        self.submit = submit
        self.w.recover()

    def state(self):
        routes = {name: {"title": item["title"], "step": item["step"]}
                  for name, item in self.w.catalog.routes.items()}
        return {
            "project": self.w.project.name or "项目",
            **({"demo": self.demo} if self.demo else {}),
            "codex": self.codex,
            "skills": routes,
            "tools": lab.TOOLS,
            "pdf": reader_io.pdf_available(),
            "jobs": self.w.cards(),
            "lessons": self.w.lessons(),
            "pulse": self.w.pulse.summary(),
        }

    def handle(self, action, data):
        if action in LOCAL and isinstance(data, dict):
            group, name, required, options = LOCAL[action]
            if not required <= data.keys() or data.keys() - required - options:
                raise ValueError("请核对请求字段")
            return getattr(getattr(self.w, group), name)(**data)
        if action not in FIELDS or not isinstance(data, dict):
            raise ValueError("不支持的操作")
        fields = FIELDS[action]
        if action in ("probe-text", "observe-text", "extend-text"):
            if data.keys() != fields or not isinstance(data["text"],str):
                raise ValueError("请核对观测输入")
            try:
                decoded = discovery.decode(data["text"])
            except (json.JSONDecodeError, RecursionError) as exc:
                raise ValueError("请检查 JSON 格式和嵌套层级") from exc
            if action == "probe-text":
                return discovery.probe(decoded)
            if action == "observe-text":
                return self.w.trials.observe(decoded)
            return self.w.trials.extend(data["id"],data["version"],decoded)
        if action == "probe":
            if data.keys() != fields:
                raise ValueError("请提供配对观测")
            return discovery.probe(data["dataset"])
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
        if action == "observation-sample":
            return tour.example()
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
            found = w.memory.search(plan["goal"], limit=3)
            if found["facts"] or found["episodes"]:
                plan["recall"] = found
            focus = w.focus(plan["goal"])
            if focus:
                plan["focus"] = focus
            return plan
        if action == "add":
            return w.add(data["goal"], key=data["key"], due=data.get("due"))
        if action == "remember":
            return w.remember(data["topic"], data["text"])
        if action in ("run","ask"):
            if self.demo:
                raise ValueError("体验项目不支持订阅调用。")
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
        if path in ("/api/reading", "/api/reading-draft", "/api/probe", "/api/observe", "/api/extend",
                    "/api/keep", "/api/observe-text", "/api/probe-text", "/api/extend-text")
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
            req = discovery.decode(raw.decode("utf-8"))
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
                with workspace.pulse.running():
                    server.serve_forever()
            except KeyboardInterrupt:
                pass
