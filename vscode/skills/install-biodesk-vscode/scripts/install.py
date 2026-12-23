"""Install the local BioDesk VSIX and verify VS Code's extension inventory."""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile

SKILL = Path(__file__).resolve().parents[1]
ASSETS = SKILL / "assets"
ID = "biodesk-local.biodesk"


def checked_package():
    bundles = list(ASSETS.glob("*.vsix"))
    if len(bundles) != 1:
        raise ValueError("The skill must contain exactly one VSIX.")
    package = bundles[0]
    sha, name = (ASSETS / "SHA256SUMS").read_text(encoding="utf-8").strip().split(maxsplit=1)
    if name != package.name or hashlib.sha256(package.read_bytes()).hexdigest() != sha:
        raise ValueError("VSIX integrity check failed. Obtain a fresh copy of the installer.")
    with zipfile.ZipFile(package) as z:
        if z.testzip() or len(set(z.namelist())) != len(z.namelist()):
            raise ValueError("The extension archive is damaged.")
        info = json.loads(z.read("extension/package.json"))
        if info["publisher"] + "." + info["name"] != ID:
            raise ValueError("Unexpected extension identity.")
    minimum = info["engines"]["vscode"].removeprefix("^")
    return package, info["version"], minimum


def probe(package):
    # Test the exact copy of the backend that will be installed. Never use
    # an existing BioDesk service, user job directory, or model account.
    with tempfile.TemporaryDirectory(prefix="biodesk-check-") as tmp:
        root = Path(tmp).resolve()
        with zipfile.ZipFile(package) as z:
            for name in z.namelist():
                if not name.startswith(("extension/runtime/", "extension/src/host.py")):
                    continue
                path = (root / name).resolve()
                if not path.is_relative_to(root):
                    raise ValueError("Unexpected file in VSIX.")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(z.read(name))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("BIODESK_", "PYTHONPATH", "PYTHONHOME"))}
        env.update(BIODESK_SIM_HOME=str(root / "jobs"), BIODESK_INSTALL_PROBE="1",
                   PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        host = root / "extension" / "src" / "host.py"
        proc = subprocess.Popen([sys.executable, "-B", "-u", str(host)], cwd=root, env=env,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        line = queue.Queue()
        def handshake():
            for item in proc.stdout:
                if item.startswith("BIODESK_READY "):
                    line.put(item.split(" ", 1)[1])
                    return
            line.put(None)
        try:
            threading.Thread(target=handshake, daemon=True).start()
            try:
                answer = line.get(timeout=40)
            except queue.Empty:
                raise RuntimeError("Timed out starting the packaged Python service.") from None
            if not answer:
                raise RuntimeError("The bundled service could not start with " + sys.executable)
            data = json.loads(answer)
            port = data["port"]
            con = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
            try:
                con.request("POST", "/tool", '{"tool":"status"}',
                            {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
                res = con.getresponse()
                if res.status != 200 or "tools" not in json.loads(res.read()):
                    raise RuntimeError("BioDesk self-check failed.")
            finally:
                con.close()
            print("Backend OK · Python", data["python"], "·", sys.executable)
        finally:
            proc.stdin.close()
            try:
                proc.wait(4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            proc.stdout.close()


def locate(preferred):
    if preferred:
        found = shutil.which(preferred)
        if not found:
            raise FileNotFoundError("VS Code CLI not found: " + preferred)
        return os.path.abspath(found)
    common = []
    if sys.platform == "darwin":
        common = [Path(base) / "Visual Studio Code.app/Contents/Resources/app/bin/code"
                  for base in ("/Applications", Path.home() / "Applications")]
    elif os.name == "nt":
        for key, tail in [("LOCALAPPDATA", "Programs"), ("ProgramFiles", ""), ("ProgramFiles(x86)", "")]:
            if os.environ.get(key):
                common.append(Path(os.environ[key]) / tail / "Microsoft VS Code" / "bin" / "code.cmd")
    else:
        common = [Path("/usr/bin/code"), Path("/usr/share/code/bin/code"), Path("/snap/bin/code")]
    for p in common:
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    found = shutil.which("code")
    if found:
        return os.path.abspath(found)
    raise FileNotFoundError("VS Code CLI missing. Pass --code with its full path.")


def invoke(cli, *flags):
    result = subprocess.run([*cli, *flags], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", timeout=150)
    if result.returncode:
        raise RuntimeError(result.stdout.strip()[-900:] or "VS Code CLI failed.")
    return result.stdout


def installed(cli):
    for row in invoke(cli, "--list-extensions", "--show-versions").splitlines():
        key, _, version = row.strip().partition("@")
        if key.lower() == ID:
            return version
    return None


def check_host_version(cli, minimum):
    # Desktop prints the version on its own line. code-server reports both
    # its own version and the embedded VS Code version on a single line.
    report = invoke(cli, "--version")
    match = re.search(r"(?im)\bwith Code (\d+\.\d+\.\d+)", report)
    if not match:
        match = re.search(r"(?m)^(\d+\.\d+\.\d+)(?:-\S+)?\s*$", report)
    if match:
        engine = match.group(1)
        if tuple(map(int, engine.split("."))) < tuple(map(int, minimum.split("."))):
            raise RuntimeError(f"Found VS Code {engine}. This extension needs VS Code {minimum} or later.")
        print("VS Code", engine)
    else:
        print("Could not identify the editor version. The CLI will check compatibility.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install", action="store_true", help="Install and verify the local extension")
    mode.add_argument("--check", action="store_true", help="Only verify the offline package and backend")
    parser.add_argument("--code", help="VS Code executable or CLI path")
    parser.add_argument("--profile", help="Target VS Code profile")
    parser.add_argument("--extensions-dir", type=Path, help="Use a custom extensions directory")
    parser.add_argument("--user-data-dir", type=Path, help="Use a custom VS Code user-data directory")
    options = parser.parse_args()
    if sys.version_info < (3, 10):
        raise RuntimeError("Please use Python 3.10 or later.")
    package, version, minimum = checked_package()
    print("Package OK ·", ID + "@" + version)
    probe(package)
    if not options.install:
        return
    cli = [locate(options.code)]
    for key in ["profile", "extensions_dir", "user_data_dir"]:
        value = getattr(options, key)
        if value:
            cli.extend(["--" + key.replace("_", "-"), str(value.resolve() if isinstance(value, Path) else value)])
    print("CLI ·", cli[0])
    if options.profile:
        print("Profile ·", options.profile)
    check_host_version(cli, minimum)
    current = installed(cli)
    if current == version:
        print("Already installed and verified ·", ID + "@" + version)
        return
    if current:
        try:
            if tuple(map(int, current.split("."))) > tuple(map(int, version.split("."))):
                print("Kept newer installation ·", ID + "@" + current)
                return
        except ValueError:
            raise ValueError("Existing version requires review: " + current) from None
    invoke(cli, "--install-extension", str(package), "--force")
    actual = installed(cli)
    if actual != version:
        raise RuntimeError(f"Expected {ID}@{version}, found {actual or 'no installation'}.")
    print("Installed and verified ·", ID + "@" + version)
    print("Command Palette → BioDesk: 打开工作台")


if __name__ == "__main__":
    # Keep installation usable when a Windows CLI redirects to a legacy code page.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        sys.exit("BioDesk: " + str(exc))
