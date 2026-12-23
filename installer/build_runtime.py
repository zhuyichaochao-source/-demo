"""Assemble local CPU toolchains from verified downloads, never copy a user's environment.

Requires zstandard for conda-forge and MSYS2 archives. The input directory contains
the pinned manifests and pristine upstream downloads. This build step uses no network.
"""
from pathlib import Path, PurePosixPath
import argparse, base64, hashlib, io, json, os, re, stat, tarfile, zipfile, posixpath
import zstandard as zstd


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def content(archive):
    """Stream tar records. Only ordinary files and relative symlinks are packaged."""
    for entry in archive:
        if entry.isfile():
            yield entry.name, entry.mode & 0o777, archive.extractfile(entry).read()
        elif entry.issym():
            yield entry.name, -1, entry.linkname
        elif entry.islnk() and not entry.name.startswith("ucrt64/share/zoneinfo/"):
            raise ValueError("Inspect archive hard link " + entry.name)


def readz(stream):
    with zstd.ZstdDecompressor().stream_reader(stream) as inp:
        with tarfile.open(fileobj=inp, mode="r|") as t:
            yield from content(t)


def conda(path):
    if path.name.endswith(".conda"):
        with zipfile.ZipFile(path) as z:
            for part in ("info-", "pkg-"):
                name, = [n for n in z.namelist() if n.startswith(part)]
                with z.open(name) as f:
                    yield from readz(f)
    else:
        with tarfile.open(path, mode="r|bz2") as t:
            yield from content(t)


class Bundle:
    def __init__(self, cache, platform):
        self.base = cache
        self.downloads = cache / "downloads"
        self.platform = platform
        self.windows = platform == "win-64"
        self.site = "Lib/site-packages" if self.windows else "lib/python3.12/site-packages"
        self.data = {}
        self.prefixes = {}
        self.sources = []
        self.bins = []

    def add(self, name, mode, data):
        name = name.removeprefix("./")
        if PurePosixPath(name).is_absolute() or ".." in name.split("/") or "\\" in name:
            raise ValueError("Unsafe path " + name)
        if mode == -1:
            if data.startswith("/") or posixpath.normpath(posixpath.join(posixpath.dirname(name), data)).startswith("../"):
                raise ValueError("Unsafe link " + name)
        self.data[name] = mode, data

    def text(self, name, text):
        self.add(name, 0o644, text.encode("utf8"))

    def plan(self):
        plan = self.base / "manifests" / (self.platform + "-plan.json")
        for m in json.loads(plan.read_bytes())["actions"]["LINK"]:
            name = m["name"]
            if self.windows and name == "ucrt":
                # Windows 10 and 11 provide the Universal C Runtime.
                continue
            path = self.downloads / m["subdir"] / m["fn"]
            if digest(path) != m["sha256"]:
                raise ValueError("conda-forge integrity error: " + str(path.name))
            record = {k: m[k] for k in ("name", "version", "build", "url", "license", "sha256")}
            self.sources.append(record)
            meta = {}
            for n, mode, raw in conda(path):
                if n == "info/paths.json":
                    meta = {a["_path"]:a for a in json.loads(raw)["paths"] if "prefix_placeholder" in a}
                if n.startswith("info/"):
                    if n.startswith(("info/licenses/", "info/recipe/")) and mode != -1:
                        self.add("notices/" + name + "/" + n[5:], 0o644, raw)
                    continue
                target = n
                if n.startswith("site-packages/"):
                    target = self.site + "/" + n[14:]
                if n.startswith("python-scripts/"):
                    target = ("Scripts/" if self.windows else "bin/") + n[15:]
                if "/__pycache__/" in n or n.endswith((".pyc", ".pdb", ".pyo")) and not "pymol_path" in n:
                    continue
                if n.startswith(("include/", "Library/include/", "Library/mkspecs/", "mkspecs/", "share/man/",
                                 "share/gtk-doc/", "share/cmake/", "lib/cmake/", "Library/lib/cmake/")):
                    continue
                if n.endswith((".a", ".lib", ".exp", ".prl", ".h", ".hpp", ".pc")):
                    continue
                if n in meta:
                    entry=meta[n]
                    self.prefixes[target] = [entry["file_mode"], entry["prefix_placeholder"]]
                self.add(target, mode, raw)

    def wheel(self):
        marker = {"win-64": "win_amd64", "linux-64": "manylinux_2_34_x86_64",
                  "osx-arm64": "macosx_10_12_universal2"}[self.platform]
        paths = self.downloads / "openmm"
        path, = paths.glob("openmm-*-cp312-cp312-" + marker + ".whl")
        metadata = json.loads((self.base / "manifests/openmm-pypi.json").read_bytes())
        f, = [row for row in metadata["urls"] if row["filename"] == path.name]
        if digest(path) != f["digests"]["sha256"]:
            raise ValueError("OpenMM integrity error")
        self.sources.append(dict(name="OpenMM", version=metadata["info"]["version"],
                                 url=f["url"], sha256=f["digests"]["sha256"], license="MIT and LGPL-3.0-or-later"))
        with zipfile.ZipFile(path) as w:
            for m in w.infolist():
                if not m.is_dir():
                    self.add(self.site + "/" + m.filename, 0o755 if ".so" in m.filename else 0o644, w.read(m))

    def windows_gmx(self):
        msys = json.loads((self.base / "manifests/msys64.json").read_bytes())
        by_name = {v["FILENAME"]: v for v in msys.values()}
        for path in sorted((self.downloads/"msys2").glob("*.pkg.tar.zst")):
            m = by_name[path.name]
            if digest(path) != m["SHA256SUM"]:
                raise ValueError("MSYS2 integrity error " + path.name)
            self.sources.append(dict(name=m["NAME"],version=m["VERSION"],sha256=m["SHA256SUM"],
                                     url="https://repo.msys2.org/mingw/ucrt64/" + path.name,license=m.get("LICENSE","")))
            with path.open("rb") as inp:
                for n, mode, raw in readz(inp):
                    if n.startswith(("ucrt64/bin/", "ucrt64/share/gromacs/", "ucrt64/share/licenses/")):
                        self.add("gmx/" + n[len("ucrt64/"):], mode, raw)
                    if n in (".PKGINFO", ".BUILDINFO"):
                        self.add("notices/" + m["NAME"] + "/" + n, mode, raw)
        if "gmx/bin/gmx.exe" not in self.data:
            raise ValueError("Missing Windows GROMACS")

    def blast(self, ncbi):
        target = "ncbi-blast-2.17.0+"
        def keep(n):
            return n in ("README", "LICENSE", "ncbi_package_info", "BLAST_PRIVACY", "ChangeLog") or \
                n.startswith(("bin/blastp", "bin/blastdbcmd")) or n.endswith((".dll", ".dylib"))
        if self.platform == "linux-64":
            for d in (ncbi, ncbi/"bin"):
                for p in d.iterdir():
                    n = p.relative_to(ncbi).as_posix()
                    if keep(n) and p.is_file():
                        self.add("ncbi/" + n, 0o755 if n.startswith("bin/") else 0o644, p.read_bytes())
            source = target + "-x64-linux.tar.gz"
        else:
            source = target + ("-x64-win64.tar.gz" if self.windows else "-aarch64-macosx.tar.gz")
            with tarfile.open(self.downloads/"ncbi"/source, mode="r|gz") as t:
                for entry in t:
                    n=entry.name.partition("/")[2]
                    if keep(n) and entry.isfile():
                        self.add("ncbi/" + n, 0o755 if n.startswith("bin/") else 0o644, t.extractfile(entry).read())
        self.sources.append(dict(name="NCBI BLAST+ (blastp and blastdbcmd)",version="2.17.0",
            url="https://ftp.ncbi.nlm.nih.gov/blast/executables/blast+/2.17.0/"+source,license="NCBI-PD"))
        for name in ("blastp", "blastdbcmd"):
            if "ncbi/bin/" + name + (".exe" if self.windows else "") not in self.data:
                raise ValueError("Missing " + name)

    def save(self, output):
        output.parent.mkdir(parents=True, exist_ok=True)
        self.text("notices/packages.json", json.dumps(self.sources, indent=2, ensure_ascii=False))
        self.text("relocations.json", json.dumps(self.prefixes, ensure_ascii=False))
        links, files = [], []
        for n, (mode, value) in self.data.items():
            if mode == -1:
                links.append(n)
            else:
                files.append(n)
        print(self.platform, len(files), "files,", len(links), "links,", len(self.prefixes), "prefixes", flush=True)
        with tarfile.open(output, "w:gz", compresslevel=4) as out:
            for name in sorted(files) + sorted(links):
                mode, value = self.data[name]
                item = tarfile.TarInfo("runtime/" + name)
                if mode == -1:
                    if self.windows:
                        raise ValueError("Unresolved symlink on Windows: " + name)
                    item.mode=0o777
                    item.type=tarfile.SYMTYPE
                    item.linkname=value
                    out.addfile(item)
                else:
                    item.size=len(value)
                    item.mode=mode | 0o600
                    out.addfile(item, io.BytesIO(value))
        print(output.name, output.stat().st_size, digest(output), flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("platform", choices=("linux-64","win-64","osx-arm64"))
    parser.add_argument("cache",type=Path)
    parser.add_argument("ncbi",type=Path,help="Official extracted NCBI Linux distribution")
    a=parser.parse_args()
    bundle=Bundle(a.cache,a.platform)
    bundle.plan()
    bundle.wheel()
    if bundle.windows:bundle.windows_gmx()
    bundle.blast(a.ncbi)
    bundle.save(a.cache / "stage" / a.platform / "runtime.tar.gz")
