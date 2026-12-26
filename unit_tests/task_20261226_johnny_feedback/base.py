import json
import tempfile
import unittest
from pathlib import Path

from johnny import bridge
from johnny.desk import Desk
from johnny.workspace import Workspace


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.store = self.project / "store"
        self.now = 1_800_000_000
        self.w = Workspace(self.project, self.store, clock=lambda: self.now)
        self.desk = Desk(self.w)

    def finish(self, goal="精读论文", reflection="none", *, task=None, wait=False):
        self.now += 1
        key = task or self.w.add(goal)["id"]
        self.w.finish(
            key,
            self.w.start(key),
            dict(
                status="waiting" if wait else "done",
                answer="本任务的合成回执",
                question="采用哪个方案？" if wait else "",
                evidence=["本任务的原始依据"],
                reflection=reflection,
            ),
        )
        return key

    def request(self, task, value):
        record = self.w.get(task)
        old = record.get("feedback") or {}
        return dict(
            id=task,
            receipt=old.get("receipt") if value == "clear" else record["version"],
            previous=old.get("revision"),
            value=value,
        )

    def post(self, action, **body):
        try:
            return self.desk.handle(action, body)
        except (ValueError, KeyError, TypeError) as exc:
            self.fail(f"合法的 {action} 请求未成功。{exc}")

    def rate(self, task, value="missing-source"):
        return self.post("feedback", **self.request(task, value))

    def active(self):
        return [n["topic"] for n in self.w.lessons() if n["active"]]

    def context(self, task):
        return json.loads(bridge.context(self.w, task, local=True).splitlines()[-1])
