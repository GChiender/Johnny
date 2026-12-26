import json
import tempfile
import unittest
from pathlib import Path

from johnny.catalog import ASSIST, LEARN, Catalog


class Selection(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.catalog = Catalog()

    def plan(self, query):
        return self.catalog.plan(self.root, query)

    def prompt(self, query):
        return self.catalog.compose(self.plan(query), notes=[], history=[])

    def test_design_for_lost_receipts(self):
        self.assertIn(
            "johnny-agent-architect", self.plan("给 agent 定义幂等键、超时回执和恢复策略")["skills"]
        )

    def test_pdf_equations_when_reproduction_declined(self):
        active = self.plan("找论文公式损坏的位置，不要复现实验")["skills"]
        self.assertIn("johnny-paper-reader", active)
        self.assertNotIn("johnny-reproduce", active)

    def test_perception_replay_terms(self):
        self.assertIn("johnny-robot-agent", self.plan("机械臂相机漂移，定位回放中最早的坏帧")["skills"])

    def test_chat_robot_is_not_a_hardware_request(self):
        self.assertNotIn("johnny-robot-agent", self.plan("聊天机器人回放与对话质量评估")["skills"])

    def test_bare_timeout_is_not_an_architecture_request(self):
        self.assertNotIn("johnny-agent-architect", self.plan("修复加载图片的超时")["skills"])

    def test_partial_paper_without_a_pdf_reader(self):
        prompt = self.prompt("读论文，只有抽取片段，原文件未提供")
        self.assertIn("失真标记", prompt)
        self.assertIn("提取页码", prompt)

    def test_robot_prompt_distinguishes_clock_domain_and_episode(self):
        prompt = self.prompt("机器人 Agent 回放，只有相机时间戳")
        self.assertIn("时钟域", prompt)
        self.assertIn("回合编号", prompt)
        self.assertIn("不连接设备", prompt)

    def test_architect_handles_stale_rollbacks(self):
        prompt = self.prompt("为智能体设计工具边界")
        self.assertIn("迟到回执", prompt)
        self.assertIn("原始请求", prompt)

    def test_assistant_keeps_corrections_per_round(self):
        prompt = self.prompt("继续上次的组会材料")
        self.assertIn("逐轮", prompt)
        self.assertIn("UTC", prompt)

    def test_learning_instruction_honors_correction_and_retraction(self):
        prompt = self.prompt("撤回我对上轮答复的评价")
        self.assertIn("人工评价", prompt)
        self.assertIn("撤回", prompt)
        self.assertEqual(self.plan("撤回我对上轮答复的评价")["skills"], [ASSIST, LEARN])

    def test_portability_between_projects_without_permanent_side_effects(self):
        target = self.root / "second"
        target.mkdir()
        (target / "package.xml").write_text("", encoding="utf-8")
        query = "精读论文，核对训练与推理的时钟"
        first = self.prompt(query)
        second = self.catalog.compose(self.catalog.plan(target, query), notes=[], history=[])
        self.assertNotIn("ROS", json.loads(first.splitlines()[-1])["signals"])
        self.assertIn("ROS", json.loads(second.splitlines()[-1])["signals"])
        self.assertNotIn(str(self.root), second)
        self.assertEqual([p.name for p in target.iterdir()], ["package.xml"])
