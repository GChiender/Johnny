import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from unittest.mock import patch

from .base import Local

DATE = "2030-01-04T09:30+08:00"
LATER = "2030-01-05T09:30+08:00"


class Deadline(Local):
    def version(self, t):
        return self.w.get(t)["events"][-1]["seq"]

    def edit(self, t, due, version=None):
        return self.action(
            "schedule", id=t, due=due, version=self.version(t) if version is None else version
        )

    def test_set_date_then_clear_with_visible_history(self):
        t = self.save()
        updated = self.edit(t, DATE)
        self.assertEqual(updated["due"], datetime.fromisoformat(DATE).timestamp())
        self.assertEqual(updated["events"][-1]["kind"], "schedule")
        self.assertIn("2030", updated["events"][-1]["text"])
        self.assertIsNone(self.edit(t, None)["due"])
        self.assertIn("清除", self.reopen().get(t)["events"][-1]["text"])
        self.assertEqual(self.w.get(t)["status"], "ready")

    def test_same_instant_with_different_offset_is_noop(self):
        t = self.save(due=DATE)
        version = self.version(t)
        self.edit(t, "2030-01-04T01:30Z")
        self.assertEqual(self.version(t), version)

    def test_reschedule_paused_and_waiting_never_starts_work(self):
        t = self.save()
        self.settle(t, wait=True)
        self.assertEqual(self.edit(t, DATE)["status"], "waiting")
        self.w.change(t, "pause")
        self.assertEqual(self.edit(t, None)["status"], "paused")
        self.assertEqual(self.w.change(t, "resume")["question"], "用哪组数据？")

    def test_ready_after_deadline_becomes_attention(self):
        t = self.save()
        self.edit(t, "2024-01-01T00:00+08:00")
        self.assertEqual(self.w.brief()["due"][0]["id"], t)
        self.edit(t, DATE)
        self.assertFalse(self.w.brief()["due"])

    def test_stale_view_does_not_overwrite_user_reply(self):
        t = self.save()
        original = self.version(t)
        self.w.reply(t, "更新范围")
        with self.assertRaisesRegex(ValueError, "更新"):
            self.d.handle("schedule", dict(id=t, due=DATE, version=original))
        self.assertIsNone(self.w.get(t)["due"])

    def test_running_done_and_cancelled_cannot_be_edited(self):
        for action in ("start", "complete", "cancel"):
            t = self.save()
            if action == "start":
                self.w.start(t)
            else:
                self.w.change(t, action)
            with self.subTest(status=action), self.assertRaises(ValueError):
                self.d.handle("schedule", dict(id=t, due=DATE, version=self.version(t)))
            self.assertIsNone(self.w.get(t)["due"])

    def test_invalid_request_is_atomic(self):
        t = self.save()
        item = dict(id=t, due=DATE, version=self.version(t))
        for extra in (
            {"due": True},
            {"due": "2028-12-02T09:00"},
            {"version": "1"},
            {"version": True},
            {"id": 5},
            {"version": -2},
            {"due": []},
            {"due": ""},
            {"delete": True},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.d.handle("schedule", {**item, **extra})
        self.assertEqual(len(self.w.get(t)["events"]), 1)
        self.assertIsNone(self.w.get(t)["due"])

    def test_same_version_only_one_winner_even_with_identical_clock(self):
        t = self.save()
        seq = self.version(t)
        barrier = threading.Barrier(2)

        def attempt(due):
            barrier.wait(timeout=5)
            try:
                self.d.handle("schedule", dict(id=t, due=due, version=seq))
                return "ok"
            except ValueError:
                return "stale"

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(attempt, [DATE, LATER])), ["ok", "stale"])
        self.assertEqual(len(self.w.get(t)["events"]), 2)

    def test_roll_back_if_event_cannot_be_recorded(self):
        t = self.save()
        with patch.object(self.w, "_event", side_effect=sqlite3.OperationalError("demo")):
            try:
                with self.assertRaises(sqlite3.OperationalError):
                    self.d.handle("schedule", dict(id=t, due=DATE, version=self.version(t)))
            except ValueError as exc:
                self.fail(f"有效请求应进入写事务。{exc}")
        self.assertIsNone(self.w.get(t)["due"])

    def test_replay_respects_original_submission_after_new_scope(self):
        t = self.save("读论文", key="stable")
        self.w.reply(t, "改为只做机器人评测")
        try:
            job, lease = self.w.submit_once("读论文", key="stable")
        except ValueError as exc:
            self.fail(f"原请求重放不应因后续补充失效。{exc}")
        self.assertIsNone(lease)
        self.assertEqual(job["id"], t)
        self.assertNotIn("johnny-paper-reader", job["skills"])
        self.assertEqual(len(self.w.list()), 1)

    def test_original_key_preserves_edited_deadline_and_rejects_other_payload(self):
        t = self.save("预演", key="deadline", due=DATE)
        self.edit(t, LATER)
        replay = self.reopen().add("预演", key="deadline", due=DATE)
        self.assertEqual(replay["id"], t)
        self.assertEqual(replay["due"], datetime.fromisoformat(LATER).timestamp())
        with self.assertRaises(ValueError):
            self.w.add("预演", key="deadline", due=LATER)
        with self.assertRaises(ValueError):
            self.w.add("预演", key="deadline", due=DATE, extra=["johnny-verify"])
