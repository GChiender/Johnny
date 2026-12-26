from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from johnny import discovery
from johnny.workspace import Workspace

from .base import Case, cell, sample


class Review(Case):
    def submit(self, dataset=None):
        return self.post("observe", dataset=dataset or sample())

    def run_one(self, data=None):
        item = self.submit(data)
        self.assertIsNotNone(self.w.trials.work())
        return self.post("study", id=item["id"])

    def more(self, item, added):
        return self.post("extend", id=item["id"], version=item["version"], rows=added)

    def reject(self, item, added):
        with self.assertRaises(ValueError):
            self.desk.handle("extend", dict(id=item["id"], version=item["version"], rows=added))

    def forecast(self, item, factors):
        return self.post("replay", id=item["id"], version=item["version"], factors=factors)

    def test_no_chosen_problem_submission_survives_restart(self):
        queued = self.submit()
        self.assertEqual(queued["status"], "pending")
        self.assertNotIn("rows", str(queued))
        reopened = self.reopen()
        self.assertEqual(reopened.trials.work()["status"], "supported")
        self.assertIsNone(self.w.trials.work())
        current = self.post("study", id=queued["id"])
        self.assertEqual(current["report"]["status"], "supported")
        self.assertEqual(len(current["history"]), 1)
        self.assertNotEqual(queued["version"], current["version"])
        self.assertEqual(self.post("studies")["items"][0]["id"], current["id"])

    def test_nonmatching_factor_falls_back(self):
        entry = self.run_one()
        test = self.forecast(entry, {"光照": "逆光"})
        self.assertEqual(test["option"], "变体")
        self.assertTrue(test["offline"])
        self.assertEqual(self.forecast(entry, {"光照": "晴天"})["option"], "原版")

    def test_replay_shape_and_unapproved_policy(self):
        entry = self.run_one()
        for values in [{"光照": "逆光", "未见": "值"}, {"位置": "值"}, None, [], {"光照": 1}]:
            with self.assertRaises(ValueError):
                self.w.trials.replay(entry["id"], entry["version"], values)
        under = self.run_one({**sample(test=1), "title": "另一方案"})
        with self.assertRaises(ValueError):
            self.w.trials.replay(under["id"], under["version"], {"光照": "逆光"})

    def test_idempotent_normalized_submission_even_after_completion(self):
        entry = self.run_one()
        data = sample()
        data["rows"].reverse()
        self.assertEqual(self.submit(data)["id"], entry["id"])
        self.assertIsNone(self.w.trials.work())

    def test_same_exploration_cannot_reset_failed_validation(self):
        data = sample()
        data["rows"][-2]["scores"]["变体"] = 2
        entry = self.run_one(data)
        self.assertEqual(entry["status"], "refuted")
        with self.assertRaises(ValueError):
            self.desk.handle("observe", {"dataset": sample()})
        self.reject(entry, [cell(99, stage="test")])

    def test_supplement_never_retrains(self):
        first = self.run_one(sample(test=1))
        self.assertEqual(first["status"], "unconfirmed")
        second = self.more(first, [cell(4, stage="test"), cell(5, stage="test")])
        self.assertEqual(second["status"], "pending")
        self.assertIsNone(second["report"])
        self.assertEqual(self.reopen().trials.work()["status"], "supported")
        final = self.post("study", id=first["id"])
        self.assertEqual(final["report"]["candidate"], first["report"]["candidate"])
        self.assertEqual(final["report"]["training_id"], first["report"]["training_id"])
        self.assertEqual([s["status"] for s in final["history"]], ["unconfirmed", "supported"])

    def test_prohibit_reusing_existing_group_or_adjusting_exploration(self):
        current = self.run_one(sample(test=1))
        for rows in (
            [],
            "rows",
            [None],
            [cell(2)],
            [cell(0, "其他", stage="test")],
            [cell(0, stage="test", block="ＴＥＳＴ-0")],
            [cell(1, stage="test", block="train-2")],
        ):
            self.reject(current, rows)
        self.assertEqual(self.post("study", id=current["id"])["version"], current["version"])

    def test_post_adoption_regression_revokes_future_replay(self):
        entry = self.run_one()
        self.more(entry, [cell(66, new=55, stage="test")])
        with self.assertRaises(ValueError):
            self.w.trials.replay(entry["id"], entry["version"], {"光照": "逆光"})
        after = self.w.trials.work()
        self.assertEqual(after["status"], "revoked")
        self.assertIn("test-66", after["report"]["validation"]["loss_blocks"])
        self.assertIsNone(after["report"]["solution"])
        self.assertEqual(len(after["history"]), 2)
        self.reject(after, [cell(67, new=98, stage="test")])

    def test_fresh_failed_batch_cannot_hide_in_historic_mean(self):
        entry = self.run_one()
        self.more(entry, [cell(i, new=70, stage="test") for i in range(40, 43)])
        result = self.w.trials.work()
        self.assertGreater(result["report"]["validation"]["gain"], 0)
        self.assertEqual(result["report"]["batch"]["gain"], 0)
        self.assertEqual(result["status"], "revoked")

    def test_blocked_new_observations_withdraw_previous_rule(self):
        item = self.run_one()
        self.more(item, [cell(20, stage="test", blocked=["变体"])])
        self.assertEqual(self.w.trials.work()["status"], "revoked")

    def test_no_replay_while_new_data_pending(self):
        item = self.run_one()
        pending = self.more(item, [cell(20, stage="test")])
        with self.assertRaises(ValueError):
            self.w.trials.replay(pending["id"], pending["version"], {"光照": "逆光"})
        self.reject(pending, [cell(21, stage="test")])

    def test_removal_cancels_pending_and_cascades(self):
        item = self.run_one()
        pending = self.more(item, [cell(20, stage="test")])
        with self.assertRaises(ValueError):
            self.w.trials.remove(item["id"], item["version"])
        self.post("remove-study", id=pending["id"], version=pending["version"])
        self.assertIsNone(self.w.trials.work())
        self.assertEqual(self.post("studies")["items"], [])
        with self.w.conn() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM study_history").fetchone()[0], 0)

    def test_concurrent_workers_one_commit(self):
        item = self.submit()
        with ThreadPoolExecutor(max_workers=5) as pool:
            wins = [r for r in pool.map(lambda _: self.w.trials.work(), range(5)) if r]
        self.assertEqual(len(wins), 1)
        self.assertEqual(len(self.w.trials.get(item["id"])["history"]), 1)

    def test_failed_worker_keeps_pending(self):
        item = self.submit()
        with (
            patch.object(discovery, "analyze", side_effect=RuntimeError("fault")),
            self.assertRaises(RuntimeError),
        ):
            self.w.trials.work()
        self.assertEqual(self.w.trials.get(item["id"])["status"], "pending")
        self.assertEqual(self.reopen().trials.work()["status"], "supported")

    def test_removed_before_commit_never_reappears(self):
        item = self.submit()
        old_analyze = discovery.analyze

        def analyze(data):
            self.w.trials.remove(item["id"], item["version"])
            return old_analyze(data)

        with patch.object(discovery, "analyze", side_effect=analyze):
            self.assertIsNone(self.w.trials.work())
        self.assertEqual(self.post("studies")["items"], [])

    def test_project_isolation_and_no_private_rows_in_app_state(self):
        item = self.submit()
        other = Workspace(self.directory, self.store, clock=self.w.clock)
        self.assertIsNone(other.trials.work())
        self.assertNotIn("train-1", str(self.desk.state()))
        with self.assertRaises(KeyError):
            other.trials.get(item["id"])

    def test_submission_fields_and_untrusted_ids(self):
        self.submit()
        for action, fields in [
            ("observe", dict(dataset=sample(), codex=True)),
            ("study", dict(id=[])),
            ("studies", dict(offset=False)),
            ("remove-study", dict(id="x", version=2)),
        ]:
            with self.assertRaises(ValueError):
                self.desk.handle(action, fields)
