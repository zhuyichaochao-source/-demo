"""User-scoped offline installation. Run via the Install launcher in the extracted ZIP."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile
from xml.sax.saxutils import escape

SOURCE = Path(__file__).resolve().parents[1]
ASSETS = SOURCE / "assets"
WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"


def install_file(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_file() and path.read_bytes() == data:
        if not WINDOWS:
            path.chmod(mode)
        return
    fd, filename = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(filename, mode)
        os.replace(filename, path)
    finally:
        Path(filename).unlink(missing_ok=True)


def install_text(path, body, mode=0o600):
    install_file(path, body.encode("utf-8"), mode)


def check_package(root):
    # The launcher already checked Python, this script and the manifest.
    files = set()
    for line in (SOURCE / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        sha, name = line.split("  ", 1)
        path = (SOURCE / name).resolve()
        if name in files or not path.is_relative_to(SOURCE) or not path.is_file():
            raise ValueError("Invalid bundle member " + name)
        files.add(name)
        if name == "assets/runtime.tar.gz" and (root / (".runtime-" + sha)).is_file():
            continue
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                raise ValueError("SHA-256 mismatch, extract a fresh copy of " + name)
    data = json.loads((ASSETS / "bundle.json").read_bytes())
    expected = "win-64" if WINDOWS else "osx-arm64" if MAC else "linux-64"
    if data["platform"] != expected or root.name != data["directory"]:
        raise ValueError("Wrong platform or install directory.")
    if MAC and platform.machine() != "arm64":
        raise RuntimeError("This edition requires Apple Silicon.")
    required = {"assets/runtime.tar.gz", "assets/pdbaa.tar.gz", "assets/app.zip",
                "assets/bundle.json", "assets/" + data["chimerax"],
                "scripts/start.py", "scripts/verify.py", "scripts/setup.py",
                "extension/scripts/install.py", "extension/assets/SHA256SUMS", data["vsix"]}
    if expected == "linux-64":
        required.update({"scripts/chimerax-launch", "assets/cx-libs.tar.gz"})
    if not required.issubset(files):
        raise ValueError("Incomplete package manifest.")
    return data, files


def copy_application(root, files):
    with ZipFile(ASSETS / "app.zip") as src:
        for entry in src.infolist():
            if entry.is_dir():
                continue
            p = Path(entry.filename)
            if p.is_absolute() or ".." in p.parts or p.parts[0] != "BioDesk-Web":
                raise ValueError("Invalid application path.")
            install_file(root / "app" / p.relative_to("BioDesk-Web"), src.read(entry))
    for name in sorted(files):
        if name.startswith(("extension/", "docs/")) or name in ("README.md", "NOTICE.md", "assets/bundle.json"):
            install_file(root / name, (SOURCE / name).read_bytes())
    for script in ["start.py", "verify.py"]:
        install_file(root / script, (SOURCE / "scripts" / script).read_bytes())
    if not WINDOWS and not MAC:
        install_file(root / "chimerax-launch", (SOURCE / "scripts/chimerax-launch").read_bytes(), 0o700)


def database(root):
    destination = root / "db"
    receipt = root / ".pdbaa.json"
    if receipt.exists() and os.environ.get("BIODESK_REPAIR") != "1":
        sizes = json.loads(receipt.read_bytes())
        if sizes.get("pdbaa.pin") and all((destination / k).is_file()
                and (destination / k).stat().st_size == v for k, v in sizes.items()):
            return
    destination.mkdir(exist_ok=True, mode=0o700)
    complete = {}
    with tarfile.open(ASSETS / "pdbaa.tar.gz", "r|gz") as src:
        for entry in src:
            if not entry.isfile() or len(Path(entry.name).parts) != 1 or entry.size > 2**31:
                raise ValueError("Unexpected database member.")
            path = destination / Path(entry.name).name
            with src.extractfile(entry) as f, path.open("wb") as out:
                shutil.copyfileobj(f, out, 1024 * 1024)
            complete[path.name] = entry.size
    metadata = json.loads((destination / "pdbaa.pjs").read_bytes())
    if not all(complete.get(k) for k in metadata["files"]):
        raise ValueError("Incomplete pdbaa.")
    install_text(receipt, json.dumps(complete))


def install_mac_image(image, dest):
    with tempfile.TemporaryDirectory(prefix="biodesk-image-") as temp:
        mount = Path(temp) / "image"
        mount.mkdir()
        subprocess.run(["/usr/bin/hdiutil", "attach", "-readonly", "-nobrowse",
                        "-mountpoint", str(mount), str(image)], check=True)
        try:
            app, = [a for a in mount.glob("ChimeraX*.app")
                    if (a / "Contents/MacOS/ChimeraX").is_file()]
            subprocess.run(["/usr/bin/ditto", str(app), str(dest)], check=True)
        finally:
            subprocess.run(["/usr/bin/hdiutil", "detach", str(mount)], check=True)


def graphics(root):
    """Private fallback for minimal Linux desktops, shared by PyMOL and ChimeraX."""
    if WINDOWS or MAC:
        return
    libs = root / "CX-runtime"
    if not (libs / ".complete").is_file() or os.environ.get("BIODESK_REPAIR") == "1":
        libs.mkdir(exist_ok=True, mode=0o700)
        subprocess.run(["tar", "-xzf", str(ASSETS / "cx-libs.tar.gz"), "-C", str(libs)], check=True)
        install_text(libs / ".complete", "1")
    install_text(root / "fonts.conf", '<?xml version="1.0"?>\n<fontconfig>'
                 '<include ignore_missing="yes">/etc/fonts/fonts.conf</include>'
                 '<dir>/usr/share/fonts</dir><dir>' + escape(str(root / "runtime/fonts")) +
                 '</dir><cachedir prefix="xdg">fontconfig</cachedir></fontconfig>\n')


def chimerax(root, data):
    original = ASSETS / data["chimerax"]
    target = root / "ChimeraX"
    if WINDOWS:
        exe = target / "bin/ChimeraX.exe"
        if not exe.exists() or not (root / ".cx-complete").exists():
            # Inno Setup refuses a folder left by an interrupted installation.
            # Preserve that folder and retry only if this installer created it.
            pending = root / ".cx-in-progress"
            if target.is_dir() and pending.is_file():
                saved = Path(tempfile.mkdtemp(prefix="ChimeraX-interrupted-", dir=root))
                target.rename(saved / "ChimeraX")
                print("Preserved incomplete installation ·", saved)
            if not target.exists():
                install_text(pending, data["chimerax"])
            subprocess.run([str(original), "/CURRENTUSER", "/SP-", "/SILENT", "/NORESTART",
                            "/NOICONS", "/DIR=" + str(target)], check=True)
    elif MAC:
        target = root / "ChimeraX.app"
        exe = target / "Contents/MacOS/ChimeraX"
        if not exe.exists() or not (root / ".cx-complete").exists():
            install_mac_image(original, target)
    else:
        exe = target / "usr/lib/ucsf-chimerax/bin/ChimeraX"
        if not exe.is_file() or not (root / ".cx-complete").exists() or os.environ.get("BIODESK_REPAIR") == "1":
            subprocess.run(["dpkg-deb", "-x", str(original), str(target)], check=True)
    if not exe.is_file():
        raise RuntimeError("ChimeraX executable missing at " + str(exe))
    install_text(root / ".cx-complete", data["chimerax"])
    (root / ".cx-in-progress").unlink(missing_ok=True)
    print("ChimeraX ·", exe)


def install_extension(root, args):
    helper = root / "extension/scripts/install.py"
    spec = importlib.util.spec_from_file_location("offline_extension", helper)
    inst = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inst)
    vsix, version, _ = inst.checked_package()
    print("VSIX ·", vsix)
    if args.skip_vscode:
        return "VS Code installation skipped."
    try:
        cli = inst.locate(args.code)
    except FileNotFoundError:
        if args.code:
            raise
        print("VS Code CLI not found. Run Install again when VS Code is available, or use Install from VSIX.")
        return "VS Code CLI unavailable. VSIX saved for later."
    cmd = [sys.executable, "-I", "-B", "-u", str(helper), "--install", "--code", cli]
    for name in ("user_data_dir", "extensions_dir", "profile"):
        value = getattr(args, name)
        if value:
            cmd.extend(["--" + name.replace("_", "-"), value])
    subprocess.run(cmd, check=True)
    return "VS Code extension inventory verified by CLI."


def shortcuts(root):
    if WINDOWS:
        name = "BioDesk.cmd"
        body = ('@echo off\r\nsetlocal DisableDelayedExpansion\r\n'
                'set "PYTHONUTF8=1"\r\n"%~dp0runtime\\python.exe" -I -B "%~dp0start.py" %*\r\n'
                'if errorlevel 1 pause\r\n')
        install_text(root / name, body)
        menu = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/BioDesk.cmd"
        command = ("$dir=(Get-Content -Encoding UTF8 -LiteralPath "
                   "(Join-Path $env:USERPROFILE '.biodesk/install.json') -Raw | ConvertFrom-Json).root; "
                   "& (Join-Path $dir 'runtime/python.exe') -I -B (Join-Path $dir 'start.py'); exit $LASTEXITCODE")
        if not os.environ.get("BIODESK_HOME"):
            install_text(menu, '@echo off\r\n"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" '
                         '-NoProfile -NonInteractive -Command "' + command + '"\r\nif errorlevel 1 pause\r\n')
            return menu
        return root / name
    command = "exec " + shlex.quote(sys.executable) + " -I -B " + shlex.quote(str(root / "start.py")) + ' "$@"\n'
    name = "BioDesk.command" if MAC else "BioDesk"
    launcher = root.parent / name
    install_text(launcher, "#!/bin/sh\n" + command, 0o700)
    if MAC:
        dest = Path.home() / "Applications" / "BioDesk.command"
        install_text(dest, "#!/bin/sh\n" + command, 0o700)
        return dest
    icon = root / "docs/icon.png"
    esc = str(launcher).replace("\\", "\\\\").replace('"', '\\"').replace(chr(96), "\\" + chr(96)).replace("$", "\\$").replace("%", "%%")
    dest = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications/biodesk.desktop"
    install_text(dest, "[Desktop Entry]\nType=Application\nName=BioDesk\n"
                 "Comment=BioDesk local molecular workbench\n"
                 'Exec="' + esc + '"\nIcon=' + str(icon) + "\nTerminal=false\nCategories=Science;Education;\n", 0o700)
    return launcher


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--no-open", action="store_true")
    parser.add_argument("--skip-chimerax", action="store_true")
    parser.add_argument("--skip-vscode", action="store_true")
    parser.add_argument("--code")
    parser.add_argument("--profile")
    parser.add_argument("--user-data-dir")
    parser.add_argument("--extensions-dir")
    parser.add_argument("--full", action="store_true", help="Also render the built-in local demonstration")
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir() or not Path(sys.executable).resolve().is_relative_to((root / "runtime").resolve()):
        raise RuntimeError("Start this installer using the matching Install launcher.")
    data, files = check_package(root)
    print("3/5  Installing the application and pdbaa...")
    copy_application(root, files)
    database(root)
    home = Path(os.environ.get("BIODESK_HOME") or Path.home() / ".biodesk").expanduser().resolve()
    record = home / "install.json"
    if record.exists():
        earlier = json.loads(record.read_bytes())
        if earlier.get("application") != "biodesk" or tuple(map(int, earlier["version"].split("."))) > tuple(map(int, data["version"].split("."))):
            raise RuntimeError("Kept the existing installation record. Check " + str(record))
    errors = []
    print("4/5  Setting up local integrations and checking the private runtime...")
    graphics(root)
    if not args.skip_chimerax:
        try:
            chimerax(root, data)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            errors.append("ChimeraX · " + str(exc))
    else:
        print("ChimeraX installation skipped.")
    test = [sys.executable, "-I", "-B", "-u", str(root / "verify.py")]
    if args.full:
        test.append("--full")
    run = subprocess.run(test, cwd=root)
    if run.returncode:
        errors.append("Local tool check failed. See the specific FAILED lines above.")
    print("5/5  Registering the launchers and checking the VS Code extension...")
    install_text(record, json.dumps(dict(application="biodesk", version=data["version"], root=str(root)),
                                    ensure_ascii=False))
    try:
        print("Launcher ·", shortcuts(root))
    except OSError as exc:
        errors.append("Shortcut · " + str(exc))
    try:
        print(install_extension(root, args))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        errors.append("VS Code · " + str(exc))
    print("Install directory ·", root)
    if not args.no_open:
        opened = subprocess.run([sys.executable, "-I", "-B", str(root / "start.py")], cwd=root)
        if opened.returncode:
            errors.append("Browser launch failed. Open BioDesk from VS Code or the desktop launcher.")
    if errors:
        raise RuntimeError("Installation needs attention.\n" + "\n".join(errors))
    print("BioDesk", data["version"], "ready.")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit("BioDesk · " + str(exc))
