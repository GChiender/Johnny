from johnny import bridge
from johnny.protocol import CHECKS
from johnny.workspace import Workspace

from .base import Fixture


class Feedback(Fixture):
    def test_three_reports_from_users_activate_only_a_fixed_check(self):
        for i in range(3):
            self.rate(self.finish("论文任务 " + str(i)))
            self.assertEqual(self.w.lessons()[0]["count"], i + 1)
            self.assertEqual(bool(self.active()), i == 2)
        job = self.w.add("下一任务")["id"]
        self.assertEqual(self.context(job)["notes"], [CHECKS["missing-source"]])
        self.assertNotIn("论文任务", str(self.context(job)))

    def test_mixed_sources_and_one_vote_per_task(self):
        k = self.finish(reflection="missing-source")
        self.rate(k)
        self.rate(self.finish())
        self.finish(reflection="missing-source")
        (check,) = self.w.lessons()
        self.assertEqual((check["count"], check["by_user"], check["active"]), (3, 2, True))

    def test_positive_response_overrides_model_and_does_not_promote(self):
        k = self.finish(reflection="weak-comparison")
        self.finish(reflection="weak-comparison")
        self.finish(reflection="weak-comparison")
        self.assertEqual(self.active(), ["weak-comparison"])
        self.rate(k, "helpful")
        self.assertEqual(self.active(), [])
        self.assertEqual(self.w.lessons()[0]["count"], 2)
        self.assertFalse(self.context(k)["notes"])

    def test_changing_the_category_moves_one_count(self):
        k = self.finish()
        self.rate(k, "untested")
        self.rate(k, "too-verbose")
        (row,) = self.w.lessons()
        self.assertEqual((row["topic"], row["count"]), ("too-verbose", 1))

    def test_manual_category_overrides_prior_model_allocation(self):
        k = self.finish(reflection="missing-source")
        self.finish(reflection="missing-source")
        self.rate(k, "untested")
        self.assertEqual(
            {r["topic"]: r["count"] for r in self.w.lessons()}, {"missing-source": 1, "untested": 1}
        )

    def test_removal_restores_instead_of_recreating_model_rating(self):
        k = self.finish(reflection="unclear-scope")
        original = self.w.lessons()[0]["id"]
        self.rate(k, "helpful")
        self.rate(k, "clear")
        (category,) = self.w.lessons()
        self.assertEqual((category["count"], category["id"], category["by_user"]), (1, original, 0))
        self.assertIsNone(self.w.get(k)["feedback"])

    def test_useful_without_prior_model_feedback_never_creates_memory(self):
        key = self.finish()
        self.rate(key, "helpful")
        self.assertEqual(self.w.lessons(), [])
        self.assertEqual(self.w.get(key)["feedback"]["value"], "helpful")

    def test_repeated_click_does_not_change_counts_or_revision(self):
        key = self.finish()
        self.rate(key)
        before = self.w.get(key)
        self.rate(key)
        self.assertEqual(self.w.get(key), before)
        self.assertEqual(self.w.lessons()[0]["count"], 1)

    def test_task_reopened_then_second_round_still_counts_as_one(self):
        k = self.finish()
        self.rate(k)
        first = self.w.get(k)["feedback"]
        self.w.reply(k, "只看数字")
        self.finish(task=k)
        self.rate(k)
        self.assertEqual(self.w.lessons()[0]["count"], 1)
        self.assertNotEqual(first["receipt"], self.w.get(k)["feedback"]["receipt"])

    def test_can_withdraw_old_feedback_while_reopened(self):
        k = self.finish()
        self.rate(k)
        self.w.reply(k, "增加对照组")
        self.rate(k, "clear")
        self.assertIsNone(self.w.get(k)["feedback"])
        self.assertEqual(self.w.lessons(), [])

    def test_user_correction_survives_restart(self):
        k = self.finish()
        self.rate(k, "weak-comparison")
        w = Workspace(self.project, self.store)
        self.assertEqual(w.get(k)["feedback"]["value"], "weak-comparison")
        self.assertEqual(w.lessons()[0]["by_user"], 1)

    def test_forget_check_deletes_reviews_and_model_samples_for_category(self):
        k = self.finish(reflection="missing-source")
        self.rate(k)
        for _ in range(2):
            self.rate(self.finish())
        self.w.forget(self.w.lessons()[0]["id"])
        self.assertEqual(self.w.lessons(), [])
        self.assertIsNone(self.w.get(k)["feedback"])
        self.assertEqual(self.w.get(k)["events"][-1]["evidence"], ["本任务的原始依据"])
        self.rate(self.finish())
        self.assertEqual(self.w.lessons()[0]["count"], 1)

    def test_no_feedback_leaks_to_sharing_export_or_time_line(self):
        k = self.finish()
        before = (bridge.cockpit(self.w, k), self.w.journal(k), self.context(k), self.w.get(k)["events"])
        self.rate(k)
        self.assertEqual(
            (bridge.cockpit(self.w, k), self.w.journal(k), self.context(k), self.w.get(k)["events"]), before
        )

    def test_project_memory_does_not_cross_projects(self):
        k = self.finish()
        self.rate(k)
        other = Workspace(self.store, self.store)
        self.assertEqual(other.lessons(), [])
        with self.assertRaises(KeyError):
            other.get(k)
