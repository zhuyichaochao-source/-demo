"""Build self-contained BioDesk web and VSIX releases from the same checkout."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import stat
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

EXT = Path(__file__).resolve().parents[1]
WEB = EXT.parent
PACKAGE = json.loads((EXT / "package.json").read_text(encoding="utf-8"))
SKILL = ".agents/skills/bio-research-workflow/"
PYTHON = """
activity_commands adapters chimerax_agent chimerax_bridge chimerax_plugin chimerax_session cloud_settings desk_hub suite_env
cx_surface cx_surface_export response_tools skill_profiles
desktop_followup desktop_vmd frames geometry_commands md_engines md_inputs md_native md_openmm md_results
openmm_argon protein_search pymol_bridge pymol_plugin recommendations
render server shared_project simulations vmd_agent vmd_simulation web_commands workbench workflow workflow_tools desk_data
""".split()
EXT_FILES = [
    "package.json", "README.md", "media/icon.png", "media/biodesk.svg", "media/webview.js",
    "src/extension.js", "src/page.js", "src/service.js", "src/host.py",
]
WEB_EXTRA = ["README.md", "使用说明.md", "Windows.md", "ChimeraX.md", "Start-Windows.cmd", "启动.command"]


def contents(root, relative):
    p = root / relative
    if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root):
        raise ValueError("Missing or unsafe input " + relative)
    return p.read_bytes()


def check_guide(files):
    """Keep the built-in help available after edits to the web application."""
    tree = ast.parse(files[SKILL + "scripts/agent_loop.py"])
    pins = next((ast.literal_eval(item.value) for item in tree.body
                 if isinstance(item, ast.Assign) and isinstance(item.targets[0], ast.Name)
                 and item.targets[0].id == "_PRODUCT"), {})
    if "index.html" not in pins:
        raise ValueError("Missing product guide checksums")
    for name, expected in pins.items():
        data = files[name].replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Review the product guide before packaging changes to " + name)


def application():
    html = contents(WEB, "index.html").decode("utf-8")
    names = re.findall(r'(?:src|href)="([\w.-]+\.(?:js|css))"', html)
    if set(names) != {p.name for p in WEB.iterdir() if p.suffix in (".js", ".css")}:
        raise ValueError("Review the web resource list before packaging.")
    files = ["index.html", "3Dmol-LICENSE.txt", "ThirdParty.txt", "requirements-data.txt", "3Dmol-min.js.LICENSE.txt",
             "vmd_agent.tcl", "vmd_simulation.tcl", SKILL + "SKILL.md",
             SKILL + "scripts/agent_loop.py", SKILL + "references/biodesk-files.md",
             SKILL + "references/scenes.md"]
    files.extend(names)
    files.extend(name + ".py" for name in PYTHON)
    result = {name: contents(WEB, name) for name in files}
    check_guide(result)
    return result


def xml_bytes(element):
    return ET.tostring(element, encoding="UTF-8", xml_declaration=True)


def manifest():
    pkg = PACKAGE
    root = ET.Element("PackageManifest", Version="2.0.0", xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011")
    meta = ET.SubElement(root, "Metadata")
    ET.SubElement(meta, "Identity", Language="en-US", Id=pkg["name"], Version=pkg["version"], Publisher=pkg["publisher"])
    for key, value in [("DisplayName", pkg["displayName"]), ("Description", pkg["description"]),
                       ("Tags", "biodesk,3Dmol,visualization"), ("Categories", ",".join(pkg["categories"])),
                       ("GalleryFlags", "Public"), ("Icon", "extension/media/icon.png")]:
        ET.SubElement(meta, key).text = value
    props = ET.SubElement(meta, "Properties")
    for key, value in [("Engine", pkg["engines"]["vscode"]), ("ExtensionKind", "workspace"),
                       ("ExtensionDependencies", ""), ("ExtensionPack", ""), ("ExecutesCode", "true")]:
        ET.SubElement(props, "Property", Id="Microsoft.VisualStudio.Code." + key, Value=value)
    ET.SubElement(ET.SubElement(root, "Installation"), "InstallationTarget", Id="Microsoft.VisualStudio.Code")
    ET.SubElement(root, "Dependencies")
    assets = ET.SubElement(root, "Assets")
    for kind, name in [("Microsoft.VisualStudio.Code.Manifest", "package.json"),
                       ("Microsoft.VisualStudio.Services.Content.Details", "README.md"),
                       ("Microsoft.VisualStudio.Services.Icons.Default", "media/icon.png")]:
        ET.SubElement(assets, "Asset", Type=kind, Path="extension/" + name, Addressable="true")
    return xml_bytes(root)


def content_types(files):
    root = ET.Element("Types", xmlns="http://schemas.openxmlformats.org/package/2006/content-types")
    mime = {"json": "application/json", "js": "application/javascript", "py": "text/x-python",
            "css": "text/css", "png": "image/png", "svg": "image/svg+xml", "md": "text/markdown",
            "html": "text/html", "vsixmanifest": "text/xml"}
    for suffix in sorted({Path(name).suffix.lstrip(".") for name in files}):
        ET.SubElement(root, "Default", Extension=suffix, ContentType=mime.get(suffix, "text/plain"))
    return xml_bytes(root)


def archive(path, files):
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.compress_type = ZIP_DEFLATED
            entry.external_attr = (stat.S_IFREG | (0o755 if name.endswith(".command") else 0o644)) << 16
            bundle.writestr(entry, data)
    with ZipFile(path) as bundle:
        if bundle.testzip() or any(bundle.read(n) != content for n, content in files.items()):
            raise ValueError(f"Failed archive check for {path}")
    print(path.name, len(files), "files,", path.stat().st_size, "bytes", hashlib.sha256(path.read_bytes()).hexdigest())


def build(out):
    version = PACKAGE["version"]
    app = application()
    data = {"extension/runtime/" + key: v for key, v in app.items()}
    data.update({"extension/" + key: contents(EXT, key) for key in EXT_FILES})
    data["extension.vsixmanifest"] = manifest()
    data["[Content_Types].xml"] = content_types(data)
    extension = out / f"BioDesk-{version}.vsix"
    web = out / f"BioDesk-Web-{version}.zip"
    archive(extension, data)
    # Offline dataset recipes and the test suite that depends on them stay in
    # the source checkout. Both release formats ship the same runtime.
    site = {**app, **{name: contents(WEB, name) for name in WEB_EXTRA}}
    archive(web, {"BioDesk-Web/" + k: v for k, v in site.items()})
    with ZipFile(extension) as a, ZipFile(web) as b:
        for name, content in app.items():
            if a.read("extension/runtime/" + name) != content or b.read("BioDesk-Web/" + name) != content:
                raise ValueError("Versions differ in " + name)
    print(len(app), "shared application files verified byte-for-byte.")
    skill_name = "install-biodesk-vscode"
    template = EXT / "skills" / skill_name
    installer = {skill_name + "/" + name: contents(template, name)
                 for name in ("SKILL.md", "agents/openai.yaml", "scripts/install.py")}
    payload = extension.read_bytes()
    installer[skill_name + "/assets/" + extension.name] = payload
    installer[skill_name + "/assets/SHA256SUMS"] = (
        hashlib.sha256(payload).hexdigest() + "  " + extension.name + "\n").encode()
    archive(out / f"{skill_name}.zip", installer)
    return extension, web


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out.resolve())
