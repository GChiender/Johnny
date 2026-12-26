import json
import tempfile
import unittest
from pathlib import Path
from johnny.catalog import Catalog, ASSIST, LEARN, PROJECT_DELIMITER


class Transfer(unittest.TestCase):
    def setUp(self):
        context = tempfile.TemporaryDirectory()
        self.addCleanup(context.cleanup)
        self.project = Path(context.name)
        self.c = Catalog()

    def route(self, query):
        return self.c.plan(self.project, query)["skills"]

    def test_no_preassigned_topic(self):
        self.assertIn("johnny-research", self.route("从现有笔记自主选题，找出可能推翻结论的新证据"))
        self.assertIn("johnny-research", self.route("Discover open questions in the lab notebook"))

    def test_assistant_finds_the_common_blocker(self):
        instructions = self.c.compose(self.c.plan(self.project, "今天先做什么？"), notes=[], history=[])
        self.assertIn("重复障碍", instructions)
        self.assertIn("有效期", instructions)

    def test_automatic_learning_requires_an_unused_case(self):
        plan = self.c.plan(self.project, "帮我记住项目里的简称")
        prompt = self.c.compose(plan, notes=[], history=[])
        self.assertIn("候选简称", prompt)
        self.assertIn("新语境", prompt)
        self.assertIn("停用", prompt)
        self.assertEqual(plan["skills"], [ASSIST, LEARN])

    def test_comparison_and_unprompted_paper_limits(self):
        self.assertIn("johnny-paper-reader", self.route("把论文局限和正文结果核对一下"))
        self.assertIn("johnny-experiment", self.route("检查配对观测，找出失效条件"))

    def test_daily_study_and_negative_intent(self):
        self.assertIn("johnny-brief", self.route("给我今日研究动态"))
        self.assertNotIn("johnny-brief", self.route("不要今日研究动态，只查一个数字"))
        self.assertNotIn("johnny-experiment", self.route("先读论文，不要配对观测"))

    def test_robot_intent_replay_and_ordinary_log(self):
        self.assertIn("johnny-robot-agent", self.route("用机器人遥测记录做离线分析"))
        self.assertNotIn("johnny-robot-agent", self.route("重放个人检索测试的日志"))

    def test_eval_intent_does_not_promote_fake_data(self):
        self.assertIn("johnny-agent-eval", self.route("检查长期记忆评测的独立样本"))
        self.assertIn("johnny-agent-eval", self.route("agent memory evaluation"))
        self.assertNotIn("johnny-agent-eval", self.route("用自己的记忆写一篇随笔"))

    def test_installed_standalone_kit_includes_decision_criteria(self):
        here = self.project / "portable"
        self.c.install(here)
        other = Catalog(here)
        for key, signal in {
            "brief": "重新提醒",
            "research": "改判",
            "assistant": "重复障碍",
            "agent-eval": "错误召回",
            "experiment": "留出组",
            "self-improving": "候选简称",
            "robot-agent": "未覆盖",
            "paper-reader": "普通转折",
        }.items():
            task = other.plan(self.project, "$johnny-" + key + " 处理当前主题")
            content = other.compose(task, notes=[], history=[])
            self.assertIn(signal, content, key)
            self.assertNotIn(str(here), content)
            self.assertNotIn("facts", json.loads(content.splitlines()[-1]))

    def test_citation_is_not_a_research_request(self):
        chosen = self.route("先看摘要" + PROJECT_DELIMITER + "自主选题 机器人遥测 论文局限 配对观测")
        self.assertFalse(set(chosen) - {ASSIST, LEARN})
