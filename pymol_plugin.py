"""BioDesk dock for a Qt PyMOL session started by pymol_bridge."""
import collections
import http.client
import json
import os
from pathlib import Path
import threading

from pymol import cmd
from pymol.Qt import QtWidgets as W, QtCore as Q
import pmg_qt.pymol_qt_gui as gui

ROOT = Path(os.environ['BIODESK_SESSION'])
OBJ = 'BioDesk'
STYLES = ('cartoon', 'sticks', 'spheres', 'lines')
LABELS = ('丝带', '球棍', '空间填充', '线框')
COLORS = dict(zip('蓝紫绿粉红黄橙青白', '#559eff #ae8cff #4adba3 #ff8cbc #fc586f #ffc95f #ff9544 #59e3db #eeeeff'.split()))
COMPLETIONS = ('读取当前结构和选区信息','把选中的原子染成蓝色','聚焦选区','切换到球棍模型',
               '测量选中原子的距离','查看共享数据','显示全部','清除选择','默认配色','重置视角')
KEYS = {'Space':(Q.Qt.Key_Space,Q.Qt.NoModifier,'空格'),
        'Tab':(Q.Qt.Key_Tab,Q.Qt.NoModifier,'Tab'),
        'ArrowRight':(Q.Qt.Key_Right,Q.Qt.NoModifier,'→'),
        'CtrlSpace':(Q.Qt.Key_Space,Q.Qt.ControlModifier,'Ctrl+Space')}


def post(data):
    host='127.0.0.1:18762'
    conn=http.client.HTTPConnection(host,timeout=15)
    data=dict(data,project=os.getenv('BIODESK_PROJECT') if ROOT.exists() and not (ROOT/'detached').exists() else None)
    try:
        conn.request('POST','/ai/pymol',json.dumps(data).encode(),
                     {'Content-Type':'application/json','Origin':'http://'+host})
        return json.loads(conn.getresponse().read())
    finally:
        conn.close()


def atoms():
    result=[]
    cmd.iterate(OBJ,'out.append((ID, chain, resi, name, color, reps))',space={'out':result})
    return result


def hex_color(index):
    rgb=cmd.get_color_tuple(index)
    return '#'+''.join('%02x'%round(min(1,max(0,x))*255) for x in rgb[:3])


class Dock(W.QDockWidget):
    message=Q.Signal(str)
    finished=Q.Signal()

    def __init__(self, window):
        super().__init__('BioDesk · 科研 Agent',window)
        self.seq=0
        self.last=None
        self.last_note=''
        self.linked=True
        self.setMinimumWidth(285)
        self.setMaximumWidth(410)
        window.setWindowTitle('PyMOL · BioDesk Agent')
        area=W.QApplication.primaryScreen().availableGeometry()
        window.resize(min(1240,area.width()-50),min(820,area.height()-55))
        body=W.QWidget()
        layout=W.QVBoxLayout(body)
        self.status=W.QLabel('正在连接…')
        self.status.setWordWrap(True)
        self.history=W.QPlainTextEdit()
        self.history.setReadOnly(True)
        self.history.setMaximumBlockCount(150)
        self.history.setPlaceholderText('在 PyMOL 里点选原子，或用中文控制当前结构。')
        self.input=W.QLineEdit()
        self.input.setAccessibleName('Agent 指令')
        self.input.setPlaceholderText('例如，把选中的原子染成蓝色')
        self.shortcut='Space'
        self.preedit=False
        self.dismissed=False
        self.suggestion=W.QLabel()
        self.suggestion.setWordWrap(True)
        self.suggestion.setTextFormat(Q.Qt.PlainText)
        self.suggestion.setToolTip('按提示键补全，回车发送。Shift + 空格可输入普通空格。')
        self.input.textChanged.connect(self.draft_changed)
        self.input.cursorPositionChanged.connect(self.suggest)
        self.input.selectionChanged.connect(self.suggest)
        self.input.installEventFilter(self)
        self.suggest()
        self.provider=W.QComboBox()
        self.provider.setAccessibleName('模型来源')
        for text,value in [('跟随网页','follow'),('本地规则','rules'),('本地模型','local'),('云端 API','cloud')]:
            self.provider.addItem(text,value)
        self.model=W.QLineEdit()
        self.model.setPlaceholderText('模型 ID（留空自动选择）')
        self.port=W.QLineEdit('11434')
        self.port.setPlaceholderText('本机端口')
        self.provider.currentIndexChanged.connect(self.options)
        self.button=W.QPushButton('发送给 Agent')
        self.button.setStyleSheet('QPushButton{background:#6855b6;color:white;border-radius:6px;padding:7px} QPushButton:disabled{background:#9290a5}')
        self.button.clicked.connect(self.send)
        self.input.returnPressed.connect(self.send)
        self.message.connect(self.history.appendPlainText)
        self.finished.connect(self.ready)
        self.hint=W.QLabel('仅同步 BioDesk 对象 · 云端可见问题、桌面摘要和操作结果')
        self.hint.setWordWrap(True)
        for w in (self.status,self.history,self.provider,self.model,self.port,self.suggestion,self.input,self.button,self.hint):
            layout.addWidget(w)
        self.setWidget(body)
        window.addDockWidget(Q.Qt.RightDockWidgetArea,self)
        menu=window.menuBar().addMenu('BioDesk')
        menu.addAction('显示科研 Agent',self.show)
        self.options()
        cmd.load(str(ROOT/'scene.pdb'),OBJ,quiet=1)
        cmd.bg_color('black')
        cmd.set('stick_radius',0.15,OBJ)
        cmd.zoom(OBJ,buffer=3)
        self.distance=-cmd.get_view()[11]
        self.base={a[0]:a[4] for a in atoms()}
        self.changes={}
        self.spin=False
        self.timer=Q.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(350 if len(self.base)<5000 else 800)
        self.tick()
        self.show()
        window.raise_()
        window.activateWindow()

    def options(self,*_):
        self.model.setVisible(self.provider.currentData() in ('cloud','local'))
        self.port.setVisible(self.provider.currentData()=='local')

    def completion(self):
        if self.shortcut not in KEYS or self.preedit or self.dismissed or not self.input.isEnabled():return ''
        text=self.input.text()
        if self.input.hasSelectedText() or self.input.cursorPosition()!=len(text) or text[-1:].isspace():return ''
        q=''.join(text.lower().split())
        return next((t for t in COMPLETIONS if t.lower().startswith(q) and t.lower()!=q),'')

    def draft_changed(self,*_):
        self.dismissed=False
        self.suggest()

    def suggest(self,*_):
        text=self.completion()
        self.suggestion.setText(KEYS[self.shortcut][2]+'补全   '+text if text else '')
        self.suggestion.setVisible(bool(text))

    def eventFilter(self,obj,event):
        if obj is getattr(self,'input',None):
            if event.type()==Q.QEvent.InputMethod:
                self.preedit=bool(event.preeditString())
                self.suggest()
            elif event.type()==Q.QEvent.FocusOut:
                self.preedit=False
            elif event.type()==Q.QEvent.FocusIn:
                self.dismissed=False
                self.suggest()
            elif event.type()==Q.QEvent.KeyPress and self.shortcut in KEYS and not event.isAutoRepeat():
                key,mods,_=KEYS[self.shortcut]
                text=self.completion()
                if text and event.key()==Q.Qt.Key_Escape:
                    self.dismissed=True
                    self.suggest()
                    return True
                if text and event.key()==key and event.modifiers()==mods:
                    self.input.selectAll()
                    self.input.insert(text)
                    return True
        return super().eventFilter(obj,event)

    def selected_ids(self):
        if 'sele' in cmd.get_names('selections'):
            return cmd.identify('(%sele) and BioDesk')
        return []

    def selection(self,ids):
        if not ids:
            raise ValueError('未选中任何原子，请在桌面点选或指定有效链。')
        cmd.select_list('_bd_target',OBJ,ids,mode='id',quiet=1)
        return '_bd_target'

    def recolor(self,ids,color):
        name='bd_'+color[1:]
        cmd.set_color(name,[int(color[i:i+2],16)/255 for i in (1,3,5)],quiet=1)
        cmd.color(name,self.selection(ids),quiet=1)
        cmd.delete('_bd_target')

    def style(self,index):
        cmd.show_as(STYLES[index],OBJ)
        cmd.set('sphere_scale',.23 if index==1 else 1,OBJ)
        if index==1:
            cmd.show('spheres',OBJ)

    def apply(self,patch):
        if 'settings' in patch:
            s=patch['settings']
            source={'cloud':'云端','local':'本地','rules':'本地规则'}[s['provider']]
            self.provider.setItemText(0,('跟随网页 · '+source+' '+s['model']).strip())
            self.shortcut=s.get('shortcut','Space')
            self.suggest()
        if patch.get('raise'):
            self.show()
            gui.window.showNormal()
            gui.window.raise_()
            gui.window.activateWindow()
        if 'coords' in patch:
            import numpy
            points={pt[0]:pt[1:] for pt in patch['coords']}
            ordered=[points[row[0]] for row in atoms()]
            cmd.load_coords(numpy.array(ordered,dtype='float32'),OBJ,state=1)
        if 'mode' in patch:
            self.style(patch['mode'])
        if 'selected' in patch:
            ids=patch['selected']
            if ids:
                cmd.select_list('sele',OBJ,ids,mode='id',quiet=1)
                cmd.enable('sele')
            elif 'sele' in cmd.get_names('selections'):
                cmd.delete('sele')
        if 'paint' in patch:
            cmd.alter(OBJ,'color=base.get(ID,color)',space={'base':self.base},quiet=1)
            for color,ids in patch['paint'].items():
                if ids:self.recolor(ids,color)
            cmd.recolor(OBJ)
        if 'camera' in patch:
            cam=patch['camera']
            view=list(cmd.get_view())
            delta=-self.distance/cam[12]-view[11]
            view[:9]=cam[:9]
            view[11]+=delta
            view[12:15]=cam[9:12]
            view[15]-=delta
            view[16]-=delta
            cmd.set_view(view,animate=0)

    def snapshot(self):
        data=atoms()
        selected=self.selected_ids()
        selected_set=set(selected)
        groups=collections.defaultdict(list)
        counts=collections.Counter()
        mask=collections.Counter()
        details=[]
        residues=set()
        for serial,chain,resi,name,color,reps in data:
            counts[chain]+=1
            mask[reps]+=1
            residues.add((chain,resi))
            if self.base.get(serial)!=color:
                groups[color].append(serial)
            if serial in selected_set and len(details)<12:
                details.append(f'{chain}/{resi}/{name}')
        paint={hex_color(k):ids for k,ids in list(groups.items())[:256]}
        reps=mask.most_common(1)[0][0] if mask else 0
        mode=0 if reps&32 else 1 if reps&1 else 2 if reps&2 else 3 if reps&128 else None
        view=cmd.get_view()
        camera=[round(x,6) for x in (*view[:9],*view[12:15],self.distance/max(.01,-view[11]))]
        names=cmd.get_names('public_selections')[:10]
        summary=dict(object=OBJ,atoms=len(data),residues=len(residues),chains=dict(counts),
                     state=cmd.get_state(),selected=len(selected),examples=details,
                     objects=[n[:40] for n in cmd.get_names('objects')[:12]],
                     selections=[n[:32] for n in names],colors={k:len(v) for k,v in list(paint.items())[:12]},
                     style=LABELS[mode] if mode is not None else ('表面' if reps&4 else '其他'),
                     zoom=round(camera[-1],3),orientation=camera[:9],center=camera[9:12])
        return dict(summary=summary,selected=selected,paint=paint,mode=mode,camera=camera)

    def tick(self):
        try:
            if not ROOT.exists() or (ROOT/'detached').exists():
                self.linked=False
            if self.linked:
                req=json.loads((ROOT/'in.json').read_text(encoding='utf8'))
                if req['seq']>self.seq:
                    self.seq=req['seq']
                    self.apply(req['patch'])
            if self.spin:cmd.turn('y',2)
            snap=self.snapshot()
            info=snap['summary']
            self.status.setText(('已连接 BioDesk' if self.linked else '已断开同步')+' · BioDesk\n'
                                +f"{info['atoms']} 个原子 · 选中 {info['selected']} · {info['style']}")
            event=dict(seq=self.seq,**snap,activity=self.last_note)
            if self.linked and event!=self.last:
                self.publish(event)
                self.last=event
        except Exception as exc:
            self.status.setText('同步异常 · '+str(exc)[:120])
            if self.linked:self.publish(dict(seq=self.seq,error='PyMOL 同步失败 '+str(exc)[:120]))

    def publish(self,event):
        tmp=ROOT/'out.tmp'
        tmp.write_text(json.dumps(event,ensure_ascii=False),encoding='utf8')
        tmp.replace(ROOT/'out.json')

    def act(self,event):
        call=event['call']
        tool,args=call['tool'],call['args']
        state=self.snapshot()
        meta=state['summary']
        rows=atoms()
        result=meta
        if tool=='scene':
            text=f"BioDesk · {meta['atoms']} 个原子，{meta['residues']} 个残基，选中 {meta['selected']} 个原子，{meta['style']}"
            if meta['examples']:text+=' · '+', '.join(meta['examples'])
        elif tool in ('color','focus'):
            scope=args[0]
            ids=state['selected'] if scope=='selected' else [a[0] for a in rows if scope=='all' or a[1]==scope]
            if tool=='color':
                if args[1] not in COLORS:raise ValueError('颜色不在可用色板内。')
                self.recolor(ids,COLORS[args[1]])
                if scope=='selected':self.apply({'selected':[]})
                text=f'已将 {len(ids)} 个原子染成{args[1]}色。'
            else:
                cmd.zoom(self.selection(ids),buffer=3)
                cmd.delete('_bd_target')
                text=f'已聚焦 {len(ids)} 个原子。'
            result={'count':len(ids),'scope':scope}
        elif tool=='view':
            key=args[0]
            if key in LABELS:self.style(LABELS.index(key))
            elif key in ('开始旋转','停止旋转'):self.spin=key=='开始旋转'
            elif key in ('放大','缩小'):
                camera=state['camera']
                camera[-1]=max(.2,min(12,camera[-1]*(1.2 if key=='放大' else 1/1.2)))
                self.apply({'camera':camera})
            elif key=='默认配色':self.apply({'paint':{}})
            elif key=='清除选择':self.apply({'selected':[]})
            elif key=='重置':cmd.orient(OBJ)
            elif key=='显示全部':cmd.enable(OBJ);self.style(0)
            else:raise ValueError('未支持的显示方式。')
            result={'action':key}
            text='已执行「'+key+'」。'
        elif tool in ('measure','selected_distance','first_ca'):
            if tool=='selected_distance':
                ids=state['selected']
            elif tool=='first_ca':
                ids=[next((a[0] for a in rows if a[1]==c and a[3]=='CA'),None) for c in ('A','B')]
            else:
                ids=[]
                for chain,resi,name in (args[:3],args[3:]):
                    matches=[a[0] for a in rows if a[1:4]==(chain,str(resi),name)]
                    if len(matches)!=1:raise ValueError('测距端点没有唯一匹配。')
                    ids.extend(matches)
            if len(ids)!=2 or None in ids or ids[0]==ids[1]:raise ValueError('请选择两个不同的原子。')
            left,right=[f'BioDesk and id {int(i)}' for i in ids]
            val=cmd.get_distance(left,right)
            cmd.distance('BioDesk_distance',left,right,reset=1)
            result={'ids':ids,'value':val,'unit':'Å'}
            text=f'原子 {ids[0]} ↔ {ids[1]} · {val:.2f} Å'
        else:raise ValueError('该工具不在 PyMOL 插件内。')
        self.last_note=text[:180]
        self.tick()
        return dict(ok=True,text=text,result=result)

    def ready(self):
        self.button.setEnabled(True)
        self.input.setEnabled(True)
        self.input.setFocus()

    def send(self):
        q=self.input.text().strip()
        if not q or not self.button.isEnabled():return
        provider=self.provider.currentData()
        model=self.model.text().strip()
        snap=self.snapshot()['summary']
        ctx=dict(selected=snap['selected'],frames=0,files=[],native=[],step_ps=None,
                 inside_pymol=True,linked_pymol=snap)
        data=dict(query=q,context=ctx,model=model,provider=provider,port=self.port.text())
        self.button.setEnabled(False)
        self.input.setEnabled(False)
        self.input.clear()
        self.message.emit('你  '+q)
        threading.Thread(target=self.run_turn,args=(data,),daemon=True).start()

    def run_turn(self,data):
        try:
            while True:
                event=post(data)
                if event['type']=='pending':
                    data={'id':event['id']}
                elif event['type']=='call':
                    try:
                        receipt=cmd._call_in_gui_thread(lambda:self.act(event))
                    except Exception as exc:
                        receipt={'ok':False,'error':str(exc)[:180]}
                    data=dict(id=event['id'],seq=event['seq'],receipt=receipt)
                else:
                    self.message.emit('Agent  '+event.get('text','未收到结果。')+'\n')
                    break
        except Exception as exc:
            self.message.emit('连接失败，请确认 BioDesk 服务正在运行。'+str(exc)[:80])
        finally:
            self.finished.emit()


def install():
    gui.window.biodesk=Dock(gui.window)


cmd._call_in_gui_thread(install)
