import contextlib
import io
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

from johnny.cli import main

from .test_reading import PAPER, ReadingCase, source


class Limits(ReadingCase):
    def allowed(self, path, size, content="application/json", **extra):
        from johnny.desk import allowed

        headers = {
            "Content-Type": content,
            "Content-Length": str(size),
            "Host": "127.0.0.1:8801",
            "Origin": "http://127.0.0.1:8801",
            **extra,
        }
        try:
            return allowed(headers, 8801, path)
        except TypeError:
            return allowed(headers, 8801)

    def test_local_reader_limits_do_not_apply_to_submitting_tasks(self):
        for path in ("/api/reading", "/api/reading-draft"):
            self.assertTrue(self.allowed(path, 3145728))
            self.assertFalse(self.allowed(path, 3145729))
        for path in ("/api/ask", "/api/remember", "/api/plan", "/api/reading/other"):
            self.assertFalse(self.allowed(path, 32769))

    def test_pdf_stream_can_only_reach_one_route(self):
        self.assertTrue(self.allowed("/api/pdf", 12582912, "application/pdf"))
        self.assertFalse(self.allowed("/api/pdf", 12582913, "application/pdf"))
        self.assertFalse(self.allowed("/api/pdf", 40))
        self.assertFalse(self.allowed("/api/ask", 40, "application/pdf"))
        self.assertFalse(self.allowed("/api/pdf", 200, "application/pdf", Origin="https://example.com"))

    def test_active_desk_reports_optional_pdf_support(self):
        data = self.desk.state()
        self.assertIsInstance(data.get("pdf"), bool)

    def request(self, **kw):
        return self.desk.handle(
            "reading", dict({"sources": [source(PAPER)], "question": "", "mode": "read"}, **kw)
        )

    def test_no_path_or_raw_process_options(self):
        for extra in (
            {"path": "other.pdf"},
            {"save": True},
            {"runner": "shell"},
            {"project": ".."},
            {"sources": [dict(source("示例文字"), path="elsewhere")]},
        ):
            with self.subTest(extra=list(extra)), self.assertRaises(ValueError):
                self.request(**extra)

    def test_input_shape_and_bounds(self):
        for value in (
            [],
            None,
            "a",
            [None],
            [1],
            [[2]],
            [{}],
            [source("  ")],
            [source(83)],
            [source("内容", "")],
            [source("内容", "首行\n次行")],
            [source("内容", "a" * 121)],
            [source("a" * 600001)],
            [source("a\f" * 240 + "b")],
            [source("a" * 400000), source("b" * 300000)],
            [source("正文" + str(k)) for k in range(4)],
        ):
            with self.subTest(t=type(value)), self.assertRaises(ValueError):
                self.request(sources=value)

    def test_mode_and_question(self):
        for kw in (
            {"question": "文" * 241},
            {"question": {}},
            {"mode": "download"},
            {"mode": []},
            {"mode": "compare"},
        ):
            with self.subTest(item=str(kw)[:18]), self.assertRaises(ValueError):
                self.request(**kw)

    def test_secrets_and_invisible_invalid_text(self):
        for raw in ("Some\x00data", "password=" + "x" * 18, "\ud800", "\x1e", "\f\n\f"):
            with self.subTest(n=len(raw)), self.assertRaises(ValueError):
                self.request(sources=[source(raw)])

    def test_at_most_six_excerpts_and_no_raw_overflow(self):
        long_docs = [
            source(
                "\n".join([f"Study {i} reports score {i + n} at station {n}." for i in range(40)]),
                title="测试" + str(n),
            )
            for n in range(3)
        ]
        result = self.analyze(*long_docs, question="score", mode="compare")
        candidates = [r["id"] for doc in result["documents"] for r in doc["matches"]]
        self.assertGreater(len(candidates), 6)
        with self.assertRaises(ValueError):
            self.select(*candidates[:7])
        selected = candidates[:2] + [doc["matches"][0]["id"] for doc in result["documents"][1:]]
        self.assertLessEqual(len(self.select(*selected)["goal"]), 4000)

    def test_compare_requires_two_selected_papers(self):
        docs = self.analyze(
            source(PAPER),
            source("Independent validation had little successful output.", "B"),
            mode="compare",
        )["documents"]
        with self.assertRaises(ValueError):
            self.select(docs[0]["matches"][0]["id"])


class Import(ReadingCase):
    def test_research_filenames_do_not_trigger_secret_filter(self):
        for title in ("Author attribution.md", "Action tokens for robotics.txt", "Tokenization.txt"):
            f = self.root / title
            f.write_text(PAPER, encoding="utf-8")
            with self.subTest(file=title):
                code, out, err = self.command(f)
                self.assertEqual(code, 0, err[:100])
                self.assertTrue(json.loads(out)["documents"][0]["matches"])

    def test_busy_reader_fails_fast_then_allows_recovery(self):
        m = self.module()
        src = b"%PDF-1.4\nlocal"

        def worker(*args, **kwargs):
            with self.assertRaisesRegex(ValueError, "稍后"):
                m.extract_pdf(src)
            return subprocess.CompletedProcess([], 0, json.dumps({"pages": ["ok"]}).encode(), b"")

        with patch("subprocess.run", side_effect=worker):
            self.assertEqual(m.extract_pdf(src)["text"], "ok")
            self.assertEqual(m.extract_pdf(src)["text"], "ok")

    def command(self, *args):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(["read", *map(str, args)])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def module(self):
        from importlib import import_module, util

        self.assertIsNotNone(util.find_spec("johnny.reader_io"), "缺少本机受限文件读取入口")
        return import_module("johnny.reader_io")

    def test_cli_handles_utf8_bom_and_returns_structured_locations(self):
        f = self.root / "笔记.md"
        f.write_text(PAPER, encoding="utf-8-sig")
        code, out, err = self.command(f, "--question", "成功率")
        self.assertEqual(code, 0, err[:200])
        data = json.loads(out)
        self.assertEqual(data["documents"][0]["matches"][0]["page"], 2)
        self.assertNotIn(str(self.root), out)

    def test_cli_selects_markdown_and_handles_missing_files(self):
        f = self.root / "reading.txt"
        self.assertEqual(self.command(f)[0], 2)
        f.write_text(PAPER, encoding="utf-8")
        code, out, err = self.command(f, "--format", "md", "--mode", "reproduce")
        self.assertEqual(code, 0, err[:150])
        self.assertIn("第 2 页", out)
        self.assertIn("reading", out)
        self.assertNotIn(str(self.root), out)

    def test_cli_rejects_invalid_encoding_without_dump(self):
        f = self.root / "notes.txt"
        f.write_bytes(b"\xff\xffprivate text")
        code, _, err = self.command(f)
        self.assertEqual(code, 2)
        self.assertNotIn("private text", err)
        self.assertIn("UTF-8", err)

    def test_reject_secret_path_before_read(self):
        io_module = self.module()
        blocked = self.root / "ID"
        blocked.mkdir()
        for f in (
            self.root / "credentials.json",
            self.root / "tokens.txt",
            blocked / "data.md",
            self.root / ".env",
            self.root / "private.pem",
            self.root / "secrets.pdf",
            self.root / "test.bin",
        ):
            f.write_bytes(b"unrelated fixture")
            with (
                self.subTest(suffix=f.suffix),
                patch.object(Path, "open", side_effect=AssertionError("意外读取")),
                self.assertRaises(ValueError),
            ):
                io_module.load_source(f)

    def test_pdf_header_and_size_checked_before_worker(self):
        m = self.module()
        for data in (b"", "", None, b"html", b"%PDF-1.7\n" + b"x" * 12_582_912):
            with (
                self.subTest(kind=type(data)),
                patch("subprocess.run", side_effect=AssertionError("不应启动")),
                self.assertRaises(ValueError),
            ):
                m.extract_pdf(data)

    def test_worker_has_an_input_limit_and_preserves_blank_pages(self):
        m = self.module()
        result = json.dumps({"pages": ["First page", "", "Third page"]}).encode()
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, result, b"")) as proc:
            src = b"%PDF-1.7\nsample"
            res = m.extract_pdf(src)
        params = proc.call_args
        self.assertIn("-I", params.args[0])
        self.assertLessEqual(params.kwargs["timeout"], 35)
        self.assertEqual(params.kwargs["input"], src)
        self.assertFalse(params.kwargs.get("shell", False))
        self.assertEqual(res["text"], "First page\f\fThird page")
        self.assertEqual(res["blank_pages"], [2])

    def test_timeout_and_worker_errors_hide_untrusted_output(self):
        m = self.module()
        for outcome in (
            subprocess.TimeoutExpired(["fake"], 32),
            OSError("internal test failure"),
            subprocess.CompletedProcess([], 1, b"internal test failure", b"private"),
            subprocess.CompletedProcess([], 0, b"not-json", b"private"),
        ):
            with self.subTest(reason=type(outcome)), patch("subprocess.run", side_effect=[outcome]):
                with self.assertRaises(ValueError) as error:
                    m.extract_pdf(b"%PDF-1.7\nsample")
                self.assertNotIn("private", str(error.exception))
                self.assertNotIn("internal test", str(error.exception))

    def test_scans_or_encrypted_docs_are_not_a_success(self):
        m = self.module()
        for payload in (
            {"pages": ["", " \n"]},
            {"error": "encrypted"},
            {"error": "missing"},
            {"pages": ["a"] * 241},
            {"pages": [4]},
            {"pages": ["page\ffin"]},
        ):
            run = subprocess.CompletedProcess([], 0, json.dumps(payload).encode(), b"")
            with (
                self.subTest(keys=list(payload)),
                patch("subprocess.run", return_value=run),
                self.assertRaises(ValueError),
            ):
                m.extract_pdf(b"%PDF-1.7\nsample")
