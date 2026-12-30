"""Single-structure orbit and pan with real mouse input and the built-in 1CRN."""
import math
import threading
import time
from http.server import ThreadingHTTPServer

from browser_buttons import INSTRUMENT, Static, assert_camera, wait_native
from browser_smoke import browser


def exercise(page):
    wait_native(page)
    assert page.js("model.value.startsWith('1CRN') && v.referenceState().structures.length===1")
    # Independently project a world point to CSS pixels and eye-space depth.
    page.js("""window.orbitHits=[]
        $('view').addEventListener('biodesk-native-pick',e=>orbitHits.push(atoms[e.detail.index].resi))
        window.projectPoint=(point=v.referenceState().structures[0].center)=>{
            const {target,position,up,fov}=v.scene().camera
            const sub=(a,b)=>a.map((n,i)=>n-b[i]),dot=(a,b)=>a.reduce((s,n,i)=>s+n*b[i],0)
            const axis=sub(target,position),forward=axis.map(n=>n/Math.hypot(...axis))
            const right=forward.map((_,i)=>forward[(i+1)%3]*up[(i+2)%3]-forward[(i+2)%3]*up[(i+1)%3])
            const delta=sub(point,position),depth=dot(delta,forward)
            const scale=v.getCanvas().clientHeight/(2*depth*Math.tan(fov/2))
            return [dot(delta,right)*scale,-dot(delta,up)*scale,depth]
        }
        window.initialTarget=v.referenceCameraTarget()
        true""")
    x,y=page.js("""(()=>{const r=v.getCanvas().getBoundingClientRect()
        return [Math.round(r.x+r.width/2),Math.round(r.y+r.height/2)]})()""")

    def gesture(button,start,path=()):
        buttons=4 if button=='middle' else 1
        def mouse(kind,point,mask):
            page.call('Input.dispatchMouseEvent',type=kind,button=button,buttons=mask,
                      x=point[0],y=point[1],clickCount=1)
        mouse('mouseMoved',start,0)
        mouse('mousePressed',start,buttons)
        for point in path:
            mouse('mouseMoved',point,buttons)
        mouse('mouseReleased',path[-1] if path else start,0)

    # A single movement must contribute its full displacement, including the first pixel.
    gesture('middle',(x,y),[(x+67,y-39)])
    page.wait("Math.hypot(...projectPoint(initialTarget).slice(0,2))>1")
    pan=page.js("projectPoint(initialTarget)")
    assert math.dist(pan[:2],[67,-39])<.1,pan
    view=page.js("v.getView()")

    # Pick two widely separated solid parts of the ribbon, avoiding empty space and axes.
    points=page.js("""(()=>{
        const c=v.capture(),w=c.width,h=c.height,r=v.getCanvas().getBoundingClientRect()
        const pixels=c.getContext('2d').getImageData(0,0,w,h).data
        const solid=i=>Math.min(pixels[i],pixels[i+1],pixels[i+2])<190
        const hits=[]
        for(let x=8;x<w-8;x+=2)for(let y=Math.floor(h*.25);y<h*.75;y+=2){
            const i=4*(y*w+x)
            if([i,i-16,i+16,i-16*w,i+16*w].every(solid)){
                hits.push([r.x+x*r.width/w,r.y+y*r.height/h])
                break
            }
        }
        return [.12,.86,.3,.68,.48].map(f=>hits[Math.floor(f*hits.length)])
    })()""")
    for point in points:
        gesture('left',point)
        time.sleep(.55)  # A native click focus interpolates over 250 ms.
        assert_camera(page,view)
        if page.js("new Set(orbitHits).size>=2"):break
    assert page.js("new Set(orbitHits).size>=2"),page.js("orbitHits")

    center=page.js("projectPoint()")
    for dx,dy in [(56,24),(-29,48)]:
        before=page.js("v.getView().slice(4)")
        gesture('left',(x,y),[(x+2,y+1),(x+dx,y+dy)])
        page.wait(f"v.getView().slice(4).some((n,i)=>Math.abs(n-{before}[i])>.01)")
        after=page.js("projectPoint()")
        assert math.dist(center[:2],after[:2])<.1 and abs(center[2]-after[2])<1e-4,(center,after)

    page.js("choose([0],false,false);v.ready()")
    page.click('#focus')
    page.wait("Math.hypot(...projectPoint([atoms[0].x,atoms[0].y,atoms[0].z]).slice(0,2))<.1")
    assert not page.errors,page.errors
    print('PASS 1CRN pan, residue clicks, fixed screen position and depth during orbit, explicit focus')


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
