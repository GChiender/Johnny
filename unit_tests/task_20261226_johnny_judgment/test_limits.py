from unit_tests.task_20261226_johnny_discovery.base import Case, sample, cell


def all_better():
    study = sample()
    for row in study["rows"]:
        row["scores"]["变体"] = 80
    return study


class Limits(Case):
    def ready(self, study):
        self.w.trials.observe(study)
        self.w.pulse.tick()
        return self.w.trials.get(self.w.trials.studies()["items"][0]["id"])

    def query(self, entry, factors):
        return self.w.trials.replay(entry["id"], entry["version"], factors)

    def test_global_training_rule_is_not_universal(self):
        entry = self.ready(all_better())
        answer = self.query(entry, {"光照": "未观测条件"})
        self.assertEqual(answer["option"], "原版")
        self.assertFalse(answer["matched"])
        self.assertFalse(answer["covered"])

    def test_seen_values_but_never_combined(self):
        data = all_better()
        for row in data["rows"]:
            row["factors"]["位置"] = "A" if row["factors"]["光照"] == "正常" else "B"
        entry = self.ready(data)
        self.assertEqual(self.query(entry, {"光照": "正常", "位置": "B"})["option"], "原版")
        self.assertEqual(self.query(entry, {"位置": "B", "光照": "逆光"})["option"], "变体")

    def test_train_only_is_never_implied_to_be_validated(self):
        data = all_better()
        data["rows"] = [r for r in data["rows"] if r["stage"] == "train" or r["factors"]["光照"] == "正常"]
        entry = self.ready(data)
        self.assertEqual(entry["status"], "supported")
        self.assertEqual(self.query(entry, {"光照": "逆光"})["option"], "原版")
        self.assertTrue(self.query(entry, {"光照": "正常"})["covered"])

    def test_new_test_value_cannot_raise_measured_gain(self):
        data = all_better()
        data["rows"].append(cell(7, "海面反光", new=10000, stage="test"))
        report = self.probe(data)
        self.assertEqual(report["validation"]["gain"], 8)
        self.assertEqual(report["validation"]["unseen"], 1)
        self.assertEqual(report["validation"]["affected"], 4)
        self.assertEqual(report["validation"]["blocks"], 5)

    def test_missing_all_training_conditions_requires_a_new_sample(self):
        data = all_better()
        for row in data["rows"]:
            if row["stage"] == "test":
                row["factors"]["光照"] += "日落"
        result = self.probe(data)
        self.assertEqual(result["status"], "unconfirmed")
        self.assertEqual(result["validation"]["need"], 3)

    def test_unseen_baseline_prohibition_still_stops_the_rule(self):
        data = all_better()
        data["rows"].append(cell(91, "未见", new=70, stage="test", blocked=["原版"]))
        self.assertEqual(self.probe(data)["status"], "blocked")

    def test_new_loss_visible_even_if_average_remains_positive(self):
        entry = self.ready(all_better())
        added = cell(41, "逆光", new=65, stage="test", block="采样轮第 41 组")
        self.w.trials.extend(entry["id"], entry["version"], [added])
        self.w.pulse.tick()
        alarm = self.w.pulse.feed()["items"][0]
        self.assertEqual(alarm["status"], "revoked")
        self.assertIn("采样轮第 41 组", alarm["summary"])
        self.assertIn("5", alarm["summary"])
        self.assertIn("退化", alarm["summary"])

    def test_prohibited_option_is_visible_as_a_stop_reason(self):
        data = all_better()
        data["rows"][-1]["blocked"] = ["变体"]
        self.ready(data)
        row = self.w.pulse.feed()["items"][0]
        self.assertIn(data["rows"][-1]["block"], row["summary"])
        self.assertEqual(row["status"], "blocked")

    def test_unseen_followup_alone_cannot_support_adoption(self):
        data = all_better()
        data["rows"] = [r for r in data["rows"] if r["stage"] == "train"]
        entry = self.ready(data)
        self.w.trials.extend(
            entry["id"], entry["version"], [cell(i, "未见光", stage="test") for i in range(3)]
        )
        self.w.pulse.tick()
        self.assertEqual(self.w.trials.get(entry["id"])["status"], "unconfirmed")
