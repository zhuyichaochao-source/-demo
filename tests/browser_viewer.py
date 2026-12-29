"""Check the standalone web layout via Chromium, with no model credentials."""
import threading
from browser_smoke import QuietHandler, browser, server


def resize(p, width, height):
    p.call('Emulation.setDeviceMetricsOverride',width=width,height=height,deviceScaleFactor=1,mobile=False)
    p.wait('innerWidth===' + str(width) + ' && document.body.scrollWidth<=innerWidth')
    p.wait("v.getCanvas().clientWidth===$('view').clientWidth && $('view').clientHeight>0")


def exercise(p):
    p.wait("window.viewerLayout && atoms.length===327")
    resize(p,1440,900)
    assert p.js("!$('log').getClientRects().length && $('sequence').querySelectorAll('button').length===46")
    assert p.js("seq.querySelector('button').firstChild.nodeValue==='T'")
    width=p.js("viewWidth=()=>$('view').clientWidth;viewWidth()")
    p.click('#pv-tree')
    p.wait('viewWidth()>'+str(width))
    p.click('#pv-tree')
    p.click('#pv-fold')
    assert p.js("!$('rows').children[1].getClientRects().length")
    p.click('#pv-fold')
    p.click('#rows .obj:nth-child(2) button:last-child')
    assert p.js('hiddenAtoms.size===327')
    p.click('#rows .obj:nth-child(2) button:last-child')
    assert p.js('!hiddenAtoms.size')
    p.click('#sequence button')
    assert p.js('chosen.size===7')
    p.click('#swatches button[title="染成蓝色"]')
    assert p.js("dyes.size===7&&!chosen.size")
    p.click('#undoColor')
    assert p.js('!dyes.size')
    p.click('#styles button:nth-child(2)')
    assert p.js("mode===1 && $('pv-ribbon').parentElement.hidden")
    p.click('#pv-full')
    p.wait("viewWidth()===innerWidth && $('view').clientHeight===innerHeight")
    p.click('#pv-full')
    p.click('#pv-config')
    assert p.js("$('provider').getClientRects().length===1")
    p.click('#cloudOpen')
    p.wait("$('cloudPanel').open")
    p.click('#cloudClose')
    p.click('#pv-programs')
    assert p.js("$('linkCx').getClientRects().length===1")
    p.click('#launch')
    p.wait("$('mdStudio').open")
    p.click('#mdClose')
    p.js("model.selectedIndex=1;model.dispatchEvent(new Event('change'));true")
    p.wait("$('pv-chain').options.length===3")
    p.js("$('pv-chain').selectedIndex=2;$('pv-chain').dispatchEvent(new Event('change'));true")
    assert p.js("Array.from(seq.querySelectorAll('button:not([hidden])')).every(b=>atoms[b.ids[0]].chain==='B')")
    p.click('#sequence button:not([hidden])')
    assert p.js("chosen.size===4 && [...chosen].every(i=>atoms[i].chain==='B')")
    for w,h in [(1024,768),(744,1000),(390,844),(320,640),(812,375),(1440,900)]:
        resize(p,w,h)
        assert p.js("$('input').clientWidth>60 && $('go').getBoundingClientRect().right<=innerWidth+1")
        if w<740:
            p.wait("document.querySelector('aside').hidden")
            p.click('#pv-tools')
            p.wait("$('styles').getClientRects().length===1")
            p.click('#pv-close-tools')
    p.click('#pv-chat')
    assert p.js("$('log').getClientRects().length===1")
    assert not p.errors,p.errors
    print('PASS web structure tree, sequence filtering, visibility, styles, undo, panels, focus and six viewports')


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
