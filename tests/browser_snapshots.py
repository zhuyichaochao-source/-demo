"""Local snapshots, native session files and recovery. No app or model service."""
import threading
from http.server import ThreadingHTTPServer
from browser_buttons import native_style, Static, INSTRUMENT, browser, assert_camera, open_state_tree, show_snapshots, show_tools, wait_native


def exercise(p):
    wait_native(p)
    p.wait("!!window.bioScene")
    p.js("""window.records=()=>document.querySelectorAll('.bd-snapshot')
        window.done=()=>!document.querySelector('.bd-session').inert
        window.blobs={}
        const create=URL.createObjectURL.bind(URL)
        URL.createObjectURL=blob=>{const url=create(blob);blobs[url]=blob;return url}
        document.addEventListener('click',e=>{if(e.target.download)window.lastFile=blobs[e.target.href]},true)
        load(1);v.ready()""")
    show_tools(p)
    native_style(p,'spacefill')
    native_style(p,'pv-outline')
    p.wait("$('pv-native').shadowRoot.querySelector('#pv-outline-width').getClientRects().length")
    p.js("$('pv-native').shadowRoot.querySelector('#pv-outline-width').value=2;$('pv-native').shadowRoot.querySelector('#pv-outline-width').dispatchEvent(new Event('input',{bubbles:true}));v.ready()")
    assert p.js("v.captureState().snapshot.canvas3d.props.postprocessing.outline.params.scale===2")
    p.js("v.ready()")
    open_state_tree(p)
    p.js("""nodes()[0].firstElementChild.click()
        v.rotate(15,'x');choose([2,3])
        bioSelection.perform('save_selection',['selected','site2'])
        dye([1],'#23ad4f',true);hide([7]);annotate([0]);v.ready()""")
    p.wait("v.captureState().display.path.some(x=>x.collapsed)")
    camera=p.js('v.getView()')
    show_snapshots(p)
    p.js("document.querySelector('.bd-session input[maxlength]').value='My first view';true")
    p.click('#bd-add-snapshot')
    p.wait("done()&&records().length===1&&records()[0].querySelector('img').naturalWidth")
    show_tools(p)
    native_style(p,'pv-normal')
    p.js("clearPick();showAllAtoms();v.rotate(33,'x');v.ready()")
    show_snapshots(p)
    p.click('#bd-add-snapshot')
    p.wait("done()&&records().length===2")
    p.click('.bd-snapshot button:last-child')
    p.click('.bd-edit:not([hidden]) button:nth-of-type(2)')
    p.wait("records()[1].textContent.includes('My first view')")
    p.click('.bd-snapshot button:last-child')
    p.click('.bd-edit:not([hidden]) button:last-child')
    p.wait('records().length===1')
    p.click('#bd-save-status button')
    p.wait('records().length===2')
    p.click('#bd-snapshot-list > .bd-snapshot:nth-child(3) button:first-child')
    p.wait("done()&&v.appearance.illustrative&&chosen.has(2)&&hiddenAtoms.has(7)&&v.hasNotes")
    assert_camera(p,camera)
    assert p.js("bioSelection.saveView().named[0][0]==='site2' && dyes.get(1)==='#23ad4f' && model.options.length===2")
    p.click('#bd-save-scene')
    p.wait("done()&&downloads.at(-1)==='BioDesk.molx'")
    p.js("""(async()=>{window.saved=new Uint8Array(await lastFile.arrayBuffer())
        window.doc=JSON.parse(BioMol.strFromU8(BioMol.unzipSync(saved)['state.json']))})()""")
    assert p.js("doc.entries.length===2&&doc.entries.every(e=>e.snapshot.data.tree.transforms.length>5&&e.snapshot.camera.current)&&doc.current===doc.entries[1].snapshot.id"),p.js("doc.entries.map(e=>e.name)")
    assert p.js("!JSON.stringify(doc).includes('api_key')&&!JSON.stringify(doc).includes('biodesk.language')")
    p.js("load(0);v.ready()")
    p.js("bioScene.open(saved)")
    assert p.js("chosen.has(2)&&hiddenAtoms.has(7)&&v.hasNotes&&v.captureState().display.path.some(x=>x.collapsed)")
    assert_camera(p,camera)
    p.js("""$('bd-session-type').value='molj';$('bd-session-type').onchange();true""")
    p.click('#bd-save-scene')
    p.wait("done()&&downloads.at(-1)==='BioDesk.molj'")
    p.js("""(async()=>{window.jsonFile=new Uint8Array(await lastFile.arrayBuffer())
        window.second=JSON.parse(BioMol.strFromU8(jsonFile))
        await bioScene.open(jsonFile)})()""")
    assert p.js("second.entries.length===2 && v.appearance.illustrative && v.appearance.outlineWidth===2 && v.hasNotes"),p.js("[second.entries.map(x=>x.name),records().length,v.appearance,v.hasNotes]")
    assert p.js("""(async()=>{
        const {display}=v.captureState(),layer=display.layers[0]
        layer.repr.params.type.params.alpha=.6
        layer.extra.push(structuredClone(layer.repr))
        await v.restoreState(display)
        if(v.representations!==2)return false
        const bytes=await bioScene.pack('molx')
        load(0);await v.ready();await bioScene.open(bytes)
        return v.representations===2&&v.captureState().display.layers[0].repr.params.type.params.alpha===.6
    })()""")
    p.js("choose([4]);v.ready()")
    assert p.js("v.representations===2&&chosen.has(4)")
    p.js("applyQuickStyle(2,{surface:true,illustrative:false});localStyle([4],'sphere');v.ready()")
    assert p.js("v.scene().layers.some(x=>x.name==='space')&&v.scene().layers.some(x=>x.name==='surface')")
    assert p.js("""(async()=>{
        const before=JSON.stringify(v.getView()),routesBefore=routes.length
        try{await bioScene.open(BioMol.strToU8(JSON.stringify({entries:[{snapshot:{data:{url:'untrusted'}}}]})))}
        catch{return routes.length===routesBefore&&JSON.stringify(v.getView())===before}
        return false
    })()""")
    assert not p.errors and p.js("!errorsDuringClicks.length"),p.errors
    # Start with an empty in-memory gallery. Saving a reopened session without
    # visiting each thumbnail must preserve its other native Mol* snapshots.
    p.js("sessionStorage.setItem('example',JSON.stringify(doc))")
    p.call('Page.reload')
    p.wait("window.viewerLayout && window.bioScene && !window.doc")
    wait_native(p)
    p.js("bioScene.open(BioMol.strToU8(sessionStorage.getItem('example')))")
    assert p.js('''(async()=>{
        const again=JSON.parse(BioMol.strFromU8(await bioScene.pack('molj')))
        return again.entries.length===2 && again.entries.every(e=>e.snapshot.data.tree.transforms.length>5&&e.snapshot.camera.current)
          && again.current===again.entries[1].snapshot.id && chosen.has(2) && v.appearance.outlineWidth===2 && v.hasNotes
    })()''')
    p.call('Input.dispatchKeyEvent',type='keyDown',modifiers=4,code='KeyS',key='s')
    p.call('Input.dispatchKeyEvent',type='keyUp',modifiers=4,code='KeyS',key='s')
    p.wait("downloads.at(-1)==='BioDesk.molx'")
    assert not p.errors and p.js("!errorsDuringClicks.length"),p.errors
    print('PASS named snapshots, reorder, undo, MOLX/MOLJ, fresh reload, shortcut, camera, notes, native layers and local style on surface')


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
