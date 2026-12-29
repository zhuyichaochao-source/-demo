"""Read-only arithmetic on a tab's numeric journal.

The policy receives the same messages as the model. It can read an advertised
archive page, return numbers or ask which revision the user wants. It cannot
run tools. Unrecognised wording is delegated before the first page is read.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import NamedTuple


class Request(NamedTuple):
    operation: str
    positions: tuple = ()
    count: int | None = None
    turn: int | None = None
    revision: int | None = None   # One-based replacement, or -1 for the latest.
    edits: int | None = None      # Explicit "the cell edited N times".


# A second line in the benchmark can specify the numeric wire format. Treat an
# unrecognised continuation as a separate instruction and leave it to the caller.
_NOTE = re.compile(
    r'(?:只数已报出的值|只用记录，先按轮号|请回读最初那轮的完整工具记录|'
    r'Count only values already reported|Reconstruct the table from the records|'
    r'Review the complete original chain of receipts).*(?:不附单位或说明。|whole-valued measurements\.)', re.I)
_UNSUPPORTED = re.compile(
    r'再测一次|测一下|新查|补查|[请去]查|(?<!不再)打开|同时|染色|染成|聚焦|选区|保存|导出|'
    r'发送|上传|下载|删除|关闭|分享|写入|粘贴|截图|清空|运行|切换|隐藏|还原视图|'
    r'加上|减去|乘以|除以|[加减乘除]\s*[0-9零一二三四五六七八九十两]|(?:最[大小]|中位|总)值|去重|'
    r'运行|执行|启动|播放|模拟|追加|插入|求和|相加|平均|差值|计算|换算|单位|(?<!最)小数|舍入|四舍五入|'
    r'别倒序|不要倒序|升序.*降序|降序.*升序|从小到大.*从大到小|[0-9]\s*(?:至|到|[-~～.])\s*[0-9]|'
    r'\b(?:export|save|run|load|edit the|change|replace|average|sum|compute|round|'
    r'open|share|delete|drop|send|upload|download|store|write|start|stop|close|display in|'
    r'add|multiply|subtract|divide|plus|minus|median|maximum|minimum|unique|deduplicate|'
    r'convert|units?|difference|last \d+|first \d+|between|through|to \d+)\b', re.I)
_REVERSE = re.compile(
    r'倒序|倒着|逆序|从晚到早|从新到旧|从后往前|从末项到第一项|从最后一格往前|从末尾往前|'
    r'从最后一个数往回|由近到远|从最后收到的数往回|从表尾.*往回|从末栏.*首栏|'
    r'reverse|backwards|latest first|most recent to earliest|last (?:slot )?to (?:the )?first', re.I)
_REPORTED = re.compile(
    r'已报|报给我|报数|报的|报出|之前的读数|之前的回答|先前报|现有读数|前面那|只看你的回答|'
    r'漏记|从最后一个数往回|reported|replies|earlier (?:results|output)|recorded numbers|'
    r'(?:previous|recorded|all) readings|results you already gave|read back the results|报过|给过的数|'
    r'收到的(?:这些)?(?:读数|数)|答过的数|给出的数|我记下的|复述当时|每笔读数|'
    r'数字.*编号|已给出|先前的数|过往读数|记录在案的数字|'
    r'figures i received|reply order|numbered each answer|initial figure numbered|'
    r'numerical repl(?:y|ies)|previous answers|earlier readings|reported figures', re.I)
_CHAIN = re.compile(r'工具(?:回执|结果|读取)|最早那组调用|tool (?:readings|results|receipts)|original (?:chain|sequence)', re.I)
_NUMBERING = re.compile(
    r'(?:第\s*1\s*(?:个读数|个数字|个数值|项|格|栏|笔)\s*(?:算|记作|编号为)\s*1\b|'
    r'从\s*1\s*(?:开始|算起|编号|算)|首项为\s*1\b|算\s*1\b|'
    r'(?:from|starting at|beginning at)\s+(?:1|one)\b)', re.I)
_SLOT = re.compile(r'(?:第\s*(\d+)\s*(?:项|格|栏|笔|位(?!数)|列|个(?:位置|格子|数字|读数|数值|单元格))|'
                   r'(?:槽位|格子|位置|栏位)\s*#?\s*(\d+)|'
                   r'\b(?:slot|entry|item|position|box|cell|column)\s*#?\s*(\d+)\b)')
_REVISED = re.compile(r'修订|订正|修正|更正|纠正|修改|更新|换过|改过|改后|覆盖|替换|改完|校正|改动后|'
                       r'\b(?:revised|updated|corrected|edited|amended|replacement)\b')
_TABLE_OPS = {'slot', 'old', 'revised', 'original'}
# Numbers supplied in the request are data, not ordinals into the journal.
# Match a reporting verb followed directly by values. Leave "take positions
# 3, 1, 3 from previous readings" available to the ordinal parser.
_INLINE_VALUES = re.compile(
    r'(?:已报(?:过|出)?(?:的?(?:读数|数字|值))?|(?:读数|数字|数列|清单)(?:依次)?(?:是|为)|'
    r'依次报(?:出)?|(?:reported|readings|values)\s+(?:are|were|as|of))'
    r'\s*(?:依次)?\s*[:=]?\s*[\[(]?\s*[+\-−]?(?:\d+(?:\.\d+)?|\.\d+)'
    r'(?:\s*[,、;]\s*|\s+)(?:[+\-−]?\d|[+\-−]?\.\d)')
_LAST_CHANGE = re.compile(
    r'上(?:一)?次|最近(?:的)?(?:一次|那次)?|最后(?:的)?(?:一次|那次|一笔)|刚才|'
    r'\b(?:last|latest|most recent|just (?:changed|replaced|updated))\b')
_ANY_CHANGE = re.compile(
    r'某次|哪(?:一)?次|哪(?:一)?处|其中(?:一个|一处|一次)|还没选|待定|先让我选|'
    r'\b(?:one of|which change|which edit|not (?:chosen|decided))\b')
_EDIT_COUNT = re.compile(
    r'(?:改|改写|更新|更正|修订|写回)(?:过|了)\s*(\d{1,2}|[一二两三四五六七八九十])\s*次的那(?:一)?(?:格|项|栏)')
_EDIT_ORDER = re.compile(
    r'第\s*(\d{1,2}|[一二两三四五六七八九十])\s*次(?=(?:修改|替换|更正|订正|更新|修订|校正|覆盖|改动|换掉|写回)(?:之|以)?前)')
_ASC = re.compile(r'[从由]小[到至往]大|升序|低到高|最小(?:的数|数|的)排(?:在)?(?:开头|第一|最前)|'
                  r'ascending order|smallest(?: value)? to (?:the )?largest|lowest to highest')
_DESC = re.compile(r'[从由]大[到至往]小|降序|高到低|最高到最低|最大(?:的数|数|的)排(?:在)?(?:开头|第一|最前)|'
                   r'descending order|largest(?: value)? to (?:the )?smallest|highest to lowest')


class _NeedChoice(ValueError):
    """Valid evidence with multiple possible answers."""


def _ordinal(s):
    return int(s) if s.isdecimal() else '零一二三四五六七八九十'.index(s.replace('两', '二'))


def _normalize(text):
    """Normalize ordinals only. Numbers in receipts and labels remain untouched."""
    digits = '零一二三四五六七八九'
    def ordinal(m):
        value = m[1].replace('两', '二')
        if '十' in value:
            a, b = value.split('十')
            return '第' + str((digits.index(a) if a else 1)*10 + (digits.index(b) if b else 0))
        return '第' + str(digits.index(value))
    text = unicodedata.normalize('NFKC', text).casefold().replace('’', "'")
    return re.sub(r'第\s*([一二两三四五六七八九]?十[一二三四五六七八九]?|[零一二两三四五六七八九])'
                  r'(?=\s*(?:格|项|栏|笔|位|列|个(?:位置|格子|数字|读数|数值|单元格)))', ordinal, text)


def _slots(text):
    return [int(next(v for v in m.groups() if v)) for m in _SLOT.finditer(text)]


def _one_index_list(text):
    """Reject counts, labels and other numbers mixed with selection indexes."""
    if re.search(r'帧|秒|步号|坐标|距离|轨迹|数据列|行号|\b(?:file|frame|second|step|time)\s*#?\d+',text):
        return False
    indexes = list(re.finditer(r'\d+', text))
    if len(indexes) == 1:
        return bool(_SLOT.search(text) or re.search(
            r'取第\s*\d+|(?:positions?|items?|indices|entries)\s*(?:#|:)?\s*\d+', text))
    # The list can be "2, 1, 2", "2 1 2" or "第2项、第1项和第2项".
    for a,b in zip(indexes,indexes[1:]):
        join = text[a.end():b.start()]
        if not re.fullmatch(r'(?:\s*(?:项|格|笔|个|个数|个读数|位|号))?'
                            r'(?:\s+|\s*[,、;]\s*(?:and\s+)?|\s*(?:和|与|以及|及|and)\s*)'
                            r'(?:第|#)?\s*',join):
            return False
    return bool(indexes)


def parse(query):
    if not isinstance(query, str) or not 0 < len(query) <= 2000:
        return None
    lines = query.strip().splitlines()
    if not lines or len(lines) > 2 or (len(lines) == 2 and not _NOTE.fullmatch(lines[1])):
        return None
    q = _normalize(lines[0].strip())
    if _INLINE_VALUES.search(q):
        return None
    if len(lines) == 2 and _UNSUPPORTED.search(re.sub(
            r'不附单位或说明。|without text or units\.|no new measurements\.', '', lines[1], flags=re.I)):
        return None
    if _UNSUPPORTED.search(q) or re.search(
            r'[-+*/×÷]\s*\d|(?:不要?|别|无需|do not |don\'t |never )\s*'
            r'(?:排序|升序|降序|倒着|从小到大|从大到小|逆序|反转|reverse|sort|reorder)', q):
        return None
    # "from 1" identifies the index base, not the first requested slot.
    if re.search(r'从\s*(?:0|零)\s*(?:开始|算起|编号|算)|首项为\s*0|(?:from|starting at)\s+(?:0|zero)\b', q):
        return None
    clean = _NUMBERING.sub('', q)
    # A version ordinal or edit count never consumes a table position.
    edit_count = _EDIT_COUNT.search(clean)
    edit_order = _EDIT_ORDER.search(clean)
    if edit_count or edit_order:
        if len(_EDIT_COUNT.findall(clean)) > 1 or len(_EDIT_ORDER.findall(clean)) > 1:
            return None
        clean = _EDIT_ORDER.sub('', _EDIT_COUNT.sub('', clean))
    # The end point in "last to first" is not a selection index.
    clean = re.sub(r'从末项到第1项', '从末项到首项', clean)
    numbered = bool(_NUMBERING.search(q))
    turn = re.search(r'第\s*(\d+)\s*轮|\bturn\s+(\d+)\b', clean)
    if turn:
        if re.search(r'第\s*\d+\s*轮|\bturn\s+\d+\b', clean[turn.end():]):
            return None
        n = int(turn[1] or turn[2])
        if not n:
            return None
        clean = clean[:turn.start()] + clean[turn.end():]
    positions = tuple(map(int, re.findall(r'\d+', clean)))
    if any(not 1 <= n <= 32 for n in positions) or len(positions) > 64:
        return None
    array = bool(re.search('数组|array|positions|按顺序|依次|as a list', q))
    if _CHAIN.search(q) and positions and array:
        if not _one_index_list(clean):
            return None
        if re.search(r'第\s*\d+\s*(?:栏|列)|中间|最后一(?:项|格)', q):
            return None
        if not (turn or re.search('第一轮|最初|最早|first request|original', q)):
            return None
        return Request('receipts', positions, turn=n if turn else 1)
    if turn:
        if not positions and re.fullmatch(r'(?:repeat|copy) the value reported in turn \d+[.?!]?|'
                                          r'(?:复述|回顾)第\s*\d+\s*轮的(?:读数|报数)[。？]?', q):
            return Request('turn', turn=n)
        return None
    slots = _slots(clean)
    # A request to change the table or to combine multiple lookups is never
    # a request to echo one value from it.
    if re.search(r'改成|更正为|订正为|改为|填为|更新为|写成\s*[-\d]|现在记为|设为|覆盖为|写回(?!(?:之|以)?前)|'
                 r'请替换|请更新|改一下|录入|跟.*比较|\b(?:set|update|overwrite)\b', q):
        return None
    if not positions or (len(positions) == 1 and slots == list(positions)):
        if re.search(r'最初的?(?:原始)?(?:读数|值|数字)|初始值|\b(?:initial|very first) value\b', q):
            if slots and not _REVERSE.search(q):
                return Request('original', positions)
        if re.search(r'(?:改掉|换掉|替换掉|覆盖掉|换下)的(?:那(?:个|笔))?(?:旧|原始)?(?:读数|数字|数值|数|值)|'
                     r'(?:修改|替换|更正|订正|更新|修订|校正|覆盖|改动|换掉|写回)(?:之|以)?前|'
                     r'被替换掉的那个旧数|换下来的数字|修改记录里的原数字|被覆盖的(?:数|值)|'
                     r'superseded value|original value that was replaced|old number from before|'
                     r'before (?:i |we |you )?(?:edited|amended|corrected|updated)', q):
            if not _REVERSE.search(q) and not re.search('新旧|和现在|和当前|前后|both|and now', q):
                revision = _ordinal(edit_order[1]) if edit_order else None
                edits = _ordinal(edit_count[1]) if edit_count else None
                ambiguous = _ANY_CHANGE.search(q)
                if revision == 0 or edits == 0 or (revision and (ambiguous or _LAST_CHANGE.search(q))):
                    return None
                if revision is None and not ambiguous and (positions or _LAST_CHANGE.search(q)):
                    revision = -1
                return Request('old', positions, revision=revision, edits=edits)
            return None
        if slots and not array and re.search(r'现在|当前|最终|最后保留|最后到|最后记|最新|现值|'
                               r'\b(?:now|current|currently|final|version i should keep)\b', q):
            if not _REVERSE.search(q) and not re.search(
                    r'数组|array|一组数|中间|末项|末格|分别|排序|升序|降序|更新一下|改一下|旧值|写入|修改一下|'
                    r'设成|改到|挪到|改写|换成|删除|清除|清空|设置|\b(?:sort|move|write)\b', q):
                if (re.search(r'表格|表内|表中|表上|这张表|这一行|记录|数值|读数|这儿最终|'
                              r'第\s*\d+\s*(?:项|格|栏|笔).*(?:是多少|哪个数|的值|几|什么)|'
                              r'\b(?:slot|cell|box|entry|table)\b', q)
                        and not re.search('时间|多少帧|文件|轨迹|温度|密度|哪个工具|参数|坐标|颜色', q)):
                    return Request('slot', positions)
    if edit_count or edit_order:
        return None
    asc,desc=bool(_ASC.search(q)),bool(_DESC.search(q))
    if asc and desc:
        return None
    if _REVERSE.search(q) or '从末项到首项' in clean:
        if asc or desc:
            return None
        if not positions and _REVISED.search(q) and re.search(
                r'表|行|格|数组|替换值|table|array|line|row|cells', q):
            return Request('revised')
        if not _REPORTED.search(q):
            return None
        if positions and not (len(positions) == 1 and re.search(
                r'\d+\s*(?:个(?:值|结果|读数)|reported numbers|results you already gave)', q)):
            return None
        return Request('reverse', count=positions[0] if positions else None)
    if not _REPORTED.search(q):
        return None
    if asc or desc:
        return None if positions else Request('ascending' if asc else 'descending')
    if positions and array and (numbered or re.search(
            r'摘取|取第|positions|indices|按.*顺序|这些位置|逐项抄|依次为|'
            r'items|entries|indexed by|in that order', q)):
        return Request('subset', positions) if _one_index_list(clean) else None
    if len(positions) == 1 and not array and re.search(
            r'第\s*\d+\s*(?:次|项|个)|(?:position|slot|reading|result|number)\s+\d+', q):
        return Request('single', positions)
    return None


def request_for(query, previous=None):
    """Only bind a short answer to the immediately pending, read-only lookup."""
    current = parse(query)
    if not isinstance(query, str) or len(query) > 60 or not isinstance(previous, dict):
        return current
    if previous.get('fields') != ['goal']:
        return current
    earlier = parse(previous.get('query'))
    if not earlier or earlier.operation != 'old':
        return current
    text = _normalize(query).strip(' 。.!?')
    choice = re.fullmatch(r'(?:请看|就看|选|要|取|用)?\s*第\s*(\d{1,2})\s*(?:格|项|栏|笔|列)', text)
    if choice and not earlier.positions and 1 <= int(choice[1]) <= 32:
        return earlier._replace(positions=(int(choice[1]),))
    version = re.fullmatch(r'(?:请看|就看|选|要|取|用)?\s*第\s*(\d{1,2}|[一二两三四五六七八九十])\s*次(?:修改|写回|更新)?(?:之前|前)?', text)
    if version and 1 <= _ordinal(version[1]) <= 32:
        return earlier._replace(revision=_ordinal(version[1]))
    if re.fullmatch(r'(?:就看|选|要)?(?:最近|最后|上)(?:的)?(?:那|一)?次(?:修改|写回|更新)?(?:之前|前)?', text):
        return earlier._replace(revision=-1)
    return current


def _number(value):
    if isinstance(value, str):
        value = json.loads(value)
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('Not a scalar reading')
    return value


def _take(values, pos):
    if not 1 <= pos <= len(values):
        raise ValueError('Unavailable position')
    return values[pos - 1]


_CHANGE = re.compile(
    r'改为|改成|改写|改填|修改|改掉|写回|换为|换成|换掉|代替|取代|替换|覆盖|更替|更正|纠正|'
    r'校正|订正|修订|修正|重填|更新|重记|重写|改记|覆写|改用|新数顶替|替掉|重新填写|'
    r'以.+为准|现在(?:记|填|写)(?:成|为)|'
    r'\b(?:correct|correction|revise|overwrite|replace|substitute|amend|update|change|'
    r'should (?:now )?(?:be|read)|now (?:is|reads))\b')
_KEEP = re.compile(
    r'仅(?:作|供|用作|用于)对照|只(?:作|做|供|用来|用作|用于)(?:比较|对照|参考)|仅供参考|'
    r'保持(?:原值|不变|原样)|保留原(?:值|数)|维持原值|留作对照|留在表外|不(?:入表|计入|写入|写回|覆盖|替换|更新|改动)|'
    r'\b(?:comparison only|only for comparison|for reference only|keep .{0,40}unchanged|leave .{0,40}intact)\b')
_SUSPECT = re.compile(
    r'对照|作废|撤销|删掉|删除|回退|取消|插入|调换|移除|换回|原位|恢复原|冲销|退回|校改|'
    r'作准|重排|勘误|写错|有误|重录|替代|调序|新值|更改|更动|改动|顶替|换掉|改正|重来|'
    r'取而代之|不算|调一下|重算|再核定|不用了|作比较|修补|修掉|'
    r'\b(?:undo|revert|cancel|remove|delete|discard|erase|swap|insert|reorder|ignore|correction)\b')


_MULTI_SLOT = re.compile(
    r'(?:第\s*\d+\s*(?:项|格|栏|笔|列)?|(?:slot|cell|entry|box|item|position|column)\s*#?\s*\d+)'
    r'\s*(?:和|及|还有|与|、|到|至|～|~|-|and|or|through)\s*(?:第\s*)?'
    r'(?:\d|[一二两三四五六七八九十])')
_LITERAL = re.compile(
    r'(?:(?:改|换|写|填|记|更正|修正|订正|更新|修改|替换)(?:成|为)|'
    r'用(?=[+-]?\s*\d+(?:\.\d+)?\s*(?:替换|代替|覆盖|取代))|'
    r'\b(?:should (?:now )?(?:be|read)|now (?:is|reads)|'
    r'(?:slot|box|cell|entry|item|position|column)\s*#?\s*\d+\s+(?:with|by|to))\s+)'
    r'\s*([+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?)'
    r'(?=$|\s|[。!?;:,]|[.](?!\d)|替换|代替|覆盖|取代)')


def _edit(query, value):
    """Bind an operation to one explicit slot and the actual reported number."""
    if not isinstance(query, str) or not query.strip() or len(query) > 2000:
        raise ValueError('Missing journal instruction')
    q = _normalize(query)
    if '...' in q:
        raise ValueError('Truncated journal instruction')
    size = re.search(r'之前的\s*(\d+)\s*个读数已按报数|the table already contains the (\d+) readings', q)
    count = int(size[1] or size[2]) if size else None
    slots = set(_slots(q))
    keep = _KEEP.search(q)
    positive = re.sub(r'(?:不要|别|无需|不必|不)(?:覆盖|替换|更新|改动|修改|改写|写回)|'
                      r'\bchange in\b|\bcorrect (?:column|file|source|key|field)\b|(?:指标|字段|文件|附件|数据源)换成|'
                      r'换成(?=[^。,，\n]{0,14}(?:文件|附件|数据源))', '', q)
    change = _CHANGE.search(positive)
    if len(slots) > 1 or _MULTI_SLOT.search(q) or (keep and change):
        raise ValueError('Conflicting edit instructions')
    if keep:
        return next(iter(slots), None), 'keep', count
    if slots and change:
        # An explicit numeric correction cannot be silently replaced with
        # the result of another read from the same turn.
        for literal in _LITERAL.findall(q.replace('−', '-')):
            try:
                if Decimal(literal) != Decimal(str(value)):
                    raise ValueError('Correction and returned number disagree')
            except InvalidOperation as exc:
                raise ValueError('Invalid correction') from exc
        if re.search(r'撤销|作废|调换|交换|删除|换回|(?:改|换|移)到第|\b(?:undo|revert|swap|delete)\b', q):
            raise ValueError('Unsupported compound edit')
        if re.search(r'如果|除非|是否|假如|能否|要不要|请勿|先别|尚未|没有|能不能|别再改|不再改|'
                     r'(?:不要|不必|不|别)(?:改|换|更正|订正|替换|覆盖|更新)|'
                     r'\b(?:(?<!even )if|unless|whether|never|until)\b|'
                     r'(?:\bnot|n\'t|without)\s+(?:\w+\s+)?(?:replace|change|edit|update|overwrite)\b', q):
            raise ValueError('Conditional or negated edit')
        return next(iter(slots)), 'replace', count
    # A fresh reading with an explicit position is acceptable only in order.
    if slots and re.search(r'第\s*\d+\s*(?:项|格|栏|笔|列|个数字|个读数|个数值)(?:是|要|填|抄|写|用|请|先|取|录|需要|记|查|对应)', q):
        if not change and not _SUSPECT.search(q):
            return next(iter(slots)), 'insert', count
    if not slots and not size and re.search(r'^(?:继续,换成|接下来要写的改为|下一(?:个|项|格|笔).{0,5}换成)', q):
        return None
    if slots or size or change or _SUSPECT.search(q):
        raise ValueError('Unresolved table operation')
    return None


def _table(request, answers):
    slots, initial, changes = [], [], {}
    last_slot = None
    # Rows outside a closed table are still reports but do not extend it.
    closed = False
    anchored = set()
    for item, value in answers:
        edit = _edit(item['query'], value)
        if edit is None and closed:
            continue
        slot, op, size = edit or (len(slots)+1, 'insert', None)
        if size is not None and size != len(slots):
            raise ValueError('Inconsistent table size')
        if op == 'insert':
            if slot != len(slots)+1:
                raise ValueError('Unconfirmed change to an existing position')
            if edit:
                anchored.add(slot)
            slots.append(value)
            initial.append(value)
            continue
        if size is not None:
            closed = True
            anchored.update(range(1, size+1))
        if slot is None and op == 'keep':
            continue
        original = _take(slots, slot)
        anchored.add(slot)
        if op == 'replace':
            last_slot = slot
            changes.setdefault(slot, []).append(original)
            slots[slot-1] = value
    if request.operation in ('slot', 'original'):
        # A stream of scalar outputs proves the Nth reported value, not
        # necessarily what is now in table cell N. Require table evidence.
        if request.positions[0] not in anchored:
            raise ValueError('No explicit assignment or declared table')
        source = initial if request.operation == 'original' else slots
        return _take(source, request.positions[0])
    if not changes:
        raise ValueError('No replacement')
    if request.operation == 'old':
        candidates = [n for n, versions in changes.items()
                      if (not request.positions or n in request.positions)
                      and (request.edits is None or len(versions) == request.edits)]
        if not candidates:
            raise ValueError('No matching replacement')
        if request.revision == -1 and not request.positions and not request.edits:
            return changes[last_slot][-1]
        if len(candidates) > 1:
            choices = '、'.join(f'第 {n} 格' for n in sorted(candidates))
            raise _NeedChoice(f'{choices}都改写过。要看哪一格修改前的数？')
        slot = candidates[0]
        versions = changes[slot]
        if request.revision == -1:
            return versions[-1]
        if request.revision is not None:
            return _take(versions, request.revision)
        if len(versions) > 1:
            raise _NeedChoice(f'第 {slot} 格改写过 {len(versions)} 次。要看哪一次修改前的数？')
        return versions[0]
    if request.operation != 'revised':
        raise ValueError('Unknown table operation')
    return slots[::-1]


def _reported(item):
    # A failed main source may precede a successful authorised fallback.
    # It contributes no extra ordinal. A failed final read is inconclusive.
    receipts = item.get('receipts', [])
    if item['status'] != 'answer' or (receipts and receipts[-1]['ok'] is not True):
        raise ValueError('Unknown or incomplete answer')
    return _number(item['answer'])


def _answer(request, records):
    if request.turn is not None:
        item = records[request.turn]
        if item['status'] != 'answer':
            raise ValueError('No answer in that turn')
        if request.operation == 'receipts':
            chain = item['receipts']
            if not chain or not all(r['ok'] is True for r in chain):
                raise ValueError('Incomplete chain')
            values = [_number(r['result']) for r in chain]
            return [_take(values, n) for n in request.positions]
        return _reported(item)
    answers = []
    previous = None
    for index in sorted(records):
        item = records[index]
        prior, previous = previous, None
        if item['status'] == 'ask':
            previous = {'query': item.get('query'), 'fields': ['goal']}
        if item['status'] in ('ask', 'pending', 'cancelled', 'error'):
            continue
        if request.operation in _TABLE_OPS and item['status'] == 'answer':
            # Repeating the value from before an update or displaying a row
            # does not restore the old value or append a new cell.
            query = item.get('query')
            if (isinstance(query, str) and '...' not in _normalize(query)
                    and request_for(query, prior if not item.get('receipts') else None)):
                continue
        answers.append((item, _reported(item)))
    values = [v for _, v in answers]
    if not values or (request.count is not None and len(values) != request.count):
        raise ValueError('Inconsistent reading count')
    op = request.operation
    if op == 'subset':
        return [_take(values, n) for n in request.positions]
    if op == 'single':
        return _take(values, request.positions[0])
    if op == 'reverse':
        return values[::-1]
    if op in ('ascending', 'descending'):
        return sorted(values, reverse=op == 'descending')
    return _table(request, answers)


def _message(message, role):
    if message['role'] != role:
        raise ValueError('Unexpected archive message')
    body = json.loads(message['content'])
    if not isinstance(body, dict):
        raise ValueError('Expected a message object')
    return body


def _resolve(request, workspace, messages):
    turns = workspace['archived_turns']
    if (type(turns) is not list or not 1 <= len(turns) <= 32 or
            any(type(i) is not int or i < 1 for i in turns) or turns != sorted(set(turns))):
        raise ValueError('Invalid archive index')
    recent = {}
    for item in workspace['recent_turns']:
        n = item['turn']
        if type(n) is not int or n not in turns or n in recent:
            raise ValueError('Unexpected recent turn')
        recent[n] = item
    if request.turn is not None:
        if request.turn not in turns:
            return None
        # The recent display can omit intermediate results even for turn one.
        todo = [request.turn] if request.operation == 'receipts' or request.turn not in recent else []
    else:
        if turns != list(range(1, len(turns)+1)):
            return None  # A rolling window cannot establish ordinal number one.
        # A 180-character tab preview can hide a correction. Reopen that
        # page before reconstructing the table, even for a recent turn.
        todo = [n for n in turns if n not in recent or (
            request.operation in _TABLE_OPS and recent[n].get('query', '').endswith('…'))]
    if len(messages) % 2:
        return None
    part = ''
    for i in range(0, len(messages), 2):
        action = _message(messages[i], 'assistant')
        page = _message(messages[i+1], 'user')['archive_page']
        if not todo:
            return None
        n = todo[0]
        if (type(action.get('recall_turn')) is not int or type(action.get('offset')) is not int or
                action != {'recall_turn': n, 'offset': len(part)} or
                type(page['turn']) is not int or page['turn'] != n or
                not isinstance(page['text'], str) or not 0 < len(page['text']) <= 2000):
            return None
        part += page['text']
        offset = page['next_offset']
        if offset is not None:
            if type(offset) is not int or offset != len(part):
                return None
            continue
        item = json.loads(part)
        if type(item['turn']) is not int or item['turn'] != n:
            return None
        if n in recent and any(recent[n][k] != item[k] for k in ('status','answer')):
            return None
        if n in recent and request.operation in _TABLE_OPS:
            preview = recent[n]['query']
            if not item['query'].startswith(preview[:-1] if preview.endswith('…') else preview):
                return None
        recent[n] = item
        todo.pop(0)
        part = ''
    if todo:
        return {'recall_turn': todo[0], 'offset': len(part)}
    try:
        return {'answer': _answer(request, recent)}
    except _NeedChoice as choice:
        return {'ask': str(choice), 'fields': ['goal']}


def _lookup(messages):
    """Find the current request in the visible conversation only."""
    previous = None
    for i, message in enumerate(messages):
        if not isinstance(message, dict) or message.get('role') != 'user':
            continue
        body = _message(message, 'user')
        if 'request' in body:
            return i, body, request_for(body['request'], previous)
        if 'previous_question' in body:
            previous = body['previous_question']
    return None


def _action(messages, *, host, archive_available=True):
    try:
        lookup = _lookup(messages)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError):
        return None
    if not lookup or lookup[2] is None:
        return None
    index, body, request = lookup
    try:
        action = _resolve(request, body['workspace'], messages[index+1:])
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError):
        action = None
    if host:
        # Leave one action for a final answer within the 48-action budget.
        can_recall = archive_available and len(messages) - index - 1 < 2 * 47
        if action is None or ('recall_turn' in action and not can_recall):
            return {'ask': '无法从本次会话完整核对读数，请提供原始记录或明确要回顾的位置。', 'fields': ['goal']}
    return action


def next_action(messages):
    """Return one verifiable action, or None. Never read private setup data."""
    return _action(messages, host=False)


def policy_action(messages, *, archive_available=True):
    """Host and fresh evaluation use the same refusal to guess.

    Delegate an unrecognised request to the caller. Once a read-only
    lookup has started, ask for missing evidence rather than guessing.
    """
    return _action(messages, host=True, archive_available=archive_available)
