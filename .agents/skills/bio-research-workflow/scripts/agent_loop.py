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


def host_protocol() -> str:
    """Read just the embedded protocol with stable LF newlines on all platforms."""
    skill = SKILL_FILE.read_text(encoding="utf-8")
    marker = "```"
    blocks = skill.split("\n" + marker + "markdown\n")
    if len(blocks) == 2:
        text, end, _ = blocks[1].partition("\n" + marker + "\n")
        if end and text.strip():
            return text + "\n"
    raise ValueError(f"Expected one nonempty markdown protocol block in {SKILL_FILE}")


def protocol_sha256() -> str:
    return hashlib.sha256(host_protocol().encode("utf-8")).hexdigest()


# Hashes of the LF-normalized BioDesk code, not machine paths or user files.
_PRODUCT = {
    'md_inputs.py': '539b2c721d5c2837b4260f21bb0f628cd633aeeb4f77e6e50c2a9a26012f6267',
    'md_files.js': '34446eb029397277b55823b7e97eec7e32c8a97849c7d5042b9b3102edcc0e15',
    'md_engines.py': '9bacbab6a0454087721a969ebb303e6c94cd10af7e590b148cbacc828dc6bef8',
    'md_results.py': '6e15a08291ec2831cb6c8adc70668d59f0d76b2317d1a3e9fc2ee1ff01feefc6',
    'index.html': '498bb1670e4f178cfc7845a6667eac92928625c40766b57026eb7950273e5eba',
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


def system_prompt(menu: str, *, request: str = '', product_root: Path | None = None) -> str:
    # The legacy keyword arguments are accepted for callers using the old API.
    # Guides are loaded only by a model-selected file_guide action.
    return host_protocol() + "\n本轮可选软件：" + menu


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
            if dispatch is not None and receipt.get("ok") is False:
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
