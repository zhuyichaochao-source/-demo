"""Offline release checks. Use the generated installers, never the active VS Code profile."""
import contextlib
from hashlib import sha256
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

EXT = Path(__file__).resolve().parents[1]
WEB = EXT.parent


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="biodesk-release-")
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name) / "BioDesk 测试"
        subprocess.run([sys.executable, "-B", EXT / "scripts/build.py", cls.root],
                       check=True, stdout=subprocess.PIPE, timeout=60)
        cls.vsix = next(cls.root.glob("*.vsix"))
        with ZipFile(cls.vsix) as z:
            z.extractall(cls.root / "expanded")
        cls.ext = cls.root / "expanded/extension"
        cls.package = json.loads((cls.ext / "package.json").read_text(encoding="utf-8"))
        with ZipFile(cls.root / "install-biodesk-vscode.zip") as z:
            z.extractall(cls.root)
        cls.skill = cls.root / "install-biodesk-vscode"
        cls.script = cls.skill / "scripts/install.py"
        spec = importlib.util.spec_from_file_location("installer", cls.script)
        cls.installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.installer)

    def test_guide_matches_packaged_files(self):
        spec = importlib.util.spec_from_file_location("builder", EXT / "scripts/build.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        assets = builder.application()
        lf = assets["index.html"].replace(b"\r\n", b"\n")
        assets["index.html"] = lf.replace(b"\n", b"\r\n")
        builder.check_guide(assets)
        assets["index.html"] += b"<!-- changed -->"
        with self.assertRaisesRegex(ValueError, "index.html"):
            builder.check_guide(assets)

    def test_shared_sources(self):
        with ZipFile(next(self.root.glob("BioDesk-Web-*.zip"))) as web, ZipFile(self.vsix) as ide:
            runtime = "extension/runtime/"
            files = [n[len(runtime):] for n in ide.namelist() if n.startswith(runtime)]
            offline = {"reading_history.py", "offline_activity.py", "offline_chimerax.py",
                       "offline_geometry.py", "offline_web.py"}
            self.assertTrue(offline.isdisjoint(files))
            skill = '.agents/skills/bio-research-workflow/'
            for name in ('SKILL.md', 'scripts/agent_loop.py', 'references/scenes.md', 'references/biodesk-files.md'):
                self.assertIn(skill + name, files)
            self.assertEqual(set(f.name for f in WEB.glob("*.py")) - offline,
                             {f for f in files if "/" not in f and f.endswith(".py")})
            for name in files:
                self.assertEqual(web.read("BioDesk-Web/" + name), ide.read(runtime + name), name)
                self.assertEqual((WEB / name).read_bytes(), ide.read(runtime + name), name)
            for z in (web, ide):
                self.assertFalse(any(set(Path(n).parts) & {".git", ".env", ".tools", "work", "__pycache__"}
                                     for n in z.namelist()))

    def test_native_entrypoints(self):
        info = self.package["contributes"]
        commands = {c["command"] for c in info["commands"]}
        self.assertEqual(len(commands), len(info["commands"]))
        self.assertTrue({"biodesk.open", "biodesk.openFile", "biodesk.attach", "biodesk.diagnostics"} <= commands)
        self.assertTrue({"biodesk.desktopApps", "biodesk.volseg"} <= commands)
        self.assertNotIn("biodesk.syncViews", commands)
        menu, = info["menus"]["explorer/context"]
        self.assertIn(menu["command"], commands)
        pattern = re.search(r"=~ /(.*)/i", menu["when"]).group(1)
        html = (self.ext / "runtime/index.html").read_text(encoding="utf-8")
        self.assertIn('id="desktopApps"', html)
        for old in ('syncViews', 'syncWeb', 'applySync', 'stopSync', 'cxSync'):
            self.assertNotIn(f'id="{old}"', html)
        for ext in re.search(r'id="file"[^>]*accept="([^"]+)"', html).group(1).split(","):
            self.assertRegex(ext.upper(), re.compile(pattern, re.I))
        self.assertFalse(self.package["capabilities"]["untrustedWorkspaces"]["supported"])

    def test_embedded_installer_probe(self):
        raw = self.vsix.read_bytes()
        self.assertEqual(raw, (self.skill / "assets" / self.vsix.name).read_bytes())
        self.assertEqual(sha256(raw).hexdigest(), (self.skill / "assets/SHA256SUMS").read_text().split()[0])
        result = subprocess.run([sys.executable, "-B", self.script, "--check"], cwd=self.root,
                                capture_output=True, timeout=65)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"Backend OK", result.stdout)

    def test_damaged_vsix_is_refused(self):
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            assets = Path(temp)
            (assets / self.vsix.name).write_bytes(self.vsix.read_bytes()[:-1])
            (assets / "SHA256SUMS").write_bytes((self.skill / "assets/SHA256SUMS").read_bytes())
            with patch.object(self.installer, "ASSETS", assets), self.assertRaisesRegex(ValueError, "integrity"):
                self.installer.checked_package()

    def run_installer(self, installed, host="1.90.1", actual=None):
        inst = self.installer
        versions = iter([installed, actual])
        calls = []

        def cli(_, *args):
            calls.append(args[0])
            if args[0] == "--version":
                return host + "\n"
            if args[0] == "--list-extensions":
                version = next(versions)
                return "" if version is None else f"{inst.ID}@{version}\n"
            self.assertEqual(args[0], "--install-extension")
            self.assertEqual(Path(args[1]).read_bytes(), self.vsix.read_bytes())
            return ""

        with patch.object(inst, "invoke", side_effect=cli), patch.object(inst, "probe"), \
                patch.object(inst, "locate", return_value="code"), \
                patch.object(sys, "argv", ["install.py", "--install"]), contextlib.redirect_stdout(io.StringIO()):
            inst.main()
        return calls

    def test_fresh_install_and_upgrade_are_verified(self):
        for old in (None, "0.1.2"):
            calls = self.run_installer(old, actual=self.package["version"])
            self.assertEqual(calls[-2:], ["--install-extension", "--list-extensions"])
        with self.assertRaisesRegex(RuntimeError, "Expected"):
            self.run_installer(None, actual=None)

    def test_same_or_newer_extension_is_kept(self):
        for existing in (self.package["version"], "100.0.1"):
            self.assertNotIn("--install-extension", self.run_installer(existing))

    def test_incompatible_editor_is_rejected(self):
        for host in ("1.84.2", "4.1.2 abc with Code 1.72.0"):
            with self.assertRaisesRegex(RuntimeError, "needs VS Code"):
                self.run_installer(None, host=host)

    def test_node_bridge(self):
        subprocess.run(["node", EXT / "tests/check_bridge.js", self.ext,
                        self.root / "storage", sys.executable], check=True, timeout=90)


if __name__ == "__main__":
    unittest.main()
