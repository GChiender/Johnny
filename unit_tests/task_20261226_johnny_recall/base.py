import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from johnny import bridge
from johnny.desk import Desk
from johnny.workspace import Workspace


class Case(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.directory = Path(area.name).resolve()
        self.project = self.directory / "原项目"
        self.project.mkdir()
        self.store = self.directory / "store"
        self.now = 1_800_000_000
        self.w = self.reopen()
        self.desk = Desk(self.w)

    def reopen(self):
        return Workspace(self.project, self.store, clock=lambda: self.now)

    @property
    def m(self):
        memory = getattr(self.w, "memory", None)
        self.assertIsNotNone(memory, "重开项目后仍应能按时间召回有出处的事实")
        return memory

    def iso(self, shift=0):
        return datetime.fromtimestamp(self.now + shift, timezone.utc).isoformat()

    def put(self, title="腕部相机", text="同步误差 7 毫秒", source="标定记录 第 2 节", **extra):
        return self.m.put(title, text, source, **extra)

    def answer(
        self,
        goal="排查机械臂",
        text="腕部相机需要重新标定",
        evidence=("校验表第 3 行",),
        *,
        task=None,
        wait="",
    ):
        task = task or self.w.add(goal)["id"]
        return self.w.finish(
            task,
            self.w.start(task),
            dict(
                status="waiting" if wait else "done",
                answer=text,
                question=wait,
                evidence=list(evidence),
                reflection="none",
            ),
        )

    def context(self, task):
        return json.loads(bridge.context(self.w, task, local=True).splitlines()[-1])

    def post(self, op, **body):
        try:
            return self.desk.handle(op, body)
        except (ValueError, TypeError, KeyError) as exc:
            self.fail(f"应能执行 {op}。{exc}")
