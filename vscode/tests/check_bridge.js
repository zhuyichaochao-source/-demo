'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const [root, storage, python] = process.argv.slice(2);
process.env.BIODESK_HOME = path.join(storage, 'user');
process.env.BIODESK_INSTALL_PROBE = '1';
const { renderPage } = require(path.join(root, 'src/page'));
const { Service, request, interpreters } = require(path.join(root, 'src/service'));

async function check() {
  const source = fs.readFileSync(path.join(root, 'runtime/index.html'), 'utf8');
  const page = () => renderPage(source, 'https://example.invalid', n => 'asset/' + n, 'bridge.js');
  const first = page();
  const nonce = first.match(/'nonce-(\w+)'/)[1];
  assert(!page().includes(nonce));
  assert(first.includes("default-src 'none'"));
  assert(!/<iframe|\son\w+=["']/i.test(first));
  assert.equal((first.match(/src="bridge.js"/g) || []).length, 1);
  for (const [, name] of source.matchAll(/<script src="(.+?\.js)"/g)) {
    assert(first.includes('<script nonce="' + nonce + '" src="asset/' + name + '">'), name);
  }
  assert.deepEqual(first.match(/\bid="[^"]+"/g), source.match(/\bid="[^"]+"/g));
  assert.throws(() => renderPage(source + '<script>bogus()</script>', '', String, 'bridge.js'));
  assert.throws(() => interpreters('relative/python'));
  assert.deepEqual(interpreters(python), [[python, []]]);
  assert.equal(interpreters('', 'win32')[0][0], 'py');

  const svc = new Service(root, storage, () => python, () => {});
  try {
    const [a, b] = await Promise.all([svc.connect(), svc.connect()]);
    assert.strictEqual(a.child, b.child);
    const status = await svc.post('/tool', '{"tool":"status"}');
    assert.equal(status.status, 200);
    assert('PyMOL' in JSON.parse(Buffer.from(status.bytes)).tools);
    await assert.rejects(request(a.info.port, '/unexpected', '{}'), /接口/);
    await assert.rejects(request(a.info.port, '/tool', ''), /限制/);
    await assert.rejects(request(a.info.port, '/simulation', 'x'.repeat(2049)), /限制/);
    await assert.rejects(request(a.info.port, '/workflow', 'x'.repeat(4000000)), /限制/);
    a.child.stdin.end();
    await a.exited;
    const next = await svc.connect();
    assert.notEqual(next.child, a.child);
    assert.equal((await svc.post('/tool', '{"tool":"status"}')).status, 200);
  } finally {
    await svc.stop();
  }
  await assert.rejects(svc.connect(), /关闭/);
}

check().catch(err => { console.error(err); process.exitCode = 1; });
