"""BioDesk 2.0 local data UI with real Gemmi, MDAnalysis and DuckDB."""
import json
import threading

from browser_smoke import QuietHandler, browser, server
from test_desk_data import CIF


def exercise(p):
    p.wait("window.bioData && window.mdStudio && atoms.length===327")
    p.js("bioData.importFiles([new File([" + json.dumps(CIF) + "],'demo.cif')])")
    assert p.js("formats[idx]==='cif' && atoms[0].site.id==='81' && atoms[1].site.alt==='B' && atoms[0].chain==='CHAIN_LONG'")
    p.js("bioGeometry.perform(new Map(),'pymol',{tool:'translate',args:['all',2,0,0,'current']});true")
    assert p.js("(async()=>{const copy=await bioData.parse(await bioData.exportCif());return copy.records[0].at(-3)===2.123456&&copy.records[0][0]==='81'})()")
    p.js("bioData.open();true")
    p.wait("$('dataDesk').open && $('dataDesk').textContent.includes('CHAIN_LONG')")
    p.click('#dataDesk .dataClose')
    p.js("""bioFlow.include('input.log','ETITLE: TS TEMP\\n\\nENERGY: 5 300\\nENERGY: 9 324')
             bioFlow.include('report.xvg','# step density\\n5 1.05\\n9 0.98')
             bioData.open();true""")
    p.wait("$('dataDesk').querySelectorAll('.dataJoin select').length===6")
    p.js("""[...$('dataDesk').querySelectorAll('button')].find(b=>b.textContent==='查询').click();true""")
    p.wait("$('dataDesk').textContent.includes('2 / 2 条匹配')")
    p.click('#dataDesk .dataClose')
    result=p.js("bioData.join(new Map(bioFlow.tables().map(f=>[f.name,f])),['input.log','TS','TEMP','report.xvg','step','density','max'])")
    assert result['result']['rows']==[[9,324,.98,4,3]],result
    # Generate a 246-frame DCD with a 10 Å box, so two seeks leave the initial
    # window. Use original bytes and a real HTTP transfer to exercise the reader.
    p.js("""window.dataImport=(async()=>{
        const rows=Array.from({length:246},(_,i)=>[i,i,null,null,null,null])
        const coords=new Float32Array(rows.flatMap((_,i)=>[.2,0,0,9.8,0,0]))
        const dcd=mdFiles.toDCD({title:'test',atoms:2,rows,coords,cell:10})
        await mdStudio.importFiles([new File([dcd],'test.dcd')])
    })();true""")
    p.wait("bioData.canMeasure() && mdPlayer.context().total===246")
    p.js('bioData.seek(245)')
    assert p.js("mdPlayer.context().frame===245 && mdPlayer.current().window.first===241")
    p.wait("window.bioTrajectoryRenderer?.engine==='Mol*' && bioTrajectoryRenderer.frame===4")
    assert p.js("(async()=>{await bioTrajectoryRenderer.ready();return $('mdScene').dataset.frame==='4' && !document.querySelector('[data-render-error]')})()")
    result=p.js("bioData.distance([1,2,'pbc'])")
    assert abs(result['result']['distance']-.4)<1e-4,result
    p.js("bioData.seek(120)")
    p.js("mdPlayer.play()")
    p.wait("mdPlayer.context().frame>120")
    p.js("mdPlayer.pause();true")
    p.wait("bioTrajectoryRenderer.frame===mdPlayer.index()")
    p.js("bioData.release(mdPlayer.current());true")
    assert not p.errors,p.errors
    print('PASS mmCIF load, numeric joins, physical source lines, DCD chunk playback, seek, PBC')


if __name__ == '__main__':
    with server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with browser() as page:
                page.call('Page.navigate',url='http://'+server.host+'/')
                exercise(page)
        finally:
            http.shutdown()
