import json
from unittest.mock import patch

from unit_tests.task_20261226_johnny_discovery.base import cell, sample
from unit_tests.task_20261226_johnny_recall.commands import Commands

from .base import Case


class Console(Commands, Case):
    def file(self, data, name="review.json"):
        p = self.directory / name
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        p.write_text(text, encoding="utf-8")
        return str(p)

    def test_cli_research_with_explicit_document_update(self):
        item = self.cli("keep", self.file("抓取耗时 = 63 ms", "实测.txt"))
        self.cli("keep", self.file("抓取耗时 <= 50 ms", "限额.md"))
        self.assertEqual(len(self.cli("library")["items"]), 2)
        self.assertEqual(self.cli("discover")["items"][0]["status"], "breach")
        self.assertEqual(self.cli("investigate", "抓取耗时")["calculation"]["gap"], "13")
        changed = self.cli("keep", self.file("抓取耗时 = 48 ms", "实测.txt"), "--previous", item["version"])
        self.assertEqual(self.cli("discover")["items"][0]["status"], "met")
        self.cli("remove-source", changed["version"])
        self.assertFalse(self.cli("discover")["items"])

    def test_cli_follow_pause_step_and_stop(self):
        topic = self.cli("follow", "复现速度")
        self.cli("pulse", "pause")
        self.assertFalse(self.cli("think")["scanned"])
        self.assertTrue(self.cli("pulse")["paused"])
        self.cli("pulse", "resume")
        self.assertTrue(self.cli("think")["scanned"])
        (row,) = self.cli("pulse")["items"]
        self.cli("react", row["version"], "mute")
        self.assertFalse(self.cli("pulse")["items"])
        self.assertTrue(self.cli("pulse", "--hidden")["items"])
        self.cli("unfollow", topic["id"])
        self.cli("think")
        self.assertFalse(self.cli("pulse", "--hidden")["items"])

    def test_cli_draft_unchanged_until_review(self):
        self.cli("follow", "试验台")
        self.cli("fact", "试验台", "甲", "--source", "记录")
        self.cli("think")
        (item,) = self.cli("pulse")["items"]
        self.assertIn("试验台", self.cli("finding-draft", item["version"])["goal"])
        self.assertEqual(self.w.list(), [])

    def test_cli_offline_probe_without_storing(self):
        result = self.cli("probe", self.file(sample()))
        self.assertEqual(result["status"], "supported")
        self.assertEqual(self.cli("studies")["items"], [])

    def test_cli_offline_adoption_and_revocation(self):
        item = self.cli("observe", self.file(sample()))
        self.cli("think")
        study = self.cli("study", item["id"])
        self.assertEqual(study["status"], "supported")
        replay = self.cli("replay", item["id"], study["version"], self.file({"光照": "逆光"}))
        self.assertEqual(replay["option"], "变体")
        self.cli("extend", item["id"], study["version"], self.file([cell(90, stage="test", new=2)]))
        self.cli("think")
        latest = self.cli("study", item["id"])
        self.assertEqual(latest["status"], "revoked")
        self.assertTrue(self.cli("remove-study", item["id"], latest["version"])["removed"])

    def test_reject_broken_duplicate_or_nonfinite_json(self):
        for data in ("[", '{"k":1,"k":2}', '{"score":NaN}', "[" * 3000 + "]" * 3000):
            msg = self.cli("observe", self.file(data), ok=False)
            self.assertIn("JSON", msg)
        self.assertFalse(self.cli("studies")["items"])

    def test_file_input_limits_and_protected_path(self):
        for filename in ("secret_data.json", "credentials.json", "sample.csv", "auth.json"):
            self.assertIn("观测", self.cli("observe", self.file(sample(), filename), ok=False))
        self.assertIn("大小", self.cli("probe", self.file(" " * 3_145_729), ok=False))

    def test_tour_never_touches_active_project_or_subscription(self):
        initial = self.w.pulse.summary()
        with patch("subprocess.run", side_effect=AssertionError("unexpected model")):
            result = self.cli("tour")
        self.assertTrue(result["synthetic"])
        self.assertEqual(result["research"], ["unconfirmed", "supported", "revoked"])
        self.assertEqual(result["revisit"], ["open", "fact"])
        self.assertEqual(result["learning"], ["trial", "active", "conflict"])
        self.assertEqual(initial, self.w.pulse.summary())
        self.assertFalse(self.w.list())
        self.assertFalse(self.w.trials.studies()["items"])

    def test_example_is_available_as_read_only_http_and_cli_input(self):
        data = self.post("observation-sample")
        self.assertEqual(self.post("probe", dataset=data)["status"], "supported")
        self.assertEqual(self.cli("observation-sample"), data)
        self.assertEqual(self.w.trials.studies()["total"], 0)
