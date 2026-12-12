"""独立集成验证。只访问临时项目和本机服务，不发出模型请求。"""
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from johnny import bridge
from johnny.catalog import Catalog
from johnny.desk import Desk, Handler
from johnny.workspace import Workspace


def multiprocess_check(work, state):
    w = Workspace(work, state)
    task = w.add("只有一个进程能领取")["id"]
    code = """
import sys
from johnny.workspace import Workspace
w=Workspace(*sys.argv[1:3])
try:
    w.start(sys.argv[3])
    print('claimed')
except ValueError:
    print('busy')
"""
    workers = [subprocess.Popen([sys.executable, "-B", "-c", code, str(work), str(state), task],
                                stdout=subprocess.PIPE) for _ in range(6)]
    replies = [p.communicate(timeout=20)[0].strip() for p in workers]
    assert all(p.returncode == 0 for p in workers)
    assert replies.count(b"claimed") == 1 and replies.count(b"busy") == 5
    assert w.get(task)["status"] == "running"
    print("6 个原生进程，领取 1 次，拒绝 5 次。领取进程退出后仍为未收回执。")


def http_check(work, state):
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.desk = Desk(Workspace(work, state))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = "http://127.0.0.1:" + str(server.server_port)
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def request(path, *, data=None, origin=base, expect=200):
            req = urllib.request.Request(base + path, data=data,
                                         headers={"Origin":origin, "Content-Type":"application/json"})
            try:
                with client.open(req, timeout=4) as r:
                    assert r.status == expect
                    return r.read()
            except urllib.error.HTTPError as exc:
                assert exc.code == expect, exc.code
        try:
            assert b"Johnny" in request("/")
            assert json.loads(request("/api/state"))["project"] == work.name
            request("/missing", expect=404)
            payload = json.dumps({"goal":"中文请求", "key":"http"}, ensure_ascii=False).encode()
            request("/api/add", data=payload, origin="https://example.org", expect=403)
            request("/api/add", data=b"[]", expect=400)
            request("/api/add", data=b"{", expect=400)
            assert server.desk.w.list() == []
            job = json.loads(request("/api/add", data=payload))
            assert job["goal"] == "中文请求" and job["status"] == "ready"
            request("/api/run", data=json.dumps({"id":job["id"]}).encode(), expect=400)
            print("本机 HTTP 通过。静态页、中文提交、错误输入、来源和未开启模型检查完成。")
            exercise_worker(server, request)
        finally:
            server.shutdown()
            thread.join(3)


def exercise_worker(server, request):
    """真实 HTTP、线程池和数据库，只有模型传输被固定 JSONL 回执替代。"""
    w = server.desk.w
    prompts = []
    pending = []
    release = threading.Event()
    entered = threading.Event()

    def post(action, **body):
        return json.loads(request("/api/" + action, data=json.dumps(body).encode()))

    def reply(project, prompt):
        assert project == w.project
        prompts.append(json.loads(prompt.splitlines()[-1]))
        entered.set()
        assert release.wait(6)
        first = len(prompts) == 1
        result = dict(status="waiting" if first else "done", answer="对照模拟试次",
                      question="选择哪组？" if first else "", evidence=["模拟数据第 1 行"],
                      reflection="weak-comparison")
        lines = ({"type":"item.completed", "item":{"type":"agent_message","text":json.dumps(result)}},
                 {"type":"turn.completed"})
        return bridge.parse("\n".join(json.dumps(row) for row in lines), 0)

    with patch.object(bridge, "invoke", reply), ThreadPoolExecutor(max_workers=2) as pool:
        def submit(fn):
            pending.append(pool.submit(fn))
        server.desk = Desk(w, codex=True, submit=submit)
        first = dict(goal="比较复现记录", key="case-1")
        try:
            job = post("ask", **first)
            assert entered.wait(3)
            task = job["id"]
            assert post("ask", **first)["id"] == task
            assert post("show", id=task)["status"] == "running" and len(pending) == 1
        finally:
            release.set()
        assert pending.pop().result(timeout=4)["status"] == "waiting"
        assert not w.lessons()
        assert post("reply", id=task, text="用分组 B")["status"] == "ready"
        assert len(prompts) == 1
        post("run", id=task)
        assert pending.pop().result(timeout=4)["status"] == "done"
        assert prompts[-1]["history"][-1]["text"] == "用分组 B"
        for i in (2,3,4):
            post("ask", goal=f"分组对照 {i}", key=f"case-{i}")
            assert pending.pop().result(timeout=4)["status"] == "done"
        assert not prompts[3]["notes"] and len(prompts[4]["notes"]) == 1
        assert len(prompts) == 5
        entry = w.lessons()[0]
        assert entry["count"] == 4
        post("forget", id=entry["id"])
        assert not w.lessons()
        print("模拟回执通过。重复请求只执行一次，追问续办成功，三项独立完成后启用检查，撤销成功。")


def discover(work, *, installed=False):
    """只调用 Codex 的技能发现协议，不创建对话，也不导出用户的其他技能。"""
    cli = bridge.executable()
    env = bridge.child_env(os.environ)
    catalog = Catalog()
    if not installed:
        fake = work / "test-home"
        fake.mkdir()
        env.update(HOME=str(fake), USERPROFILE=str(fake), CODEX_HOME=str(fake / ".codex"))
        (fake / ".codex").mkdir()
        catalog.install(work / ".agents" / "skills")
    child = subprocess.Popen([cli, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, cwd=work, env=env, text=True, encoding="utf-8")
    inbox = queue.Queue()
    def receive():
        for line in child.stdout:
            event = json.loads(line)
            if event.get("id") in (1,2) and "method" not in event:
                inbox.put(event)
    reader = threading.Thread(target=receive,daemon=True)
    reader.start()
    def send(method, params, key=None):
        req = {"method":method, "params":params}
        if key:
            req["id"] = key
        print(json.dumps(req), file=child.stdin, flush=True)
        if key:
            event = inbox.get(timeout=20)
            assert "result" in event, ("Codex 请求失败", method, event.get("error",{}).get("code"))
            return event["result"]
    try:
        send("initialize", {"clientInfo":{"name":"johnny_check","title":"Johnny","version":"1.0.0"}}, 1)
        send("initialized", {})
        result = send("skills/list", {"cwds":[str(work)], "forceReload":True}, 2)
        entries = [s for row in result["data"] for s in row["skills"] if s["name"] in catalog.routes]
        found = {s["name"] for s in entries if s.get("enabled",True)}
        assert set(catalog.routes) == found, ("尚未发现", sorted(set(catalog.routes)-found))
        print("Codex skills/list 可见且启用", len(found), "个 Johnny 技能。")
    finally:
        child.stdin.close()
        try:
            child.wait(5)
        except subprocess.TimeoutExpired:
            child.terminate()
            child.wait(5)
        reader.join(2)
        child.stdout.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for child in ("进程", "HTTP", "目录"):
            (base / child).mkdir()
        multiprocess_check(base / "进程", base / "jobs")
        http_check(base / "HTTP", base / "state")
        if "--codex" in sys.argv:
            discover(base / "目录", installed="--installed" in sys.argv)
