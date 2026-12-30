"""Optional independent-window test. Run with a display, Chromium, ChimeraX, PyMOL and VMD.

This starts and closes real desktop programs in a disposable loopback project.
Only built-in 1CRN coordinates and a scripted local model fixture are used.
"""
import json
import os
from subprocess import TimeoutExpired
import time
from unittest.mock import patch
from urllib.request import Request, urlopen

from browser_chimerax import application, open_connections, open_desktop, assert_render, capture, scripted_model, server, submit, wait
import chimerax_bridge as cx
import desktop_vmd as vmd
import pymol_bridge as pymol
import workbench


def exercise(p, project):
    open_desktop(p, '#projectMol')
    wait(p,"bioDesktop.context()?.atoms===327",45)
    open_desktop(p, '#projectVmd')
    wait(p,"analysisDesk.hasVMD()",40)
    open_desktop(p, '#projectCx')
    assert_render(p)
    p.click('#cxClose')
    room=workbench._rooms[project]
    m,v,c=[workbench._live(room,k) for k in ('pymol','vmd','chimerax')]
    assert c['mode']=='desktop'
    assert (v['path']/'panel-ready.txt').is_file()

    def state():
        mol=json.loads((m['root']/'out.json').read_text(encoding='utf8'))
        native=json.loads((c['root']/'out.json').read_text(encoding='utf8'))
        report=vmd.control(dict(id=room['vmd']))
        assert report['total']==native['total']==24
        web=p.js('[[...chosen].map(i=>atoms[i].serial),frameNo+1]')
        return dict(web=web,pymol=mol['summary']['selected'],vmd=report['frame'],
                    chimerax=[native['selected'],native['frame']])

    p.js('choose([1,9],false,false);frame(3);true')
    time.sleep(1)
    before=state()
    assert before==dict(web=[[2,10],4],pymol=0,vmd=1,chimerax=[[],1]),before
    # The real AI endpoint asks this specific Chrome tab for its current selection.
    url='http://'+server.host
    request=Request(url+'/ai/chimerax',headers={'Content-Type':'application/json','Origin':url},
                    data=json.dumps(dict(id=room['chimerax'],provider='local',model='test',port='11434',
                                         query='把网页选区发送到 ChimeraX，测量这两个原子的距离')).encode())
    with scripted_model(('cx_selection',),('cx_distance',)),urlopen(request,timeout=20) as response:
        answer=json.load(response)
    assert answer['type']=='answer' and 'Å' in answer['text'],answer
    assert state()==dict(before,chimerax=[[2,10],1])
    open_connections(p)
    capture(p,'independent-windows')
    p.click('#closeConnections')
    submit(p,'在 ChimeraX 选中 3 和 11 号原子并切换到第 7 帧',('cx_pick','3,11'),('cx_frame',7))
    assert state()==dict(before,chimerax=[[3,11],7])
    cx.handle(dict(id=room['chimerax'],op='act',patch=dict(selected=[4,12])))
    assert state()==dict(before,chimerax=[[4,12],7])
    p.js('choose([1],false,false);frame(10);true')
    time.sleep(1.3)
    assert state()==dict(before,web=[[2],11],chimerax=[[4,12],7]),state()
    assert not p.errors,p.errors
    print('PASS native AI one-time transfer and independent selections and frames across four windows')


def main():
    with patch.dict(os.environ,BIODESK_CHIMERAX_MODE='desktop'),application() as p:
        os.environ['BIODESK_PORT']=server.host.rsplit(':',1)[1]
        wait(p,'inventory.chimeraxDesktop&&inventory.pymolDesktop&&inventory.vmdDesktop')
        p.js('sampleDesk.show();true')
        p.click('#sampleLoad')
        project=p.js('projectID')
        try:
            exercise(p,project)
        finally:
            for sessions,lock in ((cx.sessions,cx.lock),(pymol.sessions,pymol.lock),(vmd._sessions,vmd._lock)):
                with lock:
                    children=[s['proc'] for s in sessions.values() if s.get('project')==project]
                for proc in children:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=10)
                        except TimeoutExpired:
                            proc.kill()
                            proc.wait()


if __name__=='__main__':
    main()
