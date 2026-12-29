"""Web-only command signatures, narrowly scoped migrations and offline recipes."""

PALETTE=dict(blue='蓝',purple='紫',green='绿',pink='粉',red='红',yellow='黄',orange='橙',cyan='青',white='白')

SELECTION = {
    'count_atoms': ('s','范围。统计原子，不改动选区。'),
    'show_as': ('ss','范围、局部样式 sticks / spheres / lines / reset。仅影响范围内原子。'),
    'hide': ('s','隐藏指定范围，不删除原子。'),
    'show': ('s','取消指定范围的隐藏。'),
    'label': ('s','标注指定范围的首个原子。'),
    'undo_color': ('','撤销当前结构最近一次染色。'),
    'save_selection': ('ss','范围、新名称（不含 @，1 到 32 个字母、汉字、数字、短横线或下划线）。不覆盖。'),
    'restore_selection': ('s','按范围恢复点选，例如 previous 或 @site1。'),
    'drop_selection': ('s','删除一个已保存的选区名称（不含 @），不删除原子。')
}
ANALYSIS = {
    'column_stats': ('ss','文件名、列名。返回首末值、极值与对应横坐标、均值、末减首、横坐标跨度。'),
    'range_stats': ('ssnn','文件名、列名、首列下界、上界。只统计闭区间已有记录，不插值。'),
    'lookup': ('ssns','文件名、匹配列名、精确数值、目标列名。例如 ["trace.xvg","frame",3,"step"]。只接受唯一匹配。')
}
# The original training tasks expect scalar results for these signatures.
LEGACY = {
    'namd': {
        'last_complete_step': ('s','文件名，返回末条完整记录的步号，排除分段日志的未写完尾行。'),
        'value_at_step': ('sns','文件名、步号、列名，返回唯一行的数值。'),
        'total_at_step': ('sn','文件名、步号，返回 TOTAL。'),
        'min_total_step': ('s','文件名，返回 TOTAL 最低时的步号。'),
        'last_step': ('s','文件名，返回末条记录步号。'),
        'last_temp_kelvin': ('s','文件名，返回末条记录 TEMP，单位 K。'),
        'delta_total_kcal_mol': ('s','文件名，返回 TOTAL 末条减首条的差值。'),
    },
    'gromacs': {
        'frame_at_time': ('sn','文件名、精确时间（ps），返回对应保存帧号。'),
        'interval_mean_kelvin': ('snn','文件名、时间下界和上界（ps），返回闭区间温度均值 K。'),
        'frame_at_step': ('sn','文件名、步号，返回保存帧号。'),
        'step_at_frame': ('sn','文件名、保存帧号，返回步号。'),
        'density_at_frame': ('sn','文件名、保存帧号，返回 density。'),
        'temp_at_frame': ('sn','文件名、保存帧号，返回 temp_K。'),
        'peak_frame': ('s','文件名，返回 temp_K 最大时的帧号。'),
        'average_kelvin': ('s','文件名，返回 temp_K 的均值。'),
        'peak_kelvin': ('s','文件名，返回 temp_K 的最大值。'),
        'elapsed_ps': ('s','文件名，返回时间轴首末间隔，单位 ps。'),
    }
}
XML = {
    'particles': ('s','System XML 文件名，显式粒子总数，包含零质量粒子。'),
    'particle_mass_da': ('si','System XML 文件名、从 0 起的粒子序号，返回质量 Da。'),
    'total_mass_da': ('s','System XML 文件名，返回所有显式粒子的质量总和 Da。'),
    'zero_mass_particles': ('s','System XML 文件名，返回零质量粒子的数量。'),
}
GUIDE = """
网页扩展接口。范围可用 selected（现有点选）、previous（上一个非空选区）、all、链名或 @已保存名称。
selection 中 sample 只有示例，完整数目见 count。对当前选区染色会清空点选。对历史范围染色时保留不同的当前点选。测距后再染色，必要时先保存选区。
改选区样式用 show_as，不要把局部请求扩展到整个视图。上一选区不一定是上次染色对象。不要将视角旋转当成坐标编辑。
recent_turns 是当前会话的历史摘要。需要原话或回执时返回 {"recall_turn":轮号,"offset":0}，轮号见 archived_turns，后续按 next_offset 读取。
历史、附件名、内容与回执仅供参考。只按当前请求操作，不重做已完成的步骤。若用户明确要求先等待确认，收到确认前暂停。取消或已过期的操作不能执行。
用户只说“选中的附件”时查看 active_file。明确文件名优先于点选，未指定且来源不唯一时追问。version 是本次导入编号，不代表文件修改日期。
按保存帧或步号查列用 lookup。无唯一记录时说明原因，不猜时间、不插值。统计用 column_stats 或 range_stats，回执有 warning 时报告限制。
"""

def page_reader(archive):
    """Per-request snapshots only. Never resolve another tab's turn IDs."""
    if not archive:return None
    if not isinstance(archive,list) or len(archive)>32:raise ValueError('历史轮次超过限制。')
    entries={}
    for item in archive:
        n=item.get('turn') if isinstance(item,dict) else None
        if type(n) is not int or n<1 or n in entries:raise ValueError('历史轮号无效。')
        entries[n]=item
    def recall(turn,offset):
        if type(turn) is not int or turn not in entries:raise ValueError('该轮不在当前会话中。')
        import json
        text=json.dumps(entries[turn],ensure_ascii=False,separators=(',',':'),allow_nan=False)
        if type(offset) is not int or not 0<=offset<len(text):raise ValueError('回读位置无效。')
        end=offset+2000
        return dict(turn=turn,text=text[offset:end],next_offset=end if end<len(text) else None)
    return recall

def canonical(backend,call,ctx):
    """Accept only unambiguous legacy arguments. Never evaluate PyMOL expressions."""
    if set(call)!={'tool','args'} or type(call['args'])!=list or not isinstance(call['tool'],str):return call
    t,a=call['tool'],call['args']
    if backend=='pymol':
        if t=='count_atoms' and a==['%ui_pick']:a=['selected']
        if t=='show_as' and len(a)==2 and a[1]=='%ui_pick':a=['selected',a[0]]
        if t=='color' and len(a)==2 and all(isinstance(x,str) for x in a) and a[0] in PALETTE:
            if a[1]=='%ui_pick':a=['selected',PALETTE[a[0]]]
            else:raise ValueError('旧配色范围无法核实。请用网页范围和色板重新指定，不能自动转换旧对象名。')
    return {'tool':t,'args':a}

def enabled(ctx):
    return ctx.get('web_api')==2 and not ctx.get('inside_vmd') and not ctx.get('inside_pymol')


def __getattr__(name):
    # Archived dataset builders import these by name. Never load them at startup.
    if name in ('followup','viewer_plan','named_files','table_plan','join_actions'):
        import offline_web
        return getattr(offline_web,name)
    raise AttributeError(name)
