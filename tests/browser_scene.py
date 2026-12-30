"""Verify Mol* rendering, scene state and revision handoff on two real browser tabs."""
import json
import threading
from browser_smoke import QuietHandler,browser,server
import desk_hub
from test_desk_data import CIF


def check(p):
    p.wait("window.bioScene && window.bioRenderer?.count===327")
    assert p.js("v.engine==='Mol*'&&v.representations===1")
    assert p.js("""(async()=>{
        await v.ready()
        v.renameStructure('main','输入 A')
        const pixels=v.capture().getContext('2d')
        const img=pixels.getImageData(0,0,pixels.canvas.width,pixels.canvas.height)
        return img.data.some((n,i)=>i%4===0&&n<130)
    })()""")
    assert p.js("""(async()=>{
        applyQuickStyle(2,{illustrative:true,surface:false})
        dye([3],'#4286cb');choose([28]);hide([22]);localStyle([8],'line');v.rotate(20,'z')
        bioGeometry.perform(new Map(),'pymol',{tool:'translate',args:['all',1,2,3,'current']})
        const state=()=>JSON.stringify([mode,v.appearance,[...dyes],[...chosen],[...hiddenAtoms],[...overrides],v.getView(),v.scene().text])
        const snapshot=state(), bytes=await bioScene.pack()
        if(bioScene.read(bytes).points.length!==327)return false
        v.renameStructure('main','临时名称')
        load(1)
        await bioScene.open(bytes)
        return state()===snapshot&&v.count===327&&v.inputName()==='输入 A'
    })()""")
    p.wait("deskLink.connected")
    p.js('deskLink.sync()')
    print('PASS Mol* pixels, MVS validation, atom colors, selection, local style, coordinates and camera')


def share(p,other,url):
    other.call('Page.navigate',url=url)
    other.wait("window.deskLink?.connected && window.bioScene && v.count===327 && chosen.has(28)")
    other.wait("v.inputName()==='输入 A'")
    p.js("bioData.importFiles([new File(["+json.dumps(CIF)+"],'shared.cif')])")
    p.js("choose([1]);v.rotate(25,'x');true")
    other.wait("formats[idx]==='cif' && atoms[0].site.id==='81' && atoms[1].site.alt==='B' && chosen.has(1)")
    other.js("dye([1],'#ff9544');window.dispatchEvent(new Event('biodesk-state'));true")
    p.wait("dyes.get(1)==='#ff9544'")
    assert not other.errors and not p.errors
    print('PASS authenticated revision wake-up and bidirectional mmCIF scene edits')


if __name__=='__main__':
    with server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        http.desk=desk_hub.Workspace()
        url='http://'+server.host+'/#workspace='+http.desk.secret
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with browser() as first:
                first.call('Page.navigate',url=url)
                check(first)
                with browser() as second:
                    share(first,second,url)
        finally:
            http.desk.exchange({'op':'exit'})
            http.shutdown()
