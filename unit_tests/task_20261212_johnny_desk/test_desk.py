import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from johnny.catalog import Catalog
from johnny.workspace import Workspace


class TimeHints(unittest.TestCase):
    def hint(self, goal):
        return Catalog().plan(Path.cwd(), goal).get("when")

    def test_minutes(self):
        self.assertEqual(self.hint("15 分钟后提醒我喝水"), {"minutes": 15})

    def test_tomorrow_afternoon(self):
        self.assertEqual(self.hint("明天下午3点半提醒我开会"), {"days": 1, "hour": 15, "minute": 30})

    def test_midnight_rollover(self):
        self.assertEqual(self.hint("后天凌晨12点整理周报"), {"days": 2, "hour": 0, "minute": 0})

    def test_not_a_reminder(self):
        self.assertIsNone(self.hint("文中说模型会在10分钟后退出，帮我改写成英文"))

    def test_numerical_time(self):
        self.assertEqual(self.hint("今天 18:05 前交给我"), {"days": 0, "hour": 18, "minute": 5})

    def test_ambiguous_or_invalid(self):
        for goal in ("明天上午，等我确认", "今天26点", "明天下午16点", "明早8:89", "0分钟后提醒我",
                     "提醒我明天八九点开会", "明天10点和后天11点都要去", "今天下午3点到5点"):
            with self.subTest(goal=goal):
                self.assertIsNone(self.hint(goal))

    def test_english_hours(self):
        self.assertEqual(self.hint("Remind me in 2 hours"), {"minutes": 120})


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "现场"
        self.project.mkdir()
        self.state = self.root / "data"


class Console(Fixture):
    def call(self, *args, status=0):
        from johnny.cli import main
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--project", str(self.project), "--state", str(self.state), *args])
        self.assertEqual(code, status, err.getvalue())
        return err.getvalue() if code else out.getvalue()

    def test_preview_no_persistent_state(self):
        parsed = json.loads(self.call("plan", "帮我总结会议"))
        self.assertIn("johnny-brief", parsed["skills"])
        self.assertFalse(self.state.exists())

    def test_add_reply_show_complete(self):
        key = json.loads(self.call("add", "会议", "--skill", "johnny-verify"))["id"]
        self.assertIn("johnny-verify", self.call("show", key))
        self.call("reply", key, "只看结论")
        self.assertIn("只看结论", self.call("show", key))
        self.call("complete", key)
        self.assertEqual(json.loads(self.call("brief"))["next"], [])
        self.assertIn('"done"', self.call("list"))

    def test_export_from_same_project(self):
        key = json.loads(self.call("add", "准备草稿"))["id"]
        self.assertTrue(self.call("export", key).startswith("---\n"))
        self.assertEqual(list(self.project.iterdir()), [])

    def test_recover_command(self):
        self.assertEqual(json.loads(self.call("recover"))["recovered"], 0)

    def test_learn_and_forget(self):
        key = json.loads(self.call("remember", "格式", "简明"))["id"]
        self.assertIn("简明", self.call("lessons"))
        self.call("forget", key)
        self.assertEqual(json.loads(self.call("lessons")), [])

    def test_bad_input_exit_no_trace(self):
        self.assertNotIn("Traceback", self.call("show", "bad-id", status=2))
        self.assertIn("时区", self.call("add", "出门", "--due", "08:30", status=2))

    def test_run_failure_returns_nonzero(self):
        task = json.loads(self.call("add", "一次失败"))["id"]
        with patch("johnny.bridge.executable", side_effect=FileNotFoundError):
            self.call("run", task, status=1)
        self.assertEqual(json.loads(self.call("show", task))["status"], "failed")

    def test_catalog_and_install(self):
        self.assertIn("johnny-assistant", self.call("check"))
        dest = self.root / "test-copy"
        self.call("install", "--dest", str(dest))
        self.assertTrue((dest / "johnny-self-improving/SKILL.md").exists())


class Controller(Fixture):
    def setUp(self):
        super().setUp()
        from johnny.desk import Desk
        self.w = Workspace(self.project, self.state)
        self.d = Desk(self.w)

    def test_dashboard_excludes_project_path(self):
        view = self.d.state()
        self.assertEqual(view["project"], "现场")
        self.assertNotIn(str(self.root), str(view))
        self.assertFalse(view["codex"])
        self.assertIn("johnny-ui-ux", view["skills"])

    def test_no_processing_on_add_and_replay_protection(self):
        data = dict(goal="整理会议纪要", key="one")
        response = self.d.handle("add", data)
        self.assertEqual(response["id"], self.d.handle("add", data)["id"])
        self.assertEqual(response["status"], "ready")
        self.assertEqual(len(self.d.state()["jobs"]), 1)
        with self.assertRaises(ValueError):
            self.d.handle("run", {"id": response["id"]})

    def test_service_does_not_mutate_freeform_arguments(self):
        sample = {"goal": "读取", "key": "one"}
        for extra in ({"project": "elsewhere"}, {"permission": "full"}, {"runner": "other"}, {"key": None}):
            with self.subTest(fields=list(extra)), self.assertRaises(ValueError):
                self.d.handle("add", {**sample, **extra})
        self.assertFalse(self.w.list())

    def test_undocumented_routes_are_not_callable(self):
        for method in ("__dict__", "conn", "forget_all", "serve", "start", "recover"):
            with self.subTest(method=method), self.assertRaises(ValueError):
                self.d.handle(method, {})

    def test_preview_suggests_without_call(self):
        response = self.d.handle("plan", {"goal": "明天9点整理简报"})
        self.assertEqual(response["when"]["hour"], 9)
        self.assertFalse(self.w.list())

    def test_transition_and_reply(self):
        task = self.w.add("检查")["id"]
        self.d.handle("change", {"id": task, "action": "pause"})
        self.d.handle("change", {"id": task, "action": "resume"})
        self.d.handle("reply", {"id": task, "text": "请关注异常"})
        self.assertEqual(self.d.handle("show", {"id": task})["events"][-1]["text"], "请关注异常")

    def test_unknown_and_malformed_data(self):
        for a, data in [("add", []), ("change", {"id": "z", "action": {}}),
                        ("show", {"id": []}), ("reply", {}), ("plan", {"goal": 1})]:
            with self.subTest(action=a), self.assertRaises(ValueError):
                self.d.handle(a, data)

    def test_preference_creation_and_forget(self):
        row = self.d.handle("remember", {"topic": "界面", "text": "高对比度"})
        self.assertEqual(self.d.state()["lessons"][0]["topic"], "界面")
        self.d.handle("forget", {"id": row["id"]})
        self.assertFalse(self.d.state()["lessons"])

    def test_single_background_dispatch(self):
        from johnny.desk import Desk
        calls = []
        desk = Desk(self.w, codex=True, submit=lambda *args: calls.append(args))
        task = self.w.add("对比")["id"]
        self.assertEqual(desk.handle("run", {"id": task})["status"], "running")
        with self.assertRaises(ValueError):
            desk.handle("run", {"id": task})
        self.assertEqual(len(calls), 1)

    def test_failed_dispatch_does_not_orphan_job(self):
        from johnny.desk import Desk
        def error(*args):
            raise RuntimeError("worker busy")
        d = Desk(self.w, codex=True, submit=error)
        task = self.w.add("准备")["id"]
        self.assertEqual(d.handle("run", {"id": task})["status"], "failed")

    def test_restart_recovers_stale_state(self):
        from johnny.desk import Desk
        w = Workspace(self.project, self.state, clock=lambda: 10)
        task = w.add("任务")["id"]
        w.start(task)
        self.assertEqual(Desk(self.w).state()["jobs"][0]["status"], "unknown")


class HttpLimits(unittest.TestCase):
    def request(self, **update):
        from johnny.desk import allowed
        good = {"Host": "127.0.0.1:7500", "Content-Type": "application/json; charset=utf-8",
                "Origin": "http://127.0.0.1:7500", "Content-Length": "20"}
        return allowed({**good, **update}, 7500)

    def test_local_json(self):
        self.assertTrue(self.request())

    def test_reject_foreign_origin_and_host(self):
        for headers in [{"Origin": "null"}, {"Origin": ""}, {"Origin": "http://127.0.0.1:7501"},
                        {"Host": "example.org:7500"}, {"Content-Type": "text/plain"},
                        {"Transfer-Encoding": "chunked"}]:
            with self.subTest(headers=headers):
                self.assertFalse(self.request(**headers))

    def test_size(self):
        for value in ("", "0", "-1", "40.5", "90000", "2" * 5000):
            with self.subTest(length=len(value)):
                self.assertFalse(self.request(**{"Content-Length": value}))



class DirectRequest(Fixture):
    def service(self, **kwargs):
        from johnny.desk import Desk
        self.w = Workspace(self.project,self.state)
        return Desk(self.w,**kwargs)

    def test_offline_mode_never_accepts_direct_execution(self):
        d = self.service()
        with self.assertRaises(ValueError):
            d.handle("ask", {"goal":"请处理","key":"opaque"})
        self.assertEqual(self.w.list(),[])

    def test_direct_request_only_launches_once(self):
        calls = []
        d = self.service(codex=True,submit=calls.append)
        payload = {"goal":"做一份简报","key":"once"}
        try:
            first = d.handle("ask",payload)
        except ValueError as exc:
            self.fail("已启用订阅入口，但不接受用户直接处理任务的请求。"+str(exc))
        second = d.handle("ask",payload)
        self.assertEqual(first["id"],second["id"])
        self.assertEqual(first["status"],"running")
        self.assertEqual(len(calls),1)

    def test_no_implicit_second_run_after_failed_dispatch(self):
        def fail(_):
            raise RuntimeError("test")
        d = self.service(codex=True,submit=fail)
        payload = {"goal":"请准备一份简报","key":"once"}
        try:
            first = d.handle("ask",payload)
        except ValueError as exc:
            self.fail("请求尚未创建失败记录。"+str(exc))
        self.assertEqual(first["status"],"failed")
        second = d.handle("ask",payload)
        self.assertEqual(len(second["events"]),3)
        self.assertEqual(second["id"],first["id"])

    def test_cli_direct_request_has_explicit_offline_error(self):
        from johnny.cli import main
        out, err = io.StringIO(),io.StringIO()
        with patch("johnny.bridge.executable", side_effect=FileNotFoundError), \
                contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            try:
                status = main(["--project",str(self.project),"--state",str(self.state),"ask","整理开发方案"])
            except SystemExit as exc:
                self.fail(f"未能处理自然语言的一次性请求，退出码 {exc.code}")
        self.assertEqual(status,1)
        self.assertEqual(json.loads(out.getvalue())["status"],"failed")

    def test_no_hidden_task_if_busy(self):
        d = self.service(codex=True,submit=lambda fn:None)
        for i in range(2):
            self.w.start(self.w.add(str(i))["id"])
        with self.assertRaisesRegex(ValueError,"两项"):
            d.handle("ask",{"goal":"测试","key":"third"})
        self.assertEqual(len(self.w.list()),2)
