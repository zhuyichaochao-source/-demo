"""Skill editor tests use temporary settings and an in-memory HTTP connection only."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import skill_profiles as skills


class SkillProfiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'settings'
        env = patch.dict(os.environ, BIODESK_HOME=str(self.root), HOME=temp.name,
                         BIODESK_SIM_HOME=str(self.root / 'simulations'),
                         BIODESK_CHIMERAX_WORK=str(self.root / 'chimerax'))
        env.start()
        self.addCleanup(env.stop)
        self.file = self.root / 'skills' / 'profiles.json'

    def save(self, revision='0', name='写作格式', text='## 结论', id=''):
        return skills.request(dict(op='save', revision=revision, id=id, name=name, text=text))

    def test_default_is_private_and_read_only(self):
        state = skills.request(dict(op='list'))
        self.assertEqual(state, dict(revision='0', profiles=[], active='default'))
        self.assertFalse(self.root.exists())
        with self.assertRaises(ValueError):self.save(id='default')
        with self.assertRaises(ValueError):
            skills.request(dict(op='delete', revision='0', id='default'))
        self.assertEqual(skills.request(dict(op='list')), state)

    def test_markdown_round_trip_replacement_and_reset(self):
        text = '# 说明\n\n    文件名\n\n```python\nraise RuntimeError("example")\n```\n'
        first = self.save(name='  说明  ', text=text)
        original = first['active']
        self.assertEqual(first['profiles'], [dict(id=original, name='说明', text=text)])
        if os.name != 'nt':
            self.assertEqual(self.file.stat().st_mode & 0o077, 0)
        edited = self.save(first['revision'], '说明改名', '另一条要求', original)
        self.assertEqual(edited['active'], original)
        self.assertEqual(edited['profiles'][0], dict(id=original, name='说明改名', text='另一条要求'))
        self.assertEqual(skills.request(dict(op='list')), edited)
        second = self.save(edited['revision'], '另一个文件', '备注')
        self.assertNotEqual(second['active'], original)
        self.assertEqual(second['profiles'], [dict(id=second['active'], name='另一个文件', text='备注')])
        self.assertNotIn('另一条要求', self.file.read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):self.save(second['revision'], id=original)
        with self.assertRaises(ValueError):
            skills.request(dict(op='delete', revision=second['revision'], id=original))
        reset = skills.request(dict(op='delete', revision=second['revision'], id=second['active']))
        self.assertEqual(reset, dict(revision=reset['revision'], active='default', profiles=[]))
        self.assertEqual(skills.request(dict(op='list')), reset)
        self.assertNotIn('备注', self.file.read_text(encoding='utf-8'))
        with self.assertRaises(skills.Conflict):self.save()

    def test_schema_limits_and_non_bmp_characters(self):
        for invalid in (None, [], {}, dict(op='run'), dict(op='list', path='a.md'),
                        dict(op='save', id='', name='A', text='B'),
                        dict(op='select', id='default', revision='0'),
                        dict(op='delete', id='', revision='0')):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                skills.request(invalid)
        for name in ('', ' ', None, [], 'A\u200bB', 'x'*49):
            with self.subTest(name=name), self.assertRaises(ValueError):self.save(name=name)
        for text in ('', '\n ', 123, {}, 'bad\0', '\ud800', 'x'*64001):
            with self.assertRaises(ValueError):self.save(text=text)
        state = self.save(name='🧬'*48, text='🧭'*64000)
        self.assertEqual(skills.request(dict(op='list')), state)

    def test_two_processes_cannot_overwrite_the_same_revision(self):
        state = self.save()
        program = (
            'import sys, skill_profiles\n'
            'try:\n'
            '    skill_profiles.request(dict(op="save", id="", name=sys.argv[1], '
            'text="new", revision=sys.argv[2]))\n'
            'except skill_profiles.Conflict:\n'
            '    sys.exit(3)\n')
        def save_in_process(name):
            return subprocess.run([sys.executable, '-B', '-c', program, name, state['revision']],
                                  cwd=Path(skills.__file__).parent, timeout=15).returncode
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(save_in_process, ('A', 'B'))), [0, 3])
        updated = skills.request(dict(op='list'))
        self.assertEqual(len(updated['profiles']), 1)
        self.assertIn(updated['profiles'][0]['name'], ('A', 'B'))
        with self.assertRaises(skills.Conflict):
            skills.request(dict(op='delete', revision=state['revision'], id=state['active']))
        self.assertEqual(skills.request(dict(op='list')), updated)

    def test_write_failures_and_corruption_preserve_original(self):
        state = self.save()
        old = self.file.read_bytes()
        with patch.object(os, 'replace', side_effect=OSError('no space')), self.assertRaises(ValueError):
            self.save(state['revision'], name='保存失败')
        self.assertEqual(self.file.read_bytes(), old)
        for damaged in (b'{', b'{}', b'[]', old.replace(b'"profiles": [', b'"profiles": [false,')):
            self.file.write_bytes(damaged)
            with self.assertRaises(ValueError):skills.request(dict(op='list'))
            with self.assertRaises(ValueError):self.save()
            self.assertEqual(self.file.read_bytes(), damaged)

    def http(self, method, path, query=None, key=None, shared=True, origin=None):
        import server
        body = json.dumps(query).encode() if query is not None else b''
        headers = {'Origin': origin or 'http://'+server.host, 'Host': server.host,
                   'Content-Type': 'application/json', 'Content-Length': str(len(body))}
        if key is not None:headers['X-BioDesk-Key'] = key
        wire = f'{method} {path} HTTP/1.0\r\n' + ''.join(f'{k}: {v}\r\n' for k,v in headers.items())
        sock = Mock()
        sock.makefile.return_value = io.BytesIO(wire.encode()+b'\r\n'+body)
        reply = io.BytesIO()
        sock.sendall.side_effect = reply.write
        desk = SimpleNamespace(secret='test-key') if shared else None
        with patch.object(server.Handler, 'log_message'):
            server.Handler(sock, ('127.0.0.1', 0), SimpleNamespace(desk=desk),
                           directory=Path(server.__file__).parent)
        header, data = reply.getvalue().split(b'\r\n\r\n', 1)
        return int(header.split()[1]), data

    def test_private_resources_are_not_served_even_with_session_key(self):
        root = '/.agents/skills/bio-research-workflow/'
        for path in ('/skills', '/skill_profiles.py', '/skills/profiles.json', '/.agents/',
                     root, root+'SKILL.md', root+'SKILL.md?download', root+'references/scenes.md',
                     root+'scripts/agent_loop.py'):
            for method in ('GET', 'HEAD'):
                with self.subTest(path=path,method=method):
                    status, data = self.http(method, path, key='test-key')
                    self.assertEqual(status, 404)
                    self.assertNotIn(b'bio-research-workflow', data)
        for path in ('/', '/index.html', '/workspace_sync.js', '/workflow.js?version=2'):
            self.assertEqual(self.http('GET', path)[0], 200)
            self.assertEqual(self.http('HEAD', path), (200, b''))

    def test_skills_post_authentication_and_error_responses(self):
        def post(query, key=None, shared=True, origin=None):
            status, data = self.http('POST', '/skills', query, key, shared, origin)
            return status, json.loads(data) if status == 200 else None
        listing = dict(op='list')
        for key in (None, 'wrong'):
            self.assertEqual(post(listing, key)[0], 403)
        self.assertEqual(post(listing, shared=False, origin='https://elsewhere.invalid')[0], 403)
        self.assertEqual(post(listing, shared=False), (200, skills.request(listing)))
        save = dict(op='save', revision='0', id='', name='示例', text='🌐'*64000)
        status, result = post(save, 'test-key')
        self.assertEqual((status, result), (200, skills.request(listing)))
        self.assertEqual(post(listing, shared=False)[1], result)
        status, conflict = post(save, 'test-key')
        self.assertTrue(status == 200 and conflict['error'] and conflict['conflict'])
        self.assertIn('error', post(dict(op='run'), 'test-key')[1])
        self.assertEqual(post(dict(save, text='x'*skills.MAX_REQUEST), 'test-key')[0], 413)
