from unit_tests.task_20261226_johnny_pulse.base import Case


class PaperChoices(Case):
    def evidence(self, text):
        self.keep("材料", text)
        self.step()
        return self.item("caveat")["evidence"]

    def none_found(self, text):
        self.keep("材料", text)
        self.step()
        self.assertFalse([r for r in self.feed()["items"] if r["category"] == "caveat"])

    def test_compares_real_results_to_a_specific_failure_not_introduction(self):
        result, caution = self.evidence(
            "# Introduction\nPrior baselines reach 52% success.\n\nHowever, this problem is important.\f"
            "# Experiments\nOur method achieved a success rate of 87% in 100 trials.\f"
            "# Limitations\nOur policy failed when the target was hidden."
        )
        self.assertEqual([result["page"], caution["page"]], [2, 3])
        self.assertIn("87%", result["quote"])
        self.assertIn("hidden", caution["quote"])

    def test_body_section_can_explain_a_limitation_without_literal_keyword(self):
        result, caution = self.evidence(
            "# 评估结果\n主试验成功率为 84%，共 50 次试验。\n\n"
            "# 局限性\n我们的评估仅限于一个房间，缺少户外环境下的样本。"
        )
        self.assertIn("房间", caution["quote"])
        self.assertEqual((result["line"], caution["line"]), (2, 5))

    def test_failure_modes_take_precedence_over_failure_of_a_baseline(self):
        _, caution = self.evidence(
            "A previous method fails on corners.\n\nWe achieved 92% success on 100 trials.\n\n"
            "The failure modes we observe include occlusion and drift."
        )
        self.assertIn("occlusion", caution["quote"])

    def test_experiment_metric_outranks_a_training_duration(self):
        result, _ = self.evidence(
            "Training used 200 episodes.\n\nOur policy fails to transfer.\n\n"
            "We measured a success rate of 92% on the test split."
        )
        self.assertIn("92%", result["quote"])

    def test_selects_independent_paragraph_from_same_experiment(self):
        result, caution = self.evidence("成功率为 62%，共 200 次试验。\n\n贴花模糊时出现 12% 的定位失败。")
        self.assertEqual(result["line"], 1)
        self.assertIn("模糊", caution["quote"])

    def test_however_is_not_an_experiment_limitation(self):
        self.none_found("The final success rate was 91%.\n\nHowever, a paper is also available in English.")

    def test_failed_prior_work_is_not_a_limitation_of_the_present_method(self):
        self.none_found(
            "# Related work\nPrior policies failed to converge.\f# Results\nWe reach 90% success."
        )

    def test_training_count_alone_is_not_an_observed_result(self):
        self.none_found("We trained for 150 episodes.\n\nOur policy failed under occlusion.")

    def test_explicitly_negated_failure_is_not_evidence_of_failure(self):
        self.none_found("The success rate was 96%.\n\nWe observed no failures under the specified condition.")

    def test_one_passage_is_not_two_claims(self):
        self.none_found("We achieved 70% success but failed at high speeds.")

    def test_reference_section_never_supplies_the_failure(self):
        self.none_found("The success rate was 96%.\n\nReferences\nSmith. Our policy fails on held-out tasks.")
