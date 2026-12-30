"""Hold the renderer and layout bundles separately, checking visible frames at startup."""
import threading
from unittest.mock import patch
from browser_smoke import QuietHandler, browser, server


class Delayed(QuietHandler):
    gates = {url: threading.Event() for url in ('/mol_engine.js','/viewer_layout.js')}

    def do_GET(self):
        if self.path in self.gates:
            self.gates[self.path].wait(35)
        return super().do_GET()


def check(page):
    page.socket.settimeout(60)
    page.call('Page.addScriptToEvaluateOnNewDocument',source="""
      ;(()=>{
      const localFetch=window.fetch
      window.fetch=(url,...args)=>new URL(url,location).origin===location.origin || String(url).startsWith('data:')
        ?localFetch(url,...args):Promise.reject(Error('Offline fixture'))
      window.flash={frames:0,waiting:0,invalid:0}
      function frame(){
        const body=document.body, main=document.querySelector('main')
        if(body&&main){
          const visible=el=>el&&el.getClientRects().length&&getComputedStyle(el).visibility==='visible'&&+getComputedStyle(el).opacity>0
          const ready=!!document.querySelector('.pv-native-bar')&&!!document.getElementById('pv-native')?.shadowRoot?.querySelector('canvas')
          flash.frames++
          if(visible(document.querySelector('header'))||
             (!ready&&visible(main))||getComputedStyle(body).backgroundColor==='rgb(16, 17, 26)')flash.invalid++
          if(visible(document.getElementById('bd-start')))flash.waiting++
        }
        requestAnimationFrame(frame)
      }
      requestAnimationFrame(frame)
      })()
    """)
    page.call('Page.navigate',url='http://'+server.host+'/')
    page.wait("window.flash?.waiting>1")
    assert page.js("document.querySelector('header').hidden && getComputedStyle(document.querySelector('main')).visibility==='hidden'")
    Delayed.gates['/mol_engine.js'].set()
    page.wait("!!window.bioData && window.flash.waiting>2")
    assert page.js("!!document.getElementById('bd-start')&&!window.viewerLayout")
    Delayed.gates['/viewer_layout.js'].set()
    for stage in ('cold start','reload'):
        page.wait("window.viewerLayout && !document.querySelector('#bd-start') && v.fullViewer && v.count===327")
        page.js('v.ready()')
        page.wait("flash.frames>flash.waiting && getComputedStyle(document.querySelector('main')).visibility==='visible'")
        assert page.js("$('pv-native').shadowRoot.contains(v.getCanvas()) && v.getCanvas().clientWidth>0 && $('save').getClientRects().length")
        assert page.js('flash.invalid===0'),page.js('flash')
        assert not page.errors,page.errors
        print('PASS',stage,page.js('flash'),flush=True)
        if stage=='cold start':
            page.js("window.wasLoaded=true")
            page.call('Page.reload',ignoreCache=True)
            page.wait("!!window.flash&&!window.wasLoaded")
    page.click('#bd-data')
    page.wait("$('dataDesk').open")
    print('PASS interactive toolbar',flush=True)


if __name__=='__main__':
    with server.ThreadingHTTPServer(('127.0.0.1',0),Delayed) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.object(server,'catalog',return_value={'models':['test']}),browser() as page:
                check(page)
        finally:
            for gate in Delayed.gates.values():
                gate.set()
            http.shutdown()
