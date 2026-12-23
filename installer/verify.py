"""Offline runtime smoke check, run with the embedded interpreter."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile


CHECKS = ("Python", "Open Babel", "GROMACS", "BLAST+", "pdbaa files", "blastdbcmd -info",
          "PyMOL PNG", "Open Babel demo", "GROMACS demo", "OpenMM demo")


def write_summary(root, result, full):
    """Keep a local, allowlisted QA receipt, without command output, paths or user data."""
    manifest = root / "assets/bundle.json"
    if not manifest.is_file():
        return
    bundle = json.loads(manifest.read_bytes())
    if bundle.get("application") != "biodesk":
        raise ValueError("Invalid application manifest")
    names = CHECKS if full else CHECKS[:6]
    checks = {key: key in result and key not in result["failures"] for key in names}
    for tool in ("Open Babel", "GROMACS", "BLAST+", "BLASTP"):
        checks[tool + " in runtime"] = tool + " outside runtime" not in result["failures"]
    detected = result["detected"].get("tools", {})
    tools = {k: bool(detected.get(k)) for k in ("PyMOL", "ChimeraX", "Open Babel", "OpenMM",
                                               "GROMACS", "BLAST+", "BLASTP", "VMD", "NAMD", "CHARMM")}
    summary = dict(application="biodesk", version=bundle["version"], platform=bundle["platform"],
                   full=full, tools_detected=tools, checks=checks,
                   passed=not result["failures"] and all(checks.values()))
    fd, filename = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
            f.write("\n")
        os.replace(filename, root / "tool-check.json")
    finally:
        Path(filename).unlink(missing_ok=True)
    print("Local tool report · tool-check.json", flush=True)


def verify(root, full=False):
    app = root/"app"
    sys.path.insert(0, str(app))
    import suite_env
    suite_env.configure(root)
    import adapters
    report={}
    state=adapters.invoke({"tool":"status"})
    report["detected"]=state
    failed=[]
    binaries=adapters.binaries()

    def check(name, run):
        try:
            text=run()
            report[name]=str(text)[:240]
            print("OK",name,report[name],flush=True)
        except Exception as exc:
            failed.append(name)
            report[name]=str(exc)[:300]
            print("FAILED",name,repr(exc)[:300],flush=True)

    def command(*args, cwd=None):
        r=subprocess.run(args,cwd=cwd,capture_output=True,timeout=55,stdin=subprocess.DEVNULL)
        s=(r.stdout+r.stderr).decode("utf8","replace")
        if r.returncode or not s:
            raise RuntimeError("exit %s, %s"%(r.returncode,s[-155:]))
        return next((k for k in s.splitlines() if "GROMACS version" in k),s.strip().splitlines()[0])

    def pyversion():
        import numpy, pymol2
        from PyQt5 import QtCore
        import openmm as mm
        return f"Python {sys.version.split()[0]}, NumPy {numpy.__version__}, Qt {QtCore.QT_VERSION_STR}, OpenMM {mm.__version__}, PyMOL imports OK"
    check("Python",pyversion)
    check("Open Babel",lambda:command(binaries["Open Babel"],"-V"))
    check("GROMACS",lambda:command(binaries["GROMACS"],"--version"))
    check("BLAST+",lambda:command(binaries["BLASTP"],"-version"))
    def metadata():
        db=root/"db"
        info=json.loads((db/"pdbaa.pjs").read_bytes())
        if info["dbname"]!="pdbaa" or not all((db/k).stat().st_size for k in info["files"]):
            raise ValueError("Incomplete pdbaa files")
        return f'{info["number-of-sequences"]:,} entries · {info["last-updated"][:10]}'
    check("pdbaa files",metadata)
    check("blastdbcmd -info",lambda:command(binaries["BLAST+"],"-db","pdbaa","-info",cwd=root/"db"))
    for name in ("Open Babel","GROMACS","BLAST+","BLASTP"):
        p = binaries.get(name)
        if not p or not Path(p).resolve().is_relative_to((root/"runtime").resolve()):
            failed.append(name+" outside runtime")
    if full:
        sample=json.loads((app/"models.js").read_text(encoding="utf-8").split("=",1)[1].rstrip().rstrip(";"))[0]
        def picture():
            proc=subprocess.run([sys.executable,"-B",str(app/"render.py")],
                                input=json.dumps({"pdb":sample,"mode":0,"color":""}).encode(),
                                stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=65)
            if not proc.stdout.startswith(b"\x89PNG"):
                raise ValueError(proc.stderr.decode("utf-8","replace")[-195:])
            return str(len(proc.stdout))+" bytes"
        check("PyMOL PNG",picture)
        for name in ("Open Babel","GROMACS","OpenMM"):
            def invoke():
                out=adapters.invoke(dict(tool=name,pdb=sample))
                if out.get("error") or not out.get("text"):
                    raise RuntimeError(out.get("error") or "No receipt")
                return out["text"]
            check(name+" demo",invoke)
    report["failures"]=failed
    return report


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf8",errors="replace")
    base = Path(__file__).resolve().parent
    full = "--full" in sys.argv
    result=verify(base,full)
    write_summary(base, result, full)
    print(json.dumps(result["detected"],ensure_ascii=False))
    if result["failures"]:
        raise SystemExit(", ".join(result["failures"]))
