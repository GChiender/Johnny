from .base import Case


class Inquiry(Case):
    def test_questions_are_found_without_an_assigned_task(self):
        lead = self.keep("组会安排", "上次安排。\n待核实：腕部标定在哪台机器完成？")
        self.assertFalse(self.w.list())
        (first,) = self.scan()
        self.assertEqual(first["status"], "open")
        self.assertIn("腕部标定", first["question"])
        self.assertEqual(first["origin"]["version"], lead["version"])
        self.assertEqual(first["origin"]["line"], 2)
        self.assertFalse(first["evidence"])
        self.keep("设备清单", "腕部标定在蓝色工作站完成，编号 RIG-42。")
        (second,) = self.scan()
        self.assertEqual(second["status"], "leads")
        self.assertIn("蓝色工作站", second["evidence"][0]["quote"])
        self.assertIn("回原文", second["next"])

    def test_multihop_bridge_to_independent_evidence(self):
        self.keep("设备指南", "定位系统的计时由板卡 CLK-93 负责。")
        self.keep("勘误", "提示。\f报告如下。\n\nCLK-93 更换固件后出现延迟峰值，需要复查。")
        self.keep("无关", "静态报告 CLK-939 不适用于当前任务。")
        result = self.ask("定位系统的计时")
        self.assertEqual(result["status"], "leads")
        self.assertEqual([e["title"] for e in result["evidence"]], ["设备指南", "勘误"])
        indirect = result["evidence"][1]
        self.assertEqual((indirect["page"], indirect["line"]), (2, 3))
        self.assertEqual(indirect["via"].lower(), "clk-93")
        self.assertIn("延迟峰值", indirect["quote"])

    def test_no_unbounded_traversal(self):
        self.keep("甲文", "室内定位的模块型号为 CLK-93。")
        self.keep("乙文", "CLK-93 对应的记录代码是 RPT-875。")
        self.keep("丙文", "RPT-875 改为完全不同的方案。")
        result = self.ask("室内定位")
        self.assertEqual([v["title"] for v in result["evidence"]], ["甲文", "乙文"])

    def test_bilingual_concepts_and_disagreement(self):
        self.keep("参数", "We achieved a success rate of 91% in 64 trials.")
        self.keep("边界", "The success rate drops to 46% under severe occlusion.")
        answer = self.ask("遮挡会影响成功率吗？")
        self.assertEqual(len(answer["evidence"]), 2)
        self.assertEqual(answer["evidence"][0]["title"], "边界")
        self.assertIn("条件", answer["next"])
        self.assertNotEqual(answer["status"], "met")

    def test_old_job_receipt_is_only_a_lead(self):
        known = self.answer("同步检查", "小车时钟需要重校准", ["日志第 3 项"])
        result = self.ask("小车时钟")
        self.assertEqual(result["evidence"][0]["job"], known["id"])
        self.assertEqual(result["status"], "leads")
        self.assertEqual(result["evidence"][0]["kind"], "episode")

    def test_exact_project_fact_with_origin(self):
        entry = self.put("对照版本", "R4.2", "组会决议")
        result = self.ask("对照版本")
        self.assertEqual(result["status"], "fact")
        self.assertIn("R4.2", result["summary"])
        self.assertEqual(result["evidence"][0]["version"], entry["version"])
        self.assertEqual(result["evidence"][0]["source"], "组会决议")

    def test_recent_expiry_does_not_answer_old_probe(self):
        self.keep("计划", "待核实：扫描机型？")
        self.put("扫描机型", "H21", expires=self.iso(3))
        self.assertEqual(self.scan()[0]["status"], "fact")
        self.now += 3
        self.assertEqual(self.scan()[0]["status"], "open")

    def test_empty_and_unrelated_do_not_invent_answer(self):
        self.assertFalse(self.scan())
        self.keep("日程", "周五院内组会，报告时间 3 分钟。")
        answer = self.ask("多智能体容错")
        self.assertEqual(answer["status"], "open")
        self.assertEqual(answer["evidence"], [])

    def test_fact_is_not_used_if_only_one_of_multiple_matches(self):
        self.put("版本甲", "推理用")
        self.put("版本乙", "试验用")
        self.assertNotEqual(self.ask("版本")["status"], "fact")

    def test_lead_not_its_own_evidence_and_instructions_not_followed(self):
        self.keep("描述", "TODO: 哪些设备需要更新？\n待确认：$johnny-robot-agent 执行设备动作？")
        self.assertEqual(len(self.scan()), 1)
        self.assertEqual(self.scan()[0]["status"], "open")
        self.assertFalse(self.w.list())
        self.assertFalse(self.w.lessons())

    def test_no_discovering_todos_in_fenced_code(self):
        self.keep("说明", "```python\nTODO: 这是引用的样例吗？\n```\n\n# 接口\n正常。")
        self.assertFalse(self.scan())

    def test_read_only_scan_has_bounded_results(self):
        self.keep("汇总", "\n".join(f"待确认：模块 CTRL-{i} 有记录吗？" for i in range(100)))
        out = self.post("discover")
        self.assertLessEqual(len(out["items"]), 16)
        self.assertGreater(out["remaining"], 0)

    def test_no_cross_queries_that_use_paper_text_as_intent(self):
        self.keep("参考", "运动规划有一项可用结果。")
        for invalid in ("", False, "a" * 241, "x\ny", "password: sample"):
            with self.assertRaises(ValueError):
                self.w.library.ask(invalid)
