import contextlib
import io
import json

from johnny.cli import main

from .base import Local


class Commands(Local):
    def cli(self, *args):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(["--state", str(self.store), "--project", str(self.project), *args])
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, 0, err.getvalue()[:148])
        return out.getvalue()

    def test_deadline_command(self):
        t = self.save()
        job = json.loads(self.cli("deadline", t, "2029-01-01T09:00+08:00"))
        self.assertGreater(job["due"], self.now)
        self.assertIsNone(json.loads(self.cli("deadline", t, "--clear"))["due"])

    def test_search_by_user_message(self):
        t = self.save("周会")
        self.w.reply(t, "明天讨论指标体系")
        self.assertEqual(json.loads(self.cli("find", "指标"))["items"][0]["id"], t)

    def test_journal_works_without_exporting_a_runner(self):
        t = self.save("周会")
        output = self.cli("journal", t)
        self.assertIn("周会", output)
        self.assertNotIn("runner: codex", output)

    def test_remember_scoped(self):
        row = json.loads(self.cli("remember", "论文", "补全出处", "--skill", "johnny-paper-reader"))
        self.assertEqual(row["skill"], "johnny-paper-reader")
        self.assertEqual(self.context(self.save("读论文"))["notes"], ["补全出处"])

    def test_desk_surface_does_not_poll_the_full_excerpts(self):
        from johnny.catalog import SOURCE_DELIMITER

        t = self.save("准备读书会" + SOURCE_DELIMITER + "仅出现在详情的证据")
        self.assertNotIn("仅出现在详情", str(self.d.state()))
        self.assertIn("仅出现在详情", self.d.handle("show", {"id": t})["goal"])
