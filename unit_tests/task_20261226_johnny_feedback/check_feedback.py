"""临时项目中，通过回环 HTTP 检查评价、降级、来源和本地执行上下文。"""

import json
import tempfile
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path

from johnny import bridge
from johnny.desk import Desk, Handler
from johnny.protocol import CHECKS
from johnny.workspace import Workspace


def check(root):
    w = Workspace(root, root / "local")
    jobs = []
    for i in range(3):
        job = w.add(f"合成任务 {i}")["id"]
        jobs.append(job)
        w.finish(
            job,
            w.start(job),
            dict(
                status="done",
                answer="仅作测试的回答",
                reflection="none" if i == 2 else "missing-source",
                question="",
                evidence=["模拟来源"],
            ),
        )
    key = jobs[-1]
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.desk = Desk(w)
        base = f"http://127.0.0.1:{server.server_port}"
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()

        def post(action, **data):
            req = urllib.request.Request(
                base + "/api/" + action,
                data=json.dumps(data).encode(),
                headers={"Origin": base, "Content-Type": "application/json"},
            )
            client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                with client.open(req, timeout=10) as res:
                    return json.loads(res.read())
            except urllib.error.HTTPError as exc:
                with exc:
                    if exc.code != 400:
                        raise
                    return json.loads(exc.read())

        try:
            assert post("plan", goal="整理论文")["memory"] == []
            receipt = post("show", id=key)["version"]
            sync = threading.Barrier(2)

            def compete(_):
                sync.wait(timeout=10)
                return post("feedback", id=key, value="missing-source", receipt=receipt, previous=None)

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(compete, range(2)))
            assert sum("feedback" in r for r in results) == 1
            assert sum("更新" in r.get("error", "") for r in results) == 1
            (lesson,) = w.lessons()
            assert lesson["active"] and lesson["by_user"] == 1 and lesson["count"] == 3
            rows = post("signals", id=lesson["id"])["items"]
            assert {r["id"] for r in rows} == set(jobs)
            assert sum(r["origin"] == "user" for r in rows) == 1
            assert "模拟来源" not in str(rows)
            other = post("add", key="new", goal="审查下一份研究简报")["id"]
            planned = post("show", id=other)["memory"]
            assert planned == [CHECKS["missing-source"]]
            message = json.loads(bridge.context(w, other, local=True).splitlines()[-1])
            assert message["notes"] == planned and not message["history"]
            assert "合成任务" not in str(message)
            review = post("show", id=key)["feedback"]
            assert post(
                "feedback", id=key, receipt=receipt, value="clear", previous=review["revision"]
            ) == {"feedback": None}
            assert post("show", id=other)["memory"] == []
            assert Workspace(root, root / "local").lessons()[0]["count"] == 2
            print("两个 HTTP 客户端同时评价，1 次接受，1 次拒绝。3 项启用、来源复核和撤回后降至 2 项通过。")
        finally:
            server.shutdown()
            worker.join(5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
