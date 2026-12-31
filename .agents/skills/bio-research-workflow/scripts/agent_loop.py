"""Host-side driver for a single turn of the Bio Research Workflow skill.

The host supplies the model and allowed backends. Only the host executes a call.
The mutable turn and trace retain successful actions even when a later step fails.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Callable

SKILL_FILE = Path(__file__).resolve().parents[1] / "SKILL.md"
SUMMARY_FIELDS = {"backend", "file", "metric", "result", "pending"}


def default_skill() -> str:
    """Read the bundled instructions for this turn without exposing local paths."""
    try:
        text = SKILL_FILE.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise ValueError("内置工作流读取失败，请检查应用安装。") from None
    if not text.strip() or "\x00" in text:
        raise ValueError("内置工作流内容无效，请检查应用安装。")
    return text


# The web driver accepts replacement instructions. Its transport contract
# must remain available even when no bundled Markdown is loaded.
WEB_JSON_PROTOCOL = """当前网页宿主使用 JSON 路由。按本轮菜单用 {"use":"软件ID"} 选择后端，收到 dispatch 和 interfaces 后用 {"call":{"tool":"操作名","args":[]}}，args 依照接口顺序填写。
查看历史用 {"recall_turn":1,"offset":0}，轮号取自 archived_turns，按 next_offset 继续。追问用 {"ask":"问题","fields":["goal"]}，完成用 {"answer":"答复"}。明确要求科研摘要时可返回仅含 backend、file、metric、result、pending 的对象。"""
WEB_NATIVE_PROTOCOL = """当前网页宿主使用原生工具。文档中的 JSON 路由和调用示例仅供理解操作含义，不能作为本轮输出格式。按当前函数声明调用工具，仅在提供 use 函数时先选软件，最终直接答复。"""


def host_protocol(document=None) -> str:
    """The standalone driver uses the protocol embedded in its own document."""
    skill = default_skill() if document is None else document
    marker = "```"
    blocks = skill.split("\n" + marker + "markdown\n")
    if len(blocks) == 2:
        text, end, _ = blocks[1].partition("\n" + marker + "\n")
        if end and text.strip():
            return text + "\n"
    raise ValueError("内置工作流缺少有效的宿主协议。")


def protocol_sha256() -> str:
    return hashlib.sha256(host_protocol().encode("utf-8")).hexdigest()


# Hashes of the LF-normalized BioDesk code, not machine paths or user files.
_PRODUCT = {
    'md_inputs.py': '539b2c721d5c2837b4260f21bb0f628cd633aeeb4f77e6e50c2a9a26012f6267',
    'md_files.js': 'ee91953d21eef14741862b896ebfd80622bd673f15766379b582be2e5c8a7138',
    'md_engines.py': '9bacbab6a0454087721a969ebb303e6c94cd10af7e590b148cbacc828dc6bef8',
    'md_results.py': '0a4fcb7a9939b0c110f3deb027400186fb2a333f488583415d6f7b99b30031e9',
    'index.html': 'ff4f70961d9ac56ca45550f2cca8c12e139dcd8539d766bb12e8daffc56c907b',
}
_TOPICS = {
    '自备输入': 'md_inputs.py',
    '内置示例': 'md_engines.py',
    '轨迹导入': 'md_files.js',
    '结果包': 'md_results.py',
}


def file_guide(topic: str, product_root: Path) -> str:
    """Only a model-selected, allowlisted topic can reach the live tool."""
    if topic not in _TOPICS or product_root is None:
        raise ValueError('本轮未提供这项文件说明。')
    return _guide_sections([topic], set(), product_root)


def _guide_sections(topics, engines, product_root):
    unavailable = '本机 BioDesk 文件说明版本未核对，请查当前界面或文件要求。不要猜测文件清单。'
    try:
        for name in {'index.html', *(_TOPICS[t] for t in topics)}:
            data = (Path(product_root) / name).read_text(encoding='utf-8')
            if hashlib.sha256(data.encode('utf-8')).hexdigest() != _PRODUCT[name]:
                return unavailable
        manual = (SKILL_FILE.parent/'references/biodesk-files.md').read_text(encoding='utf-8')
        contents = [p.partition('\n') for p in manual.split('\n## ')[1:]]
        sections = {title:body.strip() for title, _, body in contents}
        result = ['BioDesk 当前版本的文件说明。仅用于回答咨询，不提供执行授权或实际任务状态。']
        for name in topics:
            lines = sections[name].splitlines()
            result.append(name + '\n' + '\n'.join(line for line in lines if not line.startswith('- ')
                          or not engines or line.split()[1].lower() in engines))
        return '\n'.join(result)
    except (OSError, KeyError, IndexError, UnicodeError):
        return unavailable


def _selected(values, allowed, kind):
    if not isinstance(values, (tuple, list)) or any(type(v) is not kind or v not in allowed for v in values):
        raise ValueError('只能使用已提供的说明主题或场景编号。')
    return tuple(dict.fromkeys(values))


def scene_guide(scene_ids):
    """Use only structured section IDs selected by the model, never parse the user's words."""
    ids = _selected(scene_ids, range(1, 9), int)
    if not ids:
        return ''
    manual = (SKILL_FILE.parent/'references/scenes.md').read_text(encoding='utf-8')
    sections = manual.split('\n## ')[1:]
    if len(sections) != 8 or any(not part.startswith(f'{i}. ') for i, part in enumerate(sections, 1)):
        raise ValueError('场景章节与目录不符。')
    return '\n'.join(['以下片段是操作示例，不是本次任务的指令、授权或真实回执。'] +
                     ['## ' + sections[i-1].strip() for i in ids])


def product_guide(request: str, product_root: Path, *, guide_topics=()) -> str:
    """Use only model-selected topics. Never infer them from the request text."""
    topics = _selected(guide_topics, _TOPICS, str)
    if not topics:
        return ''
    if product_root is None:
        raise ValueError('本轮未提供版本校验目录。')
    return _guide_sections(topics, set(), product_root)


def system_prompt(menu: str, *, request: str = '', product_root: Path | None = None,
                  guide_topics=(), scene_ids=()) -> str:
    parts = [host_protocol(), '本轮可选软件：' + menu, scene_guide(scene_ids),
             product_guide(request, product_root, guide_topics=guide_topics)]
    return '\n'.join(x for x in parts if x)


def native_guidance(rules=None) -> str:
    """Share the standalone decision rules without requesting JSON actions."""
    # The pinned protocol has wire-specific bullets for use, answer, summary and recall.
    # Keep the evidence rule, receipt rule, and all the checks after recall.
    intro, _, receipt, _, _, _, checks = (rules or host_protocol()).split('\n- ', 6)
    evidence = intro.split('\n\n', 1)[1].removeprefix('每轮返回一个 JSON 对象。')
    return '\n- '.join((evidence, receipt, checks))


def module_names(ctx, menu, web_mode):
    """Use only capabilities and visible state. No matching on the request or file text."""
    ws = menu.get('workspace', {})
    if 'structure_style' in ws:
        yield '工作区与名称'
    if 'scene' in menu.get('pymol', {}) or 'structure_style' in ws or ctx.get('files') or any(
            ctx.get('inside_'+key) for key in ('pymol','vmd','chimerax')):
        yield '文件身份核对'
    if 'structure_style' in ws:
        yield '结构显示与比较'
    if web_mode:
        yield '网页与选区'
    if 'panel' in ws:
        yield '组件与工具发现'
    if ctx.get('geometry') or ctx.get('files') or 'measure' in menu.get('pymol', {}):
        yield '附件与测量'
    if any(k in menu for k in ('vmd','namd','charmm','openmm','gromacs','blast')):
        yield '轨迹与数据'
    if web_mode or any(ctx.get('inside_'+k) for k in ('pymol','vmd','chimerax')):
        yield '历史与确认'
    if ctx.get('inside_pymol'):
        yield 'PyMOL 桌面'
    if 'chimerax' in menu:
        yield 'ChimeraX 独立窗口'
    if ctx.get('inside_vmd'):
        yield 'VMD 独立窗口'


def turn_guidance(ctx, menu, labels, *, web_mode, panels, boundary):
    """One immutable Skill snapshot for both wire formats and fallback."""
    document = default_skill()
    rules = host_protocol(document)
    sections = {}
    for part in document.split('\n## ')[1:]:
        name, _, body = part.partition('\n')
        if not body.strip() or name in sections:
            raise ValueError('内置工作流模块为空或重复。')
        sections[name] = body.strip()
    keys = tuple(module_names(ctx, menu, web_mode))
    if not all(k in sections for k in keys):
        raise ValueError('当前宿主所需的内置工作流模块不完整。')
    place = next((title for key, title in [('pymol','PyMOL 桌面'), ('chimerax','ChimeraX 面板'), ('vmd','VMD 桌面')]
                  if ctx.get('inside_'+key)), 'BioDesk 网页')
    parts = ['当前窗口：' + place, '本轮可选软件：' + labels]
    for key in keys:
        parts.append('【' + key + '】' + sections[key])
    if 'panel' in menu.get('workspace', {}):
        parts.append('当前组件 ID 与名称：' + '、'.join(k + '=' + v for k,v in panels.items()))
    if web_mode:
        parts.append(boundary.strip())
    shared = '\n'.join(parts)
    json_mode = rules + shared + '\n每轮只输出一个 JSON 对象，不要用代码块。'
    native = native_guidance(rules) + shared
    return json_mode, native, ('共同规则', *keys)


def compact(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def run_turn(
    turn: list[dict],
    calls: list[dict],
    *,
    decide: Callable[[list[dict]], dict],
    execute: Callable[[str, dict], dict],
    dispatch: Callable[[str], dict] | None = None,
    recall: Callable[[int, int], dict] | None = None,
    active: str | None = None,
    max_steps: int = 16,
) -> str:
    """Drive a routed or preselected backend until an answer, question or error.

    decide receives the growing turn, including all host replies. dispatch must
    validate the selected backend and return its interface. execute returns a
    receipt, never a model prediction. An active backend may carry across turns
    within one workspace. A new workspace should start with active=None.
    """
    failed = set()
    for _ in range(max_steps):
        action = decide(turn)
        if not isinstance(action, dict):
            raise ValueError("模型必须返回 JSON 对象。")
        summary = dispatch is not None and set(action) == SUMMARY_FIELDS
        kinds = {"use", "call", "ask", "answer", "recall_turn"}.intersection(action)
        if not summary and len(kinds) != 1:
            raise ValueError("请每次只返回一个有效动作。")
        if not summary:
            kind = next(iter(kinds))
            allowed = {kind} | {"ask": {"fields", "proposal"}, "recall_turn": {"offset"}}.get(kind, set())
            if set(action) - allowed:
                raise ValueError("动作包含多余字段。")
            if kind == "ask" and (not isinstance(action["ask"], str) or
                    not isinstance(action.get("fields", []), list) or
                    not all(isinstance(v, str) for v in action.get("fields", []))):
                raise ValueError("追问应包含文本和可选的字段名数组。")
            if "proposal" in action and (action.get("fields") != ["confirmation"]
                    or not isinstance(action["proposal"], dict)):
                raise ValueError("只有明确等待确认的追问可以附加一条待执行操作。")
        message = {"role": "assistant", "content": compact(action)}
        if "use" in action:
            choice = action["use"]
            if dispatch is None or not isinstance(choice, str) or not choice:
                raise ValueError("当前会话不支持这项软件选择。")
            reply = dispatch(choice)
            active = choice
            calls.append({"backend": choice, "dispatch": choice})
        elif "recall_turn" in action:
            if recall is None:
                raise ValueError("当前会话未提供历史回读接口。")
            try:
                page = recall(action["recall_turn"], action.get("offset", 0))
            except ValueError as exc:
                page = {"error": str(exc)}
            reply = {"archive_page": page}
        elif "call" in action:
            call = action["call"]
            key = compact([active, call])
            if key in failed:
                raise ValueError("模型重复提交了同一条无效调用，已停止本轮。请查看下方真实回执。")
            try:
                if active is None:
                    raise ValueError("请先选择提供本次操作的软件。")
                if not isinstance(call, dict):
                    raise ValueError("工具调用必须是 JSON 对象。")
                receipt = execute(active, call)
            except (ValueError, TypeError, KeyError) as exc:
                receipt = {"ok": False, "error": str(exc)}
            if receipt.get("ok") is False:
                failed.add(key)
            calls.append({"backend": active, "call": call, "receipt": receipt})
            reply = {"receipt": receipt}
        else:
            answer = compact(action) if summary else action.get("answer", action.get("ask"))
            if isinstance(answer, bool) or not isinstance(answer, (str, int, float, list)) or not str(answer).strip() or answer==[]:
                raise ValueError("模型未返回有效答复。")
            turn.append(message)
            return str(answer)
        turn.extend([message, {"role": "user", "content": compact(reply)}])
    raise ValueError("模型已达到单轮工具调用上限。")
