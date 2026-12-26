import contextlib
import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from johnny import cli, tour
from johnny.desk import Desk, WEB
from johnny.workspace import Workspace


class Showcase(unittest.TestCase):
    def session(self):
        create = getattr(tour, "session", None)
        self.assertTrue(callable(create), "需要一个独立、退出后回收的真实工作台体验")
        return create()

    def run_demo(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                rc = cli.main([*args, "serve", "--demo", "--port", "0"])
            except SystemExit as exc:
                rc = exc.code
        self.assertEqual(rc, 0, out.getvalue()[-200:])

    def test_page_includes_a_visible_temporary_session_notice(self):
        html = (WEB / "index.html").read_text(encoding="utf8")
        self.assertIn('id="demoBar"', html)
        self.assertIn("合成", html)
        self.assertIn("退出", html)
        self.assertIn("反例", (WEB / "trials.js").read_text(encoding="utf8"))

    def test_cli_ignores_real_locations_even_if_project_does_not_exist(self):
        with tempfile.TemporaryDirectory() as td, patch("johnny.desk.serve", return_value=None) as server:
            project = Path(td) / "missing"
            store = Path(td) / "data"
            self.run_demo("--project", str(project), "--state", str(store))
            self.assertFalse(project.exists())
            self.assertFalse(store.exists())
            server.assert_called_once()
            self.assertFalse(server.call_args.args[0].path.exists())

    def test_cli_unreachable_project_and_stored_user_data_are_untouched(self):
        with tempfile.TemporaryDirectory() as td, patch("johnny.desk.serve", return_value=None):
            root = Path(td)
            user = Workspace(root, root / "state")
            user.memory.put("专有记录", "别处不应出现", "仅限本地")
            before = user.path.read_bytes()
            self.run_demo("--project", str(root), "--state", str(root / "state"))
            self.assertEqual(user.path.read_bytes(), before)
            self.assertFalse(user.list())

    def test_shutdown_cleans_up_even_if_startup_fails(self):
        paths = []

        def fail(w, *args, **kwargs):
            paths.extend([w.project, w.path])
            raise PermissionError("测试用端口忙")

        with patch("johnny.desk.serve", side_effect=fail), contextlib.redirect_stderr(io.StringIO()):
            try:
                self.assertEqual(cli.main(["serve", "--demo"]), 2)
            except SystemExit as exc:
                self.assertEqual(exc.code, 2)
        self.assertEqual(len(paths), 2)
        self.assertFalse(any(p.exists() for p in paths))

    def test_codex_flag_conflicts_explicitly(self):
        with contextlib.redirect_stderr(io.StringIO()), patch("johnny.desk.serve") as server:
            with self.assertRaises(SystemExit):
                cli.arguments().parse_args(["serve", "--demo", "--codex"])
            server.assert_not_called()
        serve = cli.arguments().parse_args(["serve", "--codex"])
        self.assertTrue(serve.codex)
        self.assertIn("demo", vars(serve))

    def test_live_workspace_does_not_offer_fixture_actions(self):
        with tempfile.TemporaryDirectory() as td:
            real = Workspace(Path(td), Path(td) / "store")
            state = Desk(real).state()
            self.assertFalse(state.get("demo"))
            self.assertFalse(real.trials.studies()["items"])
            self.assertFalse(real.memory.registry()["items"])

    def test_full_demo_uses_ordinary_research_and_provides_both_sources(self):
        with patch("subprocess.run", side_effect=AssertionError("不应启动外部执行器")), self.session() as w:
            desk = Desk(w)
            meta = desk.state()["demo"]
            self.assertTrue(meta["synthetic"])
            results = desk.handle("pulse", {})["items"]
            by_type = {r["category"]: r for r in results}
            self.assertIn("23 ms", by_type["metric"]["summary"])
            self.assertEqual(len(by_type["metric"]["evidence"]), 2)
            self.assertEqual(by_type["question"]["prior"], "open")
            self.assertEqual(by_type["question"]["status"], "fact")
            self.assertIn("job", by_type["pattern"])
            self.assertEqual(by_type["study"]["status"], "supported")
            self.assertEqual(by_type["study"]["study"], meta["study"])

    def test_real_learning_is_reversible(self):
        with self.session() as w:
            obj = w.memory.search("小鲸 维护")["facts"][0]
            self.assertIn("项目用语", obj["reason"])
            self.assertGreaterEqual(len(w.memory.history(obj["version"])), 2)
            learned = next(r for r in w.adapt.report()["rules"] if r["cue"] == "小鲸")
            self.assertEqual(learned["state"], "active")
            w.adapt.undo(learned["proof"])
            self.assertFalse(w.memory.search("小鲸 维护")["facts"])

    def test_counterexample_runs_real_review_and_cannot_be_reused(self):
        with self.session() as w:
            demo = Desk(w).state()["demo"]
            args = dict(id=demo["study"], version=demo["version"], text=json.dumps(demo["counterexample"]))
            self.assertEqual(Desk(w).handle("extend-text", args)["status"], "pending")
            self.assertEqual(w.pulse.tick()["processed"], 1)
            study = w.trials.get(args["id"])
            self.assertEqual(study["status"], "revoked")
            self.assertEqual([i["status"] for i in study["history"]], ["supported", "revoked"])
            with self.assertRaises(ValueError):
                Desk(w).handle("extend-text", args)
            with self.assertRaises(ValueError):
                w.trials.replay(study["id"], study["version"], {"环境": "低照度"})

    def test_demo_desk_never_enables_the_executor(self):
        with self.session() as w, patch("subprocess.run", side_effect=AssertionError) as invocation:
            desk = Desk(w, codex=True, submit=invocation)
            self.assertFalse(desk.state()["codex"])
            with self.assertRaises(ValueError):
                desk.handle("ask", {"goal": "提交", "key": "abcd"})
            invocation.assert_not_called()

    def test_independent_demo_runs_do_not_share_any_changes(self):
        def run(i):
            with self.session() as w:
                self.assertFalse(w.memory.search("会话独占")["facts"])
                w.memory.put("会话独占", str(i), "试验记录")
                return w.path, w.memory.search("会话独占")["facts"][0]["text"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.map(run, [123, 456])
        self.assertNotEqual(a[0], b[0])
        self.assertEqual([a[1], b[1]], ["123", "456"])
        self.assertFalse(a[0].exists() or b[0].exists())
