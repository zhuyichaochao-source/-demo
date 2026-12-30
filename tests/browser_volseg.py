"""Exercise the native left-panel action with no access to a VolSeg server."""
import base64
import os
from pathlib import Path
import threading
import time
from unittest.mock import patch

from browser_smoke import QuietHandler, browser, server


def exercise(p):
    def shot(name):
        if os.environ.get('BIO_TEST_SCREENSHOTS'):
            time.sleep(.45)
            target = Path(os.environ['BIO_TEST_SCREENSHOTS']) / (name + '.png')
            target.write_bytes(base64.b64decode(p.call('Page.captureScreenshot', format='png')['data']))

    p.socket.settimeout(60)
    p.call('Page.addScriptToEvaluateOnNewDocument', source="""
        const fetchResource=window.fetch
        window.remote=[]
        window.fetch=async(url,...args)=>{
          if (/^https?:/.test(new URL(url,location).protocol) && new URL(url,location).origin!==location.origin) {
            remote.push(String(url))
            throw Error('Offline test')
          }
          return fetchResource(url,...args)
        }
    """)
    p.call('Page.navigate',url='http://'+server.host+'/?panel=volseg')
    p.wait("window.bioFlow?.enabled && v.fullViewer && v.count===327")
    p.js("""window.root=$('pv-native').shadowRoot
        window.left=()=>root.querySelector('.msp-layout-left')
        window.right=()=>root.querySelector('.msp-layout-right')
        window.button=(node,name)=>[...node.querySelectorAll('button')].find(b=>b.textContent.trim()===name)
        window.form=()=>[...left().querySelectorAll('.msp-transform-wrapper')].find(el=>el.textContent.includes('EMD-1832'))
        v.ready()""")
    p.wait("form()?.innerText.includes('离线示例')")
    assert p.js("button(form(),'加载体数据与分割') && button(form(),'应用')!=null")
    shot('BioDesk-Volseg-Menu')
    p.click('#pv-language')
    p.wait("button(form(),'Load Volume & Segmentation')!=null")
    p.js("button(form(),'EMD-1832 · Offline').click()")
    p.wait("['EMDB','EMPIAR','IDR'].every(name=>!!button(left(),name))")
    p.js("button(left(),'EMDB').click()")
    p.wait("[...left().querySelectorAll('input')].some(i=>i.value==='https://molstarvolseg.ncbr.muni.cz/v2')")
    p.js("""const volForm=button(left(),'Load Volume & Segmentation').closest('.msp-transform-wrapper')
        button(volForm,'EMDB').click()""")
    p.wait("!!button(left(),'EMD-1832 · Offline')")
    p.js("button(left(),'EMD-1832 · Offline').click()")
    p.click('#pv-language')
    p.wait("form()?.innerText.includes('离线示例')")
    p.js("button(form(),'应用').click()")
    p.wait("left().innerText.includes('emd-1832') && left().innerText.includes('分割') && left().innerText.includes('体数据')")
    p.wait("right().innerText.includes('分割数据') && right().innerText.includes('MCM7')")
    p.js("""window.seg=()=>[...right().querySelectorAll('button')].filter(b=>b.textContent.includes('MCM2'))[0]
        window.eye=()=>seg().nextElementSibling
        seg().scrollIntoView({block:'center'})
        true""")
    p.wait("root.querySelector('.msp-layout-bottom')?.innerText.includes('Created Segment in')")
    time.sleep(.8)
    shot('BioDesk-Volseg')
    p.js('window.openEye=eye().innerHTML')
    p.js("eye().click()")
    p.wait("eye().innerHTML!==openEye")
    p.js("eye().click()")
    p.wait("eye().innerHTML===openEye")
    p.js("seg().click()")
    p.wait("right().innerText.includes('P49735')")
    assert p.js("remote.every(url=>url.includes('/list_entries/')) && idx===0 && v.count===327")
    p.js("$('pv-native').dispatchEvent(new Event('biodesk-volseg'))")
    p.wait("form()?.innerText.includes('离线示例')")
    p.click('#desktopApps')
    p.wait("$('connections').open")
    assert p.js("!$('syncViews') && !$('cxSync') && !$('applySync') && !$('stopSync') && !document.querySelector('#peers input') && !links.enabled && !links.participates && ['projectMol','projectVmd','projectCx'].every(id=>$(id).getClientRects().length)")
    shot('BioDesk-Integrations-ZH')
    p.click('#closeConnections')
    assert not p.errors, p.errors
    print('PASS VolSeg native launcher, language, source options, offline density, segmentation, hide/show and annotation.')


if __name__ == '__main__':
    with server.ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler) as http:
        server.host = server.workbench.HOST = f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.object(server,'catalog',return_value={'models':['test'],'preferred':'test'}), browser() as page:
                exercise(page)
        finally:
            http.shutdown()
