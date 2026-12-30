"""Local, structured data operations. Never interpret an uploaded path, SQL or command."""
from __future__ import annotations

import atexit
import base64
import math
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
import warnings
from decimal import Decimal
from collections import Counter


class Invalid(ValueError):
    """An actionable message safe to return to the local browser."""


def require(condition, reason):
    if not condition:
        raise Invalid(reason)


def integer(n, lo, hi):
    return type(n) is int and lo <= n <= hi


def finite(n):
    return type(n) in (int, float) and math.isfinite(n)


def label(value, maximum=160, empty=False):
    require(isinstance(value, str) and (empty or value.strip()) and len(value) <= maximum,
            '文件名、列名或单位无效。')
    return value.strip()


def structure(query):
    import gemmi
    text = query.get('text')
    require(isinstance(text, str) and 0 < len(text) <= 24_000_000 and '\0' not in text,
            '请选择 24 MB 以内的 mmCIF 文件。')
    doc = gemmi.cif.read_string(text)
    blocks = [b for b in doc if b.find_values('_atom_site.Cartn_x')]
    require(len(blocks) == 1, '需要一个含 _atom_site 坐标的数据块。')
    # Reading the category retains both label and auth identifiers, even when the
    # author reuses residue numbers or the chain cannot be encoded in PDB.
    fields = {k.lower(): v for k, v in blocks[0].get_mmcif_category('_atom_site.').items()}
    size = len(fields.get('cartn_x', []))
    require(0 < size <= 250000, 'mmCIF 当前支持至多 25 万条原子记录。')
    models = Counter(str(n or '1') for n in fields.get('pdbx_pdb_model_num', [1] * size))
    model = query.get('model', next(iter(models)))
    require(model in models, '结构中不存在该模型。')
    records, ids = [], set()
    for i in range(size):
        def val(key, default=''):
            return str(fields[key][i] or default) if key in fields else default

        if val('pdbx_pdb_model_num', '1') != model:
            continue
        atom_id = val('id')
        require(atom_id and atom_id not in ids, '模型内的 _atom_site.id 缺失或重复。')
        ids.add(atom_id)
        atom = val('label_atom_id')
        elem = val('type_symbol')
        xyz = [gemmi.cif.as_number(fields['cartn_' + c][i]) for c in 'xyz']
        require(atom and elem and all(finite(n) and abs(n) < 1e7 for n in xyz),
                '原子名称、元素或坐标无效。')
        records.append([atom_id, i + 1, elem, val('group_pdb', 'ATOM'), atom, val('auth_atom_id'),
                        val('label_asym_id'), val('auth_asym_id'), val('label_seq_id'), val('auth_seq_id'),
                        val('label_comp_id'), val('auth_comp_id'), val('pdbx_pdb_ins_code'),
                        val('label_alt_id'), val('label_entity_id'), *xyz])
    if query.get('op') == 'export':
        points = query.get('points')
        require(isinstance(points, list) and len(points) == len(records), 'mmCIF 原子数量已改变。')
        columns = [blocks[0].find_values('_atom_site.Cartn_' + axis) for axis in 'xyz']
        for point, record in zip(points,records):
            require(isinstance(point, list) and len(point)==4 and point[0]==record[0] and
                    all(finite(x) and abs(x) < 1e7 for x in point[1:]), '原子标识或坐标不匹配。')
            for col, xyz, old in zip(columns,point[1:],record[-3:]):
                if xyz != old:
                    col[record[1]-1] = str(xyz)
        return dict(engine='Gemmi', model=model, text=doc.as_string())
    return dict(engine='Gemmi', block=blocks[0].name, model=model, models=dict(models),
                columns=['id','row','elem','group','labelAtom','authAtom','labelChain','authChain',
                         'labelSeq','authSeq','labelComp','authComp','ins','alt','entity','x','y','z'],
                records=records)


# A query accepts two *projected numeric columns* per source. Files, column names
# and units only appear in receipts. DuckDB runs fixed SQL on in-memory vectors.
def _table(data):
    require(isinstance(data, dict), '缺少数据表。')
    info = {k: label(data.get(k, '')) for k in ('file','key','column')}
    for k in ('keyUnit', 'unit'):
        info[k] = label(data.get(k, ''), 48, True)
    keys, values, lines = (data.get(k) for k in ('keys','values','lines'))
    require(all(isinstance(x, list) for x in (keys, values, lines)) and
            0 < len(keys) == len(lines) == len(values) <= 300000, '列长度不同或超出 30 万行。')
    require(all(finite(n) for n in keys) and all(finite(n) for n in values) and
            all(integer(line, 1, 10000000) for line in lines) and
            all(x < y for x, y in zip(lines, lines[1:])), '数值或来源行号无效。')
    # Do not collapse adjacent integer step IDs when JSON uses a JS Number.
    require(all(abs(n) <= 9007199254740991 for n in keys), '关联键超出精确范围。')
    unit = info['keyUnit'].lower()
    name = info['key'].casefold()
    if unit:
        for suffix in ('_' + unit, '(' + unit + ')', '[' + unit + ']'):
            name = name.removesuffix(suffix).strip()
    name = {'ts':'step', 'saved_frame':'frame'}.get(name, name)
    if unit in ('ps', 'fs', 'ns'):
        # Normalize exactly in decimal before conversion back to doubles.
        factor = Decimal(dict(fs='0.001', ps='1', ns='1000')[unit])
        keys = [float(Decimal(str(n)) * factor) for n in keys]
        unit = 'ps'
    else:
        unit = info['keyUnit']
    require(len(set(keys)) == len(keys), '关联键有重复值，请先按段拆分或换用唯一列。')
    return info, (name, unit), (keys, values, lines)


def join(query):
    import duckdb
    left, a, lhs = _table(query.get('left'))
    right, b, rhs = _table(query.get('right'))
    require(a == b, '两表关联列的含义或单位不匹配。仅对明确标注的 fs、ps、ns 换算。')
    mode = query.get('mode')
    require(mode in ('all','max','min'), '请指定全部、最高或最低值。')
    if query.get('op') == 'join_export':
        # One bounded join for the complete CSV, never just the visible page.
        # _table has already limited both inputs to 300,000 unique keys.
        limit, offset = len(lhs[0]), 0
    else:
        limit, offset = query.get('limit', 40), query.get('offset', 0)
        require(integer(limit, 1, 200) and integer(offset, 0, len(lhs[0]) - 1), '分页超出范围。')
    # Rank *before* joining. Never answer with a different peak if the right
    # table is missing the true extremum. Show ties and provenance explicitly.
    predicate = {'all':'true', 'max':'v=(SELECT max(v) FROM l)',
                 'min':'v=(SELECT min(v) FROM l)'}[mode]
    with duckdb.connect(':memory:', config={'enable_external_access':'false', 'threads':1,
                                            'memory_limit':'128MB'}) as db:
        for name, params in (('l', lhs), ('r', rhs)):
            db.execute(f'CREATE TEMP TABLE {name} AS SELECT unnest(?::DOUBLE[]) k, '
                       'unnest(?::DOUBLE[]) v, unnest(?::INTEGER[]) src', params)
        count, matched = db.execute(
            f'SELECT count(*), count(r.src) FROM (SELECT * FROM l WHERE {predicate}) a '
            'LEFT JOIN r USING (k)').fetchone()
        rows = db.execute(
            f'SELECT a.k,a.v,r.v,a.src,r.src FROM (SELECT * FROM l WHERE {predicate}) a '
            'LEFT JOIN r USING(k) ORDER BY a.src LIMIT ? OFFSET ?', [limit, offset]).fetchall()
    require(offset < count, '分页超出范围。')
    return dict(engine='DuckDB', left=left, right=right, keyUnit=a[1], count=count,
                matched=matched, mode=mode, offset=offset, rows=rows)


CHUNK = 2 * 1024 * 1024
MAX_UPLOAD = 4 * 1024**3
MAX_POINTS = 250000
TTL = 3600
_uploads = {}
_lock = threading.RLock()
_scheduled = False


class Upload:
    def __init__(self, kind, size):
        root = Path(os.environ.get('BIODESK_DATA_HOME') or
                    Path(os.environ.get('BIODESK_SIM_HOME', Path(__file__).resolve().parent/'work'/'simulations')).parent/'data')
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(dir=root, prefix='frames-')
        self.path = Path(self.directory.name) / ('data.' + kind)
        self.kind = kind
        self.size = size
        self.offset = 0
        self.reader = None
        self.touched = time.monotonic()

    def close(self):
        try:
            if self.reader is not None:
                self.reader.close()
        finally:
            self.directory.cleanup()

    def append(self, query):
        offset, chunk = query.get('offset'), query.get('chunk')
        require(integer(offset, 0, self.size - 1) and self.offset == offset and isinstance(chunk, str)
                and 0 < len(chunk) <= 4 * ((CHUNK + 2) // 3), '上传分块的偏移量或长度无效。')
        data = base64.b64decode(chunk, validate=True)
        require(0 < len(data) <= CHUNK and self.offset + len(data) <= self.size, '分块超出轨迹大小。')
        with self.path.open('ab') as f:
            self.offset += f.write(data)
        return {'offset':self.offset}

    def open(self):
        require(self.offset == self.size, '轨迹尚未上传完成。')
        if self.reader is not None:
            return
        # Reject implausible atom counts before constructing native readers.
        with self.path.open('rb') as file:
            if self.kind == 'dcd':
                prefix = file.read(8)
                endian = 'little' if prefix[:4] == b'T\0\0\0' else 'big'
                require(int.from_bytes(prefix[:4], endian) == 84 and prefix[4:] == b'CORD',
                        'DCD 文件头无效。')
                file.seek(92)
                length = int.from_bytes(file.read(4), endian)
                require(4 <= length < min(500000, self.size), 'DCD 标题记录无效。')
                file.seek(96 + length + 8)
            else:
                require(int.from_bytes(file.read(4), 'big') == 1995, 'XTC 文件头无效。')
                endian = 'big'
            n = int.from_bytes(file.read(4), endian)
            require(integer(n, 1, MAX_POINTS), '每帧最多支持 25 万个原子。')
        from MDAnalysis.coordinates.DCD import DCDReader
        from MDAnalysis.coordinates.XTC import XTCReader
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', DeprecationWarning)
            reader = (XTCReader if self.kind == 'xtc' else DCDReader)(str(self.path))
        if reader.n_atoms != n or len(reader) < 1:
            reader.close()
            raise Invalid('轨迹帧头与数据不一致。')
        self.reader = reader

    def read(self, query):
        import numpy as np
        self.open()
        reader = self.reader
        total, n = len(reader), reader.n_atoms
        first, count = query.get('first', 1), query.get('count', 120)
        require(integer(first, 1, total) and integer(count, 1, 2000), '轨迹帧号或分块大小超出范围。')
        width = min(count, MAX_POINTS // n)
        last = min(total, first - 1 + width)
        xyz = np.empty((last - first + 1, n, 3), dtype='<f4')
        rows, boxes = [], []
        for i in range(first - 1, last):
            ts = reader[i]
            require(ts.frame == i, '未读到目标帧。')
            xyz[i-first+1] = ts.positions
            cell = ts.dimensions
            boxes.append(cell.tolist() if cell is not None and np.isfinite(cell).all() else None)
            step = ts.data.get('step')
            if self.kind == 'dcd':
                header = reader._file.header
                step = header['istart'] + i * header['nsavc']
            rows.append([int(step) if step is not None else None,
                         float(ts.time) if math.isfinite(ts.time) else None, None, None, None, None])
        require(np.isfinite(xyz).all() and (np.abs(xyz) < 1e7).all(), '轨迹包含无效坐标。')
        return dict(engine='MDAnalysis', kind=self.kind.upper(), first=first, last=last, total=total,
                    width=width, atoms=n, unit='Å', timeUnit='ps', rows=rows, boxes=boxes,
                    xyz=base64.b64encode(xyz.tobytes()).decode('ascii'))

    def distance(self, query):
        import numpy as np
        from MDAnalysis.lib.distances import calc_bonds
        self.open()
        reader = self.reader
        i, j, frame = query.get('a'), query.get('b'), query.get('frame')
        boundary = query.get('boundary')
        require(boundary in ('pbc', 'direct') and integer(frame, 1, len(reader)) and
                integer(i, 1, reader.n_atoms) and integer(j, 1, reader.n_atoms) and i != j,
                '请核对帧号和两个不同的原子位置序号（从 1 开始）。')
        ts = reader[frame - 1]
        require(ts.frame == frame - 1, '未读到目标帧。')
        box = ts.dimensions if boundary == 'pbc' else None
        if boundary == 'pbc':
            require(box is not None and np.isfinite(box).all() and np.all(box[:3] > 0)
                    and np.all((box[3:] > 0) & (box[3:] < 180)) and ts.volume > 0,
                    '该帧没有有效周期盒，无法计算最小镜像距离。')
        distance = float(calc_bonds(ts.positions[i-1], ts.positions[j-1], box=box))
        require(math.isfinite(distance), '距离无效。')
        return dict(engine='MDAnalysis', frame=frame, a=i, b=j, boundary=boundary,
                    distance=distance, unit='Å', box=box.tolist() if box is not None else None)


def _expire():
    global _scheduled
    with _lock:
        _scheduled = False
        for token, upload in list(_uploads.items()):
            if time.monotonic() - upload.touched >= TTL:
                _uploads.pop(token).close()
        if _uploads:
            _schedule()


def _schedule():
    global _scheduled
    if _scheduled:
        return
    _scheduled = True
    timer = threading.Timer(60, _expire)
    timer.daemon = True
    timer.start()


@atexit.register
def _shutdown():
    with _lock:
        while _uploads:
            _uploads.popitem()[1].close()


def trajectory(query):
    # Opaque, random handles, process-local only. No paths supplied by clients.
    with _lock:
        op = query.get('op')
        if op == 'begin':
            kind, size = query.get('kind'), query.get('size')
            require(kind in ('xtc','dcd') and integer(size, 1, MAX_UPLOAD),
                    '请选择不超过 4 GiB 的 XTC 或 DCD 轨迹。')
            require(len(_uploads) < 8 and sum(x.size for x in _uploads.values()) + size <= 2*MAX_UPLOAD,
                    '轨迹缓存已满，请关闭其他轨迹。')
            token = secrets.token_urlsafe(32)
            _uploads[token] = Upload(kind, size)
            if len(_uploads) == 1:
                _schedule()
            return dict(token=token, chunkSize=CHUNK)
        token = query.get('token')
        require(isinstance(token, str) and token in _uploads, '轨迹已关闭或缓存已过期，请重新导入。')
        item = _uploads[token]
        item.touched = time.monotonic()
        if op == 'close':
            _uploads.pop(token).close()
            return {'closed':True}
        if op == 'append':
            return item.append(query)
        if op == 'window':
            return item.read(query)
        if op == 'distance':
            return item.distance(query)
        raise Invalid('未知的数据操作。')


def request(query):
    try:
        require(isinstance(query, dict), '请求格式错误。')
        if query.get('op') in ('structure', 'export'):
            return structure(query)
        if query.get('op') in ('join', 'join_export'):
            return join(query)
        return trajectory(query)
    except Invalid as exc:
        return {'error':str(exc)}
    except ImportError:
        return {'error':'本机缺少数据分析组件，请安装 BioDesk 2.1.1 的 Python 依赖。'}
    except Exception:
        # Do not return the cache root or internal parser diagnostics to clients.
        return {'error':'无法处理该文件或数据，请核对文件内容、格式与列类型。'}

