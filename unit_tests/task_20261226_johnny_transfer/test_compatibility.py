import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from johnny import installer
from johnny.catalog import Catalog, files


class Compatibility(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dest = Path(directory.name).resolve() / "skills"
        self.catalog = Catalog()
        self.name = "johnny-assistant"
        self.doc = self.dest / self.name / "SKILL.md"

    def manifests(self):
        base = Path(installer.__file__).resolve().parent
        versions = [base / name for name in ("v0.1.0.json", "v0.2.0.json")]
        self.assertTrue(all(p.is_file() for p in versions), "需要两个旧版本的真实摘要清单")
        return [json.loads(p.read_text(encoding="utf8")) for p in versions]

    def test_original_known_file_keeps_both_legacy_releases(self):
        first, second = self.manifests()
        self.assertEqual(len(second), 20)
        manifest = (json.dumps(second, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
        self.assertEqual(
            hashlib.sha256(manifest).hexdigest(),
            "2553e9efc0012b21010e5d7ef466cd32682184a454385789c45ff6cc2f73368f",
        )
        self.assertNotEqual(first[self.name], second[self.name])
        known = installer.known()
        for old in [first, second]:
            for name, digest in old.items():
                self.assertIn(digest, known[name])

    def test_eight_distinct_skill_contracts_updated(self):
        _, second = self.manifests()
        changes = {k for k, v in second.items() if installer.digest(files(self.catalog.pack / k)) != v}
        self.assertEqual(
            changes,
            {
                "johnny-" + name
                for name in (
                    "assistant",
                    "brief",
                    "self-improving",
                    "research",
                    "agent-eval",
                    "paper-reader",
                    "experiment",
                    "robot-agent",
                )
            },
        )

    def test_upgrade_keeps_exact_previous_content_and_is_idempotent(self):
        self.catalog.install(self.dest)
        latest = self.doc.read_bytes()
        old = latest + b"\nPrevious example.\n"
        self.doc.write_bytes(old)
        fingerprint = installer.fingerprint(self.doc.parent)
        with patch.object(installer, "known", return_value={self.name: frozenset(["a" * 64, fingerprint])}):
            plan = self.catalog.manage(self.dest, upgrade=True, preview=True)
            self.assertEqual(plan["upgraded"], [self.name])
            self.assertEqual(self.doc.read_bytes(), old)
            self.assertFalse(list(self.dest.parent.glob("johnny-backup-*")))
            real = self.catalog.manage(self.dest, upgrade=True)
            self.assertEqual((Path(real["backup"]) / self.name / "SKILL.md").read_bytes(), old)
            self.assertEqual(self.doc.read_bytes(), latest)
            self.assertEqual(len(self.catalog.manage(self.dest, upgrade=True)["unchanged"]), 20)

    def test_legacy_digest_for_a_different_skill_is_rejected(self):
        self.catalog.install(self.dest)
        self.doc.write_bytes(self.doc.read_bytes() + b"\nCustom\n")
        fingerprint = installer.fingerprint(self.doc.parent)
        with patch.object(installer, "known", return_value={"johnny-research": frozenset([fingerprint])}):
            with self.assertRaises(FileExistsError):
                self.catalog.manage(self.dest, upgrade=True)
        self.assertTrue(self.doc.read_bytes().endswith(b"Custom\n"))

    def test_do_not_upgrade_on_mere_substring(self):
        self.catalog.install(self.dest)
        self.doc.write_bytes(self.doc.read_bytes() + b"\nCustom example\n")
        fingerprint = installer.fingerprint(self.doc.parent)
        with patch.object(installer, "known", return_value={self.name: "x" + fingerprint}):
            self.assertIn(self.name, self.catalog.manage(self.dest, upgrade=True, preview=True)["conflicts"])
