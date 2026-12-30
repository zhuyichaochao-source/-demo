"""Bounded local ChimeraX surface jobs for BioDesk's generated atom_site table."""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import math
import os
from pathlib import Path
import re
import shutil
import signal
import struct
import subprocess
import tempfile
import threading
import zipfile

import chimerax_bridge


class SurfaceError(ValueError):
    """A short, public error code. Never return paths or native diagnostics."""


SCRIPT = Path(__file__).resolve().with_name('cx_surface_export.py')
MAX_INPUT = 10 << 20
MAX_ATOMS = 20_000
MAX_CHAINS = 128
MAX_SPAN = 240
MAX_CELLS = 24_000_000
MAX_VERTICES = 2_000_000
MAX_TRIANGLES = 3_000_000
TIMEOUT = 45
CACHE_BYTES = 64 << 20
CACHE_ITEMS = 4
_cache = OrderedDict()
_slot = threading.Lock()

# Keep this in step with cif(points) in src/mol_engine.js. Arbitrary mmCIF,
# filenames, metadata blocks, scripts and command arguments are not inputs.
_COLUMNS = ('group_PDB id type_symbol label_atom_id label_alt_id label_comp_id '
            'label_asym_id label_entity_id label_seq_id pdbx_PDB_ins_code Cartn_x '
            'Cartn_y Cartn_z occupancy B_iso_or_equiv auth_seq_id auth_comp_id '
            'auth_asym_id auth_atom_id pdbx_PDB_model_num').split()
_TAGS = ['_atom_site.' + key for key in _COLUMNS]
_HEADER = "data_BioDesk\n_entry.id 'BioDesk'\n#\nloop_\n" + '\n'.join(_TAGS) + '\n'
_ID = re.compile(r"'[A-Za-z0-9_+.-]{1,32}'")
_ATOM = re.compile(r"""(?:'[A-Za-z0-9_+.*-]{1,16}'|"[A-Za-z0-9_+.*'-]{1,16}")""")
_SEQ = re.compile(r"'-?[0-9]{1,7}'")
_SINGLE = re.compile(r"'[A-Za-z0-9]'")
_FLOAT = re.compile(r'-?[0-9]{1,16}(?:\.[0-9]{1,24})?(?:e[+-]?[0-9]{1,3})?')
_SCRIPT_ERRORS = {'input', 'surface', 'atom_map', 'esp', 'output'}


def _require(condition, code='input'):
    if not condition:
        raise SurfaceError(code)


def _validate(text):
    import gemmi

    _require(text.startswith(_HEADER) and text.endswith('\n#\n'))
    count = text.count('\n') - _HEADER.count('\n') - 1
    _require(0 < count <= MAX_ATOMS, 'limit')
    lines = text[len(_HEADER):-2].split('\n')
    _require(all(0 < len(line) <= 512 and line.startswith(('ATOM ', 'HETATM '))
                 and line.count(' ') == len(_TAGS)-1 for line in lines[:-1]))
    block = gemmi.cif.read_string(text).sole_block()
    entry, data = block
    _require(block.name == 'BioDesk' and entry.pair == ('_entry.id', "'BioDesk'"))
    _require(data.loop is not None and data.loop.tags == _TAGS and data.loop.length() == count)
    chains = {}
    auth_chains = {}
    low, high = [math.inf]*3, [-math.inf]*3
    for i, row in enumerate(block.find_mmcif_category('_atom_site.')):
        # Exact round trip excludes comments, alternate tokenization and extra records.
        _require(' '.join(row) == lines[i])
        _require(row[0] in ('ATOM', 'HETATM') and row[1] == str(i+1) and row[13] == row[19] == '1')
        _require(re.fullmatch(r"'[a-zA-Z]{1,2}'", row[2]) and gemmi.Element(row[2][1:-1]).atomic_number)
        _require(_ATOM.fullmatch(row[3]) and _ATOM.fullmatch(row[18]))
        _require(all(_ID.fullmatch(row[k]) and '..' not in row[k] for k in (5, 6, 16, 17)))
        _require(row[4] == '.' or _SINGLE.fullmatch(row[4]))
        _require(row[9] == '?' or _SINGLE.fullmatch(row[9]))
        _require((_SEQ.fullmatch(row[8]) if row[0] == 'ATOM' else row[8] == '.') and _SEQ.fullmatch(row[15]))
        _require(row[7] == str(chains.setdefault(row[6], len(chains)+1)))
        chain_low, chain_high = auth_chains.setdefault(row[17], ([math.inf]*3, [-math.inf]*3))
        _require(max(len(chains), len(auth_chains)) <= MAX_CHAINS, 'limit')
        for j, k in enumerate((10, 11, 12, 14)):
            _require(_FLOAT.fullmatch(row[k]))
            value = float(row[k])
            _require(math.isfinite(value))
            _require(abs(value) <= 100_000, 'limit')
            if j < 3:
                low[j] = min(low[j], value)
                high[j] = max(high[j], value)
                chain_low[j] = min(chain_low[j], value)
                chain_high[j] = max(chain_high[j], value)
    spans = [b-a for a,b in zip(low,high)]
    # SES can compute several chain grids at once. Bound both a single
    # padded grid (0.5 Å spacing) and the sum over overlapping chains.
    def cells(lo, hi):
        return math.prod(math.ceil(2*(b-a))+32 for a,b in zip(lo,hi))
    _require(max(spans) <= MAX_SPAN and cells(low,high) <= MAX_CELLS, 'limit')
    _require(sum(cells(lo,hi) for lo,hi in auth_chains.values()) <= MAX_CELLS, 'limit')
    return count


def _run(binary, folder):
    # No display or renderer is needed for geometry. Invoke the executable
    # directly, so a timeout can terminate this job without touching an open app.
    env = {k:os.environ[k] for k in ('PATH','LANG','LC_ALL','SYSTEMROOT','WINDIR','COMSPEC',
                                     'PATHEXT','PROGRAMFILES','PROGRAMFILES(X86)') if k in os.environ}
    env.update({key:str(folder) for key in ('HOME','USERPROFILE','APPDATA','LOCALAPPDATA','TEMP','TMP','TMPDIR')})
    env.update(OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='1')
    args = [binary, '--nogui', '--notools', '--nostatus', '--exit', '--script', SCRIPT.name]
    try:
        with subprocess.Popen(args, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              start_new_session=os.name == 'posix') as proc:
            try:
                status = proc.wait(timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                if os.name == 'posix':
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                else:
                    proc.kill()
                proc.wait()
                raise SurfaceError('timeout') from None
    except OSError:
        raise SurfaceError('unavailable') from None
    report = folder / 'error.txt'
    if report.exists():
        _require(not report.is_symlink() and report.is_file() and report.stat().st_size <= 16, 'output')
        code = report.read_text(encoding='ascii').strip()
        raise SurfaceError(code if code in _SCRIPT_ERRORS else 'output')
    _require(status == 0, 'surface')


def _pack(path, mode, count):
    import numpy as np

    # Accept just the five uncompressed arrays from np.savez. Check shape and
    # byte length before materializing any buffer. No pickle or archive extraction.
    fields = (('vertices','<f4'), ('normals','<f4'), ('triangles','<i4'),
              ('atom_ids','<i4'), ('colors','|u1'))
    _require(not path.is_symlink() and path.is_file(), 'output')
    _require(path.stat().st_size <= 31*MAX_VERTICES + 12*MAX_TRIANGLES + 65536, 'limit')
    arrays = []
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        _require(sorted(e.filename for e in entries) == sorted(key+'.npy' for key,_ in fields), 'output')
        for name, expected in fields:
            item = archive.getinfo(name + '.npy')
            _require(item.compress_type == zipfile.ZIP_STORED and item.file_size == item.compress_size, 'output')
            with archive.open(item) as src:
                _require(np.lib.format.read_magic(src) == (1,0), 'output')
                shape, fortran, dtype = np.lib.format.read_array_header_1_0(src)
                _require(not fortran and dtype.str == expected and len(shape) > 0, 'output')
                if name == 'vertices':
                    n = shape[0]
                    _require(0 < n <= MAX_VERTICES, 'limit')
                elif name == 'triangles':
                    m = shape[0]
                    _require(0 < m <= MAX_TRIANGLES, 'limit')
                want = (n,) if name == 'atom_ids' else (m if name == 'triangles' else n, 3)
                _require(shape == want and src.tell()+math.prod(shape)*dtype.itemsize == item.file_size, 'output')
                arrays.append(np.frombuffer(src.read(), dtype=expected).reshape(shape))
    vertices, normals, triangles, atom_ids, colors = arrays
    _require(np.isfinite(vertices).all() and np.isfinite(normals).all(), 'output')
    _require(np.allclose(np.einsum('ij,ij->i', normals, normals), 1, atol=0.005), 'output')
    _require(triangles.min() >= 0 and triangles.max() < n, 'output')
    _require(atom_ids.min() >= 0 and atom_ids.max() < count, 'atom_map')
    if mode == 'plain':
        _require(np.all(colors == np.array((134,184,221), dtype=np.uint8)), 'output')
    else:
        red,green,blue = colors.T
        _require(np.any(red != blue) and np.all(np.maximum(red,blue) == 255)
                 and np.array_equal(np.minimum(red,blue),green), 'esp')
    # Nonnegative signed little-endian indices already have the UInt32 encoding.
    return b''.join([struct.pack('<III', 0x31535843, n, m), *arrays])


def _compute(text, mode, count):
    binary = chimerax_bridge.find()
    _require(binary and Path(binary).is_absolute() and SCRIPT.is_file() and not SCRIPT.is_symlink(), 'unavailable')
    base = os.environ.get('BIODESK_CHIMERAX_WORK')
    if base:
        Path(base).mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cx-surface-', dir=base) as job:
        folder = Path(job).resolve()
        shutil.copyfile(SCRIPT, folder / SCRIPT.name)
        (folder / 'input.cif').write_bytes(text.encode('ascii'))
        (folder / 'mode.txt').write_bytes(mode.encode('ascii'))
        _run(binary, folder)
        return _pack(folder / 'output.npz', mode, count)


def generate(body):
    """Return a CXS1 packet. Only a successful mesh is eligible for the LRU."""
    _require(type(body) is dict and set(body) == {'mode', 'cif'})
    mode, text = body['mode'], body['cif']
    _require(type(mode) is str and mode in ('plain','esp') and type(text) is str)
    _require(len(text) <= MAX_INPUT, 'limit')
    _require(text.isascii())
    _require(_slot.acquire(blocking=False), 'busy')
    try:
        key = (mode, hashlib.sha256(text.encode('ascii')).digest())
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
        try:
            count = _validate(text)
        except SurfaceError:
            raise
        except ImportError:
            raise SurfaceError('unavailable') from None
        except Exception:
            raise SurfaceError('input') from None
        packet = _compute(text, mode, count)
        if len(packet) <= CACHE_BYTES:
            _cache[key] = packet
            while len(_cache) > CACHE_ITEMS or sum(map(len, _cache.values())) > CACHE_BYTES:
                _cache.popitem(last=False)
        return packet
    except SurfaceError:
        raise
    except ImportError:
        raise SurfaceError('unavailable') from None
    except Exception:
        raise SurfaceError('output') from None
    finally:
        _slot.release()
