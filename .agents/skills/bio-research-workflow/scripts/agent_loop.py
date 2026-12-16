"""Host-side driver for a single turn of the Bio Research Workflow skill.

The host supplies the model and allowed backends. Only the host executes a call.
The mutable turn and trace retain successful actions even when a later step fails.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Callable

SKILL_FILE = Path(__file__).resolve().parents[1] / "SKILL.md"
SUMMARY_FIELDS = {"backend", "file", "metric", "result", "pending"}


def host_protocol() -> str:
    """Read just the embedded protocol with stable LF newlines on all platforms."""
    skill = SKILL_FILE.read_text(encoding="utf-8")
    blocks = re.findall(r"^```markdown\n(.*?)^```[ \t]*$", skill, re.M | re.S)
    if len(blocks) != 1 or not blocks[0].strip():
        raise ValueError(f"Expected one nonempty markdown protocol block in {SKILL_FILE}")
    return blocks[0]


def protocol_sha256() -> str:
    return hashlib.sha256(host_protocol().encode("utf-8")).hexdigest()


def system_prompt(menu: str) -> str:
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
            if not isinstance(answer, (str, int, float, list)) or not str(answer).strip():
                raise ValueError("模型未返回有效答复。")
            turn.append(message)
            return str(answer)
        turn.extend([message, {"role": "user", "content": compact(reply)}])
    raise ValueError("模型已达到单轮工具调用上限。")
