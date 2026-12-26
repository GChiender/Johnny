from .base import Case


class Ranking(Case):
    def test_old_task_appears_after_reopening_and_many_intervening_turns(self):
        first = self.answer()
        for i in range(15):
            self.answer(f"组会 {i}", "整理进度")
        plan = self.post("plan", goal="上次腕部相机怎样处理的？")
        found = plan.get("recall", {}).get("episodes", [])
        self.assertEqual([i["job"] for i in found], [first["id"]])
        self.assertIn("重新标定", found[0]["excerpt"])
        self.assertEqual(found[0]["seq"], first["version"])
        self.assertEqual(found[0]["evidence"], ["校验表第 3 行"])

    def test_title_wins_over_newer_body_match(self):
        initial = self.put()
        self.now += 30
        self.put("会议", "讨论腕部相机的计划")
        result = self.m.search("具体说说腕部相机的同步情况")
        self.assertEqual(result["facts"][0]["version"], initial["version"])
        self.assertIn("主题", result["facts"][0]["reason"])

    def test_chinese_noncontiguous_match(self):
        self.put("相机时间同步")
        self.assertEqual(self.m.search("怎么同步这两台相机")["facts"][0]["title"], "相机时间同步")

    def test_alias_nfkc_and_word_boundaries(self):
        item = self.put(aliases=["  W-Cam ", "ｗ－ｃａｍ", "腕部相机", "WR1"])
        self.assertEqual(item["aliases"], ["W-Cam", "WR1"])
        self.assertIn("别名", self.m.search("把Ｗ－ＣＡＭ接入 ROS")["facts"][0]["reason"])
        self.assertTrue(self.m.search("复核 WR1")["facts"])
        self.assertFalse(self.m.search("WR10 and prew-cam")["facts"])

    def test_technical_identifier_not_inside_another(self):
        self.put("ROS", "机器人中间件")
        self.assertFalse(self.m.search("macros for ROS2")["facts"])
        self.assertTrue(self.m.search("ROS 1 bridge")["facts"])

    def test_excerpt_near_a_late_match(self):
        self.answer("质量追踪", "无关" * 6000 + "扰动恢复时间在可用范围内")
        hit = self.m.search("扰动恢复时间")["episodes"][0]
        self.assertLessEqual(len(hit["excerpt"]), 260)
        self.assertIn("扰动恢复时间", hit["excerpt"])

    def test_unsupported_model_answer_not_factual(self):
        self.answer("磁场测量", "磁力计漂移", ())
        self.assertFalse(self.m.search("磁力计")["episodes"])

    def test_feedback_missing_source_blocks_an_episode(self):
        record = self.answer()
        self.w.feedback(record["id"], "missing-source", record["version"], None)
        self.assertFalse(self.m.search("腕部相机")["episodes"])

    def test_no_hidden_leak_from_waiting_cancelled_or_reply(self):
        w = self.answer(wait="腕部相机用哪一台？")
        self.assertFalse(self.m.search("腕部相机")["episodes"])
        self.w.change(w["id"], "cancel")
        self.assertFalse(self.m.search("腕部相机")["episodes"])
        done = self.answer()
        self.w.reply(done["id"], "这个结论错了")
        self.assertFalse(self.m.search("腕部相机")["episodes"])

    def test_as_of_latest_at_the_time_and_no_leak_of_current_evidence(self):
        first = self.answer()
        at = self.iso()
        self.now += 200
        self.w.reply(first["id"], "复核")
        self.answer(task=first["id"], text="腕部相机已经更换", evidence=["新证据"])
        old = self.m.search("腕部相机", at=at)["episodes"]
        self.assertEqual(len(old), 1)
        self.assertEqual(old[0]["seq"], first["version"])
        self.assertNotIn("新证据", str(old))
        self.assertNotIn("重新标定", str(self.m.search("腕部相机")))

    def test_no_association_to_different_task_or_to_self(self):
        one = self.answer()
        seen = self.m.search("腕部相机", exclude=one["id"])
        self.assertEqual(seen["episodes"], [])

    def test_non_answers_cannot_be_reconstructed_from_goals(self):
        pending = self.w.add("腕部相机的状态")["id"]
        self.w.change(pending, "complete")
        self.assertFalse(self.m.search("腕部相机")["episodes"])

    def test_nonmatching_and_generic_questions_abstain(self):
        self.put()
        for query in ("今天应该干什么？", "图像风格", "状态", "???", "相", "how is it", "7"):
            self.assertEqual(self.m.search(query)["facts"], [])

    def test_limits_invalid_values(self):
        m = self.m
        for opt in (0, -1, 13, 1.1, "5", True):
            with self.assertRaises(ValueError):
                m.search("示例", limit=opt)
        for query in ("", None, "a" * 4001):
            with self.assertRaises(ValueError):
                m.search(query)

    def test_limit_and_tie_break(self):
        for i in range(10):
            self.put("测试工具 " + str(i))
        result = self.m.search("测试工具", limit=2)
        self.assertEqual([f["title"] for f in result["facts"]], ["测试工具 9", "测试工具 8"])
