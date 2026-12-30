"""A single local Markdown override. Never read or expose the bundled instructions here."""
import json
import secrets
import threading
import unicodedata

import desk_hub

MAX_NAME = 48
MAX_TEXT = 64000
MAX_REQUEST = 1024**2  # also accepts 64,000 non-BMP characters escaped as surrogate pairs
_guard = threading.Lock()


class Conflict(ValueError):
    """A different window changed the store after this editor opened."""


def validate(name, text):
    if (not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME
            or any(unicodedata.category(c).startswith('C') for c in name)):
        raise ValueError('名称应为 1 至 48 个可见字符。')
    if (not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT
            or any(unicodedata.category(c) in ('Cc', 'Cs') and c not in '\t\n\r' for c in text)):
        raise ValueError('请填写 1 至 64000 个字符的有效 Markdown 内容。')


def _token(value):
    return isinstance(value, str) and len(value) == 24 and all(c in '0123456789abcdef' for c in value)


def _read(path):
    # A damaged file must not look like an empty configuration on the next save.
    try:
        with path.open('rb') as stream:
            raw = stream.read(MAX_REQUEST + 1)
        if len(raw) > MAX_REQUEST:
            raise ValueError()
        state = json.loads(raw)
        if (not isinstance(state, dict) or set(state) != {'revision', 'active', 'profiles'}
                or not _token(state['revision'])
                or not isinstance(state['profiles'], list) or len(state['profiles']) > 1):
            raise ValueError()
        if state['profiles']:
            item = state['profiles'][0]
            if (not isinstance(item, dict) or set(item) != {'id', 'name', 'text'}
                    or not _token(item['id']) or state['active'] != item['id']):
                raise ValueError()
            validate(item['name'], item['text'])
        elif state['active'] != 'default':
            raise ValueError()
        return state
    except FileNotFoundError:
        return dict(revision='0', active='default', profiles=[])
    except (RecursionError, ValueError):
        raise ValueError('本机技能配置格式异常，已保留原文件，未覆盖。') from None


def _edit(state, data):
    if data['revision'] != state['revision']:
        raise Conflict('其他窗口已更改技能配置，请重新加载后再操作。')
    target = data['id']
    if (target or data['op'] == 'delete') and (not state['profiles'] or target != state['active']):
        raise ValueError('当前上传的技能已变化，请重新加载。')
    if data['op'] == 'delete':
        state.update(active='default', profiles=[])
        return
    name, text = data['name'], data['text']
    validate(name, text)
    target = target or secrets.token_hex(12)
    state.update(active=target, profiles=[dict(id=target, name=name.strip(), text=text)])


def request(data):
    """Read, replace or remove the upload. Only its current revision is writable."""
    op = data.get('op') if isinstance(data, dict) else None
    if op not in ('list', 'save', 'delete'):
        raise ValueError('不支持的技能操作。')
    fields = {'op'}
    if op != 'list':
        if not isinstance(data.get('id'), str) or not isinstance(data.get('revision'), str):
            raise ValueError('请先读取当前技能版本。')
        fields.update(('id', 'revision'))
    if op == 'save':
        fields.update(('name', 'text'))
    if set(data) != fields:
        raise ValueError('技能请求格式无效。')
    try:
        path = desk_hub.home() / 'skills' / 'profiles.json'
        with _guard:
            if op == 'list':
                state = _read(path)
            else:
                # Cross-process lock covers the re-read, revision check and atomic replacement.
                with desk_hub.exclusive(path.parent):
                    state = _read(path)
                    _edit(state, data)
                    state['revision'] = secrets.token_hex(12)
                    desk_hub.atomic(path, state)
        return state
    except OSError:
        raise ValueError('无法读写本机技能配置，请检查配置目录权限和可用空间。') from None
