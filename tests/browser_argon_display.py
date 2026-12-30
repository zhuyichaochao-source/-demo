"""Regression for switching either structure after narrowing Mol*'s clipping slab.

Uses a disposable browser profile, the built-in argon lattice and the normal
web app. No bundle instrumentation, external models or trajectory runs.
"""
import json
import math
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import patch

from browser_smoke import QuietHandler, browser, server
import md_engines


def exercise(p):
    p.socket.settimeout(60)
    p.call('Page.navigate', url='http://' + server.host + '/')
    p.wait('window.bioFlow?.enabled && v.fullViewer && v.count===327')
    p.js('v.ready()')
    with tempfile.TemporaryDirectory() as tmp:
        md_engines.topology(Path(tmp))
        data = (Path(tmp) / 'argon.pdb').read_text()
    p.js('window.lattice=' + json.dumps(data))
    p.js("""window.controls=viewerLayout.comparison
        window.shadow=$('pv-native').shadowRoot
        window.picker=()=>shadow.querySelector('#bd-display-target')
        window.rows=()=>v.referenceState().structures
        window.cameraState=()=>v.captureState().snapshot.camera.current
        samples.push(lattice); model.add(new Option('argon.pdb'))
        load(samples.length-1); v.ready()""")
    assert p.js("atoms.length===500 && atoms.every(a=>a.elem.toUpperCase()==='AR' && !a.bonds.length)")
    p.js("""(async()=>{
        await v.addReference([new File([lattice],'argon.pdb',{type:'text/plain'})])
        await controls.added(new Set(['main']))
        return true
    })()""")
    p.wait("picker()?.value==='ref1' && rows().every(r=>r.visible && r.count===500)")
    labels = p.js('Array.from(picker().options,o=>o.text)')
    assert labels==['结构 1 · argon.pdb','结构 2 · argon.pdb','全部结构（2）'],labels

    def style(target, value):
        p.js("""(()=>{const el=picker();el.value=%s
            el.dispatchEvent(new Event('change',{bubbles:true}))
        })()""" % json.dumps(target))
        p.wait('controls.target===' + json.dumps(target))
        p.js("""shadow.querySelector('[data-bd-value="%s"]').click(); true""" % value)
        p.wait('!controls.snapshot().busy')
        assert not p.js('controls.snapshot().error'),p.js('controls.snapshot().error')
        p.js('v.ready()')
        time.sleep(.2)

    # The native Shift+wheel gesture only changes the depth interval. Its
    # documented snapshot is an independent observation of the clipping radius.
    def narrow():
        x,y=p.js("""(()=>{const r=v.getCanvas().getBoundingClientRect()
            return [r.x+r.width/2,r.y+r.height/2]})()""")
        p.call('Input.dispatchMouseEvent',type='mouseMoved',x=x,y=y)
        # Mol* reads the modifier from keydown, independently of the wheel.
        p.call('Input.dispatchKeyEvent',type='keyDown',key='Shift',code='ShiftLeft',modifiers=8)
        try:
            for _ in range(28):
                if p.js('cameraState().radius<9'):break
                p.call('Input.dispatchMouseEvent',type='mouseWheel',x=x,y=y,
                       modifiers=8,deltaX=0,deltaY=-120)
                time.sleep(.06)
        finally:
            p.call('Input.dispatchKeyEvent',type='keyUp',key='Shift',code='ShiftLeft')
        time.sleep(.2)
        camera=p.js('cameraState()')
        assert camera['radius']<10,camera
        return camera

    # A front-facing argon surface covers the center of its half of the canvas.
    # Compare to its own uncut silhouette to avoid depending on pixel ratio.
    def center_ink():
        return p.js("""(()=>{
            const c=v.capture(),w=c.width,h=c.height
            const pixels=c.getContext('2d').getImageData(0,0,w,h).data
            const count=[0,0]
            for(let y=Math.floor(.46*h);y<.54*h;y++){
              for(let x=Math.floor(.1*w);x<.9*w;x++){
                const i=4*(y*w+x)
                if(Math.min(pixels[i],pixels[i+1],pixels[i+2])<225)count[+(x>=w/2)]++
              }
            }
            return count
        })()""")

    style('all','surface')
    before=center_ink()
    assert min(before)>100,before
    # Starting Dynamics uses a different path from representation presets.
    # In a narrow slab it used to hide one structure and slice the other.
    for effect in ('dynamics','clear'):
        pose=narrow()
        style('ref1',effect)
        p.wait("rows()[1].animation==="+json.dumps(effect))
        for _ in range(2):
            time.sleep(.3)
            cam=p.js('cameraState()')
            assert cam['radius']>pose['radius']
            assert p.js("rows()[0].animation==='clear'")
            for key in ('target','position','up'):
                assert math.dist(cam[key],pose[key])<.01,(key,pose,cam)
            assert all(a>.85*b for a,b in zip(center_ink(),before))
        print('PASS',effect,'restores full depth and keeps camera pose',flush=True)
    for target,index in [('ref1',1),('main',0)]:
        pose=narrow()
        other=p.js('rows()')[1-index]
        style(target,'ball-and-stick')
        current=p.js('rows()')
        after=p.js('cameraState()')
        assert current[1-index]==other and current[index]['type']=='ball-and-stick',current
        assert after['radius']>pose['radius'],(pose,after)
        for key in ('position','target','up'):
            assert math.dist(pose[key],after[key])<.01,(key,pose,after)
        ink=center_ink()
        assert ink[1-index]>.85*before[1-index],(before,ink)
        style(target,'spacefill')
        filled=center_ink()
        assert filled[index]>ink[index],(ink,filled)
        style(target,'surface')
        restored=center_ink()
        assert all(a>.85*b for a,b in zip(restored,before)),(before,restored)
        print('PASS',target,'clip recovery, camera, representation isolation and center pixels',before,ink,restored,flush=True)
    assert not p.errors,p.errors


if __name__=='__main__':
    with server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.object(server,'catalog',return_value={'models':['test']}), \
                 patch.object(server,'complete',side_effect=AssertionError),browser() as page:
                exercise(page)
        finally:
            http.shutdown()
