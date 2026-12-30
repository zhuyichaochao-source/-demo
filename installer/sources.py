"""Curate companion source archives without copying user data or private assets."""
import argparse
import json
from pathlib import Path
import tarfile
from zipfile import ZipFile
from package import archive, digest, sums, VERSION, PLATFORMS, HERE, WEB


def as_json(data):
    return (json.dumps(data,indent=2,ensure_ascii=False) + "\n").encode()


def notices(cache, files):
    for arch in PLATFORMS:
        runtime = cache / "stage" / arch / "runtime.tar.gz"
        with tarfile.open(runtime,"r|gz") as t:
            for m in t:
                if not m.isfile() or not m.name.startswith(("runtime/notices/","runtime/gmx/share/licenses/",
                                                            "runtime/ncbi/LICENSE","runtime/ncbi/BLAST_PRIVACY")):
                    continue
                files["build/" + arch + "/" + m.name.removeprefix("runtime/")] = t.extractfile(m).read()
    for title in ("GPL-2","GPL-3","LGPL-2","LGPL-2.1","LGPL-3","MPL-2.0","MPL-1.1","GFDL-1.3"):
        files["licenses/" + title + ".txt"] = Path("/usr/share/common-licenses") / title


def upstream(cache, support, out):
    files = {}
    records = []
    for row in json.loads((cache / "manifests/source-archives.json").read_bytes()):
        file = cache / "downloads/oss" / row["file"]
        sha = digest(file)
        if row.get("sha256") and sha != row["sha256"]:
            raise ValueError("Source integrity failed " + row["file"])
        if not file.stat().st_size or (file.name.endswith(".zst") and file.open("rb").read(4) != b"\x28\xb5\x2f\xfd"):
            raise ValueError("Invalid source package " + file.name)
        records.append({**row, "sha256":sha})
        files["archives/"+file.name] = file
    base = support / "structbio-tools"
    wanted = {"pymol-open-source-3.1.0.tar.gz","gromacs-2026.4.tar.gz","openmm-8.6.1.tar.gz","ncbi-blast-2.17.0+-src.tar.gz"}
    for row in json.loads((base / "manifest.json").read_bytes())["packages"]:
        name = Path(row["path"]).name
        if name not in wanted:
            continue
        file = base / "sources" / name
        if digest(file) != row["sha256"]:
            raise ValueError("Invalid upstream source " + name)
        records.append(dict(name=row["name"],url=row["url"],file=name,sha256=row["sha256"]))
        files["archives/"+name] = file
        wanted.remove(name)
    if wanted:
        raise ValueError(str(wanted))
    print("Upstream archives",len(records),flush=True)
    files["source-index.json"] = as_json(records)
    notices(cache, files)
    files["README.md"] = """# BioDesk 第三方源码

本归档供内测接收人审阅和重构建。安装工作台只需要对应平台的一体包。

- archives 中保留主要第三方开源软件、编译工具运行库与有关依赖的源码压缩文件。source-index.json 记录上游地址和 SHA-256。
- build 中按平台列出软件包和运行时所保留的构建配方、补丁、许可。使用 conda-forge 的包可以在相应的 recipe 或 recipe/parent 中查阅编译选项。MSYS2 源码包为 src.tar.zst，包含 PKGBUILD。通用许可文本在 licenses 中。
- Windows GROMACS 使用 MSYS2 UCRT 构建，另两个平台使用 conda-forge。运行时通过文件筛选和目录组装构建，打包源码见 BioDesk 的 Source ZIP。
- Ubuntu 补充图形库在安装后 CX-runtime/usr/share/doc 中保留对应软件包的版权及上游说明。可由 Ubuntu 22.04 对应源包取得发行补丁。
- 未包含 ChimeraX、VMD、NAMD、CHARMM、用户数据、模型权重或任何访问凭据。不得据此归档推定其他程序适用相同许可。
""".encode()
    files["SHA256SUMS"] = sums(files)
    archive(out / ("BioDesk-" + VERSION + "-ThirdParty-Sources.zip"), files, "third-party-sources/")


def project(cache, out):
    # Only include the packaged application and known development directories.
    web = cache / "stage/core" / ("BioDesk-Web-" + VERSION + ".zip")
    with ZipFile(web) as z:
        files={n.removeprefix("BioDesk-Web/"):z.read(n) for n in z.namelist()}
    # The running app needs only the generated bundles. Keep their build
    # inputs and license in the source archive without traversing node_modules.
    viewer_sources = """
        build.cjs package.json package-lock.json chart_data.mjs charts.js
        mol_engine.js state_tree.js display_state.js camera_bookmarks.js
        protein_viewer.js cx_client.js cx_mesh.js sequence.js
        i18n.js i18n_features.js i18n_molstar.js i18n_panels.js
        molstar-4.8/LICENSE molstar-4.8/outlines.frag.js molstar-4.8/postprocessing.frag.js
        molstar-4.8/ssao.frag.js molstar-4.8/ssao-blur.frag.js
    """.split()
    for name in viewer_sources:
        p = WEB / "src" / name
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(WEB):
            raise ValueError("Missing or unsafe viewer source " + name)
        files["src/" + name] = p.read_bytes()
    for directory in (WEB / "vscode", HERE):
        for p in directory.rglob("*"):
            if not p.is_file() or p.is_symlink() or "__pycache__" in p.parts:
                continue
            if p.suffix not in (".py",".js",".json",".md",".yaml",".html",".png",".svg",".cmd",".sh") and p.name!="chimerax-launch":
                continue
            files[p.relative_to(WEB).as_posix()] = p.read_bytes()
    for arch in PLATFORMS:
        plan=json.loads((cache / "manifests" / (arch+"-plan.json")).read_bytes())
        keys=("name","version","build","url","license","sha256","fn","subdir")
        link=[{k:f[k] for k in keys} for f in plan["actions"]["LINK"]]
        files["manifests/"+arch+"-plan.json"]=as_json({"actions":{"LINK":link}})
    msys=json.loads((cache / "manifests/msys64.json").read_bytes())
    wanted={p.name for p in (cache / "downloads/msys2").glob("*.pkg.tar.zst")}
    files["manifests/msys64.json"]=as_json({k:v for k,v in msys.items() if v.get("FILENAME") in wanted})
    for n in ("source-archives.json","openmm-pypi.json","cx-production.json"):
        files["manifests/"+n]=(cache / "manifests" / n).read_bytes()
    # Build the sentinel from path components so this source file is also checked.
    private_prefixes = [b"/".join(parts) for parts in (
        (b"", b"inspire", b"ssd", b""), (b"", b"root", b".local", b"state", b""))]
    for k,v in files.items():
        if any(prefix in v for prefix in private_prefixes):
            raise ValueError("Remove workstation path in " + k)
    files["SHA256SUMS"]=sums(files)
    archive(out/("BioDesk-" + VERSION + "-Source.zip"),files,"BioDesk-Source/")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=["project","upstream"])
    for arg in ("cache","support","out"):
        parser.add_argument(arg,type=Path)
    a=parser.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    if a.kind=="upstream":
        upstream(a.cache,a.support,a.out)
    else:
        project(a.cache,a.out)
