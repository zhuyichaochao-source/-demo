"""Orbit one structure, a non-adjacent pair and the whole 1CRN scene."""
import math
import threading
import time
from http.server import ThreadingHTTPServer
from browser_buttons import INSTRUMENT, Static, wait_native, assert_camera
from browser_smoke import browser


def exercise(p):
    wait_native(p)
    p.js("""window.bd=q=>$('pv-native').shadowRoot.querySelector(q)
        window.rows=()=>v.referenceState().structures
        window.orbitPanel=viewerLayout.comparison
        window.orbitScope=()=>orbitPanel.snapshot().target
        window.setTarget=id=>{const e=bd('#bd-display-target');e.value=id;e.dispatchEvent(new Event('change',{bubbles:true}))}
        window.poses=()=>v.captureState().snapshot.data.tree.transforms.filter(t=>t.tags?.includes('biodesk-reference-offset')).map(t=>t.params.transform.params.data)
        window.sourceXYZ=JSON.stringify(atoms.map(a=>[a.x,a.y,a.z]))
        true""")
    p.click('#pv-compare')
    for i in (1,2):
        p.js("$('pv-accession').value='1crn';true")
        p.click('.pv-reference button')
        p.wait(f"!$('pv-folder').disabled && orbitScope()==='ref{i}' && !orbitPanel.snapshot().busy")
    p.click('#pv-compare')
    p.wait("$('pv-panel-reference').hidden")
    p.js('v.ready()')
    time.sleep(.5)
    def drag(dx,dy,button='left'):
        x,y=p.js("""(()=>{const r=v.getCanvas().getBoundingClientRect()
            return [Math.round(r.x+r.width*.56),Math.round(r.y+r.height*.32)]})()""")
        mask=1 if button=='left' else 4
        def send(event,u,v,buttons):
            p.call('Input.dispatchMouseEvent',type=event,x=x+u,y=y+v,button=button,buttons=buttons,clickCount=1)
        send('mousePressed',0,0,mask)
        for f in (.05,.45,1):
            send('mouseMoved',round(dx*f),round(dy*f),mask)
            time.sleep(.085)
        send('mouseReleased',dx,dy,0)
        time.sleep(.35)
        p.js('v.ready()')

    def midpoint(items):
        return [sum(pair)/len(items) for pair in zip(*(item['center'] for item in items))]

    def length(items):
        return math.dist(items[0]['center'],items[-1]['center'])

    def check_group(before,after):
        assert after[1]==before[1],(before,after)
        assert math.dist(midpoint(before),midpoint(after))<.001
        assert abs(length(before)-length(after))<.001
        assert math.dist(before[0]['center'],after[0]['center'])>1,(before,after)

    # The right-hand structure must spin on the spot with the camera locked.
    start=p.js('rows()')
    camera=p.js('v.getView()')
    poses=p.js('poses()')
    drag(28,17)
    assert_camera(p,camera)
    current=p.js('rows()')
    assert start[:2]==current[:2] and math.dist(start[2]['center'],current[2]['center'])<.001
    assert p.js('poses()')!=poses,(poses,p.js('poses()'))
    assert p.js("orbitScope()==='ref2'")
    print('PASS single target orbits its center while camera and other two stay fixed')
    p.js("bd('#bd-scope-group > summary').click();bd('#bd-scope-group input[value=main]').click()")
    p.wait("orbitScope()==='main,ref2'")
    drag(32,-18)
    after=p.js('rows()')
    assert_camera(p,camera)
    check_group(current,after)
    assert p.js("orbitScope()==='main,ref2'")
    p.js("bd('[data-bd-value=spacefill]').click()")
    p.wait("!orbitPanel.snapshot().busy && rows()[0].type==='spacefill' && rows()[2].type==='spacefill'")
    assert all(math.dist(a['center'],b['center'])<.001 for a,b in zip(after,p.js('rows()')))
    drag(-22,14)
    after2=p.js('rows()')
    check_group(after,after2)
    assert_camera(p,camera)
    print('PASS pair rotates rigidly, keeps its midpoint, persists across styles and leaves third unchanged')
    p.js("setTarget('all')")
    p.wait("orbitScope()==='all'")
    drag(-33,20,'middle')
    camera=p.js('v.getView()')
    def camera_coordinates():
        return p.js("""(()=>{
            const {target,position,up}=v.scene().camera
            const center=[0,1,2].map(i=>rows().reduce((s,r)=>s+r.center[i],0)/rows().length)
            const z=position.map((n,i)=>n-target[i]),d=center.map((n,i)=>n-position[i])
            const x=up.map((_,i)=>up[(i+1)%3]*z[(i+2)%3]-up[(i+2)%3]*z[(i+1)%3])
            return [x,up,z].map(v=>v.reduce((s,n,i)=>s+n*d[i],0)/Math.hypot(...v))
        })()""")
    before=camera_coordinates()
    drag(37,21)
    assert math.dist(before,camera_coordinates())<.001
    assert math.dist(camera[4:],p.js('v.getView().slice(4)'))>.01
    assert p.js('rows()')==after2
    assert p.js("sourceXYZ===JSON.stringify(atoms.map(a=>[a.x,a.y,a.z]))")
    assert not p.errors,p.errors
    print('PASS the whole scene orbits its panned common center without altering source coordinates')


if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),Static) as http:
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with browser() as page:
                page.call('Page.addScriptToEvaluateOnNewDocument',source=INSTRUMENT)
                page.call('Page.navigate',url=f'http://127.0.0.1:{http.server_port}/')
                exercise(page)
        finally:
            http.shutdown()
