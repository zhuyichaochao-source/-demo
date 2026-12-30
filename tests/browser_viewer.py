"""Check the standalone web layout via Chromium, with no model credentials."""
import threading
from browser_smoke import QuietHandler, browser, server
from browser_buttons import native_style, assert_camera, open_state_tree, show_snapshots, show_tools, wait_native


def resize(p, width, height):
    p.call('Emulation.setDeviceMetricsOverride',width=width,height=height,deviceScaleFactor=1,mobile=False)
    p.wait('innerWidth===' + str(width) + ' && document.body.scrollWidth<=innerWidth')
    p.wait("""$('pv-native').clientWidth>0 && $('pv-native').clientHeight>0 &&
        $('pv-native').shadowRoot.contains(v.getCanvas()) && v.getCanvas().closest('.msp-viewport')!==null""")
    if width>=1024:
        p.wait("v.getCanvas().clientWidth>0 && v.getCanvas().clientHeight>0")


def exercise(p):
    wait_native(p)
    resize(p,1440,900)
    assert p.js("!$('log').getClientRects().length && $('sequence').querySelectorAll('button').length===46")
    assert p.js("seq.querySelector('button').firstChild.nodeValue==='T'")
    open_state_tree(p)
    width=p.js("window.originalCanvas=v.getCanvas();originalCanvas.clientWidth")
    p.js("treeToggle().click()")
    p.wait('!nodes().length && originalCanvas.clientWidth>'+str(width))
    open_state_tree(p)
    p.wait('originalCanvas.clientWidth==='+str(width))
    assert p.js("document.documentElement.lang==='zh-CN'")
    p.click('#pv-language')
    assert p.js("document.documentElement.lang==='en' && nativeRoot.querySelector('[data-bd-value=ball-and-stick]').textContent==='Ball & stick' ")
    # Tree, viewport and structure controls share a single native Mol* plugin.
    p.wait("nodes().length===5&&nodes()[4].innerText.includes('Cartoon')")
    assert p.js("v.treeStatus().visible&&v.count===327")
    p.js("nodes()[1].querySelector('.msp-btn-tree-label').click()")
    p.wait("leftPanel().innerText.includes('Update Custom Model Properties')")
    assert p.js("leftPanel().innerText.includes('Apply Action')")
    p.js("nodes()[1].querySelector('.msp-btn-tree-label').click();nodes()[0].firstElementChild.click()")
    p.wait("!nodes()[1].getClientRects().length")
    p.js("nodes()[0].firstElementChild.click()")
    p.wait("nodes()[1].getClientRects().length")
    p.js("nodes()[1].lastElementChild.click()")
    p.wait("!v.treeStatus().visible")
    p.js("nodes()[1].lastElementChild.click()")
    p.wait("v.treeStatus().visible")
    p.js("nodes()[4].lastElementChild.previousElementSibling.click()")
    p.wait("!v.representations")
    p.js("choose([0]);clearPick();v.ready()")
    assert p.js("!v.representations")
    show_tools(p)
    p.click('#pv-show')
    # Mol* may keep a separate Measurements root after a selection.
    p.wait("v.representations===1 && v.treeStatus().mainType==='cartoon' && $('pv-show').hidden")
    p.click('#pv-language')
    p.wait("document.documentElement.lang==='zh-CN'&&nodes()[1].innerText.includes('模型')")
    assert p.js("""!$('pv-more') && !document.querySelector('.pv-pick,.pv-style') &&
        ![...document.querySelectorAll('.pv-tools summary')].some(el=>el.textContent.trim()==='组件')""")
    show_tools(p)
    assert p.js("$('pv-show').hidden && $('selection').disabled")
    p.click('#pv-selections > summary')
    p.click('#rows .obj:nth-child(2) button:last-child')
    p.wait("hiddenAtoms.size===327 && !$('pv-show').hidden && !v.treeStatus().visible")
    p.click('#rows .obj:nth-child(2) button:last-child')
    p.wait("!hiddenAtoms.size && $('pv-show').hidden && v.treeStatus().visible")
    p.click('details.pv-group:has(#pv-sequence) > summary')
    p.click('#sequence button')
    assert p.js("chosen.size===7 && !$('selection').disabled")
    p.wait("v.nativeSelection().length===chosen.size && v.nativeSelection().every(id=>chosen.has(id))")
    p.click('#selection')
    p.wait("!$('popup').hidden && !!$('popup').querySelector('button')")
    p.js('clearTips()')
    p.click('#swatches button[title="染成蓝色"]')
    assert p.js("dyes.size===7 && !chosen.size && $('selection').disabled")
    p.click('#undoColor')
    assert p.js('!dyes.size')
    native_style(p,'ball-and-stick')
    assert p.js("mode===1 && !$('pv-ribbon')")
    p.js("choose(indices(atoms));true")
    for n,kind in [(4,'line'),(3,'spacefill'),(2,'ball-and-stick'),(1,'cartoon')]:
        native_style(p,kind)
        assert p.js("v.ready().then(()=>[v.treeStatus().type,v.representations,chosen.size])")==[kind,1,327]
    p.js("clearPick();localStyle(indices(atoms),'sphere');v.ready()")
    native_style(p,'ball-and-stick')
    assert p.js("v.ready().then(()=>!overrides.size&&v.treeStatus().type==='ball-and-stick')")
    p.click('#pv-close-tools')
    p.wait("$('pv-extra-tools').hidden && v.fullViewer && v.getCanvas()===originalCanvas && nativeRoot.contains(originalCanvas)")
    p.click('#pv-config')
    assert p.js("$('provider').getClientRects().length===1")
    p.click('#cloudOpen')
    p.wait("$('cloudPanel').open")
    p.click('#cloudClose')
    assert p.js("!$('pv-programs')&&!$('completionHint')&&!$('completionKey')")
    show_tools(p)
    p.click('#rows .obj:first-child button:last-child')
    p.wait("hiddenAtoms.size===atoms.length && !$('pv-show').hidden && !v.treeStatus().visible")
    p.click('#pv-show')
    p.wait("!hiddenAtoms.size && $('pv-show').hidden && v.treeStatus().visible")
    assert p.js("$('pv-software').closest('details').open && $('mdOpen').closest('header').hidden")
    p.click('#desktopApps')
    p.wait("$('connections').open && $('desktopApps').textContent.trim()==='软件联动'")
    assert p.js("!$('connections').querySelector('input[type=checkbox]')")
    assert p.js("""['projectMol','projectVmd','projectCx'].every(id=>
        $('connections').contains($(id)) && $(id).getClientRects().length)""")
    p.click('#closeConnections')
    p.click('#launch')
    p.wait("$('mdStudio').open && $('mdAppsTab').getAttribute('aria-pressed')==='true'")
    p.click('#mdRunTab')
    p.wait("!$('mdRun').hidden && $('mdRunTab').getAttribute('aria-pressed')==='true'")
    p.click('#mdClose')
    p.js("model.selectedIndex=1;model.dispatchEvent(new Event('change'));true")
    p.wait("$('pv-chain').options.length===3 && v.count===12")
    p.js("v.ready()")
    open_state_tree(p)
    assert p.js("nativeRoot.querySelector('[data-bd-value=cartoon]').disabled")
    p.click('#pv-language')
    assert p.js("!$('styles') && nativeRoot.querySelectorAll('.bd-native-shortcuts button,.bd-light button').length===4")
    show_tools(p)
    native_style(p,'spacefill')
    native_style(p,'pv-outline')
    p.wait("v.count===12&&Array.from(nodes()).some(n=>n.innerText.includes('Spacefill'))")
    assert p.js("v.ready().then(()=>v.appearance.illustrative&&v.treeStatus().type==='spacefill')")
    assert p.js("""(()=>{
        const {outline,occlusion,shadow}=v.captureState().snapshot.canvas3d.props.postprocessing
        if(outline.name!=='on'||outline.params.scale!==1||outline.params.threshold!==.25||v.scene().camera.mode!=='perspective'||
            outline.params.color!==0||!outline.params.includeTransparent||occlusion.name!=='on'||shadow.name!=='off')return false
        const c=v.capture(),rgba=c.getContext('2d').getImageData(0,0,c.width,c.height).data
        let green=0,orange=0,black=0
        for(let i=0;i<rgba.length;i+=4){
            if(rgba[i+1]>rgba[i]+60)green++
            if(rgba[i]>rgba[i+1]+60)orange++
            if(rgba[i]<40&&rgba[i+1]<40&&rgba[i+2]<40)black++
        }
        return green>500&&orange>500&&black>50
    })()""")
    camera=p.js("v.getView()")
    p.click('#pv-language')
    assert p.js("v.appearance.illustrative&&nativeRoot.querySelector('[data-bd-value=spacefill]').getAttribute('aria-pressed')==='true'")
    assert_camera(p,camera)
    show_tools(p)
    native_style(p,'pv-normal')
    assert p.js("v.ready().then(()=>!v.appearance.illustrative&&v.treeStatus().type==='spacefill')")
    native_style(p,'surface')
    assert p.js("v.ready().then(()=>v.treeStatus().type==='molecular-surface')")
    p.js("run('紫色');v.ready()")
    native_style(p,'spacefill')
    native_style(p,'pv-outline')
    assert p.js("""v.ready().then(()=>{
        const theme=v.captureState().display.layers[0].repr.params.colorTheme
        return v.appearance.illustrative && !v.appearance.surface && v.treeStatus().type==='spacefill' &&
            tint==='紫' && theme.name==='uniform' && theme.params.value===parseInt(colors['紫'].slice(1),16)
    })""")
    native_style(p,'pv-normal')
    assert p.js("v.ready().then(()=>!v.appearance.illustrative && v.scene().layers[0].base===colors['紫'])")
    p.js("run('默认配色');v.ready()")
    native_style(p,'ball-and-stick')
    p.js("v.ready()")
    show_snapshots(p)
    assert p.js("$('pv-panel-snapshots').contains($('pv-bookmarks'))")
    p.click('details:has(> #pv-bookmarks) > summary')
    camera=p.js("v.getView()")
    p.click('#pv-bookmarks > button')
    p.wait("!!$('pv-bookmarks').querySelector('canvas')")
    p.click('#pv-bookmarks .pv-row button:nth-of-type(2)')
    p.js("document.querySelector('#pv-bookmarks input').value='Saved view 1';document.querySelector('#pv-bookmarks input').blur();true")
    p.wait("$('pv-bookmarks').textContent.includes('Saved view 1')")
    p.js("v.rotate(20,'y')")
    p.click('#pv-bookmarks .pv-row button')
    assert_camera(p,camera)
    p.click('#pv-bookmarks .pv-row button:last-child')
    assert p.js("!$('pv-bookmarks').querySelector('canvas')")
    show_tools(p)
    p.js("$('pv-chain').selectedIndex=2;$('pv-chain').dispatchEvent(new Event('change'));true")
    assert p.js("Array.from(seq.querySelectorAll('button:not([hidden])')).every(b=>atoms[b.ids[0]].chain==='B')")
    p.click('#sequence button:not([hidden])')
    assert p.js("chosen.size===4 && [...chosen].every(i=>atoms[i].chain==='B')")
    p.click('#pv-close-tools')
    for w,h in [(1024,768),(744,1000),(390,844),(320,640),(812,375),(1440,900)]:
        resize(p,w,h)
        assert p.js("$('input').clientWidth>60 && $('go').getBoundingClientRect().right<=innerWidth+1")
        p.wait("$('pv-extra-tools').hidden")
        if w<740:
            show_tools(p)
            p.click('#pv-close-tools')
        assert p.js("v.fullViewer && v.getCanvas()===originalCanvas && chosen.size===4")
    p.click('#pv-chat')
    assert p.js("$('log').getClientRects().length===1")
    assert not p.errors,p.errors
    print('PASS native State Tree, visibility, deletion, quick styles, illustration pixels, surface, bookmarks and six viewports')


if __name__=='__main__':
    with server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with browser() as page:
                page.call('Page.navigate',url='http://'+server.host+'/')
                exercise(page)
        finally:
            http.shutdown()
