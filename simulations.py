"""One local worker for fixed demos and validated user-supplied MD inputs."""
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import uuid

import adapters
import md_engines
import md_inputs
import md_native
import md_results

ACTIVE = ('queued', 'running', 'cancelling')
PHASES = {'NAMD': r'^ENERGY:\s+(\d+)', 'OpenMM': r'^Step\s+(\d+)',
          'GROMACS': r'^step\s+(\d+)', 'CHARMM': r'^DYNA>\s+(\d+)'}
ID = re.compile('[a-f0-9]{32}')


class Cancelled(Exception):
    pass


def published(folder, job):
    # Atomic rename keeps the history usable if the application is interrupted.
    tmp = folder / 'status.tmp'
    tmp.write_text(json.dumps(job, ensure_ascii=False), encoding='utf-8')
    tmp.replace(folder / 'status.json')


class LocalQueue:
    def __init__(self, path, lookup=adapters.binaries):
        self.path = Path(path)
        self.lookup = lookup
        self.lock = threading.RLock()
        self.jobs = {}
        self.pending = {}
        self.loaded = False
        self.thread = None

    def _load(self):
        if self.loaded:
            return
        self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
        for folder in self.path.iterdir():
            if folder.is_symlink() or not ID.fullmatch(folder.name):
                continue
            try:
                job = json.loads((folder / 'status.json').read_text(encoding='utf-8'))
                if job['id'] != folder.name or job['engine'] not in md_engines.ENGINES:
                    continue
                if job['state'] in ACTIVE:
                    job.update(state='failed', stage='服务曾中断，请重新运行。')
                    published(folder, job)
                self.jobs[job['id']] = job
            except (OSError, KeyError, TypeError, ValueError):
                continue
        self.loaded = True

    def _new(self, params):
        job = dict(params, id=uuid.uuid4().hex, created=time.time(), state='queued',
                   completed=0, stage='已加入本机队列', events=[])
        folder = self.path / job['id']
        folder.mkdir(mode=0o700)
        published(folder, job)
        self.jobs[job['id']] = job
        return job

    def _event(self, job, text):
        job['events'] = (job['events'] + [text])[-9:]

    def _check(self, job):
        if job['state'] == 'cancelling':
            raise Cancelled

    def _progress(self, folder, job):
        name = job['engine']
        path = folder / ('mdrun.log' if name == 'GROMACS' else 'engine.log' if job.get('custom') else 'argon.log')
        try:
            with path.open('rb') as f:
                f.seek(max(0, os.fstat(f.fileno()).st_size-12000))
                text = f.read().decode('utf-8', 'replace').replace('\r', '\n')
        except OSError:
            return
        matches = re.findall(PHASES[name] + r'(?=\s|,)', text, re.M)
        if matches:
            step = int(matches[-1])
            with self.lock:
                if job['completed'] < step <= job['steps']:
                    job['completed'] = step
                    last = next((line for line in reversed(text.splitlines()) if
                                 re.match(PHASES[name] + r'(?=\s|,)', line)), '')
                    self._event(job, last.strip()[:360])

    def _run(self, job):
        name = job['engine']
        folder = self.path / job['id']
        exe = self.lookup().get(name)
        if not exe:
            raise ValueError(f'未检测到 {name}，请检查本机安装。')
        # Never pass cloud credentials or model settings to scientific child processes.
        env = {k: v for k, v in os.environ.items() if not k.startswith('BIODESK_')}
        env.update(OMP_NUM_THREADS='2', OPENMM_CPU_THREADS='2', GMX_MAXBACKUP='-1')
        deadline = time.monotonic() + (3600 if job.get('custom') else 300)

        def launch(args, stage, *, stdin='', output='argon.log'):
            with self.lock:
                self._check(job)
                job.update(stage=stage)
                self._event(job, stage)
            with (folder / output).open('wb') as stream:
                proc = subprocess.Popen(args, cwd=folder, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                        stdin=subprocess.PIPE if stdin else subprocess.DEVNULL)
                try:
                    if stdin:
                        with proc.stdin:
                            proc.stdin.write(stdin.encode('ascii'))
                    while proc.poll() is None:
                        with self.lock:
                            self._check(job)
                        if time.monotonic() > deadline:
                            raise ValueError(f"{name} 超出 {60 if job.get('custom') else 5} 分钟运行上限。")
                        self._progress(folder, job)
                        try:
                            proc.wait(timeout=.25)
                        except subprocess.TimeoutExpired:
                            pass
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait()
            self._progress(folder, job)
            if proc.returncode:
                raise ValueError(f'{name} 在「{stage}」退出，代码 {proc.returncode}。请查看任务日志。')

        if job.get('custom'):
            with self.lock:
                plan, files = self.pending.pop(job['id'])
                self._check(job)
            md_native.run(folder, plan, files, exe, launch)
        else:
            md_engines.run_engine(folder, name, exe, job['steps'], job['temperature'], launch)
        with self.lock:
            self._check(job)
            job.update(stage='校验轨迹和时间轴')
            self._event(job, job['stage'])
        if job.get('custom'):
            summary = md_results.convert_custom(folder, plan)
        else:
            summary = md_results.convert(folder, name, job['steps'], job['temperature'])
            md_results.archive(folder, name)
        # frames.g96 is a transient, expanded copy of the XTC generated by this job.
        (folder / 'frames.g96').unlink(missing_ok=True)
        return summary

    def _worker(self):
        while True:
            with self.lock:
                job = next((item for item in self.jobs.values() if item['state'] == 'queued'), None)
                if job is None:
                    self.thread = None
                    return
                job.update(state='running', stage='准备上传的输入文件' if job.get('custom') else '准备氩原子体系', started=time.time())
            try:
                summary = self._run(job)
                final = dict(state='succeeded', stage='轨迹与能量已校验', completed=job['steps'], summary=summary)
            except Cancelled:
                final = dict(state='cancelled', stage='已停止')
            except Exception as exc:
                reason = str(exc) if isinstance(exc, ValueError) else '未完成计算或结果校验，请查看本机日志。'
                final = dict(state='failed', stage=reason[:180])
            with self.lock:
                self.pending.pop(job['id'],None)
                if job['state'] == 'cancelling':
                    final = dict(state='cancelled', stage='已停止')
                job.update(**final, elapsed=round(time.time()-job['started'], 2))
                self._event(job, job['stage'])
                try:
                    published(self.path/job['id'], job)
                except OSError:
                    self._event(job, '磁盘写入失败，任务状态仅在本次服务中可用。')

    def _enqueue(self, params, prepared=None):
        with self.lock:
            self._load()
            if not self.lookup().get(params['engine']):
                raise ValueError(f"本机尚未检测到 {params['engine']}。")
            if sum(j['state'] in ACTIVE for j in self.jobs.values()) >= 4:
                raise ValueError('已有四项计算待完成，请稍后再试。')
            job = self._new(params)
            if prepared is not None:
                self.pending[job['id']] = prepared
            if self.thread is None:
                self.thread = threading.Thread(target=self._worker, daemon=True, name='BioDesk-MD')
                self.thread.start()
            return dict(job)

    def custom(self, data):
        if (not isinstance(data,dict) or data.get('op') not in ('inspect','start')
                or set(data)-{'op','engine','files','settings'}):
            raise ValueError('请提交输入文件、所选软件和运行参数。')
        plan,files=md_inputs.prepare(data.get('engine'),data.get('files'),data.get('settings',{}),self.lookup)
        params=dict(md_inputs.public(plan),custom=True)
        if data['op']=='inspect':
            return params
        return self._enqueue(params,(plan,files))

    def request(self, data):
        if not isinstance(data, dict):
            raise ValueError('需要 JSON 对象。')
        op = data.get('op')
        run_keys = {'op', 'engine', 'steps', 'temperature'}
        allowed = {'start': run_keys, 'inputs': run_keys, 'list': {'op'}}
        if op not in ('start', 'inputs', 'list', 'status', 'cancel', 'result', 'download', 'dcd', 'log') or set(data)-allowed.get(op, {'op', 'id'}):
            raise ValueError('不支持的任务操作或参数。')
        if op == 'inputs':
            return md_engines.input_package(data.get('engine'), data.get('steps',10000), data.get('temperature',100))
        with self.lock:
            self._load()
            if op == 'list':
                newest = sorted(self.jobs.values(), key=lambda j: j['created'], reverse=True)
                return {'jobs': [dict(j) for j in newest[:60]]}
            if op == 'start':
                params = md_engines.options(data.get('engine'), data.get('steps', 10000), data.get('temperature', 100))
                return self._enqueue(params)
            key = data.get('id')
            if not isinstance(key, str) or not ID.fullmatch(key) or key not in self.jobs:
                raise ValueError('没有找到这项本机任务。')
            job = self.jobs[key]
            folder = self.path / key
            if op == 'cancel':
                if job['state'] == 'queued':
                    self.pending.pop(key,None)
                    job.update(state='cancelled', stage='已取消')
                    published(folder, job)
                elif job['state'] == 'running':
                    job.update(state='cancelling', stage='正在停止')
                return dict(job)
            if op == 'status':
                return dict(job)
            if op == 'log':
                paths = ['grompp.log', 'structure.log', 'mdrun.log', 'argon.log', 'engine.log', 'extract.log', 'convert.log']
                texts = []
                for item in paths:
                    p = folder / item
                    if p.is_file():
                        with p.open('rb') as f:
                            f.seek(max(0, p.stat().st_size - 10000))
                            texts.append('--- ' + item + ' ---\n' + f.read().decode('utf-8', 'replace'))
                return {'text': '\n'.join(texts) or job['stage']}
            if job['state'] != 'succeeded':
                raise ValueError('这项计算尚未生成可回放的结果。')
            if op == 'download':
                return (folder / 'results.zip').read_bytes()
            if op == 'dcd':
                return md_results.dcd_download(folder,job)
            return json.loads((folder / 'trajectory.bdsim').read_text(encoding='utf-8'))


queue = LocalQueue(os.environ.get('BIODESK_SIM_HOME', Path(__file__).resolve().parent/'work'/'simulations'))
