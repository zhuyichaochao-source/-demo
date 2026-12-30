"""Executed by ChimeraX, with its own Python and a pre-existing 'session'.

The only inputs are the sanitized scene and typed messages in a private, local
directory. No web-supplied strings are ever interpreted as commands or paths.
"""
import json
import math
import os
from pathlib import Path
import runpy
import time
import traceback

PALETTE = dict(zip('蓝紫绿粉红黄橙青白',
                   ('#529bff', '#ae86ff', '#49c697', '#ff8fc6', '#ed5054',
                    '#ffd454', '#ff9745', '#36ced2', '#ffffff')))
SNAPSHOT_SIZE = (960, 720)


class Scene:
    def __init__(self, session, root, request):
        from chimerax.atomic import AtomicStructure
        from chimerax.core.commands import run, StringArg
        self.session = session
        self.root = root
        self.cmd = lambda command: run(session, command, log=False)
        self.quote = StringArg.unparse
        extra = ' coordsets true' if request['total'] > 1 else ''
        models = self.cmd('open ' + self.quote(str(root/'scene.pdb')) + extra)
        structures = [m for m in models if isinstance(m, AtomicStructure)]
        if len(structures) != 1:
            raise ValueError('需要一个分子模型。请检查多模型 PDB 或轨迹。')
        self.model = m = structures[0]
        m.name = 'BioDesk ' + request['label']
        self.serials = m.atoms.serial_numbers.tolist()
        self.frames = list(map(int, m.coordset_ids))
        if (sorted(request['ids']) != sorted(self.serials) or len(self.frames) != request['total']):
            raise ValueError('ChimeraX 的原子序号或轨迹帧与网页不一致。请检查重复编号、替代构象和缺失原子。')
        self.last = 0
        self.busy = False
        self.plugin = None
        self.fatal = False
        self.last_contact = time.monotonic()
        self.cmd('set bgColor #15212e')
        m.active_coordset_id = self.frames[request['patch']['frame']-1]
        protein = sum(m.atoms.names == 'CA') >= 4 and any(r.polymer_type for r in m.residues)
        self.set_style('丝带' if protein else '球棍')
        self.fit(m.atomspec, m.atoms)

    def fit(self, target, atoms):
        # ChimeraX fixes horizontal field of view. A narrow desktop shows more
        # vertically than the PNG. Let clip planes follow the final camera.
        pad = 0.18
        self.cmd(f'view {target} clip false pad {pad}')
        view = self.session.main_view
        w, h = view.window_size
        width, height = SNAPSHOT_SIZE
        if w * height < width * h:
            view.camera.view_all(atoms.scene_bounds, window_size=SNAPSHOT_SIZE, pad=pad)

    def set_style(self, style):
        target = self.model.atomspec
        if style == '丝带' and not any(r.polymer_type for r in self.model.residues):
            raise ValueError('这份结构没有可画丝带的聚合物，请使用球棍或空间填充。')
        if style == '分子表面' and len(self.serials) > 20000:
            raise ValueError('分子表面仅支持不超过 20,000 个原子的结构。')
        if style == '分子表面':
            self.cmd('surface ' + target)
        else:
            self.cmd('hide ' + target + ' surfaces')
        if style == '丝带':
            self.cmd('cartoon ' + target)
            self.cmd('hide ' + target + ' atoms')
        else:
            self.cmd('hide ' + target + ' cartoons')
            if style == '分子表面':
                self.cmd('hide ' + target + ' atoms')
            else:
                self.cmd('show ' + target + ' atoms')
                self.cmd('style ' + target + (' sphere' if style == '空间填充' else ' ball'))
        self.style = style

    def selected_ball_stick(self):
        atoms=self.model.atoms
        if not self.model.visible:return 0
        return int((atoms.selecteds & atoms.visibles & (atoms.draw_modes==atoms.BALL_STYLE)).sum())

    def show_selected_balls(self):
        atoms=self.model.atoms
        selected=atoms[atoms.selecteds]
        if not len(selected):
            raise ValueError('ChimeraX 选区为空。请先选择原子。')
        if not self.model.visible or (selected.hides & ~atoms.HIDE_RIBBON).any():
            raise ValueError('所选原子被隐藏，请先在 ChimeraX 中检查模型的可见性。')
        # Limit the edit to the selected atoms and bonds with both ends selected.
        # A residue-wide display command would expose unselected neighbours.
        selected.draw_modes=atoms.BALL_STYLE
        selected.displays=True
        selected.clear_hide_bits(atoms.HIDE_RIBBON)
        bonds=selected.intra_bonds
        if len(bonds):bonds.displays=True
        if self.selected_ball_stick()!=len(selected):
            raise ValueError('未能核实选区的球棍显示。')

    def apply(self, patch):
        import numpy as np
        m = self.model
        atoms = m.atoms
        answer = {}
        if 'frame' in patch:
            m.active_coordset_id = self.frames[patch['frame']-1]
        if 'selected' in patch:
            atoms.selecteds = np.isin(atoms.serial_numbers, patch['selected'])
            # A previously selected bond can otherwise stay highlighted after deselection.
            b = m.bonds
            if len(b):
                a1, a2 = b.atoms
                b.selecteds = a1.selecteds & a2.selecteds
        if 'style' in patch:
            self.set_style(patch['style'])
        if 'show_as' in patch:
            if patch.get('scope')!='selected' or patch['show_as']!='球棍':
                raise ValueError('局部显示仅支持选中原子的球棍表示。')
            self.show_selected_balls()
        if 'focus' in patch or 'color' in patch:
            target = m.atomspec
            selected = patch.get('focus', patch.get('scope')) == 'selected'
            if selected:
                if not atoms.selecteds.any():
                    raise ValueError('ChimeraX 当前没有选中原子。请先选择，或发送网页选区。')
                target = '(' + target + ' & sel)'
            if 'focus' in patch:
                self.fit(target, atoms[atoms.selecteds] if selected else atoms)
            else:
                # For a local ball-and-stick edit leave ribbons and surfaces alone.
                only_atoms=selected and self.selected_ball_stick()==int(atoms.selecteds.sum())
                self.cmd('color ' + target + ' ' + PALETTE[patch['color']] + (' target a' if only_atoms else ''))
        if patch.get('distance') or 'pair' in patch:
            mask = np.isin(atoms.serial_numbers, patch['pair']) if 'pair' in patch else atoms.selecteds
            points = atoms.scene_coords[mask]
            if len(points) != 2:
                raise ValueError('请在 ChimeraX 中恰好选中两个原子，再测量距离。')
            answer['distance'] = math.dist(points[0], points[1])
        if patch.get('raise') and self.plugin:
            self.plugin.present()
        if patch.get('image'):
            path = self.root/'snapshot.png'
            path.unlink(missing_ok=True)
            width, height = SNAPSHOT_SIZE
            self.cmd(f'save {self.quote(str(path))} width {width} height {height} supersample 2')
        return answer

    def state(self):
        m = self.model
        if (m.deleted or m.atoms.serial_numbers.tolist() != self.serials or
                list(m.coordset_ids) != self.frames or m.active_coordset_id not in self.frames):
            raise ValueError('ChimeraX 中的结构或帧列表已经改变，请重新从网页打开。')
        selected = m.atoms.serial_numbers[m.atoms.selecteds].tolist()
        return dict(selected=selected,selected_ball_stick=self.selected_ball_stick(),
                    frame=self.frames.index(m.active_coordset_id)+1,
                    atoms=len(self.serials), residues=len(m.residues),
                    chains=len(set(m.residues.chain_ids)), total=len(self.frames), style=self.style)

    def tick(self):
        if self.busy:
            return True
        self.busy = True
        try:
            if self.fatal or not self.root.is_dir() or (self.root/'detached').exists():
                return False
            if self.plugin:
                self.plugin.update_link()
            elif time.monotonic()-self.last_contact > 600:
                return False
            req = read(self.root/'in.json')
            if req['seq'] <= self.last:
                return True
            self.last = req['seq']
            self.last_contact = time.monotonic()
            self.state()
            try:
                result = self.apply(req['patch'])
            except ValueError as exc:
                result = dict(error=str(exc)[:180])
            except Exception:
                traceback.print_exc()
                result = dict(error='ChimeraX 没有完成本次操作，请检查选区、显示方式或图形环境。')
            state = self.state()
            if self.plugin:
                self.plugin.update_scene(state)
            publish(self.root, dict(seq=self.last, **state, **result))
            return True
        except Exception as exc:
            traceback.print_exc()
            self.fatal = True
            if self.root.is_dir():
                publish(self.root, dict(fatal=str(exc)[:180] if isinstance(exc, ValueError)
                                        else 'ChimeraX 场景已关闭或失去连接。'))
            return False
        finally:
            self.busy = False


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def publish(root, packet):
    tmp = root/'out.tmp'
    tmp.write_text(json.dumps(packet, allow_nan=False), encoding='utf-8')
    tmp.replace(root/'out.json')


def start(session):
    root = Path(os.environ.pop('BIODESK_CX_ROOT'))
    try:
        req = read(root/'in.json')
        scene = Scene(session, root, req)
        if session.ui.is_gui:
            from Qt.QtCore import QTimer
            plugin = runpy.run_path(str(root/'biodesk_plugin.py'))['BioDeskAI']
            scene.plugin = plugin(session, root, req)
            timer = QTimer(session.ui.main_window)
            timer.setInterval(100)

            def poll():
                if not scene.tick():
                    timer.stop()
                    scene.plugin.disconnect()

            timer.timeout.connect(poll)
            scene.timer = timer
            session.biodesk_scene = scene
            poll()
            timer.start()
        else:
            while scene.tick():
                time.sleep(.045)
    except Exception as exc:
        traceback.print_exc()
        if root.is_dir():
            publish(root, dict(fatal=str(exc)[:180] if isinstance(exc, ValueError)
                         else 'ChimeraX 无法初始化场景或 AI 面板，请检查版本和显示环境。'))


if 'session' in globals():
    start(session)
