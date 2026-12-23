"""Installer regression tests with synthetic archives, isolated homes and mock OS launchers."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch, Mock
from zipfile import ZipFile

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE.parent), str(HERE)]


def module(name):
    spec = importlib.util.spec_from_file_location("biodesk_test_" + name, HERE / (name + ".py"))
    instance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(instance)
    return instance


setup, verify = module("setup"), module("verify")
import adapters


class ScopedTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="biodesk-installer-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "测试 1.1"
        self.root.mkdir()
        self.assets = self.root / "assets"
        self.assets.mkdir()
        self.meta = dict(application="biodesk", directory=self.root.name, version="1.1.2",
                         platform="linux-64", chimerax="example.bin",
                         vsix="extension/assets/BioDesk.vsix")
        self.manifest = self.assets / "bundle.json"
        self.manifest.write_text(json.dumps(self.meta), encoding="utf8")
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        for key, value in {"WINDOWS": False, "MAC": False, "SOURCE": self.root, "ASSETS": self.assets}.items():
            stack.enter_context(patch.object(setup, key, value))
        stack.enter_context(patch.dict(os.environ, {"BIODESK_REPAIR": "0"}))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))


class PackageChecks(ScopedTest):
    def make_fixture(self):
        members = ("assets/runtime.tar.gz", "assets/pdbaa.tar.gz", "assets/app.zip",
                   "assets/bundle.json", "assets/example.bin", "scripts/start.py", "scripts/verify.py",
                   "scripts/setup.py", "extension/scripts/install.py", "extension/assets/SHA256SUMS",
                   self.meta["vsix"], "scripts/chimerax-launch", "assets/cx-libs.tar.gz")
        sums = []
        for name in members:
            f = self.root / name
            f.parent.mkdir(parents=True, exist_ok=True)
            if not f.is_file():
                f.write_bytes(b"fixture")
            sums.append(hashlib.sha256(f.read_bytes()).hexdigest() + "  " + name + "\n")
        self.sums = self.root / "SHA256SUMS"
        self.sums.write_text("".join(sums), encoding="utf8")
        return members

    def test_intact_manifest_and_changed_file(self):
        names = self.make_fixture()
        self.assertEqual(setup.check_package(self.root), (self.meta, set(names)))
        (self.root / self.meta["vsix"]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            setup.check_package(self.root)

    def test_reject_repeated_and_missing_members(self):
        self.make_fixture()
        lines = self.sums.read_text(encoding="utf8").splitlines(True)
        self.sums.write_text("".join(lines + [lines[0]]), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Invalid bundle"):
            setup.check_package(self.root)
        self.sums.write_text("".join(lines[:-1]), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            setup.check_package(self.root)

    def test_reject_wrong_platform(self):
        self.make_fixture()
        with patch.object(setup, "MAC", True), self.assertRaisesRegex(ValueError, "Wrong platform"):
            setup.check_package(self.root)

    def test_app_archive_stays_inside_destination(self):
        with ZipFile(self.assets / "app.zip", "w") as z:
            z.writestr("BioDesk-Web/../unrelated.txt", "unrelated")
        with self.assertRaisesRegex(ValueError, "Invalid application path"):
            setup.copy_application(self.root, set())
        self.assertFalse((self.root / "unrelated.txt").exists())

    def test_single_file_updates_are_repeatable(self):
        dest = self.root / "docs" / "readme.md"
        setup.install_text(dest, "开")
        original = dest.stat().st_mtime_ns
        setup.install_text(dest, "开")
        self.assertEqual(dest.stat().st_mtime_ns, original)
        setup.install_text(dest, "关闭")
        self.assertEqual(dest.read_text(encoding="utf8"), "关闭")
        self.assertEqual(list(dest.parent.iterdir()), [dest])

    def test_database_receipt_recovers_truncated_file(self):
        data = {"pdbaa.pin": b"index", "pdbaa.pjs": b'{"files":["pdbaa.pin"]}'}
        with tarfile.open(self.assets / "pdbaa.tar.gz", "w:gz") as t:
            for k, v in data.items():
                m = tarfile.TarInfo(k)
                m.size = len(v)
                t.addfile(m, io.BytesIO(v))
        setup.database(self.root)
        p = self.root / "db/pdbaa.pin"
        p.write_bytes(b"x")
        setup.database(self.root)
        self.assertEqual(p.read_bytes(), b"index")

    def test_mac_image_detaches_on_copy_error(self):
        def run(argv, **kwargs):
            if "attach" in argv:
                exe = Path(argv[argv.index("-mountpoint")+1]) / "ChimeraX.app/Contents/MacOS/ChimeraX"
                exe.parent.mkdir(parents=True)
                exe.touch()
            if argv[0] == "/usr/bin/ditto":
                raise subprocess.CalledProcessError(3, argv)
        with patch.object(setup.subprocess, "run", side_effect=run) as spawn:
            with self.assertRaises(subprocess.CalledProcessError):
                setup.install_mac_image(self.root / "image.dmg", self.root / "destination")
            self.assertEqual(spawn.call_args.args[0][:2], ["/usr/bin/hdiutil", "detach"])

    def test_windows_interrupted_target_is_preserved(self):
        pending = self.root / ".cx-in-progress"
        pending.touch()
        target = self.root / "ChimeraX"
        target.mkdir()
        (target / "incomplete.txt").write_bytes(b"partial")
        def run(argv, **kwargs):
            self.assertIn("/DIR=" + str(target), argv)
            self.assertIn("/NORESTART", argv)
            self.assertFalse(target.exists())
            (target / "bin").mkdir(parents=True)
            (target / "bin/ChimeraX.exe").touch()
        with patch.object(setup, "WINDOWS", True), patch.object(setup.subprocess, "run", side_effect=run) as spawn:
            setup.chimerax(self.root, self.meta)
            setup.chimerax(self.root, self.meta)
            self.assertEqual(spawn.call_count, 1)
        self.assertFalse(pending.exists())
        saved, = self.root.glob("ChimeraX-interrupted-*/ChimeraX/incomplete.txt")
        self.assertEqual(saved.read_bytes(), b"partial")


class ToolChecks(ScopedTest):
    def status(self):
        return dict({k: "do not retain raw command output" for k in verify.CHECKS},
                    detected={"tools": {"PyMOL": True, "private": "not for export"}}, failures=[])

    def test_report_contains_only_allowed_fields(self):
        result = self.status()
        verify.write_summary(self.root, result, False)
        raw = (self.root / "tool-check.json").read_bytes()
        view = json.loads(raw)
        self.assertTrue(view["passed"])
        self.assertNotIn("PyMOL PNG", view["checks"])
        self.assertNotIn(b"private", raw)
        self.assertNotIn(b"do not retain", raw)
        self.assertNotIn(str(self.root).encode(), raw)
        self.assertFalse(view["tools_detected"]["VMD"])

    def test_failed_command_separate_from_database_metadata(self):
        result = self.status()
        result["failures"] = ["blastdbcmd -info"]
        verify.write_summary(self.root, result, True)
        view = json.loads((self.root / "tool-check.json").read_bytes())
        self.assertTrue(view["checks"]["pdbaa files"])
        self.assertFalse(view["checks"]["blastdbcmd -info"])
        self.assertFalse(view["passed"])

    def test_incomplete_full_check_never_passes(self):
        result = self.status()
        del result["PyMOL PNG"]
        verify.write_summary(self.root, result, True)
        self.assertFalse(json.loads((self.root / "tool-check.json").read_bytes())["passed"])

    def query(self, dbname, fail=True):
        db = self.root / "pdbaa"
        db.with_suffix(".pin").touch()
        meta = dict(dbname=dbname, description="fixture")
        meta.update({"number-of-sequences": 42, "last-updated": "2026-12-08"})
        db.with_suffix(".pjs").write_text(json.dumps(meta), encoding="utf8")
        runner = Mock(side_effect=subprocess.CalledProcessError(1, "test")) if fail else Mock(
            return_value=subprocess.CompletedProcess([], 0, "Database OK\nVolumes: hidden"))
        with patch.object(adapters, "db", db), patch.object(adapters, "binaries", return_value={"BLAST+": "test"}), \
                patch.object(subprocess, "run", runner):
            result = adapters.invoke({"tool": "BLAST+"})
        self.assertEqual(runner.call_args.kwargs["cwd"], self.root)
        self.assertEqual(runner.call_args.args[0][2], "pdbaa")
        return result

    def test_unavailable_engine_clearly_labels_metadata(self):
        out = self.query("pdbaa")
        self.assertEqual(out["source"], "pjs")
        self.assertIn("42", out["text"])
        self.assertIn("读取失败", out["warning"])

    def test_mismatched_metadata_is_not_shown(self):
        self.assertIn("error", self.query("different"))

    def test_engine_output_has_priority(self):
        self.assertEqual(self.query("pdbaa", False), {"text": "Database OK\n"})


if __name__ == "__main__":
    unittest.main()
