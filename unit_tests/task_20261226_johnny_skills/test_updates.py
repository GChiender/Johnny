import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from johnny.catalog import Catalog, files
from johnny.cli import main


def digest(path):
    hashes = {p.as_posix(): hashlib.sha256(raw).hexdigest() for p, raw in files(path).items()}
    return hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Updates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.input_dest = self.root / "家" / "skills"
        # Windows 的 TEMP 可能使用 8.3 别名。按安装器实际操作的路径核对备份和注入故障。
        self.dest = self.input_dest.resolve()
        self.catalog = Catalog()
        self.first = "johnny-assistant"
        self.second = "johnny-paper-reader"

    def prior(self, *names):
        self.catalog.install(self.input_dest)
        self.fingerprints = {}
        for name in names:
            p = self.dest / name / "SKILL.md"
            p.write_bytes(p.read_bytes() + b"\nLegacy sample.\n")
            self.fingerprints[name] = digest(p.parent)

    def run_install(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                status = main(["install", "--dest", str(self.input_dest), *args])
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, 0, err.getvalue()[:160])
        return json.loads(out.getvalue())

    def manage(self, *, upgrade=True, preview=False):
        fn = getattr(self.catalog, "manage", None)
        self.assertIsNotNone(fn, "需支持仅预览和有备份的升级")
        with patch("johnny.installer.known", return_value=self.fingerprints):
            return fn(self.input_dest, upgrade=upgrade, preview=preview)

    def test_cli_preview_never_creates_a_directory(self):
        result = self.run_install("--preview")
        self.assertTrue(result["preview"])
        self.assertEqual(len(result["installed"]), 20)
        self.assertFalse(self.dest.parent.exists())

    def test_repeat_install_is_idempotent(self):
        self.catalog.install(self.dest)
        state = self.run_install("--upgrade")
        self.assertEqual(len(state["unchanged"]), 20)
        self.assertEqual(state["upgraded"], [])
        self.assertIsNone(state["backup"])

    def test_default_cannot_replace_a_known_version(self):
        self.prior(self.first)
        with self.assertRaises(FileExistsError):
            self.manage(upgrade=False)
        self.assertEqual(digest(self.dest / self.first), self.fingerprints[self.first])

    def test_preview_compares_all_without_touching_any(self):
        self.prior(self.first)
        before = list(self.dest.parent.iterdir())
        report = self.manage(preview=True)
        self.assertEqual(report["upgraded"], [self.first])
        self.assertEqual(report["conflicts"], [])
        self.assertIsNone(report["backup"])
        self.assertEqual(before, list(self.dest.parent.iterdir()))
        self.assertEqual(digest(self.dest / self.first), self.fingerprints[self.first])

    def test_only_known_originals_backed_up(self):
        self.prior(self.first, self.second)
        report = self.manage()
        folder = Path(report["backup"])
        self.assertEqual(folder.parent, self.dest.parent)
        self.assertNotEqual(folder, self.dest)
        self.assertCountEqual([p.name for p in folder.iterdir()], [self.first, self.second])
        for name in self.fingerprints:
            self.assertEqual(digest(folder / name), self.fingerprints[name])
            self.assertEqual(files(self.dest / name), files(self.catalog.pack / name))
        self.assertFalse(self.manage()["upgraded"])

    def test_one_changed_reference_blocks_all(self):
        self.prior(self.first, self.second)
        custom = self.dest / self.second / "references/push-t.md"
        custom.write_text("my edits", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.manage()
        self.assertEqual(custom.read_text(encoding="utf-8"), "my edits")
        self.assertEqual(digest(self.dest / self.first), self.fingerprints[self.first])
        self.assertEqual(list(self.dest.parent.iterdir()), [self.dest])

    def test_conflict_report_lists_unexpected_files_without_reading_contents(self):
        self.prior(self.first, self.second)
        unknown = self.dest / self.second / "private.conf"
        unknown.write_bytes(b"private")
        before = self.manage(preview=True)
        self.assertIn(self.second, before["conflicts"])
        self.assertNotIn("private", str(before))
        self.assertEqual(unknown.read_bytes(), b"private")

    def test_added_file_in_previous_skill_is_not_overwritten(self):
        self.prior(self.second)
        custom = self.dest / self.second / "references/my-note.md"
        custom.write_text("keep", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.manage()
        self.assertTrue(custom.is_file())

    def test_non_directory_collision_does_not_install_other_folders(self):
        self.dest.mkdir(parents=True)
        (self.dest / self.first).write_text("existing", encoding="utf-8")
        report = self.run_install("--upgrade", "--preview")
        self.assertEqual(report["conflicts"], [self.first])
        self.assertFalse((self.dest / self.second).exists())

    def test_mixed_repair_and_upgrade(self):
        self.prior(self.first)
        (self.dest / self.second).rename(self.root / "detached")
        report = self.manage()
        self.assertEqual(report["installed"], [self.second])
        self.assertEqual(report["upgraded"], [self.first])
        self.assertEqual(files(self.dest / self.second), files(self.root / "detached"))

    def test_unrelated_personal_skill_is_untouched(self):
        self.prior(self.first)
        personal = self.dest / "other-skill"
        personal.mkdir()
        (personal / "SKILL.md").write_bytes(b"custom")
        self.manage()
        self.assertEqual((personal / "SKILL.md").read_bytes(), b"custom")

    def test_failure_during_second_publish_restores_both_originals(self):
        self.prior(self.first, self.second)
        rename = Path.rename
        counter = [0]

        def fail_second(path, target):
            if Path(target).parent == self.dest and counter[0] < 2:
                counter[0] += 1
                if counter[0] == 2:
                    raise OSError("synthetic")
            return rename(path, target)

        with patch.object(Path, "rename", fail_second), self.assertRaises(OSError):
            self.manage()
        for name in self.fingerprints:
            self.assertEqual(digest(self.dest / name), self.fingerprints[name])

    def test_changed_during_copy_is_preserved(self):
        self.prior(self.first)
        path = self.dest / self.first / "SKILL.md"
        rename = Path.rename
        seen = []

        def change_before_rename(src, target):
            if src == path.parent and not seen:
                seen.append(True)
                path.write_bytes(b"concurrent change")
            return rename(src, target)

        with patch.object(Path, "rename", change_before_rename), self.assertRaises(FileExistsError):
            self.manage()
        self.assertEqual(path.read_bytes(), b"concurrent change")
