"""Offline structural integrity and parity checks for the three generated internal ZIPs."""
import argparse
import hashlib
import io
import json
from pathlib import PurePosixPath, Path
import re
from zipfile import ZipFile

from package import PLATFORMS, VERSION, PD_SHA


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate_names(archive):
    names = archive.namelist()
    require(len(names) == len(set(names)), "Duplicate ZIP member")
    for name in names:
        path = PurePosixPath(name)
        require(not path.is_absolute() and not set(path.parts) &
                {"..", ".git", ".tools", ".env", "__pycache__", "install.json", "server.json"}
                and "\\" not in name and ":" not in name, "Invalid archive member " + name)
    return set(names)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify(path, arch):
    prefix = "install-biodesk/"
    with ZipFile(path) as outer:
        names = validate_names(outer)
        require(all(n.startswith(prefix) for n in names), "Wrong top level")
        def read(name):
            return outer.read(prefix + name)
        info = json.loads(read("assets/bundle.json"))
        require(info["platform"] == arch and info["version"] == VERSION, "Wrong build label")
        require(info["launch"] == PLATFORMS[arch][2], "Wrong launcher")
        boot = read(info["launch"]).decode("utf8")
        manifest = read("SHA256SUMS")
        require(sha(manifest) in boot and info["directory"] in boot, "Unpinned package")
        require(not re.search("@[A-Z]{3,}@", boot), "Unrendered launcher")
        rows = [line.split("  ", 1) for line in manifest.decode().splitlines()]
        index = {n:s for s, n in rows}
        require(len(rows) == len(index), "Repeated manifest entry")
        require(names == {prefix + n for n in [*index, info["launch"], "SHA256SUMS"]}, "Inventory mismatch")
        for name, target in index.items():
            with outer.open(prefix + name) as f:
                actual = hashlib.file_digest(f, "sha256").hexdigest()
            require(actual == target, "Bad SHA-256 " + name)
        require(index["assets/runtime.tar.gz"] in boot and index["scripts/setup.py"] in boot,
                "Launcher lacks pinned dependencies")
        require(index["assets/" + info["chimerax"]] == info["chimerax_sha256"], "Wrong vendor package")
        require(index["assets/pdbaa.tar.gz"] == PD_SHA, "Wrong pdbaa")
        if arch != "win-64":
            require((outer.getinfo(prefix + info["launch"]).external_attr >> 16) & 0o111, "Not executable")
        require(read("SKILL.md").startswith(b"---\nname: install-biodesk\n"), "Incorrect Codex skill")
        require("docs/BioDesk-Tech.html" in index, "Missing technical briefing")
        tech = read("docs/BioDesk-Tech.html")
        require(b"@@paired" not in tech and tech.count(b"data:image/png;base64,") == 5, "Missing built-in screenshots")
        vsix = info["vsix"]
        require(index[vsix].encode() in read("extension/assets/SHA256SUMS"), "Wrong VSIX hash")
        with ZipFile(io.BytesIO(read("assets/app.zip"))) as app, ZipFile(io.BytesIO(read(vsix))) as plugin:
            for z in app, plugin:
                validate_names(z)
                require(z.testzip() is None, "Invalid embedded file")
            runtime = "extension/runtime/"
            shared = [n for n in plugin.namelist() if n.startswith(runtime)]
            for member in shared:
                require(app.read("BioDesk-Web/" + member[len(runtime):]) == plugin.read(member), "Diverged " + member)
            require(len(shared) == info["shared_files"] == 89, "Unexpected shared entry count")
            required = {"cx_surface.py", "cx_surface_export.py", "chimerax_bridge.py",
                        "response_tools.py", "skill_profiles.py", "requirements-data.txt", "mol_engine.js"}
            require({runtime + name for name in required} <= set(shared), "Missing viewer runtime")
            require(b"/cx-surface" in plugin.read("extension/src/service.js"), "Missing VS Code surface route")
            require(b"/skills" in plugin.read("extension/src/service.js"), "Missing VS Code skills route")
            pkg = json.loads(plugin.read("extension/package.json"))
            require(pkg["version"] == VERSION and pkg["name"] == "biodesk", "Wrong extension")
            commands = [c["command"] for c in pkg["contributes"]["commands"]]
            require(len(set(commands)) == 14 and "biodesk.openBrowser" in commands, "Wrong native commands")
        print(arch, len(names), "members", len(index), "SHA-256 digests", len(shared),
              "shared files", len(commands), "commands · OK", flush=True)
        return index["assets/app.zip"], index[vsix], index["assets/pdbaa.tar.gz"], index["docs/BioDesk-Tech.html"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    root = parser.parse_args().directory
    sets = {verify(root / f"BioDesk-{VERSION}-Internal-{label}.zip", arch)
            for arch, (label, _, _) in PLATFORMS.items()}
    require(len(sets) == 1, "Platforms have divergent web, plugin, database or documentation payloads")
    print("All platforms use identical web, VSIX, database and briefing payloads.")
