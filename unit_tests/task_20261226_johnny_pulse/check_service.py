"""独立端到端复查。真实服务在当前进程内监听临时回环端口，退出后回收。"""

import json
import multiprocessing as mp
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from johnny import desk, tour
from johnny.workspace import Workspace


def wait_until(predicate, timeout=30):
    start = time.monotonic()
    while time.monotonic() < start + timeout:
        value = predicate()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError("未在预期时间内收到本机处理结果")


@contextmanager
def real_service(w):
    bound = []
    errors = []

    def server(*args):
        result = ThreadingHTTPServer(*args)
        bound.append(result)
        return result

    def run():
        try:
            desk.serve(w, port=0)
        except Exception as exc:
            errors.append(type(exc).__name__)

    # 保存真实服务对象用于从另一线程有序关停，不替换请求处理器或检查逻辑。
    with patch.object(desk, "ThreadingHTTPServer", server):
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        wait_until(lambda: errors or (bound and hasattr(bound[0], "desk")))
        assert not errors, errors
        try:
            yield f"http://127.0.0.1:{bound[0].server_port}"
        finally:
            bound[0].shutdown()
            thread.join(timeout=15)
            assert not errors and not thread.is_alive()
    assert all(t.name != "Johnny-Pulse" for t in threading.enumerate())


def request(base, op, body=None, status=200, origin=None):
    data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf8")
    req = urllib.request.Request(
        base + "/api/" + op, data, {"Origin": origin or base, "Content-Type": "application/json"}
    )
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with client.open(req, timeout=10) as res:
            assert res.status == status, (op, res.status)
            return json.load(res)
    except urllib.error.HTTPError as exc:
        with exc:
            assert exc.code == status, (op, exc.code, exc.read()[:90])


def worker(project, root, queue, event):
    w = Workspace(project, root)
    queue.put("ready")
    if not event.wait(45):
        raise RuntimeError
    queue.put(w.pulse.tick())


def process_test(w):
    context = mp.get_context("spawn")
    queue, event = context.Queue(), context.Event()
    processes = [
        context.Process(target=worker, args=(w.project, w.path.parent, queue, event)) for _ in range(4)
    ]
    try:
        for proc in processes:
            proc.start()
        for _ in processes:
            assert queue.get(timeout=45) == "ready"
        event.set()
        results = [queue.get(timeout=45) for _ in processes]
        for proc in processes:
            proc.join(timeout=15)
            assert proc.exitcode == 0
        assert sum(r["processed"] for r in results) == 1
        assert sum(r["scanned"] for r in results) == 1
        assert len(w.pulse.feed()["items"]) == 1
    finally:
        event.set()
        for proc in processes:
            if proc.is_alive():
                proc.terminate()
                proc.join(timeout=10)
        queue.close()
        queue.join_thread()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "个人助手"
        work.mkdir()
        state = Path(tmp) / "库"
        w = Workspace(work, state)
        item = w.trials.observe(tour.example())
        process_test(w)
        assert w.trials.get(item["id"])["status"] == "supported"
        print("四个独立进程竞争，一条观测只结算一次。")
        w.library.add("讨论记录", "待核实：工位号？")
        with real_service(w) as base:

            def question(state):
                return [
                    r for r in w.pulse.feed()["items"] if r["category"] == "question" and r["status"] == state
                ]

            # 只读库等待，没有浏览器请求，没有主动调用 tick。
            assert wait_until(lambda: question("open"))
            other = Workspace(work, state)
            other.memory.put("工位号", "G-4", "示例记录")
            answer = wait_until(lambda: question("fact"))[0]
            assert "G-4" in answer["summary"]
            print("没有网页请求时，服务发现待核问题并在另一客户端补录事实后完成回访。")

            def req(op, **kwargs):
                return request(base, op, kwargs)

            assert req("pulse")["unread"] >= 1
            request(base, "think", {}, 403, "https://invalid.example")
            request(base, "think", {"command": "shell"}, 400)
            request(base, "keep", b'{"title":"A","title":"B","text":"C"}', 400)
            request(base, "probe", b'{"dataset":NaN}', 400)
            request(base, "study", {"id": []}, 400)
            request(base, "pulse-control", dict(epoch="1" * 32, paused=True), 400)
            before = req("pulse")
            assert req("pulse-control", epoch=before["epoch"], paused=True)["paused"]
            req("keep", title="仪表", text="耗时 = 250 ms")
            req("keep", title="约定", text="耗时 <= 150 ms")
            assert req("think") == dict(scanned=False, processed=0)
        assert Workspace(work, state).pulse.summary()["paused"]
        with real_service(Workspace(work, state)) as base:
            frozen = request(base, "pulse", {})
            assert frozen["paused"] and not frozen["items"]
            request(base, "pulse-control", dict(epoch=frozen["epoch"], paused=False))
            alert = wait_until(lambda: [x for x in w.pulse.feed()["items"] if x["status"] == "breach"])[0]
            assert alert["calculation"]["gap"] == "100"
            request(base, "react", dict(version=alert["version"], action="read"))
            doc = request(base, "library", {})["items"][0]
            request(base, "remove-source", dict(version=doc["version"]))
            request(base, "finding-draft", dict(version=alert["version"]), 400)
            assert not w.list()
        with w.conn() as db:
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
        print("真实回环 HTTP、跨重启暂停、来源校验、旧草稿失效、关停和数据库完整性通过。")


if __name__ == "__main__":
    main()
