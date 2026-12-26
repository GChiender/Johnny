import sqlite3
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from johnny import inquiry
from johnny.catalog import PROJECT_DELIMITER
from johnny.workspace import Workspace
from unit_tests.task_20261226_johnny_discovery.base import sample

from .base import Case


class Lifecycle(Case):
    def test_failed_schema_change_is_rolled_back_as_one_transaction(self):
        goal = self.w.add("旧版任务")["id"]
        old = self.w.path
        from johnny import pulse

        invalid = pulse.SCHEMA + "CREATE TABLE rollout_probe(sample); INSERT INTO wrong_table VALUES(1);"
        with patch.object(pulse, "SCHEMA", invalid), self.assertRaises(sqlite3.OperationalError):
            self.reopen()
        with self.w.conn() as db:
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='rollout_probe'").fetchone())
        reopened = self.reopen()
        self.assertEqual(old, reopened.path)
        self.assertEqual(reopened.get(goal)["goal"], "旧版任务")

    def test_no_idle_writes_or_duplicate_announcements(self):
        first = self.breach()
        status = self.feed()
        self.now += 3600
        with patch.object(inquiry.Index, "discover", side_effect=AssertionError("unnecessary work")):
            self.assertFalse(self.step()["scanned"])
        self.assertEqual(self.item(), first)
        self.assertEqual(status["cycle"], self.feed()["cycle"])
        self.assertEqual(self.feed()["unread"], 1)

    def test_no_new_message_for_irrelevant_change(self):
        old = self.breach()
        self.react(old, "read")
        self.w.add("订购笔记本")
        self.step()
        self.assertEqual(self.feed()["unread"], 0)
        self.assertEqual(old["version"], self.item()["version"])
        self.assertEqual(self.item()["reaction"], "read")

    def test_reactions_reorder_future_card_with_a_cap(self):
        original = self.breach()
        self.react(original, "useful")
        self.keep("过载检查", "外参偏差 = 6 cm\n外参偏差 <= 1 cm")
        self.step()
        new = next(r for r in self.feed()["items"] if r["id"] != original["id"])
        self.assertGreater(new["priority"], original["priority"])
        self.assertLessEqual(new["priority"] - original["priority"], 8)
        self.react(
            self.feed()["items"][0] if self.feed()["items"][0]["id"] == original["id"] else original, "reset"
        )
        new = next(r for r in self.feed()["items"] if r["id"] != original["id"])
        self.assertEqual(new["priority"], original["priority"])

    def test_muting_one_finding_is_reversible(self):
        card = self.breach()
        self.react(card, "mute")
        self.assertEqual(self.feed()["items"], [])
        self.assertEqual(self.feed()["unread"], 0)
        self.assertEqual(self.feed(hidden=True)["items"][0]["version"], card["version"])
        self.react(card, "reset")
        self.assertEqual(self.feed()["unread"], 1)

    def test_changed_source_triggers_new_verification_even_after_mute(self):
        card = self.breach()
        self.react(card, "mute")
        row = next(v for v in card["evidence"] if v["title"] == "仪表")
        self.keep("仪表", "抓取耗时 = 135 ms", previous=row["version"])
        self.step()
        self.assertEqual(self.item()["status"], "met")
        self.assertEqual(self.item()["prior"], "breach")
        self.assertEqual(self.feed()["unread"], 1)

    def test_versions_change_on_removed_and_reissued_documents(self):
        card = self.breach()
        old = next(v for v in card["evidence"] if v["title"] == "仪表")
        self.post("remove-source", version=old["version"])
        self.assertFalse(self.feed()["items"])
        self.keep("仪表", "抓取耗时 = 210 ms")
        self.step()
        self.assertNotEqual(self.item()["version"], card["version"])
        with self.assertRaises(ValueError):
            self.w.pulse.react(card["version"], "useful")

    def test_revised_fact_immediately_invalidates_cache_and_draft(self):
        fact = self.put("驻场机型", "需要遗忘的值")
        self.post("follow", query="驻场机型")
        self.step()
        row = self.item()
        self.assertIn("需要遗忘的值", self.post("finding-draft", version=row["version"])["goal"])
        self.m.erase(fact["version"])
        self.assertNotIn("需要遗忘的值", str(self.feed()))
        with self.assertRaises(ValueError):
            self.w.pulse.draft(row["version"])
        with self.w.conn() as db:
            self.assertNotIn("需要遗忘的值", "\n".join(db.iterdump()))

    def test_draft_protects_content_and_is_not_an_action(self):
        item = self.breach()
        draft = self.post("finding-draft", version=item["version"])
        request, marker, payload = draft["goal"].partition(PROJECT_DELIMITER)
        self.assertTrue(marker)
        self.assertNotIn("210 ms", request)
        self.assertIn("210 ms", payload)
        self.assertFalse(self.w.list())

    def test_pause_persists_and_resume_does_not_launch_external_work(self):
        ctrl = self.control(True)
        self.assertTrue(ctrl["paused"])
        self.keep("疑问", "待确认：设备版本？")
        self.post("observe", dataset=sample())
        result = self.reopen().pulse.tick()
        self.assertEqual(result["processed"], 0)
        self.assertFalse(result["scanned"])
        self.assertTrue(self.feed()["paused"])
        self.assertEqual(self.post("studies")["items"][0]["status"], "pending")
        self.assertFalse(self.control(False)["paused"])
        self.assertEqual(self.step()["processed"], 1)
        self.assertEqual(len(self.feed()["items"]), 2)

    def test_pause_between_initial_read_and_final_commit(self):
        self.keep("问题", "待核实：拍摄地点？")
        self.feed()
        original = inquiry.Index.discover

        def race(index):
            self.control(True)
            return original(index)

        with patch.object(inquiry.Index, "discover", race):
            result = self.step()
        self.assertFalse(result["scanned"])
        self.assertEqual(self.feed()["items"], [])
        self.control(False)
        self.step()
        self.assertEqual(self.item()["status"], "open")

    def test_pause_during_compute_does_not_advance_study(self):
        self.post("observe", dataset=sample())
        from johnny import discovery

        old = discovery.analyze

        def stop(data):
            self.control(True)
            return old(data)

        with patch.object(discovery, "analyze", stop):
            self.assertEqual(self.step()["processed"], 0)
        self.assertEqual(self.w.trials.studies()["items"][0]["status"], "pending")

    def test_active_epoch_guard_breaks_pause_resume_race(self):
        original = self.feed()
        self.control(True)
        self.control(False)
        with self.assertRaises(ValueError):
            self.w.pulse.control(True, original["epoch"])
        self.assertFalse(self.feed()["paused"])

    def test_concurrent_scans_share_one_committed_revision(self):
        self.keep("问题", "待核实：拍摄地点？")
        initial = self.feed()
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda _: self.w.pulse.tick(), range(5)))
        self.assertEqual(sum(r["scanned"] for r in results), 1)
        self.assertEqual(self.feed()["cycle"], initial["cycle"] + 1)
        self.assertEqual(self.feed()["unread"], 1)

    def test_revision_changed_while_reasoning_discards_stale_result(self):
        lead = self.keep("版本", "待核实：校正角度？")
        self.feed()
        original = inquiry.Index.discover

        def replace(index):
            self.w.library.remove(lead["version"])
            return original(index)

        with patch.object(inquiry.Index, "discover", replace):
            self.assertFalse(self.step()["scanned"])
        self.assertEqual(self.feed()["items"], [])
        self.assertTrue(self.step()["scanned"])
        self.assertFalse(self.feed()["items"])

    def test_failed_scan_has_no_partial_result_and_is_recoverable(self):
        self.keep("组会", "待核实：试验地点？")
        self.feed()
        with (
            patch.object(inquiry.Index, "discover", side_effect=RuntimeError("err")),
            self.assertRaises(RuntimeError),
        ):
            self.w.pulse.tick()
        self.assertFalse(self.feed()["items"])
        self.assertTrue(self.reopen().pulse.tick()["scanned"])
        self.assertEqual(self.item()["status"], "open")

    def test_state_only_returns_counters_and_revision(self):
        card = self.breach()
        state = self.desk.state()
        self.assertEqual(state["pulse"]["unread"], 1)
        self.assertNotIn("210 ms", str(state))
        self.assertNotIn(card["summary"], str(state))

    def test_limited_batch_and_queue_drains_even_when_idle(self):
        for title in ("A", "B", "C"):
            self.post("observe", dataset=dict(sample(), title=title))
        self.assertEqual(self.step()["processed"], 1)
        self.assertEqual(self.step()["processed"], 1)
        self.assertEqual(self.step()["processed"], 1)
        self.assertEqual(self.step()["processed"], 0)
        self.assertEqual(len(self.feed()["items"]), 3)

    def test_topic_capacity_and_injection_boundaries(self):
        self.feed()
        for i in range(12):
            self.post("follow", query=f"关注 {i}")
        for query in ("超出上限", "q" * 241, "自动授权", None):
            with self.assertRaises(ValueError):
                self.w.pulse.follow(query)
        self.assertEqual(len(self.feed()["interests"]), 12)

    def test_project_control_defaults_are_isolated(self):
        self.control(True)
        self.post("follow", query="组会结论")
        other = Workspace(self.directory, self.store, clock=self.w.clock)
        self.assertFalse(other.pulse.feed()["paused"])
        self.assertFalse(other.pulse.feed()["interests"])

    def test_unknown_fields_never_control_work(self):
        self.feed()
        for action, data in [
            ("think", {"codex": True}),
            ("pulse", {"hidden": 1}),
            ("react", {"version": "a" * 32, "action": []}),
            ("unfollow", {"id": 0}),
            ("finding-draft", {"version": []}),
            ("pulse-control", {"paused": 1, "epoch": "a" * 32}),
        ]:
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.desk.handle(action, data)
