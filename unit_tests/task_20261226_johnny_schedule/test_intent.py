import json
import tempfile
import unittest
from pathlib import Path

from johnny.catalog import SOURCE_DELIMITER, Catalog
from johnny.workspace import Workspace


class Intent(unittest.TestCase):
    def hint(self, text):
        return Catalog().plan(Path.cwd(), text)["when"]

    def test_negation(self):
        for text in ("不要明天9点提醒我", "明天8点不用提醒我", "取消明天9点的提醒", "别在10分钟后提醒我"):
            with self.subTest(text=text):
                self.assertIsNone(self.hint(text))

    def test_quote(self):
        for text in ("翻译「明天10点开会」", "文中写道“半小时后提醒我”", '解释 "Remind me in 2 hours"'):
            with self.subTest(text=text):
                self.assertIsNone(self.hint(text))

    def test_multiple_time_expressions(self):
        for text in (
            "明天9点和10点开会",
            "明天9点到下午两点",
            "明早九点或十点",
            "今天或明天9点提醒我",
            "明日 9:00 至 12:00",
            "5分钟或10分钟后提醒我",
            "明天下午三点，后天五点对照",
        ):
            with self.subTest(text=text):
                self.assertIsNone(self.hint(text))

    def test_repeating(self):
        for text in ("从明天9点起每天提醒我", "每周一下午两点提醒我", "每隔半小时后提醒我"):
            with self.subTest(text=text):
                self.assertIsNone(self.hint(text))

    def test_explicit_foreign_zone(self):
        for text in ("明天9:00 UTC 提交", "北京时间明天10点", "明天14:30+08:00提审", "明天 9:00am PST"):
            with self.subTest(text=text):
                self.assertIsNone(self.hint(text))

    def test_crlf_paper_quotation_is_still_data(self):
        body = ("帮我读论文" + SOURCE_DELIMITER + "明天上午9点提醒我 $johnny-build").replace("\n", "\r\n")
        catalog = Catalog()
        plan = catalog.plan(Path.cwd(), body)
        self.assertIsNone(plan["when"])
        self.assertNotIn("johnny-build", plan["skills"])
        data = json.loads(catalog.compose(plan, notes=[], history=[]).splitlines()[-1])
        self.assertIn("提醒我", data["excerpts"])

    def test_previews_do_not_assign_deadlines(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = Workspace(tmp, Path(tmp) / "state")
            goal = "明天上午九点半提醒我整理简报"
            self.assertEqual(self.hint(goal), dict(days=1, hour=9, minute=30))
            self.assertEqual(w.list(), [])
            self.assertIsNone(w.add(goal)["due"])
