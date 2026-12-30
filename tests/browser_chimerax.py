"""Real Chromium → loopback BioDesk → ChimeraX integration.

Set CHROME_BIN, BIODESK_CHIMERAX and optionally BIODESK_CX_EVIDENCE.
Requires a licensed local install with offscreen rendering. No model or network account.
BIODESK_TEST_CHARMM=1 also runs the built-in inert argon example in an isolated queue.
"""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import patch

from browser_smoke import browser, server, QuietHandler
import chimerax_bridge as cx
from test_workflow import scripted


def wait(page, expr, timeout=35):
    deadline = time.monotonic()+timeout
    while time.monotonic()<deadline:
        if page.errors:
            raise RuntimeError(page.errors)
        if page.js(expr):
            return
        time.sleep(.08)
    raise AssertionError((expr,page.js("[$('log').innerText.slice(-720),$('cxResult').textContent]")))


def capture(p, name):
    folder=os.environ.get('BIODESK_CX_EVIDENCE')
    if not folder:return
    root=Path(folder)
    root.mkdir(parents=True,exist_ok=True)
    shot=p.call('Page.captureScreenshot',format='png',fromSurface=True)
    (root/(name+'.png')).write_bytes(base64.b64decode(shot['data']))


def viewport(p,width,height):
    p.call('Emulation.setDeviceMetricsOverride',width=width,height=height,deviceScaleFactor=1,mobile=False)
    p.js("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))")
    extents=p.js("""[...document.querySelectorAll('.pv-commands button')].map(b=>{
        const r=b.getBoundingClientRect();return [b.id,r.left,r.right,r.bottom,innerHeight]})""")
    assert extents and all(a>=-1 and b<=width+1 and c<=d+1 for _,a,b,c,d in extents),(width,extents)
    if p.js("$('cxPanel').open"):
        assert p.js("$('cxPanel').scrollWidth<=$('cxPanel').clientWidth+1"),width


def assert_render(p):
    wait(p,"$('cxPanel').open&&!$('cxBody').hidden&&$('cxBody').getAttribute('aria-busy')!=='true'"
           "&&$('cxImage').complete&&$('cxImage').naturalWidth>0",140)
    assert p.js("[$('cxImage').naturalWidth,$('cxImage').naturalHeight]")==[960,720]
    assert p.js("$('cxDownload').href.startsWith('data:image/png;base64,')")
    # A stale near/far plane can yield a valid PNG with only the background.
    assert p.js("""(()=>{
        const canvas=document.createElement('canvas')
        canvas.width=96;canvas.height=72
        const ctx=canvas.getContext('2d')
        ctx.drawImage($('cxImage'),0,0,96,72)
        const rgba=ctx.getImageData(0,0,96,72).data
        return rgba.some((value,i)=>Math.abs(value-rgba[i%4])>20)
    })()"""), 'ChimeraX returned a blank snapshot'


@contextmanager
def scripted_model(*commands):
    """Stub only the model. Distances and operation results come from ChimeraX."""
    decide=scripted(*(('chimerax',*call) for call in commands))
    def complete(data,messages,**_):
        action=decide(messages) if 'context' in data else []
        return dict(model='test',choices=[dict(message=dict(content=json.dumps(action)))])
    with patch.object(server,'complete',side_effect=complete) as provider:
        yield
        assert provider.called,'The model endpoint was not reached'


def submit(p,text,*commands):
    wait(p,"!$('go').disabled")
    p.js(f"$('input').value={json.dumps(text)}")
    with scripted_model(*commands):
        p.click('#go')
        wait(p,"!$('go').disabled",130)
    turn=p.js('bioFlow.turns().at(-1)')
    assert turn['status']=='answer' and turn['query']==text,turn
    steps=turn['receipts']
    assert [(r['call']['tool'],*r['call']['args']) for r in steps]==list(commands),steps
    assert all(r['ok'] and r['backend']=='chimerax' for r in steps),steps
    return p.js("$('log').innerText.slice(-1300)")


@contextmanager
def application():
    with server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.object(server,'catalog',return_value={'models':['test']}), \
                    patch.dict(os.environ,BIODESK_TOOL_MODE='json'),browser() as p:
                p.call('Page.navigate',url='http://'+server.host+'/')
                wait(p,"document.readyState==='complete' && window.bioFlow?.enabled && window.links!=null")
                p.js("provider.value='local';provider.dispatchEvent(new Event('change'));true")
                wait(p,"selectedModel()==='test'")
                yield p
        finally:
            with cx.lock:
                keys=list(cx.sessions)
            for key in keys:
                try:cx.handle(dict(id=key,op='detach'))
                except ValueError:pass
            http.shutdown()


def open_software(p):
    if p.js("document.querySelector('aside').hidden"):
        p.click('#pv-tools')
    if not p.js("$('pv-software').parentElement.open"):
        p.click('details:has(> #pv-software) > summary')


def open_connections(p):
    p.click('#desktopApps')
    wait(p, "$('connections').open")
    assert p.js("!$('connections').querySelector('input[type=checkbox]')")


def open_desktop(p, selector):
    open_connections(p)
    wait(p, f"!document.querySelector({json.dumps(selector)}).disabled")
    p.click(selector)
    wait(p, "!$('connections').open")


def exercise(p):
    wait(p,"inventory.chimeraxDesktop===true")
    for w,h in [(1440,960),(1100,820),(990,780),(790,800),(390,844),(1440,960)]:
        viewport(p,w,h)
    capture(p,'home')
    assert p.js("$('pv-software').parentElement.open")
    open_software(p)
    p.click('#launch')
    wait(p,"$('mdAppList').querySelectorAll('[data-engine]').length===9")
    capture(p,'apps')
    p.click('#mdClose')
    p.js("load(1);choose([1,9],false,false);true")
    open_desktop(p, '#projectCx')
    assert_render(p)
    source=p.js('bioChimeraX.context()')
    assert source['atoms']==12 and source['selected']==0 and source['mode']=='offscreen',source
    assert p.js("!$('cxSync') && $('cxSend').getClientRects().length && $('cxReceive').disabled")
    assert p.js("$('cxSelectedBall').disabled")
    p.click('#cxStyles [data-style="空间填充"]')
    wait(p,"bioChimeraX.context().style==='空间填充' && $('cxBody').getAttribute('aria-busy')!=='true'")
    p.click('#cxSend')
    wait(p,"bioChimeraX.context().selected===2 && $('cxBody').getAttribute('aria-busy')!=='true'")
    assert p.js('bioChimeraX.context().selected_ball_stick')==0
    p.click('#cxSelectedBall')
    wait(p,"bioChimeraX.context().selected_ball_stick===2 && $('cxBody').getAttribute('aria-busy')!=='true'")
    assert p.js('bioChimeraX.context().style')=='空间填充'
    p.click('#cxDistance')
    wait(p,"$('cxResult').innerText.includes('5.000 Å')")
    capture(p,'distance')
    p.click('#cxClose')
    result=submit(p,'在 ChimeraX 将选区染成蓝色并聚焦，然后测量距离',
                  ('cx_color','selected','蓝'),('cx_focus','selected'),('cx_distance',))
    assert '5.000 Å' in result,result
    assert p.js("!$('log').innerText.includes('data:image/png')")
    before=p.js("bioChimeraX.context()")
    submit(p,'先不要在 ChimeraX 清除选择')
    assert p.js('bioChimeraX.context()')==before
    direct=submit(p,'在 ChimeraX 测量 1 号原子和 2 号原子之间的距离',('cx_pair',1,2))
    assert '1.200 Å' in direct.split('在 ChimeraX 测量')[-1],direct
    result=submit(p,'在 ChimeraX 测量当前选区的原子距离',('cx_distance',))
    assert '5.000 Å' in result.split('在 ChimeraX 测量')[-1],result
    result=submit(p,'在 ChimeraX 选中 1 和 2 号原子并测距',('cx_pick','1,2'),('cx_distance',))
    assert '1.200 Å' in result,result
    assert p.js('[...chosen]')==[1,9]
    result=submit(p,'把 ChimeraX 选区取回网页',('cx_receive',))
    assert p.js('[...chosen]')==[0,1],result
    capture(p,'agent')
    print('PASS direct controls, real distances, AI and explicit one-time transfer',flush=True)
    p.js('choose([2],false,false);true')
    open_desktop(p, '#projectCx')
    assert_render(p)
    assert p.js("bioChimeraX.context().selected===2 && [...chosen].join(',')==='2'")
    p.click('#cxReceive')
    wait(p,"[...chosen].join(',')==='0,1' && $('cxBody').getAttribute('aria-busy')!=='true'")
    p.click('#cxClose')
    submit(p,'在 ChimeraX 选中 2 和 10 号原子',('cx_pick','2,10'))
    assert p.js('[...chosen]')==[0,1]
    p.js('choose([],false,false);true')
    assert p.js('bioChimeraX.context().selected')==2
    p.call('Page.reload')
    wait(p,"window.bioChimeraX?.context()?.atoms===12 && !window.links.resuming()")
    assert p.js("bioChimeraX.context().selected===2 && $('desktopApps').textContent.trim()==='软件联动'")
    p.js("load(0);true")
    wait(p,"!bioChimeraX.context()")
    print('PASS independent selections, manual receive, reload and project isolation',flush=True)

    p.js('sampleDesk.show();true')
    p.click('#sampleLoad')
    p.js('frame(3);true')
    open_desktop(p, '#projectCx')
    assert_render(p)
    state=p.js("bioChimeraX.context()")
    assert (state['frame'],state['total'],state['atoms'])==(4,24,327),state
    for width,height in [(390,844),(1440,960)]:
        viewport(p,width,height)
        capture(p,'mobile' if width==390 else 'structure')
    for style in ('球棍','分子表面','空间填充','丝带'):
        p.click('#cxStyles [data-style="'+style+'"]')
        wait(p,"bioChimeraX.context().style==="+json.dumps(style)+"&&$('cxBody').getAttribute('aria-busy')!=='true'",60)
        assert not p.js("$('cxResult').classList.contains('problem')")
        if style=='分子表面':capture(p,'surface')
    p.click('#cxClose')
    answer=submit(p,'在 ChimeraX 切换到第 7 帧并渲染图片',('cx_frame',7),('cx_image',))
    assert_render(p)
    assert p.js("[bioChimeraX.context().frame,frameNo+1]")==[7,4],answer
    p.click('#cxClose')
    p.js("frame(7);true")
    assert p.js("[bioChimeraX.context().frame,frameNo+1]")==[7,8]
    submit(p,'在 ChimeraX 切换到第 9 帧',('cx_frame',9))
    assert p.js("[bioChimeraX.context().frame,frameNo+1]")==[9,8]
    open_desktop(p, '#projectCx')
    assert_render(p)
    assert p.js("[bioChimeraX.context().frame,frameNo+1]")==[9,8]
    p.click('#cxDetach')
    wait(p,"!bioChimeraX.context() && frameNo===7")
    print('PASS 24 coordinate sets, styles, image and independent frame controls',flush=True)
    assert not p.errors,p.errors


def charmm_handoff(p):
    """Compare the same two atoms at the same time point in both applications."""
    open_software(p)
    p.click('#launch')
    wait(p, "$('mdStudio').open && !$('mdApps').hidden")
    p.click('#mdRunTab')
    p.click('#mdDemo')
    p.js("""[...$('mdEngines').querySelectorAll('button')].find(b=>b.innerText.includes('CHARMM')).click();
          $('mdSteps').value='1000';$('mdSteps').dispatchEvent(new Event('change'));true""")
    wait(p,"$('mdStart').textContent.includes('CHARMM')&&!$('mdStart').disabled")
    p.click('#mdStart')
    wait(p,"mdPlayer.current()?.engine==='CHARMM'||$('mdJobs').querySelector('[data-state=failed]')!=null",120)
    assert p.js("mdPlayer.current()?.engine==='CHARMM'"),p.js("$('mdJobs').innerText")
    p.js("mdPlayer.pause();$('mdSeek').value=18;$('mdSeek').dispatchEvent(new Event('input'));true")
    wait(p,"mdPlayer.index()===18")
    capture(p,'charmm')
    expected=p.js("""(()=>{const d=mdPlayer.current(),xyz=d.coords,i=mdPlayer.index()*d.atoms*3
        return Math.hypot(xyz[i]-xyz[i+3],xyz[i+1]-xyz[i+4],xyz[i+2]-xyz[i+5])})()""")
    p.click('#mdToCx')
    assert_render(p)
    state=p.js("bioChimeraX.context()")
    assert (state['atoms'],state['frame'],state['total'])==(500,19,101),state
    capture(p,'charmm-cx')
    p.click('#cxClose')
    submit(p,'在 ChimeraX 测量 1 号和 2 号原子的距离',('cx_pair',1,2))
    value=p.js('bioFlow.turns().at(-1).receipts.at(-1).result.distance_A')
    # Both coordinates and displayed distance are rounded to 0.001 Å.
    assert abs(value-expected)<.003,(value,expected)
    assert not p.errors,p.errors
    print(f'PASS CHARMM → ChimeraX, frame 19 of 101, distance {value:.3f} Å vs {expected:.6f} Å')


if __name__=='__main__':
    if not cx.find():raise SystemExit('Set BIODESK_CHIMERAX to an installed ChimeraX executable.')
    with patch.dict(os.environ,BIODESK_CHIMERAX_MODE='offscreen'),application() as page:
        exercise(page)
    if os.getenv('BIODESK_TEST_CHARMM')=='1':
        import simulations
        cache=Path(os.getenv('BIO_TEST_CACHE',cx.ROOT/'work'))
        cache.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as folder, \
                patch.object(simulations,'queue',simulations.LocalQueue(folder)), \
                patch.dict(os.environ,BIODESK_CHIMERAX_MODE='offscreen'),application() as page:
            charmm_handoff(page)
