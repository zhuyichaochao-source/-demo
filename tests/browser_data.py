"""BioDesk 2.1.0 local data UI with real Gemmi, MDAnalysis and DuckDB."""
import base64
import csv
import io
import json
import os
from pathlib import Path
import threading

from browser_smoke import QuietHandler, browser, server
from test_desk_data import CIF


def exercise_model_join_pages(p,exported):
    # Use the same uploaded files as the UI, following the model's six-row
    # receipts independently of the forty-row grid and full CSV export.
    query="""bioData.join(new Map(bioFlow.tables().map(f=>[f.name,f])),
        ['long.csv','time_ps','=value','supply.csv','time_ps','Voltage (V)','all']"""
    rows=[]
    offset=0
    for start in range(0,45,6):
        assert offset==start
        receipt=p.js(query+(')' if not start else f',{offset})'))
        assert receipt['ok'],receipt
        result=receipt['result']
        assert (result['offset'],result['count'],result['matched'])==(start,45,1),result
        assert len(result['rows'])==min(6,45-start),result
        rows.extend(result['rows'])
        offset=result['next_offset']
        assert result['truncated']==(len(rows)<45)
        assert offset==(len(rows) if result['truncated'] else None)
    assert rows==[[float(x) if x else None for x in row] for row in exported[1:]]
    print('PASS model join, seven six-row pages and final three rows match the full CSV')


def exercise_tables(p):
    def upload(files):
        paths=[]
        for name,contents in files.items():
            file=p.profile/name
            file.write_text(contents,encoding='utf-8')
            paths.append(str(file))
        root=p.call('DOM.getDocument')['root']['nodeId']
        node=p.call('DOM.querySelector',nodeId=root,selector='#dataDesk input[accept^=".csv"]')['nodeId']
        p.call('DOM.setFileInputFiles',nodeId=node,files=paths)

    def choose(selector,index,value):
        p.js("""(()=>{const selector=document.querySelectorAll(%s)[%s]
          selector.value=%s
          if(selector.selectedIndex<0)throw Error('Option missing')
          selector.dispatchEvent(new Event('change',{bubbles:true}))})()"""%
             (json.dumps(selector),index,json.dumps(value)))

    def download(selector,name):
        p.js("window.dataDownload=null")
        p.click(selector)
        p.wait("window.dataDownload?.name==="+json.dumps(name))
        raw=p.js("dataDownload.blob.text()")
        return list(csv.reader(io.StringIO(raw.lstrip('\ufeff'))))

    p.wait("window.bioData && window.bioFlow?.enabled && atoms.length===327")
    p.js("""const urls=new Map(),originalURL=URL.createObjectURL.bind(URL)
      URL.createObjectURL=blob=>{const url=originalURL(blob);urls.set(url,blob);return url}
      window.addEventListener('click',event=>{
        const a=event.target
        if(a.matches('a[download]')){
          event.preventDefault()
          window.dataDownload={name:a.download,blob:urls.get(a.href)}
        }
      },true)
      window.metrics=()=>[...document.querySelectorAll('#dataSingle .dataStats strong')].map(x=>+x.textContent)
      window.resultRows=()=>[...document.querySelectorAll('#dataJoined tbody tr')].map(r=>[...r.cells].map(c=>c.textContent))
      true""")
    p.click('#bd-data')
    p.wait("$('dataDesk').open && !!document.querySelector('#dataDesk .dataHint')")
    upload({'readings.csv':'Time (ns),Temperature (K),Power (W)\n0,294,120\n0.5,298,150\n\n1,302,-5\n1.5,302,180\n2,299,165\n2.5,293,100\n'})
    p.wait("!!$('dataSingle') && !$('dataSingle').hidden && metrics().length===4")
    assert p.js('metrics()')==[6,293,302,298]
    assert p.js("document.querySelector('[aria-controls=dataJoined]').disabled")
    assert p.js("document.querySelector('#dataSingle tr:nth-child(3) td').textContent")== '5'
    if os.environ.get('BIO_TEST_SCREENSHOTS'):
        p.js("v.ready()")
        image=p.call('Page.captureScreenshot',format='png',fromSurface=True)['data']
        (Path(os.environ['BIO_TEST_SCREENSHOTS'])/'BioDesk-Data.png').write_bytes(base64.b64decode(image))
    choose('.dataColumns select',1,'Power (W)')
    assert p.js('metrics()')[0:3]==[6,-5,180]
    copied=download('#dataExport','BioDesk-table.csv')
    assert copied[0]==['Source line','Time (ns)','Temperature (K)','Power (W)']
    assert len(copied)==7 and copied[3]==['5','1','302','-5']
    upload({'supply.csv':'time_ps,Voltage (V)\n2500,3.3\n1000,3.2\n0,3.1\n','invalid.csv':'malformed'})
    p.wait("!$('dataJoined').hidden && $('dataDesk').innerText.includes('invalid.csv')")
    assert p.js("$('dataExportJoined').disabled")
    p.click('#dataQuery')
    p.wait("resultRows().length===6")
    assert p.js("resultRows()[2]")==['1000','302','3.2','5','3']
    choose('#dataJoined .dataRow select',0,'max')
    assert p.js("$('dataExportJoined').disabled && !resultRows().length")
    p.click('#dataQuery')
    p.wait("resultRows().length===2")
    assert p.js("resultRows()[1]")==['1500','302','—','6','—']
    joined=download('#dataExportJoined','BioDesk-join.csv')
    assert joined[0][:3]==['Key (ps)','Left Temperature (K)','Right Voltage (V)'],joined
    assert joined[1:]==[['1000','302','3.2','5','3'],['1500','302','','6','']]
    choose('#dataJoined .dataRow select',0,'min')
    p.click('#dataQuery')
    p.wait("resultRows().length===1")
    assert p.js("resultRows()[0]")==['2500','293','3.3','8','2']
    choose('.dataJoin select',4,'Voltage (V)')
    p.click('#dataQuery')
    p.wait("!$('dataQuery').disabled && !!$('dataJoined').querySelector('.dataNotice').textContent")
    assert p.js("$('dataExportJoined').disabled && !resultRows().length")
    upload({'long.csv':'time_ps,=value\n'+''.join(f'{i},{i-12}\n' for i in range(45))})
    p.wait("!!document.querySelector('#dataSingle option[value=\"long.csv\"]')")
    p.click('[aria-controls=dataSingle]')
    choose('.dataColumns select',0,'long.csv')
    assert p.js('metrics()')==[45,-12,32,10]
    p.click('#dataSingle .dataPager button:last-child')
    assert p.js("$('dataSingle').querySelectorAll('tbody tr').length") == 5
    copied=download('#dataExport','BioDesk-table.csv')
    assert len(copied)==46 and copied[0][2]=="'=value" and copied[1][2]=='-12'
    p.click('[aria-controls=dataJoined]')
    choose('.dataJoin select',0,'long.csv')
    p.click('#dataQuery')
    p.wait("resultRows().length===40")
    p.click('#dataJoined .dataPager button:last-child')
    p.wait("resultRows().length===5")
    joined=download('#dataExportJoined','BioDesk-join.csv')
    assert len(joined)==46 and joined[-1]==['44','32','','46','']
    exercise_model_join_pages(p,joined)
    p.click('#dataJoined .dataPager button:first-child')
    p.wait("resultRows().length===40")
    p.click('#dataDesk .dataClose')
    p.click('#bd-data')
    p.wait("!!$('dataDesk')?.open && document.querySelector('.dataColumns select')?.length===3")
    assert not p.errors,p.errors
    print('PASS table uploads, mixed errors, statistics, exact joins, ties, missing rows, pagination and safe CSV')
    p.call('Page.reload')
    p.wait("window.bioData && !window.metrics && atoms.length===327")


def exercise(p):
    exercise_tables(p)
    p.wait("window.bioData && window.mdStudio && atoms.length===327")
    p.js("bioData.importFiles([new File([" + json.dumps(CIF) + "],'demo.cif')])")
    assert p.js("formats[idx]==='cif' && atoms[0].site.id==='81' && atoms[1].site.alt==='B' && atoms[0].chain==='CHAIN_LONG'")
    p.js("bioGeometry.perform(new Map(),'pymol',{tool:'translate',args:['all',2,0,0,'current']});true")
    assert p.js("(async()=>{const copy=await bioData.parse(await bioData.exportCif());return copy.records[0].at(-3)===2.123456&&copy.records[0][0]==='81'})()")
    p.click('#bd-data')
    p.wait("$('dataDesk').open && $('dataDesk').textContent.includes('CHAIN_LONG')")
    p.js("""window.pickers=[];window.exportsSeen=[]
    window.addEventListener('click', e=>{
        if(e.target.matches('input[type=file]')){e.preventDefault();pickers.push(e.target.accept)}
        if(e.target.matches('a[download]')){e.preventDefault();exportsSeen.push(e.target.download)}
    },true);true""")
    p.js("""[...document.querySelectorAll('#dataDesk > .dataRow:nth-child(2) button')].forEach(b=>b.click());true""")
    assert p.js("pickers.map(s=>s.split(',')[0])")==['.cif','.dcd','.csv']
    p.js("""[...$('dataDesk').querySelectorAll('button')].find(b=>b.textContent.includes('导出 mmCIF')).click();true""")
    p.wait("exportsSeen.includes('BioDesk-coordinates.cif')")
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
    # First use imports MDAnalysis and its native dependencies in the HTTP
    # worker. Await the import itself so a slow start cannot outlive the UI wait.
    timeout=p.socket.gettimeout()
    try:
        p.socket.settimeout(60)
        p.js("""(async()=>{
            const rows=Array.from({length:246},(_,i)=>[i,i,null,null,null,null])
            const coords=new Float32Array(rows.flatMap((_,i)=>[.2,0,0,9.8,0,0]))
            const dcd=mdFiles.toDCD({title:'test',atoms:2,rows,coords,cell:10})
            await mdStudio.importFiles([new File([dcd],'test.dcd')])
        })()""")
    finally:
        p.socket.settimeout(timeout)
    assert p.js("bioData.canMeasure() && mdPlayer.context().total===246"), p.js("$('mdNotice').textContent")
    p.js("window.segment=()=>document.querySelector('#dataWindow .dataRow');true")
    assert p.js("segment().querySelector('button').disabled")
    p.click('#dataWindow .dataRow button:nth-of-type(2)')
    p.wait('mdPlayer.current().window.first===121')
    p.click('#dataWindow .dataRow button:first-of-type')
    p.wait('mdPlayer.current().window.first===1')
    p.js("segment().querySelector('input').value=245;segment().querySelector('input').dispatchEvent(new Event('input'));true")
    p.click('#dataWindow .dataRow button:nth-of-type(3)')
    p.wait("mdPlayer.context().frame===245 && mdPlayer.current().window.first===241")
    assert p.js("segment().querySelectorAll('button')[1].disabled")
    p.click('#dataWindow .dataRow:nth-child(2) button')
    p.wait("$('dataPbcResult').textContent.includes('0.4 Å')")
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
