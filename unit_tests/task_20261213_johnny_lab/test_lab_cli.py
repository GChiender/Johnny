import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from johnny.cli import main
from .test_lab_routes import LAB


class Offline(unittest.TestCase):
    def test_demos_are_runnable_from_pack(self):
        from johnny.lab import demo
        for skill in LAB:
            with self.subTest(skill=skill):
                r = demo(skill)
                self.assertIsInstance(r,dict)
                self.assertTrue(r)
                json.dumps(r, allow_nan=False)

    def test_cli_json_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "实验.json"
            data.write_text('{"cases":["t"],"k":1,"trials":[]}',encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(main(["lab","agent-eval",str(data)]),0)
            self.assertIsNone(json.loads(buf.getvalue())["trial_rate"])

    def test_cli_example(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["lab","robot-agent","--demo"]),0)
        self.assertFalse(json.loads(out.getvalue())["can_execute"])

    def test_any_skill_name_is_not_a_file_path(self):
        from johnny.lab import analyze
        for bad in ("../outside","__init__","assistant","/tmp/path","x.py",None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                analyze(bad,{})

    def test_non_object_and_missing_fields(self):
        from johnny.lab import analyze
        for skill in LAB:
            for malformed in ([],None,{"no":True}):
                with self.subTest(skill=skill,payload=malformed), self.assertRaises(ValueError):
                    analyze(skill,malformed)

    def test_malformed_json_no_unhandled_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "data.json"
            for raw in ("{", '{"k":1,"k":2}', '{"k":NaN}',"["*4096):
                f.write_text(raw,encoding="utf-8")
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(main(["lab","agent-eval",str(f)]),2)
                self.assertNotIn("Traceback",err.getvalue())

    def test_demo_only_web_endpoint(self):
        from johnny.desk import Desk
        from johnny.workspace import Workspace
        with tempfile.TemporaryDirectory() as tmp:
            d = Desk(Workspace(Path.cwd(),tmp))
            self.assertFalse(d.handle("demo",{"skill":"robot-agent"})["can_execute"])
            with self.assertRaises(ValueError):
                d.handle("demo",{"skill":"robot-agent","path":"outside.json"})
            with self.assertRaises(ValueError):
                d.handle("demo",{"skill":"../path"})
            self.assertEqual(d.state()["jobs"],[])


    def test_workbench_can_edit_demo_data_without_model(self):
        from johnny.desk import Desk
        from johnny.workspace import Workspace
        with tempfile.TemporaryDirectory() as tmp:
            d = Desk(Workspace(Path.cwd(),tmp))
            with self.assertRaises(ValueError):
                d.handle("sample",{"skill":"../outside"})
            try:
                source = d.handle("sample",{"skill":"agent-eval"})
            except ValueError as exc:
                self.fail(f"合法样例应该可载入，实际收到 {exc}")
            value = source["k"]
            self.assertEqual(value,2)
            source["k"] = 1
            r = d.handle("analyze",{"skill":"agent-eval","input":json.dumps(source)})
            self.assertEqual(r["pass_at_k"],.5)
            self.assertEqual(d.handle("sample",{"skill":"agent-eval"})["k"],value)
            self.assertFalse(d.state()["jobs"])

    def test_browser_rejects_extra_keys_and_duplicate_input(self):
        from johnny.desk import Desk
        from johnny.workspace import Workspace
        with tempfile.TemporaryDirectory() as tmp:
            d = Desk(Workspace(Path.cwd(),tmp))
            for raw in ('{"k":1,"k":2}', '{"k":NaN}', '[]', '""'):
                with self.assertRaises(ValueError):
                    d.handle("analyze",{"skill":"agent-eval","input":raw})

    def test_fixture_named_like_credentials_is_refused_before_read(self):
        from johnny.lab import run
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "auth.json"
            f.write_text('{"cases":["t"],"k":1,"trials":[]}',encoding="utf-8")
            for skill in LAB:
                with self.subTest(skill=skill),self.assertRaisesRegex(ValueError,"凭证"):
                    run(skill,f)
