"""Two copies of the same local file, named independently in the real UI."""
import base64
import json
import os
from pathlib import Path
import threading
from unittest.mock import patch

from browser_smoke import QuietHandler, browser, server
from test_workflow import scripted


def exercise(page):
    page.socket.settimeout(70)
    page.call('Page.navigate',url='http://'+server.host+'/')
    page.wait('window.bioFlow?.enabled && v.fullViewer && v.count===327')
    page.js('v.ready()')
    page.js("""window.root=$('pv-native').shadowRoot
    window.qs=s=>root.querySelector(s)
    window.rows=()=>v.referenceState().structures
    window.pick=id=>{
      const s=qs('#bd-display-target')
      s.value=id
      s.dispatchEvent(new Event('change',{bubbles:true}))
    }
    provider.value='local';provider.dispatchEvent(new Event('change'));true""")
    page.wait("selectedModel()==='test' && !!qs('#bd-rename')")
    def shot(name):
        if not os.environ.get('BIO_TEST_SCREENSHOTS'):return
        data=page.call('Page.captureScreenshot',format='png',fromSurface=True)
        (Path(os.environ['BIO_TEST_SCREENSHOTS'])/(name+'.png')).write_bytes(base64.b64decode(data['data']))
    def rename(name,error=''):
        page.js("qs('#bd-rename').click();true")
        page.wait("root.activeElement?.id==='bd-structure-name'")
        page.call('Input.insertText',text=name)
        assert page.js("qs('#bd-structure-name').value")==name
        page.js("qs('.bd-name-save').click();true")
        if error:
            page.wait("qs('.bd-edit-name [role=alert]')?.textContent.includes("+json.dumps(error)+")")
            page.js("qs('.bd-edit-name button[type=button]').click();true")
        page.wait("!!qs('#bd-rename')")
    rename('游离态')
    assert page.js("rows()[0].name==='游离态' && v.captureState().display.inputName==='游离态'")
    if page.js("!!document.querySelector('.pv-expanded')"):page.click('#pv-chat')
    page.click('#pv-compare')
    page.js("$('pv-accession').value='1crn';true")
    page.click('.pv-reference button')
    page.wait("!$('pv-folder').disabled && qs('#bd-display-target').value==='ref1'")
    page.click('#pv-compare')
    rename('游离态','同名')
    rename('all','保留')
    rename('结合态')
    page.wait("""[qs('#bd-display-target'), $('pv-tools-target'), $('pv-structure-target')].every(
        s=>s.options[0].text==='游离态'&&s.options[1].text==='结合态'&&s.options[2].text==='全部结构（2）')""")
    page.wait("['游离态','结合态'].every(n=>Array.from(root.querySelectorAll('.msp-btn-tree-label span')).some(el=>el.textContent===n))")
    assert page.js("v.captureState().snapshot.bioDeskNames.map(pair=>pair[1])")==['游离态','结合态']
    page.click('#pv-language')
    page.wait("qs('#bd-rename').textContent==='Rename'")
    assert page.js("qs('#bd-display-target').options[1].text==='结合态'")
    page.click('#pv-language')
    page.wait("qs('#bd-rename').textContent==='改名'")
    page.js("pick('main');true")
    print('PASS editing, reserved names, duplicate files, menus and languages',flush=True)
    initial=page.js('rows()')
    for request,check in [
        ('把结合态改成管状丝带',"rows()[1].type==='tube'"),
        ('把结合态变成橙色',"rows()[1].color==='orange'"),
        ('只给结合态开动态效果',"rows()[1].animation==='dynamics'"),
    ]:
        page.submit(request)
        turn=page.js('bioFlow.turns().at(-1)')
        assert turn['status']=='answer' and len(turn['receipts'])==1,turn
        receipt=turn['receipts'][0]
        assert receipt['ok'] and receipt['verification']['target']=='ref1',receipt
        assert page.js(check) and page.js('rows()[0]')==initial[0]
    page.js("pick('ref1');true")
    page.wait("qs('#bd-display-target').value==='ref1'")
    shot('BioDesk-Named-Structures')
    page.js("qs('#bd-rename').click();true")
    page.wait("!!qs('.bd-name-origin button')")
    shot('BioDesk-Rename-Structure')
    page.js("qs('.bd-name-origin button').click();true")
    page.wait("rows()[1].name==='结构 2'")
    assert page.js("rows()[0].name==='游离态' && rows()[1].animation==='dynamics'")
    assert not page.errors,page.errors
    print('PASS a name sent to the model resolves to the other visible structure, reset keeps motion',flush=True)


if __name__=='__main__':
    commands={'把结合态改成管状丝带':('structure_style','tube'),'把结合态变成橙色':('structure_color','orange'),
              '只给结合态开动态效果':('structure_animation','dynamics')}
    decide=None
    def complete(data,messages,**kwargs):
        global decide
        payload=json.loads(messages[-1]['content'])
        if 'request' in payload:
            viewer=payload['workspace']['viewer']
            assert viewer['active_target']=='main'
            assert [s['name'] for s in viewer['structures']]==['游离态','结合态']
            tool,value=commands[payload['request']]
            decide=scripted(('workspace',tool,'结合态',value))
        return {'choices':[{'message':{'content':json.dumps(decide(messages))}}]}
    with server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.dict(os.environ,BIODESK_TOOL_MODE='json'),patch.object(server,'complete',complete), \
                 patch.object(server,'catalog',return_value={'models':['test'],'preferred':'test'}),browser() as page:
                exercise(page)
        finally:
            http.shutdown()
