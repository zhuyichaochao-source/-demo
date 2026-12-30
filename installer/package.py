"""Build one user-installable ZIP per platform using a vetted offline input cache."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import stat
from zipfile import ZipFile, ZipInfo, ZIP_STORED, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
WEB = HERE.parent
VERSION = json.loads((WEB / "vscode/package.json").read_bytes())["version"]
PLATFORMS = {
    "linux-64": ("Ubuntu22.04-x64", "ubuntu-22.04", "Install.sh"),
    "win-64": ("Windows-x64", "windows", "Install.cmd"),
    "osx-arm64": ("macOS-AppleSilicon", "mac_arm64", "Install.command"),
}
PD_SHA = "5775979b80b21344acf4163a26f2e6660d6ab648177ce48914b3b5dd6075a489"


def check_viewer_files(plugin):
    # A previously staged web ZIP and VSIX can agree with each other while
    # both lack a newly added server module or still expose the old routes.
    for name in ("cx_surface.py", "cx_surface_export.py", "chimerax_bridge.py",
                 "response_tools.py", "skill_profiles.py", "server.py", "requirements-data.txt", "mol_engine.js"):
        if plugin.read("extension/runtime/" + name) != (WEB / name).read_bytes():
            raise ValueError("Stale viewer runtime " + name)
    for name in ("src/service.js", "src/host.py", "media/webview.js"):
        if plugin.read("extension/" + name) != (WEB / "vscode" / name).read_bytes():
            raise ValueError("Stale viewer extension " + name)


def digest(p):
    if isinstance(p, bytes):
        return sha256(p).hexdigest()
    with p.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def sums(files):
    return "".join(digest(f) + "  " + name + "\n" for name, f in sorted(files.items())).encode()


def archive(destination, files, prefix="install-biodesk/"):
    dest = destination.with_suffix(".part")
    with ZipFile(dest, mode="w", allowZip64=True) as out:
        for name, data in sorted(files.items()):
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError(name)
            info = ZipInfo(prefix + name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            mode = 0o755 if name.endswith((".command", ".sh", "chimerax-launch")) else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            info.compress_type = ZIP_STORED if name.endswith((".gz", ".zst", ".bz2", ".xz", ".tgz", ".zip",
                                                              ".dmg", ".exe", ".deb", ".vsix", ".png")) else ZIP_DEFLATED
            if isinstance(data, bytes):
                out.writestr(info, data)
            else:
                info.file_size = data.stat().st_size
                with data.open("rb") as src, out.open(info, "w") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
    with ZipFile(dest) as z:
        bad = z.testzip()
        if bad or len(z.namelist()) != len(files):
            raise ValueError("Invalid output " + str(bad))
    dest.replace(destination)
    print(destination.name, destination.stat().st_size, digest(destination), flush=True)


def build(platform, cache, support, out, preview=False):
    stage = cache / "stage"
    target = stage / platform
    core = stage / "core"
    label, license_key, boot = PLATFORMS[platform]
    vendor = json.loads((cache / "manifests/cx-production.json").read_bytes())[2][license_key]
    name = Path(vendor["link"]).name
    folder = support / "structbio-tools/chimerax/downloads" if platform == "linux-64" else cache / "downloads/chimerax" / license_key
    cx = folder / name
    if digest(cx) != vendor["sha256"]:
        raise ValueError("UCSF SHA-256 check failed")
    extension = core / "install-biodesk-vscode"
    vsix = "extension/assets/BioDesk-" + VERSION + ".vsix"
    app = core / ("BioDesk-Web-" + VERSION + ".zip")
    payload = target / "runtime.tar.gz"
    db = stage / "shared/pdbaa.tar.gz"
    if digest(db) != PD_SHA:
        raise ValueError("NCBI archive does not match the approved snapshot")
    terms = (cache / "manifests/cx-windows-terms.html").read_text(encoding="utf-8").split("</footer>")[0]
    if "</main>" not in terms or "<script" in terms:
        raise ValueError("Review ChimeraX license")
    files = {
        "assets/runtime.tar.gz": payload, "assets/app.zip": app,
        "assets/pdbaa.tar.gz": db, "assets/" + name: cx,
        "docs/ChimeraX-License.html": (terms + "</footer>\n</body></html>\n").encode(),
        "docs/icon.png": WEB / "vscode/media/icon.png",
        "docs/packages.json": target / "check/runtime/notices/packages.json",
        "docs/Architecture.md": HERE / "Architecture.md",
        "docs/3Dmol-LICENSE.txt": WEB / "3Dmol-LICENSE.txt",
        "extension/scripts/install.py": extension / "scripts/install.py",
        vsix: extension / "assets" / Path(vsix).name,
        "extension/assets/SHA256SUMS": extension / "assets/SHA256SUMS",
    }
    for n in ["setup.py", "start.py", "verify.py"]:
        files["scripts/" + n] = HERE / n
    for n in ["README.md", "SKILL.md", "agents/openai.yaml", "NOTICE.md"]:
        files[n] = HERE / n
    if platform == "linux-64":
        files["scripts/chimerax-launch"] = HERE / "chimerax-launch"
        files["assets/cx-libs.tar.gz"] = target / "cx-libs.tar.gz"
    if (core / "BioDesk-Tech.html").exists():
        files["docs/BioDesk-Tech.html"] = core / "BioDesk-Tech.html"
    with ZipFile(app) as web, ZipFile(files[vsix]) as plugin:
        check_viewer_files(plugin)
        count = 0
        for n in plugin.namelist():
            if n.startswith("extension/runtime/"):
                if web.read("BioDesk-Web/" + n[len("extension/runtime/"):]) != plugin.read(n):
                    raise ValueError("Divergent source " + n)
                count += 1
        if count == 0:
            raise ValueError("Application missing")
    # Install side-by-side when the application, toolchain or installation code changes.
    base = sums(files)
    hashes = {line.split("  ",1)[1]:line[:64] for line in base.decode().splitlines()}
    slug = VERSION + "-" + sha256("".join(hashes[k] for k in
        ("assets/app.zip", "assets/runtime.tar.gz", "scripts/setup.py", vsix)).encode()).hexdigest()[:8]
    meta = dict(application="biodesk", version=VERSION, platform=platform, directory=slug,
                chimerax=name, chimerax_sha256=vendor["sha256"], vsix=vsix,
                launch=boot, shared_files=count, pdbaa="2026-12-08")
    files["assets/bundle.json"] = (json.dumps(meta, ensure_ascii=False, indent=2) + "\n").encode()
    files["SHA256SUMS"] = base + sums({"assets/bundle.json": files["assets/bundle.json"]})
    script = (HERE / ("Install.cmd" if platform == "win-64" else "Install.sh")).read_text(encoding="utf-8")
    values = dict(PLATFORM=platform, LABEL=label, DIRECTORY=slug, VERSION=VERSION, SUMS=digest(files["SHA256SUMS"]),
                  SETUP=hashes["scripts/setup.py"], RUNTIME=hashes["assets/runtime.tar.gz"])
    for k, v in values.items():
        script = script.replace("@" + k + "@", v)
    if platform == "win-64":
        script = script.replace("\n", "\r\n")
    files[boot] = script.encode()
    print(platform, slug, len(files), "members,", count, "shared files", flush=True)
    if preview:
        folder = target / "preview/install-biodesk"
        for n, f in files.items():
            p = folder / n
            p.parent.mkdir(parents=True, exist_ok=True)
            p.unlink(missing_ok=True)
            if isinstance(f, bytes):
                p.write_bytes(f)
            elif f.stat().st_size > 20 * 1024**2:
                os.link(f, p)
            else:
                shutil.copyfile(f, p)
            if n == boot:
                p.chmod(0o700)
        return
    out.mkdir(parents=True, exist_ok=True)
    archive(out / f"BioDesk-{VERSION}-Internal-{label}.zip", files)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("platform", choices=PLATFORMS)
    cli.add_argument("cache", type=Path)
    cli.add_argument("support", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--preview", action="store_true")
    a = cli.parse_args()
    build(a.platform, a.cache.resolve(), a.support.resolve(), a.out.resolve(), a.preview)
