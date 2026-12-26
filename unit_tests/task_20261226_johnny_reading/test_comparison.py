"""只抽取原文明确标示的实验线索，不推算缺失分母或比较优劣。"""

from .test_reading import ReadingCase, source


class Compare(ReadingCase):
    def pair(self):
        return self.analyze(
            source(
                "Experimental results\nIn simulation, we obtained 84% success over 50 trials.", "算法 A"
            ),
            source("实验结果\n实机遮挡时，抓取成功率 65%（20 次实机试验）。", "算法 B"),
            mode="compare",
            question="抓取成功率",
        )

    def test_success_expressed_without_word_rate(self):
        doc = self.pair()["documents"][0]
        self.assertTrue(doc["matches"])
        self.assertIn("84%", doc["matches"][0]["quote"])

    def test_occlusion_experiment_is_not_itself_a_limitation(self):
        doc = self.pair()["documents"][1]
        self.assertEqual(doc["matches"][0]["kind"], "结果")

    def test_reports_mixed_environments_and_trial_counts(self):
        report = self.pair()
        self.assertIn("cautions", report)
        checks = " ".join(report["cautions"])
        for expected in ("仿真", "实机", "试次", "50", "20"):
            self.assertIn(expected, checks)
        self.assertNotIn("19%", checks)

    def test_avoid_false_count_matches_and_invalid_percentages(self):
        rows = self.excerpt(
            source("Results\nSimulation runs in 15 ms. Table 3 has 32 cameras. 2025. 153% growth.")
        )
        self.assertEqual(rows[0].get("cues"), ["仿真", "15 ms"])

    def test_numeric_ranges_and_non_integral_trials_do_not_fabricate_count(self):
        rows = self.excerpt(
            source("Results\nThe budget is 25-50 trials. Our mean was 2.5 trials and costs $30.")
        )
        self.assertEqual(rows[0].get("cues"), [])

    def test_equal_counts_do_not_authorize_comparison(self):
        report = self.analyze(
            source("A score of 71% in 50 trials."), source("A score of 81% in 50 trials."), mode="compare"
        )
        self.assertIn("cautions", report)
        self.assertFalse(any("不同试次" in s or "可以直接" in s for s in report["cautions"]))

    def test_documented_units_and_english_settings(self):
        rows = self.excerpt(
            source("A real-world robot achieved 78.5% across 24 episodes with 8 ms latency.")
        )
        for cue in ("实机", "78.5%", "24 次", "8 ms"):
            self.assertIn(cue, rows[0].get("cues", []))

    def test_long_query_uses_english_phrase_not_orphaned_word(self):
        rows = self.excerpt(
            source("Results\nThe policy attained a success\nrate of 61.2%."), question="成功率"
        )
        self.assertIn("61.2%", rows[0]["quote"])

    def test_export_uses_only_selected_comparison(self):
        docs = self.analyze(
            source("In simulation we ran 50 trials.\n\nWe ran 99 trials on a robot."),
            source("We ran 25 trials on real-world equipment."),
            mode="compare",
        )["documents"]
        chosen = [next(x["id"] for x in d["matches"] if "99" not in x["quote"]) for d in docs]
        output = self.select(*chosen)
        self.assertIn("试次", output["markdown"])
        self.assertIn("核对", output["goal"])
        self.assertNotIn("99", output["markdown"])

    def test_no_change_of_line_breaks_in_extracted_quotes(self):
        raw = "1 Results\nWe recorded   \nthree trials with occlusion."
        rows = self.excerpt(source(raw))
        self.assertIn(rows[0]["quote"], raw)

    def test_no_unbounded_numeric_hints(self):
        rows = self.excerpt(source("Scores were " + " ".join(f"{i}%" for i in range(85))))
        self.assertIn("cues", rows[0])
        self.assertLessEqual(len(rows[0]["cues"]), 8)

    def test_surrogate_or_control_never_survives_trimming(self):
        for text in ("\x0bmalformed", "正文\x1f", "正文\udcff"):
            with self.assertRaises(ValueError):
                self.desk.handle("reading", dict(sources=[source(text)], question="", mode="read"))
