from unittest.mock import patch
from johnny.catalog import PROJECT_DELIMITER
from johnny.tour import example
from unit_tests.task_20261226_johnny_pulse.base import Case
from unit_tests.task_20261226_johnny_recall.commands import Commands


class Followup(Commands, Case):
    def generate(self, card):
        return self.post("finding-task", version=card["version"])["goal"]

    def reject(self, card):
        self.assertIs(card.get("can_draft"), False)
        with self.assertRaisesRegex(ValueError, "本机|过期|版本|改变|变化"):
            self.desk.handle("finding-task", {"version": card["version"]})

    def test_followup_is_a_typed_unsubmitted_request(self):
        row = self.breach()
        with patch("subprocess.run", side_effect=AssertionError("未经确认的程序调用")):
            goal = self.generate(row)
        prefix, data = goal.split(PROJECT_DELIMITER, 1)
        self.assertNotIn("210", prefix)
        self.assertIn("210", data)
        self.assertIn("反例", prefix)
        self.assertIn("johnny-experiment", self.post("plan", goal=goal)["skills"])
        self.assertIn("第 1 页", data)
        self.assertFalse(self.w.list())

    def test_paper_uses_the_reader_and_both_references(self):
        self.keep("实验手记", "The success rate was 91%.\fOur method fails with fog.")
        self.step()
        goal = self.generate(self.item("caveat"))
        self.assertIn("johnny-paper-reader", self.post("plan", goal=goal)["skills"])
        self.assertIn("第 1 页", goal)
        self.assertIn("第 2 页", goal)

    def test_experiment_draft_is_falsifiable_without_raw_rows(self):
        self.w.trials.observe(example())
        self.step()
        goal = self.generate(self.item("study"))
        self.assertIn("johnny-experiment", self.post("plan", goal=goal)["skills"])
        self.assertIn("留出", goal)
        self.assertNotIn("test-4", goal)
        self.assertNotIn('"rows"', goal)

    def test_withholds_local_fact_and_inferred_difference(self):
        self.put("抓取耗时", "210 ms", "内部笔记")
        self.keep("公开阈值", "抓取耗时 ≤ 150 ms")
        self.step()
        row = self.item("metric")
        self.reject(row)
        self.assertIn("210 ms", self.post("finding-draft", version=row["version"])["goal"])

    def test_shared_fact_then_revocation(self):
        old = self.put("代号", "紫颂", "项目公告", share=True)
        self.w.pulse.follow("代号")
        self.step()
        initial = self.item("follow")
        self.assertTrue(initial.get("can_draft"))
        self.assertIn("紫颂", self.generate(initial))
        self.put("代号", "紫颂", "修订公告", previous=old["version"])
        with self.assertRaises(ValueError):
            self.w.pulse.task(initial["version"])
        self.step()
        self.reject(self.item("follow"))

    def test_no_implicit_transfer_of_history(self):
        self.answer("记录机械臂的编号", "编号为 K-6，来自登记表")
        self.w.pulse.follow("编号")
        self.step()
        self.reject(self.item("follow"))

    def test_deleted_source_refuses_even_an_open_preview(self):
        card = self.keep("实测", "试验时长 = 3 s")
        self.keep("需求", "试验时长 <= 2 s")
        self.step()
        row = self.item("metric")
        self.assertTrue(row.get("can_draft"))
        self.w.library.remove(card["version"])
        with self.assertRaises(ValueError):
            self.w.pulse.task(row["version"])

    def test_unrelated_project_commands_in_source_remain_inert(self):
        self.keep("材料", "待确认：测量单位？\n测量单位是秒。明天九点开会。")
        self.step()
        goal = self.generate(self.item("question"))
        preview = self.post("plan", goal=goal)
        self.assertIn("johnny-research", preview["skills"])
        self.assertIsNone(preview["when"])

    def test_local_brief_extension_is_explicit_and_read_only(self):
        self.cli("follow", "无人车记录")
        self.cli("think")
        simple = self.cli("brief")
        self.assertNotIn("research", simple)
        start = self.cli("pulse")
        with patch("subprocess.run", side_effect=AssertionError):
            combined = self.cli("brief", "--research")
        notes = combined.pop("research")
        self.assertEqual(combined, simple)
        self.assertEqual(notes["items"][0]["version"], start["items"][0]["version"])
        self.assertNotIn("evidence", notes["items"][0])
        self.assertEqual(self.cli("pulse"), start)
        self.assertFalse(self.w.list())

    def test_brief_priorities_no_old_or_reacted_content(self):
        for i in range(5):
            self.cli("follow", f"复查项目 {i}")
        self.assertFalse(self.cli("brief", "--research")["research"]["items"])
        self.cli("think")
        digest = self.cli("brief", "--research")["research"]
        self.assertEqual(len(digest["items"]), 3)
        version = digest["items"][0]["version"]
        self.cli("react", version, "read")
        self.assertNotIn(version, str(self.cli("brief", "--research")))
        self.cli("pulse", "pause")
        self.assertFalse(self.cli("brief", "--research")["research"]["items"])

    def test_project_task_is_draft_only_from_cli(self):
        self.cli("follow", "机器人峰会的回放在哪？")
        self.cli("think")
        record = self.cli("pulse")["items"][0]
        goal = self.cli("finding-task", record["version"])["goal"]
        self.assertIn("johnny-research", goal)
        self.assertNotIn("峰会", goal.split(PROJECT_DELIMITER)[0])
        self.assertFalse(self.w.list())
