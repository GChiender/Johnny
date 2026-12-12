import json
import tempfile
import unittest
from pathlib import Path

from johnny import lab
from johnny.desk import Desk
from johnny.workspace import Workspace


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Desk(Workspace(Path.cwd(), tmp.name))

    def draft(self, name, data):
        try:
            return self.d.handle("draft", {"skill": name, "input": json.dumps(data)})["goal"]
        except ValueError as exc:
            self.fail(f"应该能从合法输入生成复核草稿，收到 {exc}")

    def test_all_demos_can_be_previewed_without_saving(self):
        for name in lab.TOOLS:
            with self.subTest(name=name):
                goal = self.draft(name, lab.sample(name))
                self.assertIn("样例", goal)
                self.assertLessEqual(len(goal), 1200)
                self.assertEqual(self.d.handle("plan", {"goal": goal})["skills"][1], "johnny-" + name)
        self.assertFalse(self.d.state()["jobs"])

    def test_include_measured_summary_not_raw_input(self):
        obj = {"cases":["内部代号"], "k":1, "trials":[]}
        goal = self.draft("agent-eval", obj)
        self.assertNotIn("内部代号", goal)
        self.assertIn("数据不足", goal)
        self.assertIn("未独立验证", goal)

    def test_recalculate_edited_result(self):
        obj = lab.sample("agent-eval")
        original = self.draft("agent-eval", obj)
        obj["k"] = 1
        edited = self.draft("agent-eval", obj)
        self.assertIn("83.3%", original)
        self.assertIn("50.0%", edited)
        self.assertNotIn("83.3%", edited)

    def test_robot_handoff_is_simulation_only(self):
        for name in ("robot-agent", "sim2real","ros2-audit"):
            self.assertIn("仅离线", self.draft(name, lab.sample(name)))

    def test_reject_unverified_results_and_invalid_inputs(self):
        for data in [{"skill":"agent-eval", "input":"{}", "result":"all pass"},
                     {"skill":"agent-eval", "input":"{}"}, {"skill":"../outside", "input":"{}"}]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.d.handle("draft", data)
