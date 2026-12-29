"""Offline production-bundle checks. See browser_smoke.py for Chromium setup."""
import threading

from browser_smoke import QuietHandler, browser, server


def exercise(p):
    p.wait("window.bioCharts?.version && window.bioSequence?.tracks().length === 1 && !!document.querySelector('#bd-sequence svg rect[fill]')")
    p.js("choose([1],false,false)")
    p.wait("bioSequence.selection()[0]?.begin===1 && chosen.size===1")
    p.click('#bd-sequence svg rect[fill]')
    p.wait("chosen.size>1 && bioSequence.selection()[0]?.begin===1")
    assert p.js("[...chosen].every(i=>atoms[i].chain==='A')")
    p.click('#bd-sequence button')
    p.wait("bioSequence.tracks().length===2 && document.querySelectorAll('#bd-sequence svg').length===2")
    p.click('#bd-sequence svg text')
    p.wait("chosen.size>0 && bioSequence.selection().length===1")
    assert p.js("new Set([...chosen].map(i=>residueKey(atoms[i]))).size===1")
    p.click('#bd-sequence button')
    p.wait("bioSequence.tracks().length===1 && seq.clientHeight>0")
    p.js("workspace('GROMACS'); chart('time,temp\\n0,300\\n1,400\\n3,305','GROMACS','x.csv',false)")
    p.wait("!!document.querySelector('#curveBox .bd-trace svg')")
    p.click('#curveBox .bd-trace')
    p.wait("analysisDesk.context().curve.point?.value===400")
    p.js("$('geometryOpen').click();$('geomSeries').click();$('geoDemo').click()")
    p.wait("!$('geoPlot').hidden && !!$('geoChart').querySelector('svg')")
    x,y=p.js("(() => {const r=$('geoChart').getBoundingClientRect();return [r.left+60+(r.width-82)/2,r.top+28]})()")
    for kind in ('mousePressed','mouseReleased'):
        p.call('Input.dispatchMouseEvent',type=kind,x=x,y=y,button='left',clickCount=1)
    p.wait("frameNo===3 && $('geoChart').dataset.row==='4'")
    p.js("analysisDesk.jump(2)")
    p.wait("$('geoChart').dataset.row==='2'")
    p.js("""mdStudio.display({engine:'NAMD',title:'测试',atoms:2,timed:true,energy:true,thermal:true,target:300,
      rows:[[0,0,300,1,2,3],[1,1,301,2,3,5],[2,2,298,3,4,7]],coords:[0,0,0,1,2,0,0,0,0,1,2,1,0,0,0,1,2,2]})""")
    p.wait("$('mdTC').querySelector('svg') && !!$('mdEC').querySelector('svg')")
    p.click('#mdTC')
    p.wait("mdPlayer.index()===1 && $('mdEC').dataset.row==='2' && $('mdScene').dataset.frame==='1'")
    p.click('#mdPrev')
    p.wait("mdPlayer.index()===0 && $('mdTC').dataset.row==='1'")
    assert not p.errors,p.errors
    print('PASS Saguaro ↔ selection, ECharts ↔ uneven table, geometry, replay and Mol* frame')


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
