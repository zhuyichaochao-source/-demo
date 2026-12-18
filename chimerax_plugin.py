"""Native BioDesk AI tool installed only in a BioDesk-launched ChimeraX session."""
import http.client
import json
import re
import threading

from chimerax.core.tools import ToolInstance
from chimerax.ui import MainToolWindow
from Qt import QtCore as Q, QtWidgets as W
from Qt.QtGui import QPixmap

EXAMPLES = dict(cxScene='读取当前结构和选区信息', cxTransfer='把网页选区发送到 ChimeraX', focus='聚焦选区', dye='把选区染成蓝色',
                measure='测量选中两个原子的距离', sticks='切换到球棍', cartoon='切换到丝带',
                cxSurface='显示分子表面', cxImage='渲染当前视图图片', reset='重置视角',
                clear='清除选择', shared='查看共享数据', current='查看当前帧')
KEYS = dict(Space=(Q.Qt.Key_Space, Q.Qt.NoModifier, '空格'),
            Tab=(Q.Qt.Key_Tab, Q.Qt.NoModifier, 'Tab'),
            ArrowRight=(Q.Qt.Key_Right, Q.Qt.NoModifier, '→'),
            CtrlSpace=(Q.Qt.Key_Space, Q.Qt.ControlModifier, 'Ctrl + 空格'))


class Prompt(W.QLineEdit):
    shortcut = 'Space'
    completion = ''

    def event(self,event):
        if event.type()==Q.QEvent.KeyPress and self.shortcut in KEYS:
            key,mod,_ = KEYS[self.shortcut]
            if (self.completion and event.key()==key and event.modifiers()==mod and
                    self.cursorPosition()==len(self.text()) and not event.isAutoRepeat()):
                self.setText(self.completion)
                return True
        return super().event(event)


class BioDeskAI(ToolInstance):
    SESSION_ENDURING = True
    SESSION_SAVE = False

    def __init__(self,session,root,req):
        super().__init__(session,'BioDesk AI')
        self.display_name = 'BioDesk · 科研 Agent'
        self.root = root
        self.options = {k:req[k] for k in ('project','id')}
        self.host = req['host']
        if not re.fullmatch(r'127\.0\.0\.1:\d{1,5}', self.host):
            raise ValueError('BioDesk 仅支持本机服务。')
        self.live = True
        self.busy = False
        self.state = {}
        self.ranked = []
        self.last_link = None
        self.tool_window = MainToolWindow(self,close_destroys=False)
        body = self.tool_window.ui_area
        layout = W.QVBoxLayout(body)
        layout.setContentsMargins(10,8,10,8)
        layout.setSpacing(6)

        def row(*controls):
            line = W.QHBoxLayout()
            for control in controls:
                line.addWidget(control)
            layout.addLayout(line)

        def label(text):
            item = W.QLabel(text)
            item.setTextFormat(Q.Qt.PlainText)
            item.setWordWrap(True)
            return item

        def button(text,fn):
            item = W.QPushButton(text)
            item.clicked.connect(lambda checked=False:fn())
            return item

        self.mark = label(req['label']+'   /   ChimeraX')
        self.mark.setStyleSheet('QLabel{background:#172939;padding:8px;border-radius:5px;'
                                'font-weight:600;color:'+req['tint']+';}')
        self.status = label('正在连接…')
        layout.addWidget(self.mark)
        layout.addWidget(self.status)
        self.web = button('定位网页',lambda:self.locate('web'))
        self.mol = button('PyMOL',lambda:self.locate('pymol'))
        self.vmd = button('VMD',lambda:self.locate('vmd'))
        row(self.web,self.mol,self.vmd)
        self.sync = button('独立视图 · 设置同步',lambda:self.locate('settings'))
        layout.addWidget(self.sync)
        self.history = W.QPlainTextEdit()
        self.history.setReadOnly(True)
        self.history.setMaximumBlockCount(260)
        self.history.setMinimumHeight(84)
        self.history.setPlaceholderText('在当前模型中工作。可输入“选中 2 和 11 号原子并测距”。')
        layout.addWidget(self.history,1)
        self.prompt = Prompt()
        self.prompt.setMaxLength(2000)
        self.prompt.setPlaceholderText('问 AI 或输入指令 · 回车发送')
        self.prompt.returnPressed.connect(self.send)
        self.prompt.textChanged.connect(self.suggest)
        layout.addWidget(self.prompt)
        self.hint = label('')
        layout.addWidget(self.hint)
        self.quick = [button('',lambda i=i:self.fill(i)) for i in range(3)]
        row(*self.quick)
        self.provider = W.QComboBox()
        for name,key in [('跟随网页','follow'),('本地规则','rules'),('本地模型','local'),('云端 API','cloud')]:
            self.provider.addItem(name,key)
        self.provider.currentIndexChanged.connect(self.source_changed)
        self.rank = button('用模型推荐',self.recommend)
        row(self.provider,self.rank)
        self.model = W.QLineEdit()
        self.model.setPlaceholderText('模型 ID · 留空自动选择')
        self.model.setMaxLength(180)
        self.port = W.QLineEdit('11434')
        self.port.setMaximumWidth(74)
        self.port.setMaxLength(5)
        row(self.model,self.port)
        self.source = label('')
        layout.addWidget(self.source)
        self.submit = button('发送给 Agent',self.send)
        self.save = button('另存图片',self.save_image)
        self.save.setEnabled(False)
        row(self.submit,self.save)
        self.note = label('云端可见问题、项目摘要与操作结果。原子坐标和图片留在本机。')
        layout.addWidget(self.note)
        self.source_changed()
        self.tool_window.manage('side')

    def source_changed(self,*_):
        source = self.provider.currentData()
        self.port.setVisible(source=='local')
        self.model.setVisible(source in ('cloud','local'))
        self.source.setVisible(source=='follow')
        self.rank.setEnabled(source!='rules' and self.live)
        self.ranked = []
        self.suggest()

    def present(self):
        self.tool_window.shown = True
        main = self.session.ui.main_window
        if main.isMinimized():main.showNormal()
        main.raise_()
        main.activateWindow()
        self.prompt.setFocus()

    def update_link(self):
        try:
            status = (self.root/'sync.txt').read_text(encoding='utf-8').strip()
            peers = (self.root/'peers.txt').read_text().split()
            config = json.loads((self.root/'settings.json').read_text(encoding='utf-8'))
        except (OSError,ValueError):
            return
        if self.last_link==(status,peers,config):return
        self.last_link = status,peers,config
        self.sync.setText(status+' · 设置同步')
        if len(peers)==2:
            self.mol.setText(('定位' if peers[0]=='1' else '打开')+' PyMOL')
            self.vmd.setText(('定位' if peers[1]=='1' else '打开')+' VMD')
        choice = {'rules':'本地规则','local':'本地模型','cloud':'云端 API'}.get(config.get('provider'),'网页未配置')
        self.prompt.shortcut = config.get('shortcut','Space')
        self.source.setText('网页 · '+choice+' '+config.get('model','')[:45])
        self.suggest()

    def update_scene(self,state):
        state = dict(state,selected=len(state['selected']))
        if state==self.state:return
        self.state = state
        self.ranked = []
        self.status.setText(f"{state['atoms']} 个原子 · 选中 {state['selected']} 个 · "
                            f"第 {state['frame']} / {state['total']} 帧")
        self.suggest()

    def choices(self):
        items = []
        selected = self.state.get('selected')
        if selected==2:items.append('measure')
        if selected:items.extend(('focus','dye','clear'))
        if self.state.get('total',1)>1:items.append('current')
        items += ['cxScene','cxTransfer','cxImage','sticks','cxSurface','cartoon','reset','shared']
        return items

    def suggest(self,*_):
        choices = self.choices()
        ordered = list(dict.fromkeys(k for k in self.ranked+choices if k in choices))
        self.visible_keys = ordered[:3]
        names = dict(cxScene='结构信息',cxTransfer='取网页选区',cxImage='渲染图',cxSurface='分子表面',focus='聚焦',
                     dye='染蓝',measure='测距',clear='清除',current='当前帧',sticks='球棍',
                     shared='项目摘要',cartoon='丝带',reset='全景')
        for b,key in zip(self.quick,self.visible_keys):
            b.setText(names[key])
            b.setToolTip(EXAMPLES[key])
        prefix = self.prompt.text()
        word = next((EXAMPLES[k] for k in ordered if EXAMPLES[k].startswith(prefix) and
                     EXAMPLES[k]!=prefix),'')
        self.prompt.completion = word
        key = KEYS.get(self.prompt.shortcut)
        self.hint.setText(key[2]+' 补全 · '+word if word and key else '点击建议可填入输入框')

    def fill(self,i):
        self.prompt.setText(EXAMPLES[self.visible_keys[i]])
        self.prompt.setFocus()

    def post(self,path,body,done):
        if not self.live:return
        def work():
            conn = http.client.HTTPConnection(self.host,timeout=180 if path=='/ai/chimerax' else 35)
            try:
                conn.request('POST',path,json.dumps(body).encode(),
                             {'Content-Type':'application/json','Origin':'http://'+self.host})
                result = json.loads(conn.getresponse().read(64000))
            except Exception:
                result = {'error':'无法连接本机 BioDesk，请检查网页服务。'}
            finally:
                conn.close()
            self.session.ui.thread_safe(lambda:done(result) if self.live else None)
        threading.Thread(target=work,daemon=True).start()

    def locate(self,target):
        self.post('/links',dict(self.options,op='locate',source='chimerax',target=target),self.message)

    def settings(self):
        return dict(provider=self.provider.currentData(),model=self.model.text().strip(),port=self.port.text())

    def recommend(self):
        state = dict(surface='chimerax',workspace='ChimeraX',chimerax=True,selected=self.state.get('selected',0),
                     frames=self.state.get('total',1),frame=self.state.get('frame',1),mode=self.state.get('style'))
        self.rank.setEnabled(False)
        def receive(data):
            self.rank.setEnabled(self.provider.currentData()!='rules')
            self.ranked = data.get('rank',[])
            if not self.ranked:self.message(data)
            self.suggest()
        self.post('/recommend',dict(self.settings(),project=self.options['project'],
                                    state=state,choices=self.choices()),receive)

    def message(self,result):
        text = result.get('text') or result.get('error') or result.get('notice')
        if text:self.history.appendPlainText('BioDesk · '+str(text)[:4000]+'\n')

    def send(self):
        text = self.prompt.text().strip()
        if not text or self.busy or not self.live:return
        self.busy = True
        self.submit.setEnabled(False)
        self.submit.setText('执行中…')
        self.history.appendPlainText('你 · '+text)
        self.prompt.clear()
        def receive(result):
            self.message(result)
            self.busy = False
            self.submit.setEnabled(True)
            self.submit.setText('发送给 Agent')
            if result.get('rendered'):self.save.setEnabled(True)
        self.post('/ai/chimerax',dict(self.settings(),id=self.options['id'],query=text),receive)

    def save_image(self):
        image = QPixmap(str(self.root/'snapshot.png'))
        if image.isNull():
            self.message({'text':'请先渲染当前视图。'})
            return
        path,_ = W.QFileDialog.getSaveFileName(self.tool_window.ui_area,'另存图片','BioDesk-ChimeraX.png',
                                               'PNG (*.png)')
        if path and not image.save(path,'PNG'):self.message({'text':'未能保存图片。'})

    def disconnect(self):
        self.live = False
        self.status.setText('已断开 BioDesk · 可以继续在此窗口操作结构')
        for item in (self.prompt,self.web,self.mol,self.vmd,self.sync,self.submit,self.rank,*self.quick):
            item.setEnabled(False)
