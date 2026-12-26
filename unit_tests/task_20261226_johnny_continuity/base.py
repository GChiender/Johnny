import json
import tempfile
import unittest
from pathlib import Path

from johnny import bridge
from johnny.desk import Desk
from johnny.workspace import Workspace


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "实验"
        self.project.mkdir()
        self.store = self.root / "storage"
        self.now = 1_800_000_000
        self.w = self.reopen()
        self.d = Desk(self.w)

    def reopen(self):
        return Workspace(self.project, self.store, clock=lambda: self.now)

    def save(self, goal="研读论文", **kw):
        self.now += 1
        return self.w.add(goal, **kw)["id"]

    def settle(self, key, answer="本轮核对", evidence=("原文第 7 页",), wait=False, reflection="none"):
        self.now += 1
        report = dict(
            answer=answer,
            evidence=list(evidence),
            question="用哪组数据？" if wait else "",
            status="waiting" if wait else "done",
            reflection=reflection,
        )
        return self.w.finish(key, self.w.start(key), report)

    def context(self, key, local=True):
        return json.loads(bridge.context(self.w, key, local=local).splitlines()[-1])

    def action(self, name, **kwargs):
        try:
            return self.d.handle(name, kwargs)
        except (ValueError, TypeError) as exc:
            self.fail(f"有效操作 {name} 应成功。{exc}")
