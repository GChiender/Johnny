from unittest.mock import patch

from johnny.catalog import SOURCE_DELIMITER
from unit_tests.task_20261226_johnny_discovery.base import cell, sample

from .base import Case


class Proactivity(Case):
    def test_zero_state_is_quiet_and_not_a_fabricated_to_do(self):
        self.step()
        result = self.feed()
        self.assertFalse(result["paused"])
        self.assertEqual(result["items"], [])
        self.assertEqual(result["unread"], 0)
        self.assertEqual(self.w.list(), [])

    def test_unassigned_numeric_issue_is_computed_and_explained(self):
        finding = self.breach()
        self.assertEqual(finding["status"], "breach")
        self.assertEqual(finding["calculation"]["gap"], "60")
        self.assertIn("60 ms", finding["summary"])
        self.assertTrue(finding["reason"])
        self.assertEqual(self.w.list(), [])
        self.assertEqual(self.w.lessons(), [])
        self.assertEqual(self.feed()["unread"], 1)

    def test_passive_publication_without_question_discovers_a_caveat(self):
        self.keep(
            "遮挡抓取论文",
            "We report a success rate of 89% on 100 trials.\n\n"
            "However, our policy fails under severe occlusion. The observations are limited to simulation.",
        )
        self.step()
        row = self.item("caveat")
        self.assertEqual(row["status"], "leads")
        self.assertIn("遮挡抓取论文", row["question"])
        self.assertEqual(len(row["evidence"]), 2)
        self.assertIn("89%", str(row["evidence"]))
        self.assertIn("occlusion", str(row["evidence"]))
        self.assertFalse(self.w.list())

    def test_no_overclaim_from_a_single_observation(self):
        self.keep("概述", "一次记录成功率 86%。")
        self.step()
        self.assertFalse(self.feed()["items"])

    def test_waiting_task_gets_new_fact_without_sending_reply(self):
        record = self.answer("安排组会", wait="值班机型？")
        self.step()
        self.assertFalse(self.feed()["items"])
        self.put("值班机型", "Atlas Q", source="排班表")
        self.step()
        current = self.item("answer")
        self.assertEqual(current["job"], record["id"])
        self.assertEqual(current["status"], "fact")
        self.assertIn("Atlas Q", current["summary"])
        self.assertEqual(self.w.get(record["id"]), record)

    def test_job_without_own_reply_can_use_sourced_older_task(self):
        prior = self.answer("试验记录", "独立电源型号为 BZ-9。", ["工单 74"])
        needs = self.answer("补充设计", wait="独立电源型号？")
        self.step()
        finding = self.item("answer")
        self.assertEqual(finding["job"], needs["id"])
        self.assertEqual(finding["evidence"][0]["job"], prior["id"])
        self.assertEqual(finding["status"], "leads")

    def test_quoted_task_payload_is_not_an_intent(self):
        self.put("相机信息", "已标定")
        self.w.add("整理摘要" + SOURCE_DELIMITER + "相机信息？")
        self.step()
        self.assertFalse(self.feed()["items"])

    def test_inactive_task_has_no_answer_card(self):
        self.put("值班机型", "R2")
        record = self.answer(wait="值班机型？")
        self.w.change(record["id"], "pause")
        self.step()
        self.assertFalse(self.feed()["items"])
        self.w.change(record["id"], "resume")
        self.step()
        self.assertEqual(self.item()["job"], record["id"])
        self.w.change(record["id"], "cancel")
        self.step()
        self.assertFalse(self.feed()["items"])

    def test_does_not_retry_unknown_or_failed_jobs(self):
        self.put("值班机型", "R2")
        task = self.w.add("值班机型？")["id"]
        self.w.fail(task, self.w.start(task), "需要核对")
        self.step()
        self.assertEqual(self.w.get(task)["status"], "failed")
        self.assertFalse(self.feed()["items"])

    def test_duplicate_goals_flag_without_merging_records(self):
        a = self.w.add("整理 观测 资料")
        b = self.w.add("整理  观测 资料")
        self.step()
        row = self.item("duplicate")
        self.assertEqual({x["job"] for x in row["evidence"]}, {a["id"], b["id"]})
        self.assertEqual(len(self.w.list()), 2)
        self.w.change(b["id"], "complete")
        self.step()
        self.assertFalse(self.feed()["items"])

    def test_feedback_drives_new_source_search(self):
        completed = self.answer("抓取成功率", "缺少依据的结论", ())
        self.w.feedback(completed["id"], "missing-source", completed["version"], None)
        self.step()
        self.assertFalse(self.feed()["items"])
        self.keep("试次表", "The success rate was 81% in 100 trials.")
        self.step()
        card = self.item("repair")
        self.assertEqual(card["evidence"][0]["title"], "试次表")
        self.assertEqual(card["job"], completed["id"])
        self.assertEqual(self.w.get(completed["id"])["answer"], "缺少依据的结论")

    def test_no_follow_from_own_feedback_if_already_retracted(self):
        job = self.answer("推理延迟")
        r = self.w.feedback(job["id"], "missing-source", job["version"], None)
        self.w.feedback(job["id"], "clear", job["version"], r["revision"])
        self.keep("试验", "推理延迟 6.4 ms。")
        self.step()
        self.assertFalse(self.feed()["items"])

    def test_open_inquiry_revisited_without_reassigning(self):
        self.keep("待办", "待核实：项目台架编号？")
        self.step()
        first = self.item()
        self.assertEqual(first["status"], "open")
        self.react(first, "read")
        self.put("项目台架编号", "RX5")
        self.step()
        second = self.item()
        self.assertEqual(second["id"], first["id"])
        self.assertNotEqual(second["version"], first["version"])
        self.assertEqual(second["status"], "fact")
        self.assertEqual(second["prior"], "open")
        self.assertEqual(self.feed()["unread"], 1)

    def test_deadline_reevaluation_works_without_new_mutation(self):
        self.put("驻场平台", "Atlas-X", expires=self.iso(86405))
        self.step()
        self.assertFalse(self.feed()["items"])
        self.now += 6
        self.step()
        near = self.item("expiry")
        self.assertEqual(near["status"], "expiring")
        self.now += 86400
        self.assertNotIn("Atlas-X", str(self.feed()))
        self.step()
        self.assertEqual(self.item("expiry")["status"], "expired")
        self.assertNotIn("Atlas-X", str(self.feed()))

    def test_observation_full_closed_loop_and_regression(self):
        self.post("observe", dataset=sample())
        self.assertEqual(self.step()["processed"], 1)
        current = self.item("study")
        self.assertEqual(current["status"], "supported")
        entry = self.post("study", id=current["study"])
        self.post("extend", id=entry["id"], version=entry["version"], rows=[cell(99, new=20, stage="test")])
        self.step()
        after = self.item("study")
        self.assertEqual(after["status"], "revoked")
        self.assertEqual(after["prior"], "supported")
        self.assertIn("撤回", after["summary"])

    def test_factual_problem_outranks_weak_signals(self):
        self.keep("名单", "待确认：部门抽签时间？")
        self.breach()
        self.assertEqual(self.feed()["items"][0]["status"], "breach")

    def test_explicit_interest_with_stop(self):
        first = self.post("follow", query="BETA 抓取时延")
        second = self.post("follow", query="beta  抓取时延")
        self.assertEqual(first["id"], second["id"])
        self.step()
        self.assertEqual(self.item("follow")["status"], "open")
        self.keep("更新", "BETA 抓取时延保持为 20 ms。")
        self.step()
        self.assertEqual(self.item("follow")["status"], "leads")
        self.post("unfollow", id=first["id"])
        self.step()
        self.assertFalse(self.feed()["items"])
        self.assertFalse(self.feed()["interests"])

    def test_pulse_never_delegates_or_runs_external_programs(self):
        self.keep("文档", "待确认：组会地点？")
        self.put("组会地点", "校内")
        with (
            patch("subprocess.run", side_effect=AssertionError("child")),
            patch("socket.create_connection", side_effect=AssertionError("network")),
            patch("johnny.bridge.invoke", side_effect=AssertionError("subscription")),
        ):
            self.step()
            self.assertEqual(self.item()["status"], "fact")
        self.assertFalse(self.w.list())
