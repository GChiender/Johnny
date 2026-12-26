"""从旧结构恢复，真实多进程改期和本机 HTTP。只用临时目录和合成数据。"""

import json
import multiprocessing
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from johnny.desk import Desk, Handler
from johnny.workspace import Workspace


def update(root, store, key, version, day, queue, start):
    w = Workspace(root, store)
    queue.put("ready")
    if not start.wait(45):
        raise RuntimeError("并发测试等待超时")
    try:
        w.schedule(key, f"2031-01-{day:02d}T08:00+08:00", version)
        queue.put("changed")
    except ValueError as exc:
        if "已更新" not in str(exc):
            raise
        queue.put("stale")


def race(w, key, version):
    ctx = multiprocessing.get_context("spawn")
    queue = ctx.Queue()
    start = ctx.Event()
    procs = [
        ctx.Process(target=update, args=(w.project, w.path.parent, key, version, day, queue, start))
        for day in range(1, 7)
    ]
    try:
        for p in procs:
            p.start()
        assert [queue.get(timeout=45) for _ in procs] == ["ready"] * 6
        start.set()
        results = [queue.get(timeout=45) for _ in procs]
        for p in procs:
            p.join(15)
            assert p.exitcode == 0
        assert sorted(results) == ["changed"] + ["stale"] * 5, results
    finally:
        start.set()
        for p in procs:
            if p.is_alive():
                p.terminate()
                p.join(5)
        queue.close()
        queue.join_thread()


def http(w, key, version, due):
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.desk = Desk(w)
        base = f"http://127.0.0.1:{server.server_port}"
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def post(path, expect=200, **payload):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                base + "/api/" + path,
                data=data,
                headers={"Origin": base, "Content-Type": "application/json"},
            )
            try:
                with local.open(req, timeout=10) as res:
                    assert res.status == expect
                    return json.loads(res.read())
            except urllib.error.HTTPError as err:
                with err:
                    assert err.code == expect
                    return json.loads(err.read())

        try:
            stale = post("schedule", 400, id=key, due=None, version=version)
            assert "已更新" in stale["error"]
            post("schedule", 400, id=key, due=None)
            assert post("show", id=key)["due"] == due
            post("remember", topic="输出", text="只在精读展示", skill="johnny-paper-reader")
            assert post("find", query="只在精读展示")["total"] == 0
            post("reply", id=key, text="改成 ROS 2 诊断")
            hit = post("find", query="第七页 ROS")["items"][0]
            assert hit["id"] == key and "依据" in hit["reason"]
            assert post("plan", goal="继续上次的第七页")["focus"]["jobs"][0]["id"] == key
            assert post("add", goal="精读论文", key="legacy")["due"] == due
            post("add", 400, goal="不同任务", key="legacy")
            assert len(w.list()) == 1
            w.finish(
                key,
                w.start(key),
                dict(
                    status="done",
                    answer="对照已完成",
                    reflection="none",
                    question="",
                    evidence=["第二轮回执"],
                ),
            )
            export = post("journal", id=key)["markdown"]
            assert export.index("第七页") < export.index("ROS") < export.index("第二轮回执")
            assert "只在精读展示" not in export
            with local.open(base + "/api/state", timeout=10) as res:
                card = json.loads(res.read())["jobs"][0]
                assert "第七页" not in str(card) and card["status"] == "done"
        finally:
            server.shutdown()
            thread.join(timeout=5)


def check(root):
    store = root / "local"
    w = Workspace(root, store)
    key = w.add("精读论文", key="legacy")["id"]
    w.finish(
        key,
        w.start(key),
        dict(
            status="waiting",
            answer="找到统计表",
            question="补哪些对照？",
            reflection="none",
            evidence=["第七页附表"],
        ),
    )
    # 仅在临时数据库模拟 v0.1 的两张表缺失，回执当时只存在 jobs 上。
    with w.conn(True) as db:
        db.execute("DROP TABLE event_sources")
        db.execute("DROP TABLE submissions")
    w = Workspace(root, store)
    before = w.get(key)
    assert before["events"][-1]["evidence"] == ["第七页附表"]
    race(w, key, before["version"])
    after = w.get(key)
    assert sum(e["kind"] == "schedule" for e in after["events"]) == 1
    http(w, key, before["version"], after["due"])
    w = Workspace(root, store)
    assert [e["evidence"][0] for e in w.get(key)["events"] if e["evidence"]] == ["第七页附表", "第二轮回执"]
    with w.conn() as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    print("旧版记录恢复、六进程并发改期（1 成功、5 拒绝）、HTTP 检索续办和重开后双轮证据通过。")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
