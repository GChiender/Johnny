import copy
import random

from .base import Case, cell, sample


class Selection(Case):
    def test_discovers_split_without_nomination_and_validates(self):
        report = self.probe()
        solution = dict(when={"光照": "逆光"}, choose="变体", otherwise="原版")
        self.assertEqual(report["status"], "supported")
        self.assertEqual(report["candidate"], solution)
        self.assertEqual(report["solution"], solution)
        for term in ("逆光", "变体", "核验通过分"):
            self.assertIn(term, report["question"])
        self.assertEqual(report["search"]["tested"], 3)
        self.assertEqual(report["search"]["best"]["gain"], 7.5)
        self.assertEqual(report["validation"]["gain"], 7.5)
        self.assertEqual(report["validation"]["affected"], 4)
        self.assertTrue(report["offline"])
        self.assertTrue(report["next"])

    def test_only_unconditional_change_when_supported(self):
        source = sample()
        for row in source["rows"]:
            row["scores"]["变体"] = 80
        result = self.probe(source)
        self.assertEqual(result["solution"]["when"], {})
        self.assertEqual(result["validation"]["gain"], 10)

    def test_goal_direction_minimize(self):
        source = sample()
        source["direction"] = "min"
        result = self.probe(source)
        self.assertEqual(result["solution"]["when"], {"光照": "正常"})
        self.assertEqual(result["validation"]["gain"], 5)
        self.assertEqual(result["validation"]["baseline"], 70)
        self.assertEqual(result["validation"]["value"], 65)

    def test_can_discover_interaction_when_main_effects_are_misleading(self):
        data = sample()
        new = []
        for row in data["rows"]:
            row["factors"]["协议"] = "低温"
            counter = copy.deepcopy(row)
            counter["factors"]["协议"] = "室温"
            counter["scores"]["变体"] = 55
            new.extend([row, counter])
        data["rows"] = new
        result = self.probe(data)
        self.assertEqual(result["solution"]["when"], {"光照": "逆光", "协议": "低温"})
        self.assertEqual(result["validation"]["gain"], 3.75)

    def test_title_and_factors_not_hardcoded(self):
        data = sample(3, 3)
        for row in data["rows"]:
            row["factors"] = {"缓存": "冷" if row["factors"]["光照"] == "逆光" else "热"}
            row["scores"]["分批"] = row["scores"].pop("变体")
        data.update(title="检索吞吐", metric="每分钟处理数")
        result = self.probe(data)
        self.assertEqual(result["solution"]["when"], {"缓存": "冷"})
        self.assertEqual(result["solution"]["choose"], "分批")
        self.assertIn("缓存", result["question"])

    def test_holdout_cannot_influence_choice_including_an_oracle_alternative(self):
        data = sample()
        for r in data["rows"]:
            r["scores"]["备用"] = 65 if r["stage"] == "train" else 100
        good = self.probe(data)
        for r in data["rows"]:
            if r["stage"] == "test":
                r["scores"]["变体"] = 50
        bad = self.probe(data)
        for key in ("question", "training_id", "candidate", "search"):
            self.assertEqual(good[key], bad[key])
        self.assertEqual(bad["status"], "refuted")
        self.assertIsNone(bad["solution"])
        self.assertIn("test-1", bad["validation"]["loss_blocks"])

    def test_deterministic_shuffled_rows_keys_and_tie_breaking(self):
        data = sample()
        for row in data["rows"]:
            row["scores"]["variant-b"] = row["scores"]["变体"]
        before = self.probe(data)
        random.Random(2).shuffle(data["rows"])
        for row in data["rows"]:
            row["scores"] = dict(reversed(list(row["scores"].items())))
        self.assertEqual(self.probe(data), before)

    def test_an_exploratory_win_without_fresh_observations_is_not_a_fix(self):
        report = self.probe(sample(test=0))
        self.assertEqual(report["status"], "unconfirmed")
        self.assertTrue(report["candidate"])
        self.assertEqual(report["validation"]["need"], 3)
        self.assertIsNone(report["solution"])

    def test_no_gain_keeps_original(self):
        data = sample()
        for r in data["rows"]:
            r["scores"]["变体"] = 70
        result = self.probe(data)
        self.assertEqual(result["status"], "stable")
        self.assertIsNone(result["candidate"])
        self.assertIsNone(result["solution"])

    def test_red_flag_is_disclosed_without_global_promotion(self):
        data = sample()
        result = self.probe(data)
        all_rows = result["search"]["global"]
        self.assertEqual(all_rows["gain"], 2.5)
        self.assertIn("train-1", all_rows["loss_blocks"])
        self.assertTrue(result["search"]["best"]["worst"] >= 0)

    def test_equal_block_weight_even_when_counts_differ_by_orders_of_magnitude(self):
        data = sample()
        for r in data["rows"]:
            if r["block"].endswith("0"):
                r["count"] = 10000
                if r["factors"]["光照"] == "逆光":
                    r["scores"]["变体"] = 100
        self.assertAlmostEqual(self.probe(data)["validation"]["gain"], 9.375)

    def test_per_cell_count_within_block(self):
        data = sample()
        for r in data["rows"]:
            if r["factors"]["光照"] == "逆光":
                r["count"] = 3
        self.assertAlmostEqual(self.probe(data)["validation"]["gain"], 11.25)

    def test_one_group_with_many_cells_is_not_independent_support(self):
        result = self.probe(sample(train=1, test=6))
        self.assertEqual(result["status"], "inadequate")
        self.assertIsNone(result["solution"])

    def test_underpowered_subgroup_even_with_sufficient_total_holdout(self):
        data = sample()
        data["rows"] = [
            r
            for r in data["rows"]
            if r["factors"]["光照"] == "正常" or r["stage"] == "train" or r["block"].endswith(("1", "3"))
        ]
        report = self.probe(data)
        self.assertEqual(report["status"], "unconfirmed")
        self.assertEqual(report["validation"]["blocks"], 4)
        self.assertEqual(report["validation"]["affected"], 2)
        self.assertEqual(report["validation"]["need"], 1)

    def test_unseen_condition_uses_baseline_instead_of_extrapolating(self):
        data = sample()
        data["rows"].append(cell(8, "雨天", 10, stage="test"))
        report = self.probe(data)
        self.assertEqual(report["validation"]["gain"], 6)
        self.assertEqual(report["validation"]["affected"], 4)

    def test_single_holdout_loss_trumps_large_mean(self):
        data = sample()
        data["rows"][8]["scores"]["变体"] = 69
        report = self.probe(data)
        self.assertGreater(report["validation"]["gain"], 0)
        self.assertEqual(report["validation"]["worst"], -1)
        self.assertEqual(report["status"], "refuted")
        self.assertIsNone(report["solution"])

    def test_max_loss_inclusive_and_min_gain_inclusive(self):
        data = sample()
        data["max_loss"] = 1
        data["min_gain"] = 5.5
        data["rows"][8]["scores"]["变体"] = 69
        report = self.probe(data)
        self.assertEqual(report["validation"]["gain"], 5.5)
        self.assertEqual(report["status"], "supported")

    def test_positive_but_below_target_rejected(self):
        data = sample()
        data["min_gain"] = 6
        for row in data["rows"]:
            if row["stage"] == "test" and row["factors"]["光照"] == "逆光":
                row["scores"]["变体"] = 80
        report = self.probe(data)
        self.assertEqual(report["status"], "refuted")
        self.assertIsNone(report["solution"])

    def test_hazardous_hypothesis_not_tested_in_held_out_data(self):
        data = sample()
        data["rows"][0]["blocked"] = ["变体"]
        result = self.probe(data)
        self.assertEqual(result["status"], "blocked")
        self.assertIsNone(result["validation"])
        self.assertIsNone(result["candidate"])

    def test_holdout_blocked_at_one_row_revokes_selected_rule(self):
        data = sample()
        data["rows"][8]["blocked"] = ["变体"]
        result = self.probe(data)
        self.assertEqual(result["status"], "blocked")
        self.assertIsNone(result["solution"])
        self.assertEqual(result["validation"]["blocked"], ["test-0"])

    def test_inapplicable_blocked_candidate_cannot_taint_the_baseline(self):
        data = sample()
        data["rows"][-1]["blocked"] = ["变体"]
        self.assertEqual(self.probe(data)["status"], "supported")

    def test_stop_if_original_is_blocked(self):
        data = sample()
        data["rows"][0]["blocked"] = ["原版"]
        self.assertEqual(self.probe(data)["status"], "blocked")

    def test_training_id_changes_with_threshold(self):
        data = sample()
        one = self.probe(data)
        data["min_gain"] = 0.2
        self.assertNotEqual(one["training_id"], self.probe(data)["training_id"])

    def test_analysis_is_read_only(self):
        self.probe()
        self.assertEqual(self.w.list(), [])
        self.assertEqual(self.w.lessons(), [])
        self.assertEqual(self.m.registry()["total"], 0)
