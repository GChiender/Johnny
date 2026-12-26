from unittest.mock import patch
from johnny import signals
from .base import Case, ONE, TWO, NEXT


class Lifecycle(Case):
    def test_new_evidence_changes_an_old_suggestion_without_a_new_task(self):
        self.pair()
        before = self.pattern()
        self.react(before, "read")
        fact = self.put("传感器时间基准", "单调时间轴", "采集会第 3 项")
        after = self.pattern()
        self.assertEqual(after["id"], before["id"])
        self.assertEqual(after["prior"], "open")
        self.assertEqual(after["status"], "fact")
        self.assertIn("单调时间轴", after["summary"])
        self.assertEqual(after["evidence"][0]["version"], fact["version"])
        self.assertIsNone(after["reaction"])
        self.assertIn("核对", after["next"])

    def test_evidence_is_not_a_timeless_answer(self):
        self.pair()
        self.put("传感器时间基准", "时钟 A", "变更文档", expires=self.iso(35))
        before = self.pattern()
        self.assertEqual(before["status"], "fact")
        self.now += 35
        after = self.pattern()
        self.assertEqual(after["status"], "open")
        self.assertNotIn("时钟 A", str(after))
        with self.assertRaises(ValueError):
            self.w.pulse.draft(before["version"])

    def test_research_document_adds_a_cited_lead(self):
        self.pair()
        self.keep("传感器约定", "传感器时间基准以采样启动时刻为准。")
        row = self.pattern()
        self.assertEqual(row["status"], "leads")
        self.assertEqual(row["evidence"][0]["line"], 1)
        self.assertIn("采样", str(row["evidence"]))

    def test_sensitive_reply_and_final_answer_are_never_echoed(self):
        self.pair()
        row = self.pattern()
        draft = self.w.pulse.draft(row["version"])
        for private in ["临时答复", "临时说明"]:
            self.assertNotIn(private, str(row))
            self.assertNotIn(private, str(draft))
        self.assertIn("传感器时间基准", str(draft))

    def test_disputed_receipt_withdraws_the_pattern_and_clear_restores(self):
        _, y = self.pair()
        old = self.pattern()
        review = self.w.feedback(y["id"], "untested", y["version"], None)
        self.assertFalse(self.cases())
        with self.assertRaises(ValueError):
            self.w.pulse.draft(old["version"])
        self.w.feedback(y["id"], "clear", y["version"], review["revision"])
        self.assertEqual(self.pattern()["id"], old["id"])

    def test_feedback_helpful_does_not_duplicate_or_reannounce(self):
        x, _ = self.pair()
        old = self.pattern()
        self.react(old, "useful")
        self.w.feedback(x["id"], "helpful", x["version"], None)
        self.assertEqual(self.pattern()["reaction"], "useful")

    def test_followup_removes_old_clarification_until_supported_again(self):
        x, _ = self.pair()
        self.pattern()
        self.w.reply(x["id"], "需要重新确认")
        self.assertFalse(self.cases())
        self.answer(task=x["id"])
        self.assertFalse(self.cases())
        self.w.reply(x["id"], "再次追问")
        self.solved(ONE, task=x["id"])
        self.pattern()

    def test_unsourced_and_manual_completion_do_not_qualify(self):
        self.solved(ONE)
        self.solved(TWO, refs=())
        waiting = self.answer(NEXT, wait="传感器时间基准？")
        self.w.reply(waiting["id"], "补充")
        self.w.change(waiting["id"], "complete")
        self.assertFalse(self.cases())

    def test_agreement_survives_restart_and_unrelated_changes_without_bumping(self):
        self.pair()
        old = self.pattern()
        self.react(old, "mute")
        w = self.reopen()
        w.add("考虑下一次组会时间")
        w.pulse.tick()
        self.assertFalse(w.pulse.feed()["items"])
        all_items = w.pulse.feed(hidden=True)["items"]
        self.assertEqual(all_items[0]["version"], old["version"])

    def test_stale_frame_after_dispute_cannot_republish(self):
        x, _ = self.pair()

        def change(frame):
            self.w.feedback(x["id"], "unclear-scope", x["version"], None)
            return real(frame)

        real = signals.investigate
        with patch.object(signals, "investigate", side_effect=change):
            self.assertFalse(self.step()["scanned"])
        self.assertFalse(self.cases())

    def test_paused_holds_all_inference_until_resume(self):
        self.control(True)
        self.pair()
        self.assertFalse(self.cases())
        self.control(False)
        self.pattern()
