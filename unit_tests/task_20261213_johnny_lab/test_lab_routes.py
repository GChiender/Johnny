import unittest
from pathlib import Path

from johnny.catalog import Catalog

LAB = ("paper-reader literature-map frontier-radar experiment reproduce agent-architect "
       "agent-eval robot-agent ros2-audit sim2real").split()


class Specialists(unittest.TestCase):
    def skills(self, goal):
        return [s.removeprefix("johnny-") for s in Catalog().plan(Path.cwd(), goal)["skills"][1:-1]]

    def test_single_paper(self):
        self.assertIn("paper-reader", self.skills("精读这篇论文，重点看表 2 和损失函数"))

    def test_arxiv_id(self):
        self.assertIn("paper-reader", self.skills("帮我看 arXiv:2303.04137v5 的核心假设"))

    def test_literature_map(self):
        self.assertIn("literature-map", self.skills("做一份世界模型的文献综述，比较五篇文章的证据"))

    def test_radar(self):
        self.assertIn("frontier-radar", self.skills("帮我整理本周具身智能新论文，做一次前沿追踪"))

    def test_experiment_design(self):
        self.assertIn("experiment", self.skills("规划消融实验，给出固定预算下的实验设计"))

    def test_reproducibility(self):
        self.assertIn("reproduce", self.skills("I need to reproduce the benchmark across five seeds"))

    def test_architecture(self):
        self.assertIn("agent-architect", self.skills("制定多工具 Agent 搭建规范，包含权限与故障恢复"))

    def test_agent_eval(self):
        self.assertIn("agent-eval", self.skills("衡量 Agent 多轮成功率和 pass@k，评测工具调用"))

    def test_robot(self):
        self.assertIn("robot-agent", self.skills("设计一个仓库巡检机器人 Agent，处理过期观测"))

    def test_interfaces(self):
        self.assertIn("ros2-audit", self.skills("ROS 2 里 TF 树和 QoS 有什么问题"))

    def test_transfer(self):
        self.assertIn("sim2real", self.skills("对两组仿真到实机的扰动回放做 sim-to-real 比较"))

    def test_mixed_request_is_focused(self):
        selected = self.skills("读论文后复现论文中的方法，规划消融实验")
        self.assertEqual(set(selected), {"paper-reader","reproduce","experiment"})

    def test_not_math_paper_or_software_robot(self):
        self.assertNotIn("robot-agent", self.skills("修改聊天机器人头像和 UI"))
        self.assertNotIn("paper-reader", self.skills("Order paper towels"))
        self.assertFalse(set(self.skills("做一个旅行费用简报")) & set(LAB))

    def test_local_pack(self):
        names = Catalog().validate()
        self.assertTrue({"johnny-" + k for k in LAB} <= set(names))


    def test_researcher_job_in_natural_chinese(self):
        tasks = self.skills("我是机器人和 AI 工程师，想读论文、制定 agent 搭建规范，做适用于机器人的 agent")
        self.assertEqual(set(tasks), {"paper-reader","agent-architect","robot-agent"})

    def test_terms_need_not_be_adjacent(self):
        tasks = self.skills("给仓库巡检的机器人配一个个人助手Agent，给出搭建规范和评测")
        self.assertEqual(set(tasks), {"robot-agent","agent-architect","agent-eval"})

    def test_intent_overlapping_without_english_substrings(self):
        selected = self.skills("Review an agent's design and compare its reliability across runs")
        self.assertIn("agent-architect",selected)
        self.assertIn("agent-eval",selected)
        self.assertNotIn("agent-eval",self.skills("review the reagent's reliability log"))

    def test_compact_english_robotics(self):
        self.assertIn("robot-agent",self.skills("Build a high level agent for a warehouse robot"))
        self.assertIn("paper-reader",self.skills("请看 https://arxiv.org/abs/2303.04137v5"))

    def test_followup_reroutes_with_user_text_not_old_model_output(self):
        import tempfile
        from johnny.workspace import Workspace
        from johnny.bridge import context
        with tempfile.TemporaryDirectory() as tmp:
            w = Workspace(Path.cwd(),tmp)
            key = w.add("起草一份简报")["id"]
            w.finish(key,w.start(key),{"status":"done","answer":"下一步可以做 ROS 2 接口审查",
                "question":"","evidence":[],"reflection":"none"})
            w.reply(key,"改为精读论文，重点看实验设计")
            skills = w.get(key)["skills"]
            self.assertIn("johnny-paper-reader",skills)
            self.assertIn("johnny-experiment",skills)
            self.assertNotIn("johnny-ros2-audit",skills)
            active = context(w,key,local=True)
            self.assertIn("## johnny-paper-reader",active)
            self.assertNotIn("## johnny-ros2-audit",active)

    def test_more_than_three_candidates_preserves_alternatives(self):
        from johnny.workspace import Workspace
        from johnny.bridge import context
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            w = Workspace(Path.cwd(),tmp)
            key = w.add("论文精读、消融、复现和 ROS 2 验证都需要")["id"]
            p = context(w,key,local=True)
            self.assertIn("johnny-reproduce",p)
            self.assertIn("johnny-experiment",p)
            self.assertIn("johnny-ros2-audit",p)
            self.assertIn("johnny-paper-reader",p)
            self.assertLessEqual(len(w.get(key)["skills"]),5)

    def test_chinese_exclusions_and_abbrev(self):
        self.assertNotIn("robot-agent",self.skills("只给客服机器人设计 Agent 评测"))
        self.assertNotIn("agent-architect",self.skills("论文精读，不涉及 agent 的搭建"))
        self.assertIn("robot-agent",self.skills("给移动机器人做感知规划和任务编排"))
