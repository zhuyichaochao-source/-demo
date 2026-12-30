"""Route scripted workspace actions to live UI panels, without remote requests."""
import json
import os
import threading
from unittest.mock import patch

from browser_smoke import QuietHandler, browser, server
from test_workflow import scripted
from web_commands import WEB_PANELS

# All public panel names must have a browser test, including the native Mol* tabs.
CLOSE = {
    'viewer_home':None,'state_tree':None,'viewer_snapshots':None,'viewer_settings':None,
    'viewer_help':None,'volseg':None,'tools':'#pv-close-tools','snapshots':'#pv-snapshots',
    'reference':'#pv-compare','data':'#dataDesk .dataClose','geometry':'#geomClose',
    'trajectory':'#geomClose','connections':'#closeConnections','apps':'#mdClose',
    'simulation':'#mdClose','replay':'#mdClose','history':'#historyClose',
    'activity':'#historyClose','examples':'#sampleClose','search_results':'#blastReport button:last-of-type'
}

def model_stub():
    decide=None
    def complete(data,messages,**kwargs):
        nonlocal decide
        last=json.loads(messages[-1]['content'])
        if 'request' in last:
            panel=last['request'].split()[-1]
            assert panel in WEB_PANELS
            decide=scripted(('workspace','panel',panel))
        return {'choices':[{'message':{'content':json.dumps(decide(messages))}}]}
    return complete


def exercise(p):
    assert WEB_PANELS.keys()==CLOSE.keys()
    p.call('Page.addScriptToEvaluateOnNewDocument',source="""
        const localFetch=window.fetch
        window.fetch=async(url,...args)=>{
          const u=new URL(url,location)
          if(/^https?:/.test(u.protocol)&&u.origin!==location.origin)throw Error('Offline fixture')
          return localFetch(url,...args)
        }
    """)
    p.call('Page.navigate',url='http://'+server.host+'/')
    p.wait("window.bioFlow?.enabled && v.fullViewer && v.count===327")
    p.js("v.ready()")
    p.js("provider.value='local';provider.dispatchEvent(new Event('change'));true")
    p.wait("selectedModel()==='test'")
    for panel,close in CLOSE.items():
        if panel=='search_results':
            p.js("bioBlast.remember({summary:{query:'fixture',length:1,evalueLimit:1,limit:1,distinctGroups:0},hits:[]})")
        p.submit('打开面板 '+panel)
        turn=p.js('bioFlow.turns().at(-1)')
        assert turn['status']=='answer' and len(turn['receipts'])==1,turn
        receipt=turn['receipts'][0]
        assert receipt['ok'] and receipt['call']==dict(tool='panel',args=[panel]),receipt
        assert receipt['verification']==dict(check='panel',panel=panel),receipt
        if panel=='state_tree':
            p.wait("$('pv-native').shadowRoot.querySelectorAll('.msp-tree-row').length>0")
        if panel=='viewer_help':
            p.js("""window.helpPanel=$('pv-native').shadowRoot.querySelector('.msp-layout-left')
                helpPanel.querySelectorAll('.msp-control-group-header button').forEach(b=>b.click())
                true""")
            p.wait("helpPanel.innerText.includes('鼠标中键') && helpPanel.innerText.includes('锁定鼠标指针')")
            chinese=p.js("helpPanel.innerText")
            assert not p.js("/[a-z]{2,}/i.test(helpPanel.innerText.replace(/Ctrl|Shift|PNG/g,''))")
            p.click('#pv-language')
            p.wait("helpPanel.innerText.includes('middle mouse button') && !/[一-鿿]/.test(helpPanel.innerText)")
            p.click('#pv-language')
            p.wait("helpPanel.innerText==="+json.dumps(chinese))
        if panel=='volseg':
            p.wait("$('pv-native').shadowRoot.querySelector('.msp-layout-left').innerText.includes('EMD-1832')")
        if close:
            p.click(close)
            p.wait("!document.querySelector('dialog[open]')")
        assert not p.errors,p.errors
        print('PASS',panel,flush=True)

if __name__=='__main__':
    with server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.dict(os.environ,BIODESK_TOOL_MODE='json'), \
                 patch.object(server,'complete',model_stub()), \
                 patch.object(server,'catalog',return_value={'models':['test'],'preferred':'test'}), browser() as page:
                exercise(page)
        finally:
            http.shutdown()
