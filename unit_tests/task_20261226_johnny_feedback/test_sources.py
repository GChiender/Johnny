import contextlib
import io
import json

from johnny.catalog import SOURCE_DELIMITER
from johnny.cli import main
from johnny.protocol import CHECKS

from .base import Fixture


class Sources(Fixture):
    def test_only_effective_sources_and_no_raw_responses(self):
        k = self.finish("第一项", reflection="untested")
        other = self.finish("第二项" + SOURCE_DELIMITER + "不应显示的片段")
        self.rate(other, "untested")
        result = self.post("signals", id=self.w.lessons()[0]["id"])
        self.assertEqual(result["total"], 2)
        self.assertEqual({r["id"]: r["origin"] for r in result["items"]}, {k: "model", other: "user"})
        self.assertIn("第二项", str(result))
        self.assertNotIn("不应显示", str(result))
        self.assertNotIn("本任务的", str(result))
        self.assertNotIn("goal", str(result))

    def test_no_double_attribution(self):
        k = self.finish(reflection="untested")
        self.rate(k, "untested")
        note = self.w.lessons()[0]
        result = self.post("signals", id=note["id"])
        self.assertEqual([i["origin"] for i in result["items"]], ["user"])
        self.rate(k, "clear")
        self.assertEqual(self.post("signals", id=note["id"])["items"][0]["origin"], "model")

    def test_source_pagination_is_complete(self):
        ids = [self.finish(str(i), reflection="missing-source") for i in range(23)]
        note = self.w.lessons()[0]
        items = self.post("signals", id=note["id"])["items"]
        more = self.post("signals", id=note["id"], offset=20)["items"]
        self.assertEqual(len(items), 20)
        self.assertEqual([item["id"] for item in items + more], ids[::-1])

    def test_invalid_offset_extra_fields_and_cross_project(self):
        self.finish(reflection="missing-source")
        note = self.w.lessons()[0]
        self.assertEqual(self.post("signals", id=note["id"])["total"], 1)
        for data in (dict(offset=True), dict(offset=-1), dict(limit=1), dict(id=[])):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.desk.handle("signals", {"id": note["id"], **data})
        with self.assertRaises(KeyError):
            self.desk.handle("signals", dict(id="unknown"))

    def test_scoped_preview_shows_only_applicable_items(self):
        self.w.remember("格式", "摘要先行")
        self.w.remember("格式", "附页码", skill="johnny-paper-reader")
        self.w.remember("帧", "列像素位置", skill="johnny-robot-agent")
        plan = self.post("plan", goal="精读论文")
        self.assertEqual(plan.get("memory"), ["附页码"])
        k = self.w.add("精读论文")["id"]
        self.assertEqual(self.post("show", id=k).get("memory"), self.context(k)["notes"])
        self.w.reply(k, "改成只做界面设计")
        self.assertEqual(self.post("show", id=k).get("memory"), ["摘要先行"])

    def test_earlier_reviews_do_not_silently_supply_context(self):
        self.rate(self.finish(), "weak-comparison")
        self.assertEqual(self.post("plan", goal="继续分析").get("memory"), [])
        self.rate(self.finish(), "weak-comparison")
        self.finish(reflection="weak-comparison")
        self.assertEqual(self.post("plan", goal="继续分析").get("memory"), [CHECKS["weak-comparison"]])

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(["--project", str(self.project), "--state", str(self.store), *args])
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, 0, err.getvalue()[:150])
        return json.loads(out.getvalue())

    def test_cli_roundtrip(self):
        k = self.finish()
        self.cli("feedback", k, "unclear-scope")
        note = self.w.lessons()[0]
        self.assertEqual(self.cli("signals", note["id"])["items"][0]["id"], k)
        self.cli("feedback", k, "clear")
        self.assertFalse(self.w.lessons())

    def test_cli_stale_receipt_protection(self):
        k = self.finish()
        seq = self.w.get(k)["version"]
        self.cli("feedback", k, "helpful", "--receipt", str(seq))
        self.w.reply(k, "继续")
        self.finish(task=k)
        with contextlib.redirect_stderr(io.StringIO()):
            result = main(
                [
                    "--project",
                    str(self.project),
                    "--state",
                    str(self.store),
                    "feedback",
                    k,
                    "untested",
                    "--receipt",
                    str(seq),
                ]
            )
        self.assertEqual(result, 2)
        self.assertEqual(self.w.get(k)["feedback"]["value"], "helpful")
