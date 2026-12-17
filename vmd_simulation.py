"""VMD's simulation controls. Only data in this display's private staging area is read."""
import base64
from pathlib import Path
import threading
import time
import md_inputs
import shared_project
import simulations


class Panel:
    def __init__(self,session,queue):
        self.session=session
        self.root=Path(session['path'])
        self.queue=queue
        self.seq=0
        self.packet=None
        self.engine=None
        self.job=None
        self.last=None
        self.last_write=None

    def post(self,state,title,detail='',progress=0):
        def clean(s):return ' '.join(str(s).split())[:330]
        value=f'{self.seq}\n{state}\n{progress}\n{clean(title)}\n{clean(detail)}\n'
        if value==self.last_write:return
        tmp=self.root/'md-status.tmp'
        tmp.write_text(value,encoding='utf-8')
        tmp.replace(self.root/'md-status.txt')
        self.last_write=value

    def read_packet(self,names):
        # The file chooser copies files to fixed numbered slots. Never open
        # any user-supplied path, even if a manifest is manually modified.
        require=md_inputs.require
        require(0<len(names)<=md_inputs.MAX_FILES,'请一次选择 1 至 40 个输入文件。')
        stage=self.root/('md-input-'+str(self.seq))
        require(stage.is_dir() and not stage.is_symlink(),'没有找到本次选择的输入副本。')
        total=0
        result=[]
        for i,name in enumerate(names):
            require(md_inputs.valid_name(name),'请只选择受支持的模拟数据文件。')
            f=stage/f'{i}.bin'
            require(not f.is_symlink() and f.is_file(),'输入副本缺失或格式不受支持。')
            total+=f.stat().st_size
            require(total<=md_inputs.MAX_BYTES,'输入文件合计不能超过 24 MB。')
            result.append(dict(name=name,data=base64.b64encode(f.read_bytes()).decode('ascii')))
        return result

    def control(self,op,engine,names):
        if self.job and self.job['state'] in simulations.ACTIVE and op!='cancel':
            raise ValueError('本窗口已有正在进行的计算，请等待完成或先停止。')
        if op=='inspect':
            self.packet=self.job=None
            files=self.read_packet(names)
            info=self.queue.custom(dict(op='inspect',engine=engine,files=files))
            self.packet=files
            self.engine=engine
            temp=info['temperature']
            caption=f"{engine} · {info['atoms']} 个原子 · {info['steps']} 步 · {info['timestepFs']:g} fs"
            if temp is not None:caption+=f' · {temp:g} K'
            self.post('ready',caption,info['notes'])
        elif op=='start' and self.packet and engine==self.engine:
            self.job=self.queue.custom(dict(op='start',engine=engine,files=self.packet))
            self.packet=None
            self.status()
        elif op=='cancel' and self.job:
            self.job=self.queue.request(dict(op='cancel',id=self.job['id']))
            self.status()
        elif op=='open' and self.job and self.job['state']=='succeeded':
            import workbench
            self.post('opening','正在打开独立 VMD 窗口…','当前结构及选区保持不变。',100)
            current=shared_project.settings(self.session.get('project'))
            reply=workbench.open_simulation(self.job['id'],current or None)
            if 'error' in reply:raise ValueError(reply['error'])
            self.post('succeeded',reply['text'],'原窗口保留。网页「模拟与回放」中可以下载结果。',100)
        else:
            raise ValueError('请重新选择并确认本次计算的输入文件。')

    def status(self):
        if not self.job:return
        j=self.job=self.queue.request(dict(op='status',id=self.job['id']))
        progress=round(100*j['completed']/j['steps'])
        label=f"{j['engine']} · {j['completed']} / {j['steps']} 步 · {j['stage']}"
        detail='可在网页「模拟与回放」查看日志、停止任务和下载文件。'
        if j['state']=='succeeded':
            summary=j['summary']
            label=f"{j['engine']} 完成 · {j['atoms']} 个原子 · {summary['frames']} 帧 · {summary['durationPs']} ps"
            detail='点击「打开轨迹」在新窗口加载 PDB 和 DCD。原窗口的分子和选区保持不变。'
        self.post(j['state'],label,detail,progress)

    def poll(self):
        p=self.root/'md-request.txt'
        if p.is_file():
            marker=p.stat().st_mtime_ns
            if marker!=self.last:
                self.last=marker
                if p.stat().st_size>40000 or p.is_symlink():return
                lines=p.read_text(encoding='utf-8').splitlines()
                if len(lines)>=3 and lines[0].isascii() and lines[0].isdigit() and len(lines[0])<15 and int(lines[0])>self.seq:
                    self.seq=int(lines[0])
                    self.control(lines[1],lines[2],lines[3:])
                    return
        if self.job and self.job['state'] in simulations.ACTIVE:
            self.status()


def watch(session):
    def worker():
        panel=Panel(session,simulations.queue)
        while session['proc'].poll() is None:
            try:panel.poll()
            except Exception as exc:
                if not panel.root.is_dir():return
                text=str(exc) if isinstance(exc,ValueError) else '无法读取本次输入或任务，请在网页查看本机日志。'
                try:panel.post('error',text,'请选择同一套数据文件。不会执行上传的脚本。')
                except OSError:return
            time.sleep(.28)
    threading.Thread(target=worker,daemon=True,name='BioDesk-VMD-MD').start()
