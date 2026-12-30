'use strict';

const { spawn } = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const readline = require('node:readline');

const ROUTES = new Set([
  '/render', '/tool', '/desktop', '/chimerax', '/links', '/models', '/workflow',
  '/project', '/recommend', '/plan', '/simulation', '/simulation/files', '/data',
  '/ai/vmd', '/ai/pymol', '/ai/chimerax', '/shared', '/cloud', '/skills', '/cx-surface'
]);
const LARGE = new Set(['/tool', '/desktop', '/chimerax', '/simulation/files', '/data']);

function request(port, route, body, key) {
  if (!Number.isInteger(port) || port < 1 || port > 65535 || !ROUTES.has(route)) {
    return Promise.reject(new Error('BioDesk 不支持这个接口。'));
  }
  const limit = route === '/cx-surface' ? 10 * 1024 * 1024 : route === '/cloud' ? 16384 : route === '/skills' ? 1024 * 1024 : route === '/shared' ? 76 * 1024 * 1024 :
    route === '/simulation' ? 2048 : LARGE.has(route) ? 34999999 : 3999999;
  if (typeof body !== 'string' || !body.length || Buffer.byteLength(body) > limit) {
    return Promise.reject(new Error('请求数据为空或超过 BioDesk 的大小限制。'));
  }
  return new Promise((resolve, reject) => {
    const host = '127.0.0.1:' + port;
    const req = http.request({
      hostname: '127.0.0.1', port, path: route, method: 'POST', agent: false,
      headers: { Host: host, Origin: 'http://' + host, ...((route === '/shared' || route === '/cloud' || route === '/skills' || route === '/cx-surface') && key ? {'X-BioDesk-Key': key} : {}),
        'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) }
    }, response => {
      let size = 0;
      const parts = [];
      response.on('data', data => {
        size += data.length;
        if (size > 128 * 1024 * 1024) {
          response.destroy(new Error('返回文件过大。'));
          return;
        }
        parts.push(data);
      });
      response.on('error', reject);
      response.on('end', () => {
        const bytes = Buffer.concat(parts);
        resolve({
          status: response.statusCode,
          mime: response.headers['content-type'] || 'application/octet-stream',
          bytes: bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)
        });
      });
    });
    req.setTimeout(180000, () => req.destroy(new Error('BioDesk 服务响应超时。')));
    req.on('error', reject);
    req.end(body);
  });
}

function interpreters(configured, platform = process.platform) {
  if (configured) {
    if (!path.isAbsolute(configured)) throw new Error('biodesk.pythonPath 需要使用绝对路径。');
    return [[configured, []]];
  }
  const candidates = platform === 'win32' ?
    [['py', ['-3']], ['python', []]] : [['python3', []], ['python', []]];
  if (platform === 'darwin') {
    for (const p of ['/opt/homebrew/bin/python3', '/usr/local/bin/python3']) {
      if (fs.existsSync(p)) candidates.push([p, []]);
    }
  }
  return candidates;
}

function installedBundle() {
  const base = process.env.BIODESK_HOME || path.join(require('node:os').homedir(), '.biodesk');
  try {
    const install = JSON.parse(fs.readFileSync(path.join(base, 'install.json'), 'utf8'));
    if (!path.isAbsolute(install.root) || install.application !== 'biodesk') return null;
    const runtime = path.join(install.root, 'runtime');
    const python = path.join(runtime, process.platform === 'win32' ? 'python.exe' : 'bin/python3.12');
    if (!fs.statSync(python).isFile()) return null;
    return {root:install.root, runtime, python};
  } catch { return null; }
}

function startChild(root, storage, executable, flags, log, bundle) {
  const temp = path.join(storage, 'tmp');
  fs.mkdirSync(temp, { recursive: true, mode: 0o700 });
  const env = {
    ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1',
    BIODESK_SIM_HOME: path.join(storage, 'simulations'),
    BIODESK_CHIMERAX_WORK: path.join(storage, 'chimerax'),
    TMP: temp, TEMP: temp, TMPDIR: temp
  };
  // Neither module imports nor the executable search should start in a user's project.
  delete env.PYTHONPATH;
  delete env.PYTHONHOME;
  if (bundle) {
    env.BIODESK_SUITE_ROOT = bundle.root;
    if (process.platform === 'win32') {
      const key = Object.keys(env).find(k => k.toUpperCase() === 'PATH') || 'Path';
      env[key] = [bundle.runtime, path.join(bundle.runtime, 'Library', 'bin'), env[key]].join(path.delimiter);
    }
  } else {
    delete env.BIODESK_SUITE_ROOT;
  }
  return new Promise((resolve, reject) => {
    const child = spawn(executable, [...flags, '-B', '-u', path.join(root, 'src', 'host.py')], {
      cwd: path.join(root, 'runtime'), env, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe']
    });
    let ready = false;
    let failed = false;
    let last = '';
    let closed;
    const exited = new Promise(done => { closed = done; });
    const timer = setTimeout(() => fail('启动超时'), 30000);
    function fail(message) {
      if (ready || failed) return;
      failed = true;
      clearTimeout(timer);
      child.stdin.destroy();
      if (child.pid && child.exitCode === null) child.kill();
      reject(new Error(path.basename(executable) + ' · ' + message));
    }
    child.stdin.on('error', () => {});
    child.on('error', error => fail(error.message));
    child.once('close', code => {
      closed();
      if (!ready) fail(last || '运行结束，退出码 ' + code);
      else log('BioDesk 服务已经停止。');
    });
    readline.createInterface({ input: child.stderr }).on('line', line => {
      // Do not log payloads or environment variables.
      if (!ready && line.trim()) last = line.trim().slice(0, 240);
    });
    readline.createInterface({ input: child.stdout }).on('line', line => {
      if (ready || failed || !line.startsWith('BIODESK_READY ')) return;
      let info;
      try { info = JSON.parse(line.slice('BIODESK_READY '.length)); }
      catch { return fail('服务握手格式有误'); }
      if (!Number.isInteger(info.port) || info.port < 1 || info.port > 65535) {
        return fail('服务端口无效');
      }
      ready = true;
      clearTimeout(timer);
      log('Python ' + info.python + ' · BioDesk 已就绪 · 127.0.0.1:' + info.port);
      resolve({ child, info, exited });
    });
  });
}

class Service {
  constructor(root, storage, readPython, log) {
    this.root = root;
    this.storage = storage;
    this.readPython = readPython;
    this.log = log;
  }
  async connect() {
    if (this.stopped) throw new Error('工作台已经关闭。');
    if (!this.pending) {
      this.pending = this.launch();
      this.pending.catch(() => { this.pending = undefined; });
    }
    return this.pending;
  }
  async launch() {
    const errors = [];
    const configured = this.readPython();
    const bundle = configured ? null : installedBundle();
    for (const [exe, flags] of interpreters(bundle?.python || configured)) {
      if (this.stopped) break;
      try {
        const service = await startChild(this.root, this.storage, exe, flags, this.log, bundle);
        service.exited.then(() => { this.pending = undefined; });
        return service;
      } catch (err) {
        errors.push(err.message);
      }
    }
    throw new Error('请在扩展运行的机器上选择 Python 3.10+，在设置中填写 biodesk.pythonPath。' + errors.join(' / '));
  }
  async post(route, body) {
    const { child, info } = await this.connect();
    if (this.stopped || child.exitCode !== null || child.signalCode !== null) {
      throw new Error('服务已退出，请重新打开工作台。');
    }
    return request(info.port, route, body, info.key);
  }
  async stop() {
    this.stopped = true;
    if (!this.pending) return;
    const live = await this.pending.catch(() => null);
    if (!live) return;
    live.child.stdin.end();
    const timeout = setTimeout(() => live.child.kill(), 2500);
    await live.exited;
    clearTimeout(timeout);
  }
}

module.exports = { Service, request, ROUTES, interpreters };
