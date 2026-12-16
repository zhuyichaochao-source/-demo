"""Run BLASTP against the configured local pdbaa, using one PDB protein chain."""
from pathlib import Path
import json
import re
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parent
RESIDUES = dict(zip(
    'ALA ARG ASN ASP CYS GLN GLU GLY HIS ILE LEU LYS MET PHE PRO SER THR TRP TYR VAL ASX GLX UNK MSE SEC PYL'.split(),
    'ARNDCQEGHILKMFPSTWYVBZXMUO',
))
LIMIT = 50
CUTOFF = 0.001
SLOTS = threading.BoundedSemaphore(2)


def read_chain(data):
    """Prefer the declared polymer. A coordinate fallback may omit unresolved residues."""
    chain = data.get('chain')
    if not isinstance(chain, str) or not re.fullmatch(r'[A-Za-z0-9-]', chain):
        raise ValueError('请指定一条 PDB 链，空链名用 - 表示。')
    target = data.get('target')
    if target == '1CRN':
        raw = (ROOT / 'models.js').read_text(encoding='utf-8')
        pdb = json.loads(raw.split('=', 1)[1].strip().rstrip(';'))[0]
    elif target == 'current':
        pdb = data.get('pdb')
    else:
        raise ValueError('查询来源仅支持 1CRN 或当前 PDB。')
    if not isinstance(pdb, str) or not 0 < len(pdb) <= 3000000:
        raise ValueError('请载入 3 MB 以内的 PDB 结构。')
    key = ' ' if chain == '-' else chain
    entry = 'current'
    declared, coords = [], {}
    length, row = None, 0
    for line in pdb.splitlines():
        if line.startswith('HEADER') and re.fullmatch(r'[0-9][A-Za-z0-9]{3}', line[62:66]):
            entry = line[62:66].upper()
        if line.startswith('ENDMDL'):
            break
        if line.startswith('SEQRES') and line[11:12] == key:
            row += 1
            number, size = line[7:10].strip(), line[13:17].strip()
            if not number.isdigit() or int(number) != row or not size.isdigit() or length not in (None, int(size)):
                raise ValueError('所选链的 SEQRES 行号或残基总数不一致。')
            length = int(size)
            declared.extend(line[19:70].split())
        if (line.startswith(('ATOM  ', 'HETATM')) and line[21:22] == key
                and line[12:16].strip() == 'CA' and line[17:20] in RESIDUES):
            coords.setdefault(line[22:27], line[17:20])
    if length is not None and len(declared) != length:
        raise ValueError('所选链的 SEQRES 记录不完整。请检查 PDB 文件。')
    residues = declared if length is not None else list(coords.values())
    sequence = ''.join(RESIDUES.get(r, 'X') for r in residues)
    if not sequence.strip('X'):
        raise ValueError('未找到该链的蛋白质序列，请核对链名和 PDB 格式。')
    if len(sequence) < 3 or len(sequence) > 10000:
        raise ValueError('本机比对支持 3 到 10000 个残基，请换一条蛋白链。')
    return {'query': entry + '_' + chain, 'length': len(sequence),
            'source': 'SEQRES' if declared else 'CA'}, sequence


def parse_results(output, query):
    rows, tsv = [], []
    for line in output.splitlines():
        if not line.strip():
            continue
        parts = line.split('\t')
        if len(parts) != 19 or parts[0] != query['query']:
            raise ValueError('BLASTP 返回的记录格式有误。')
        qid, sid, identity, size, _, _, q0, q1, s0, s1, e, bits = parts[:12]
        coverage, slen, nident, ids, title, qseq, sseq = parts[12:]
        if len(qseq) != len(sseq) or len(qseq) != int(size):
            raise ValueError('BLASTP 返回的比对长度有误。')
        aliases = [re.sub(r'^pdb\|([^|]+)\|(.+)$', r'\1_\2', item) for item in ids.split(';')]
        rows.append(dict(id=sid, aliases=aliases[:60], aliasCount=len(aliases),
                         title=title[:220], identity=float(identity), coverage=int(coverage),
                         evalue=e, bits=float(bits), length=int(size),
                         exact=query['length'] == int(slen) == int(nident) == int(size),
                         qrange=[int(q0), int(q1)], srange=[int(s0), int(s1)],
                         queryAligned=qseq, subjectAligned=sseq))
        tsv.append('\t'.join(parts[:12])+'\n')
    different = [h for h in rows if not h['exact']]
    same = [h for h in rows if h['exact']]
    fields = ('id', 'identity', 'coverage', 'evalue', 'bits')
    summary = dict(query, database='pdbaa', engine='BLASTP', evalueLimit=CUTOFF, limit=LIMIT,
                   groups=len(rows), distinctGroups=len(different),
                   identicalIDs=[i for h in same for i in h['aliases']][:10],
                   topDistinct=[{k: h[k] for k in fields} for h in different[:10]])
    text = f"{query['query']} · {query['length']} aa · pdbaa 返回 {len(rows)} 组命中"
    if same:
        text += f"，其中 {len(same)} 组全长相同"
    if different:
        h = different[0]
        text += f"。有差异的首组为 {h['id']}，一致率 {h['identity']:g}%，覆盖 {h['coverage']}%，E 值 {h['evalue']}"
    if query['source'] == 'CA':
        text += '。序列来自有坐标的 Cα，可能缺少未解析残基'
    return dict(text=text, summary=summary, hits=rows, tsv=''.join(tsv))


def search(executable, database, data):
    if not executable:
        return {'error': '未检测到本机 blastp，请安装 BLAST+ 并刷新检测。'}
    if not database.with_suffix('.pin').is_file():
        return {'error': '未找到本机 pdbaa 数据库，请检查数据库路径。'}
    if not SLOTS.acquire(blocking=False):
        return {'error': '当前有其他比对任务，请稍后重试。'}
    try:
        query, sequence = read_chain(data)
        fields = '6 std qcovhsp slen nident sallseqid stitle qseq sseq'
        # BLAST+ treats a space-separated -db as a list even without a shell.
        db_arg = f'"{database}"' if ' ' in str(database) else str(database)
        args = [executable, '-db', db_arg, '-outfmt', fields, '-max_hsps', '1',
                '-max_target_seqs', str(LIMIT), '-evalue', str(CUTOFF), '-num_threads', '1']
        with tempfile.TemporaryDirectory() as folder:
            proc = subprocess.run(args, input=f">{query['query']}\n{sequence}\n", cwd=folder,
                                  encoding='utf-8', errors='replace', timeout=60, capture_output=True)
        if proc.returncode:
            return {'error': f'本机 BLASTP 运行失败（退出码 {proc.returncode}），请检查 pdbaa 文件与 BLAST+ 版本。'}
        return parse_results(proc.stdout, query)
    except subprocess.TimeoutExpired:
        return {'error': '本机 BLASTP 比对超过 60 秒，已停止。'}
    except OSError:
        return {'error': '无法启动 BLASTP 或读取本机文件。'}
    except ValueError as exc:
        return {'error': str(exc)[:180]}
    finally:
        SLOTS.release()
