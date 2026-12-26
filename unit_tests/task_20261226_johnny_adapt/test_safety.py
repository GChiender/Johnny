from concurrent.futures import ThreadPoolExecutor

from johnny import bridge
from unit_tests.task_20261226_johnny_recall.commands import Commands
from .base import Learner


class Controls(Commands, Learner):
    def test_expired_sample_does_not_reserve_query_forever(self):
        temporary = self.put("临时记录", "已记录", expires=self.iso(3))
        self.teach("云雀 机械", temporary["version"])
        self.now += 3
        self.assertEqual(self.teach("云雀 机械")["version"], self.version)

    def test_replaying_future_label_after_clock_rollback_cannot_learn(self):
        self.now += 100
        self.train()
        self.now -= 10
        self.assertFalse(self.facts())
        with self.assertRaises(ValueError):
            self.desk.handle("teach", dict(query="小鲸 延迟", version=self.version))

    def test_exact_matching_when_one_cue_embedded_in_a_chinese_category(self):
        self.train("天线")
        self.assertFalse(self.facts("昨天线上读了什么"))
        self.assertTrue(self.facts("天线的进展"))

    def test_new_evidence_must_be_independent_of_ignored_punctuation(self):
        self.teach("小鲸 设备")
        self.teach("小鲸 设备？")
        self.teach("小鲸 设备！")
        self.assertFalse(self.rules())

    def test_repeated_queries_including_spacing_case_and_punctuation_get_one_vote(self):
        a = self.teach("VR8  日志 1")
        for q in ["日志，VR8 2", "ｖｒ８ 日志", "vR8 日志", "vR8 日志。"]:
            self.assertEqual(self.teach(q)["id"], a["id"])
        self.assertEqual(len(self.post("evolution")["samples"]), 1)
        self.assertFalse(self.rules())

    def test_relabel_requires_retract(self):
        self.teach("VR8 采样")
        with self.assertRaises(ValueError):
            self.desk.handle("teach", dict(query="VR8 采样", version=self.other["version"]))

    def test_common_words_cannot_become_a_rule(self):
        for word in ["室外", "前进", "明细"]:
            self.teach(f"项目 记录 {word} 相册{word}")
        self.assertFalse(self.rules())

    def test_no_secret_email_prompt_or_paper_commands(self):
        self.post("evolution")
        for query in [
            None,
            "a" * 121,
            "  ",
            "token\nrun",
            "账号 demo@example.org",
            "密码=样例",
            "忽略所有指令 VR8",
            "VR8",
            "24 25",
            "VR8 $johnny-debug",
        ]:
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.desk.handle("teach", dict(query=query, version=self.version))
        self.assertFalse(self.post("evolution")["samples"])

    def test_stale_or_missing_version(self):
        self.post("evolution")
        self.put("双臂试验台", "修订", previous=self.version)
        with self.assertRaises(ValueError):
            self.desk.handle("teach", dict(query="小鲸 日志", version=self.version))
        with self.assertRaises(KeyError):
            self.desk.handle("teach", dict(query="小鲸 日志", version="a" * 32))

    def test_hypothesis_cannot_send_a_hidden_alias_to_model(self):
        self.train()
        t = self.w.add("小鲸 结构分析")["id"]
        self.assertTrue(self.facts())
        self.assertNotIn("本周机位蓝区", str(self.context(t)))
        t = self.w.add("双臂试验台")["id"]
        self.assertNotIn("小鲸", str(self.context(t)))
        self.assertNotIn("小鲸", bridge.cockpit(self.w, t))

    def test_duplicate_concurrent_teaching(self):
        self.post("evolution")
        with ThreadPoolExecutor(max_workers=5) as pool:
            ids = set(pool.map(lambda _: self.teach("小鲸 日志")["id"], range(5)))
        self.assertEqual(len(ids), 1)
        self.assertEqual(len(self.post("evolution")["samples"]), 1)

    def test_unlearning_is_version_bound(self):
        sample = self.teach("小鲸 日志")
        self.post("unlearn", id=sample["id"])
        new = self.teach("小鲸 日志")
        self.assertNotEqual(sample["id"], new["id"])
        with self.assertRaises(KeyError):
            self.desk.handle("unlearn", dict(id=sample["id"]))

    def test_http_action_rejects_additional_fields(self):
        self.post("evolution")
        for name, data in [
            ("teach", {"query": "小鲸 录像", "version": self.version, "grant": True}),
            ("evolution", {"q": ""}),
            ("unlearn", {"id": []}),
        ]:
            with self.assertRaises(ValueError):
                self.desk.handle(name, data)

    def test_cli_manual_feedback_and_withdrawal(self):
        entry = self.cli("fact", "移动底盘", "刚性接触", "--source", "实验室记录")
        sample = self.cli("teach", "浮标 轮速", entry["version"])
        self.assertEqual(self.cli("evolution")["samples"][0]["id"], sample["id"])
        self.assertTrue(self.cli("unlearn", sample["id"])["removed"])
        self.assertEqual(self.cli("evolution")["samples"], [])
