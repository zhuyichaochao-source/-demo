"""Geometry tools for the browser only. All coordinates remain in the tab."""
from __future__ import annotations

import math

from web_commands import enabled as web_enabled

VIEW = {
    'coordinates': ('si','范围、从 0 开始的偏移量。返回该范围几何中心及最多 12 个原子的序号和 XYZ，单位 Å。'),
    'measure_geometry': ('ss','指标、范围。当前帧按顺序测 distance 两点距离、angle 三点夹角、dihedral 四点二面角、rg 等权回转半径。'),
    'translate': ('snnns','范围、dx、dy、dz（模型轴 Å）、current 或 all（帧范围）。只移动网页预览的坐标。'),
    'rotate': ('ssnss','范围、模型轴 x/y/z 或方向字符串 "1,1,0"、有符号角度 °、中心 center/origin/#序号/"x,y,z"、帧范围 current/all。右手定则。'),
    'center_coordinates': ('snnns','范围、目标中心 x、y、z（Å）、current 或 all。将范围内各原子等量平移，使每帧形心到达指定位置。'),
    'align_coordinates': ('sis','范围、参考帧、current 或 all。移动范围内的原子，使其以等权刚体拟合到参考帧相同原子。只在明确要求实际叠合坐标时使用。'),
    'turn': ('sn','镜头轴 x/y/z、角度 °。只转视角，坐标不变。'),
    'undo_transform': ('','撤销上一次原子坐标变换，不改配色。'),
    'reset_coordinates': ('','恢复当前结构所有帧的原始坐标。'),
    'atom_xyz': ('si','来源、原子序号。当前网页或单帧 PDB/XYZ 的 [x,y,z]，单位 Å。'),
    'atom_pair_distance': ('sii','来源、两个原子序号。当前网页或单帧 PDB/XYZ 的距离 Å。'),
    'preview_translate': ('sisn','来源、原子序号、轴 x/y/z、位移 Å。只返回试算的 XYZ，不修改预览。'),
    'pdb_distance': ('siii','来源、序号 A、序号 B、从 1 起的帧号。返回间距 Å，不换帧。'),
}
TRACK = {
    'atom_rmsf': ('ssiiii','来源、范围、起始帧、终止帧（0 到最后）、参考帧（0 不叠合，正数先作等权刚体拟合）、从 0 开始的原子偏移量。返回逐原子 RMSF（Å），每页最多 48 个及全局极值。'),
    'trajectory_stats': ('sssiii','来源、指标、范围、起始帧、终止帧（0 到末尾）、参考帧（默认 1）。返回逐帧值、均值和极值帧，不换帧。'),
    'frame_xyz': ('sii','来源、帧号、原子序号。返回该帧 [x,y,z]，单位 Å。'),
    'frames': ('s','来源，返回实际可读帧数。'),
    'distance': ('si','来源、帧号。只返回该帧前两个原子的距离 Å。'),
    'peak_x_frame': ('si','来源、原子序号。返回该原子 X 最大的首个帧号。'),
    'rightmost_marker': ('si','来源、帧号。返回该帧 X 最大的首个原子序号。'),
    'span_last_angstrom': ('s','来源，返回末帧前两个原子的距离 Å。'),
    'first_to_last_dx_angstrom': ('s','来源，返回第一个原子从首帧到末帧 X 的变化量 Å，末减首。'),
}
CARD = {
    'atom_count': ('s','CRD 文件名，返回原子数。'),
    'card_distance': ('sii','CRD 文件名、两个原子序号，返回间距 Å。'),
    'max_x_index': ('s','CRD 文件名，返回 X 最大的首个原子序号。'),
    **{f'{a}_at_index': ('si',f'CRD 文件名、原子序号，返回 {a.upper()} 坐标 Å。') for a in 'xyz'},
    **{f'centroid_{a}_angstrom': ('s',f'CRD 文件名，返回所有原子几何中心的 {a.upper()} 坐标 Å。') for a in 'xyz'},
}
GUIDE = """
网页几何接口。geometry 是当前网页状态，selected_serials 最多列出 8 个按点击顺序的序号。
对用户直接指定的原子进行配色、聚焦或局部显示时，请按请求中的原子序号填写范围（如 "serial:#2"）。读取坐标或进行几何操作时仍用 "#2"。操作记录编号只用于历史选区，不能当作原子序号。
来源用 current 表示网页当前结构及其预览，或写 PDB/XYZ 附件全名。附件只读，范围仅 all 或 "#1,#3"。XYZ 的序号按行从 1 起。
网页范围也可用 selected、previous、@名称、链名或有序原子序号串。帧号从 1 起。单帧编辑默认 current，用户明确要求才操作整条轨迹。范围、轴、角度、位移等缺失时先追问。
平移、旋转、中心归位及实际叠合只改网页预览的指定范围。测量 RMSD 或 RMSF 不得调用坐标变换。逐原子 RMSF 是相对各自时间平均位置的均方根波动。叠合 RMSF 和实际叠合坐标至少需要 3 个不共线原子。
previous_geometry 是上轮只读测量的调用参数，可以按要求沿用范围、帧区间、参考帧和编号。若 stale 为 true，先重新确认数据来源和原子范围。
中心 center 是指定范围每帧的几何中心，origin 是原点。试算不修改坐标。单纯查看结果不得重做变换。
转视角用 turn，转预览坐标用 rotate。旋转范围和中心分别填写。转整个结构填 all，即使中心是单个选中原子也保持 all，中心填该原子的 "#序号"。以多个选中原子的形心旋转整个结构时，先用 coordinates 读取 selected 的形心，再将其写为 "x,y,z"。角度可用中文数字表达，正角度无需额外加号。明确的操作指令本身就表示用户同意。合并上下文后参数齐全就直接调用，不再要求额外确认。
trajectory_stats 的指标有 distance、angle、dihedral、x/y/z、center_x/center_y/center_z、rg、raw_rmsd（不叠合）、rmsd（等权刚体最优叠合）。只计算可见预览帧或附件，不做周期边界修正。二面角用圆均值。只有明确要求跳转时才用 frame。
"""


def enabled(ctx):
    return web_enabled(ctx) and (ctx.get('geometry') or {}).get('api')==1


def extend(menu,ctx):
    if not enabled(ctx):return
    menu['pymol'].update(VIEW)
    if ctx.get('frames') or any(f.get('kind')=='trajectory' for f in ctx['files']):
        menu.setdefault('vmd',{}).update(TRACK)
    if any(f.get('kind')=='crd' for f in ctx['files']):
        menu.setdefault('charmm',{}).update(CARD)


def _atom_serial(token):
    # PDB serials need not be contiguous. Only the live viewer has the full map.
    if token.startswith('#') and token[1:].isascii() and token[1:].isdigit():
        n = int(token[1:])
        if 0 < n < 2**53:
            return n
    raise ValueError('原子序号应为 # 后接正整数。')


def _scope_arg(value, ctx):
    """Mirror geometry.js indices() and the named scopes in bioSelection.ids()."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError('请指定要操作的原子范围。')
    if value == 'selected':
        current = (ctx.get('selection') or {}).get('current') or {}
        count = ctx.get('selected', current.get('count'))
        if count == 0:
            raise ValueError('请先选择要操作的原子。')
    elif value.startswith(('#', 'serial:')):
        if value.startswith('serial:'):
            # bioSelection.ids() expects the literal form serial:#1,#2.
            items = value[7:].split(',')
        else:
            # bioMath.indices() also accepts #1,2 and full-width separators.
            items = [part.strip() for part in value.replace('，', ',').split(',')]
            items = [part if part.startswith('#') else '#' + part for part in items]
        ids = [_atom_serial(item) for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError('原子序号不能重复。')
    elif value.startswith('@'):
        if not 1 <= len(value[1:]) <= 32 or not all(c.isalnum() or c in '_-' for c in value[1:]):
            raise ValueError('请提供有效的已保存选区名。')
    elif value not in ('all', 'previous') and len(value) != 1 and value not in (ctx.get('pdb_chains') or []):
        raise ValueError('请指定选区、链名、原子序号或全部原子。')


def _vector_arg(value):
    parts = value.replace('，', ',').split(',')
    if len(parts) != 3 or any(c not in '0123456789eE.+-' for p in parts for c in p.strip()):
        raise ValueError('请按 x,y,z 给出三个有限数值。')
    try:
        xyz = tuple(float(p) for p in parts)
    except ValueError:
        raise ValueError('请按 x,y,z 给出三个有限数值。') from None
    if not all(math.isfinite(n) and abs(n) <= 1e9 for n in xyz):
        raise ValueError('向量或坐标超出可用范围。')
    return xyz


def validate_call(call, ctx):
    """Check typed geometry arguments and workspace state after workflow.validate.

    This path has no access to the user text or to previous turns. The model
    supplies the complete action. The browser resolves live IDs and coordinates.
    """
    tool, args = call['tool'], call['args']
    geometry = ctx.get('geometry') or {}
    if tool == 'frame':
        total = ctx.get('frames') or geometry.get('frames')
        if type(args[0]) is not int or args[0] < 1 or (total and args[0] > total):
            raise ValueError('帧号超出当前轨迹范围。')
        return
    if tool == 'turn':
        axis, angle = args
        if axis not in ('x', 'y', 'z') or not -360000 <= angle <= 360000:
            raise ValueError('请指定 x、y 或 z 轴及有效视角角度。')
        return
    if tool not in ('rotate', 'translate', 'center_coordinates', 'align_coordinates'):
        return
    if geometry.get('linked'):
        raise ValueError('请先停止网页与桌面视图的同步，再编辑独立预览。')
    _scope_arg(args[0], ctx)
    if args[-1] not in ('current', 'all'):
        raise ValueError('帧范围仅支持 current 或 all。')
    if tool == 'rotate':
        _, axis, angle, pivot, _ = args
        if axis.lower() not in ('x', 'y', 'z') and math.hypot(*_vector_arg(axis)) < 1e-12:
            raise ValueError('旋转轴方向不能为零向量。')
        if not -360000 <= angle <= 360000:
            raise ValueError('旋转角度无效或过大。')
        # The rotation pivot can be outside the target scope.
        if pivot.startswith('#'):
            _atom_serial(pivot)
        elif pivot not in ('center', 'origin'):
            _vector_arg(pivot)
    elif tool == 'align_coordinates':
        frames = geometry.get('frames') or ctx.get('frames')
        if args[1] < 1 or (frames and (frames < 2 or args[1] > frames)):
            raise ValueError('请指定轨迹内的有效参考帧。')
    elif not all(abs(n) <= 1e9 for n in args[1:4]):
        raise ValueError('坐标或位移超出可用范围。')


# Original imports for offline dataset scripts. The viewer does not ship the
# legacy parser and can run with only the structured validators above.
_OFFLINE_NAMES = {
    'TRANSLATE', 'ROTATE', 'CAMERA', 'FIXED', 'ALL_FRAMES', 'NUMBER', 'TRIPLE', 'NEGATIVE',
    'CENTER', 'ALIGN', 'READ_ONLY', 'UNDO', 'RESET', 'AXIS', 'NO_JUMP', 'JUMP', 'ANGLE',
    'viewer_serials', 'canonical', 'guard', 'ask', 'followup', 'serials', 'scope', 'reference_no',
    'transform', 'metric_name', 'target_from_file', 'joined_actions', 'REUSE', 'stale_read',
    'missing_read', 'read_while_paused', 'previous_read', 'plan',
}


def __getattr__(name):
    if name in _OFFLINE_NAMES:
        import offline_geometry
        return getattr(offline_geometry, name)
    raise AttributeError(name)
