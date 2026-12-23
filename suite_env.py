"""Prepare the private, relocatable BioDesk runtime for the current process only."""
from pathlib import Path
import os
import sys

_DLLS = []


def interpreter(root):
    return root / "runtime" / ("python.exe" if os.name == "nt" else "bin/python3.12")


def configure(root):
    root = Path(root).resolve()
    runtime = root / "runtime"
    binary = interpreter(root)
    if not binary.is_file():
        raise RuntimeError("BioDesk 私有运行环境不完整，请重新安装。")
    env = os.environ
    env.update(BIODESK_SUITE_ROOT=str(root), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    for name in ("PYTHONHOME","PYTHONPATH"):
        env.pop(name,None)
    windows = os.name == "nt"
    library = runtime / "Library" if windows else runtime
    site = runtime / ("Lib/site-packages" if windows else "lib/python3.12/site-packages")
    openmm = site / "OpenMM.libs/lib"
    tools = [runtime/"ncbi/bin"]
    if windows:
        tools.extend([runtime, library/"bin", runtime/"Scripts", runtime/"gmx/bin", openmm])
        gmx = runtime / "gmx"
        for d in tools:
            if d.is_dir():
                _DLLS.append(os.add_dll_directory(str(d)))
    else:
        # Select the relocatable binary directly. The environment's default gmx
        # shell script refers to the build prefix and is unsuitable after a move.
        native = "bin.ARM_NEON_ASIMD" if sys.platform == "darwin" else "bin.SSE2"
        if sys.platform == "linux":
            flags = Path("/proc/cpuinfo")
            if flags.is_file() and " avx2 " in flags.read_text(errors="ignore") and (runtime/"bin.AVX2_256/gmx").is_file():
                native="bin.AVX2_256"
        tools.extend([runtime/native, runtime/"bin"])
        gmx = runtime
    home = Path.home()
    if windows:
        for k in ("ProgramFiles","LOCALAPPDATA"):
            if env.get(k):
                base=Path(env[k])
                for tag in ("NAMD*", "CHARMM*", "Programs/NAMD*", "Programs/CHARMM*"):
                    for folder in sorted(base.glob(tag), reverse=True):
                        tools.extend([folder,folder/"bin"])
    elif sys.platform=="darwin":
        tools.extend([Path("/opt/homebrew/bin"),Path("/usr/local/bin")])
    # Optional user-licensed installations can also be discovered here.
    tools.extend([root/"external/bin",home/".biodesk/bin"])
    old_path=env.get("PATH","").split(os.pathsep)
    env["PATH"]=os.pathsep.join(dict.fromkeys([str(p) for p in tools if p.is_dir()]+[s for s in old_path if s]))
    env["BIODESK_TOOLS"]=str(root/"external")
    env["BIODESK_PDBAA"]=str(root/"db/pdbaa")
    env["BABEL_DATADIR"]=str(runtime/("share/openbabel" if windows else "share/openbabel/3.2.1"))
    env["BABEL_LIBDIR"]=str(library/"bin" if windows else runtime/"lib/openbabel/3.2.1")
    env["GMXLIB"]=str(gmx/"share/gromacs/top")
    env["PYMOL_PATH"]=str(site/"pymol/pymol_path")
    env["OPENMM_PLUGIN_DIR"]=str(openmm/"plugins")
    env["QT_PLUGIN_PATH"]=str(library/"plugins")
    env["QT_QPA_PLATFORM_PLUGIN_PATH"]=str(library/"plugins/platforms")
    env.setdefault("OPENMM_CPU_THREADS","2")
    env.setdefault("OMP_NUM_THREADS","2")
    env.setdefault("OPENBLAS_NUM_THREADS","1")
    env["BLAST_USAGE_REPORT"]="false"
    env["NCBI_DONT_USE_LOCAL_CONFIG"]="1"
    if windows:
        candidates = [root/"ChimeraX/bin/ChimeraX.exe"]
    elif sys.platform=="darwin":
        # The conda compatibility shims for libpython3 and ncurses reference
        # build-time prefixes. Let dyld find their local targets by basename.
        env["DYLD_FALLBACK_LIBRARY_PATH"] = os.pathsep.join(
            [str(runtime / "lib"), env.get("DYLD_FALLBACK_LIBRARY_PATH") or "/usr/local/lib:/usr/lib"])
        candidates = [root/"ChimeraX.app/Contents/MacOS/ChimeraX"]
    else:
        candidates = [root/"chimerax-launch"]
        if (root / "fonts.conf").is_file():
            env.setdefault("FONTCONFIG_FILE", str(root / "fonts.conf"))
        if hasattr(os,"geteuid") and os.geteuid()==0:
            env.setdefault("BIODESK_CHIMERAX_MODE","offscreen")
    for item in candidates:
        if item.is_file() and (item.name!="chimerax-launch" or (root/"ChimeraX/usr/lib/ucsf-chimerax/bin/ChimeraX").exists()):
            env.setdefault("BIODESK_CHIMERAX",str(item))
            break
    return binary


def pymol_environment(env):
    """Use the suite's Mesa libraries only on minimal Linux desktops without a GLX driver."""
    if sys.platform != "linux" or not env.get("BIODESK_SUITE_ROOT"):
        return
    root = Path(env["BIODESK_SUITE_ROOT"])
    libs = root / "CX-runtime/usr/lib/x86_64-linux-gnu"
    if not (libs / "dri/swrast_dri.so").is_file():
        return
    native = Path("/usr/lib/x86_64-linux-gnu")
    if (any(native.glob("libGLX_*.so.0")) and env.get("BIODESK_SOFTWARE_GL") != "1"):
        return
    paths = [root / "runtime/lib", libs, root / "CX-runtime/lib/x86_64-linux-gnu"]
    env["LD_LIBRARY_PATH"] = os.pathsep.join(map(str, paths))
    env["LIBGL_DRIVERS_PATH"] = str(libs / "dri")
    env["LIBGL_ALWAYS_SOFTWARE"] = "1"
    env.setdefault("LP_NUM_THREADS", "3")
