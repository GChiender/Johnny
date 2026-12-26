from .base import Local


class Find(Local):
    def find(self, query, **kwargs):
        return self.action("find", query=query, **kwargs)

    def test_full_width_ascii_casefold_and_normalized_space(self):
        t = self.save("ＲＯＳ２     点云处理")
        self.save("普通笔记")
        self.assertEqual([m["id"] for m in self.find("ros2 点云")["items"]], [t])

    def test_requires_all_words_even_across_fields(self):
        t = self.save("机器人巡检")
        self.w.reply(t, "遮挡与时延")
        self.save("机器人协作")
        self.save("遮挡试验")
        result = self.find("机器人 遮挡")
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["id"], t)
        self.assertIn("补充", result["items"][0]["reason"])

    def test_history_evidence_found_after_reopening(self):
        t = self.save("两篇论文")
        self.settle(t, "同样结论", ["文献表格 H12"])
        self.w.reply(t, "继续研究")
        self.d.w = self.reopen()
        row = self.find("h12")["items"][0]
        self.assertEqual(row["id"], t)
        self.assertIn("依据", row["reason"])
        self.assertIn("H12", row["snippet"])

    def test_search_does_not_make_a_new_job_or_expose_another_project(self):
        from johnny.workspace import Workspace

        self.save("当前组会")
        Workspace(self.root, self.store).add("保密代号439")
        self.w.remember("称呼", "保密代号439")
        self.assertEqual(self.find("保密代号439")["items"], [])
        self.assertEqual(len(self.w.list()), 1)

    def test_search_literal_percent_and_underscore(self):
        t = self.save("图像指标_80%")
        self.save("图像指标 80x")
        self.assertEqual([i["id"] for i in self.find("_80%")["items"]], [t])

    def test_snippet_is_bounded_around_hit_not_full_answer(self):
        t = self.save("长分析")
        self.settle(t, "前半不应出现" + "测" * 1800 + "局部命中" + "A" * 1100 + "末段也不出现")
        row = self.find("局部命中")["items"][0]
        self.assertLessEqual(len(row["snippet"]), 180)
        self.assertIn("局部命中", row["snippet"])
        self.assertNotIn("前半不应出现", str(row))
        self.assertNotIn("末段也不出现", str(row))

    def test_filter_active_attention_and_closed(self):
        active = self.save("读取记录")
        waiting = self.save("读取旧值")
        self.settle(waiting, wait=True)
        done = self.save("读取版本")
        self.w.change(done, "complete")
        self.assertCountEqual(
            [i["id"] for i in self.find("读取", scope="open")["items"]], [active, waiting]
        )
        self.assertEqual(self.find("读取", scope="attention")["items"][0]["id"], waiting)
        self.assertEqual(self.find("读取", scope="closed")["items"][0]["id"], done)
        self.assertEqual(self.find("读取")["total"], 3)

    def test_skill_title_can_be_found_with_no_text_match(self):
        t = self.save("审查通信协议", extra=["johnny-ros2-audit"])
        self.assertEqual(self.find("ROS 2")["items"][0]["id"], t)

    def test_named_continuation_offers_local_matches_without_changing_context(self):
        t = self.save("第八批轨迹质量")
        self.save("无关行程")
        result = self.d.handle("plan", dict(goal="继续上次的轨迹质量"))
        self.assertEqual([i["id"] for i in result.get("focus", {}).get("jobs", [])], [t])
        self.assertNotIn("第八批", str(self.context(self.save("继续上次的轨迹质量"))))

    def test_quoted_search_phrase_does_not_trigger_context(self):
        self.save("专用基准")
        self.assertFalse(self.d.handle("plan", dict(goal="翻译「找任务 专用基准」")).get("focus"))

    def test_reading_workflow_uses_the_paper_title_not_the_skill_command(self):
        sources = [{"title": "抓取与遮挡", "text": "遮挡条件下成功率为 50%。"}]
        study = dict(sources=sources, mode="robot", question="成功率")
        hit = self.action("reading", **study)["documents"][0]["matches"][0]
        goal = self.action("reading-draft", **study, selected=[hit["id"]])["goal"]
        task = self.save(goal)
        for card in (self.d.state()["jobs"][0], self.w.get(task), self.find("遮挡")["items"][0]):
            self.assertEqual(card["headline"], "机器人研读 · 抓取与遮挡")
        self.assertNotIn("50%", str(self.d.state()["jobs"]))

    def test_compare_headline_and_source_search(self):
        sources = [{"title": "桌面", "text": "抓取成功率 89%。"}, {"title": "仓储", "text": "成功率 70%。"}]
        study = dict(sources=sources, mode="compare", question="成功率")
        ids = [d["matches"][0]["id"] for d in self.action("reading", **study)["documents"]]
        self.save(self.action("reading-draft", **study, selected=ids)["goal"])
        result = self.find("仓储 70%")["items"][0]
        self.assertEqual(result["headline"], "文献对比 · 桌面")
        self.assertIn("70%", result["snippet"])

    def test_plain_mention_of_paper_does_not_guess_the_title(self):
        from johnny.catalog import SOURCE_DELIMITER

        self.save("独立工作" + SOURCE_DELIMITER + "A · 隐藏段落\n猜想")
        card = self.d.state()["jobs"][0]
        self.assertEqual(card["headline"], "独立工作")
        self.assertNotIn("隐藏段落", str(card))

    def test_order_newest_then_page_and_count(self):
        tasks = [self.save("检索对象" + str(i)) for i in range(24)]
        result = self.find("检索对象")
        self.assertEqual(result["total"], 24)
        self.assertEqual(len(result["items"]), 20)
        self.assertEqual(result["items"][0]["id"], tasks[-1])
        self.assertEqual(len(self.find("检索对象", offset=20)["items"]), 4)

    def test_bad_queries_and_hidden_fields(self):
        for data in (
            {"query": " "},
            {"query": 1},
            {"query": "x" * 181},
            {"query": "字", "scope": "other"},
            {"query": "字", "offset": True},
            {"query": "字", "offset": -1},
            {"query": "字", "project": ".."},
        ):
            with self.subTest(q=str(data)[:22]), self.assertRaises(ValueError):
                self.d.handle("find", data)
