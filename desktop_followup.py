"""Private, one-shot clarification state for the native BioDesk panels."""
import json
import threading


STALE = '窗口、项目、模型、结构、帧或选区已变化。上轮追问已失效，请重新发送完整指令。'


def source(data):
    """Only use the resolved model settings. Never keep the API configuration."""
    return [data.get('provider'), data.get('model'), str(data.get('port', ''))]


def question(query, event, prior=None, trace=()):
    """Follow the web panel's format without carrying forward button authorization."""
    previous = dict(query=query.strip(), asked=event['text'], fields=event.get('fields', []))
    if 'proposal' in event:
        previous['proposal'] = event['proposal']
    def oversized():
        return len(json.dumps(previous, ensure_ascii=False, separators=(',', ':'))) > 11980
    if prior:
        dialogue = list(prior.get('dialogue', []))
        dialogue.append({key:prior[key] for key in ('query','asked','fields')})
        previous['dialogue'] = dialogue
        previous['earlier'] = [*prior.get('earlier', []), prior['query']][-3:]
        while len(dialogue) > 1 and (len(dialogue) > 8 or oversized()):
            dialogue.pop(1)
        while previous['earlier'] and oversized():
            previous['earlier'].pop(0)
    # Keep the native receipt, never the raw scene, private identity or image.
    # This matters when a turn executes one action and asks about the next.
    receipts = list((prior or {}).get('receipts', []))
    for step in trace:
        result = step.get('receipt')
        if not result or step['call']['tool'] in ('operation_history', 'shared_state'):
            continue
        item = dict(backend=step['backend'], tool=step['call']['tool'], ok=result['ok'])
        if result['ok']:
            item['text'] = str(result.get('text', ''))[:180]
        receipts.append(item)
    if receipts:
        previous['receipts'] = receipts[-6:]
        while previous['receipts'] and oversized():
            previous['receipts'].pop(0)
        if not previous['receipts']:
            previous.pop('receipts')
    if oversized():
        raise ValueError('追问内容过长，请重新发送完整指令。')
    return previous


def run(session, data, current, identity, status, execute, infer):
    """VMD and ChimeraX own one conversation per live native window.

    Only conversation details reach inference. The complete selection, window
    and project identifiers stay in the session and are never serialized.
    """
    import workflow
    lock = session.setdefault('_dialog_lock', threading.Lock())
    if not lock.acquire(blocking=False):
        raise ValueError('此窗口正在处理上一个问题，请稍后再试。')
    try:
        pending = session.pop('_dialog_pending', None)
        data.pop('previous', None)
        def stamp(snapshot):
            return (session.get('project'), source(data), identity(snapshot))

        expected = stamp(current)
        if pending:
            if pending[0] != expected:
                raise ValueError(STALE)
            data['previous'] = pending[1]

        def check():
            if stamp(status()) != expected:
                raise ValueError(STALE)

        def guarded(backend, call):
            nonlocal expected
            if pending:
                check()
            result, snapshot = execute(backend, call)
            if result.get('ok'):
                # The action itself may change the frame or clear a selection.
                expected = stamp(snapshot)
            return result

        event = workflow.run(data, guarded, infer)
        if event.get('type') == 'ask':
            check()
            session['_dialog_pending'] = (expected, event.pop('follow_up'))
        return event
    finally:
        lock.release()
