import sqlite3
from unittest.mock import patch

from .base import Local


class Trail(Local):
    def test_reply_does_not_erase_previous_sources(self):
        t = self.save()
        self.settle(t, wait=True)
        updated = self.w.reply(t, "按年份")
        self.assertFalse(updated["evidence"])
        self.assertEqual(updated["events"][2].get("evidence"), ["原文第 7 页"])
        self.assertEqual(self.reopen().get(t)["events"][2]["evidence"], ["原文第 7 页"])

    def test_multiple_rounds_keep_each_source_on_its_own_event(self):
        t = self.save()
        self.settle(t, "第一轮", ["论文 A", "表二"])
        self.w.reply(t, "看第二份")
        self.settle(t, "第二轮", ["论文 B"])
        self.w.reply(t, "最后核对")
        self.w.fail(t, self.w.start(t), "读取失败")
        entries = self.reopen().get(t)["events"]
        self.assertEqual(
            [e.get("evidence", []) for e in entries if e["kind"] == "done"],
            [["论文 A", "表二"], ["论文 B"]],
        )
        self.assertFalse(entries[-1].get("evidence"))

    def test_manual_completion_does_not_clone_a_waiting_response(self):
        t = self.save()
        self.settle(t, wait=True)
        entries = self.w.change(t, "complete")["events"]
        self.assertEqual([e["kind"] for e in entries if e.get("evidence")], ["waiting"])

    def test_context_includes_bounded_evidence_only_for_local_execution(self):
        t = self.save()
        self.settle(t, evidence=["第七页"] + ["第" + str(i) + "行" + "其" * 998 for i in range(10)])
        self.w.reply(t, "给出论证链")
        first = self.context(t)["history"][0]
        self.assertIn("第七页", str(first.get("evidence")))
        self.assertLess(len(str(first["evidence"])), 1800)
        self.assertNotIn("第七页", str(self.context(t, local=False)))
        self.assertEqual(len(self.w.get(t)["events"][2]["evidence"]), 11)

    def test_older_history_is_not_reinserted_as_current_evidence(self):
        t = self.save()
        self.settle(t, evidence=["保留在时间线"])
        for i in range(9):
            self.w.reply(t, str(i))
        self.assertNotIn("保留在时间线", str(self.context(t)))
        self.assertIn("保留在时间线", str(self.w.get(t)["events"]))

    def test_dossier_has_chronology_and_user_visible_sources_not_private_fields(self):
        self.w.remember("内部要求", "保留私密笔记")
        t = self.save("阅读复现清单", key="opaque-local-key")
        self.settle(t, "第一次回答", ["原文图表四"])
        self.w.reply(t, "还有追问")
        self.settle(t, "随后补充", ["第三方说明"])
        text = self.action("journal", id=t)["markdown"]
        items = ["阅读复现清单", "第一次回答", "原文图表四", "还有追问", "随后补充", "第三方说明"]
        offsets = [text.find(x) for x in items]
        self.assertTrue(all(i >= 0 for i in offsets))
        self.assertEqual(offsets, sorted(offsets))
        self.assertIn("UTC", text)
        for term in ("保留私密笔记", "opaque-local-key", str(self.root), "lease"):
            self.assertNotIn(term, text)

    def test_dossier_escapes_markup_and_has_no_execution_frontmatter(self):
        t = self.save("---\nrunner: codex\n---\n<img src='bad'>")
        self.settle(t, "[测试](https://example.org)", ["<script>"])
        text = self.action("journal", id=t)["markdown"]
        self.assertTrue(text.startswith("# "))
        self.assertNotIn("<img", text)
        self.assertNotIn("<script>", text)
        self.assertNotIn("](https://", text)

    def test_legacy_latest_evidence_is_visible_and_retained_without_assuming_prior_artifacts(self):
        t = self.save()
        self.settle(t, "旧回复", ["已丢失"])
        self.w.reply(t, "第二轮")
        self.settle(t, "新回复", ["可恢复的依据"])
        with self.w.conn(True) as db:
            db.execute("DROP TABLE IF EXISTS event_sources")
        w = self.reopen()
        rows = [e for e in w.get(t)["events"] if e["kind"] == "done"]
        self.assertEqual(rows[0].get("evidence", []), [])
        self.assertEqual(rows[1].get("evidence"), ["可恢复的依据"])
        w.reply(t, "继续")
        self.assertIn("可恢复的依据", str(self.reopen().get(t)["events"]))
        self.assertNotIn("已丢失", str(self.reopen().get(t)["events"]))

    def test_error_during_recording_rolls_back_entire_settlement(self):
        t = self.save()
        lease = self.w.start(t)
        with patch.object(self.w, "_event", side_effect=sqlite3.OperationalError("demo")):
            with self.assertRaises(sqlite3.OperationalError):
                self.w.finish(
                    t,
                    lease,
                    dict(
                        status="done",
                        answer="合成报告",
                        evidence=["未写入"],
                        question="",
                        reflection="missing-source",
                    ),
                )
        job = self.w.get(t)
        self.assertEqual(job["status"], "running")
        self.assertEqual(job["evidence"], [])
        self.assertFalse(self.w.lessons())
        self.w.fail(t, lease, "已恢复")
        self.assertEqual(self.w.get(t)["status"], "failed")
