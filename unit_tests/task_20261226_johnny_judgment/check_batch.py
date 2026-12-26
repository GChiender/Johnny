"""按相同快照交叉核对批量和逐个回查结果。耗时只作本机描述，不作为验收阈值。"""

import json
import statistics
import tempfile
import time
from pathlib import Path

from johnny import recall
from johnny.workspace import Workspace


def check():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        w = Workspace(root, root / "store")
        tasks = []
        for i in range(180):
            key = w.add(f"整理编号 DYN-{1000 + i} 的同步日志")["id"]
            receipt = dict(
                status="done",
                question="",
                reflection="none",
                answer=(
                    "同一批测量按日志时间排序，先核对版本再检查环境变化。" * 34
                    + f"承载记录 DYN-{1000 + i}。本次测量涉及编号 CAM-{i % 5} ，第 {i} 次项目复查。"
                ),
                evidence=[f"复查记录第 {i + 1} 行"],
            )
            w.finish(key, w.start(key), receipt)
            tasks.append(key)
        now = time.time()
        requests = [(f"DYN-{1000 + 13 * i}", None) for i in range(12)] + [
            (f"CAM-{i % 5} 日志 {i}", tasks[i]) for i in range(16)
        ]
        with w.conn() as db:

            def individual():
                return {(q, e): recall.top(recall.episodes(db, now, q, e), 2) for q, e in requests}

            def combined():
                return recall.batch(db, now, requests)

            expected = individual()
            assert combined() == expected and all(expected.values())
            elapsed = {"individual": [], "combined": []}
            for seq in range(5):
                order = (individual, combined) if seq % 2 == 0 else (combined, individual)
                for fn in order:
                    start = time.perf_counter()
                    result = fn()
                    elapsed[fn.__name__].append(round((time.perf_counter() - start) * 1000, 2))
                    assert result == expected
        medians = {k: statistics.median(v) for k, v in elapsed.items()}
        print(
            json.dumps(
                dict(
                    receipts=len(tasks), questions=len(requests), same=True, run_ms=elapsed, median_ms=medians
                )
            )
        )


if __name__ == "__main__":
    check()
