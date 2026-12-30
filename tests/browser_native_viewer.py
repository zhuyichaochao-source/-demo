"""Full Mol* UI on Chromium, using local ChimeraX, 1CRN and scripted model replies.

BIO_TEST_SCREENSHOTS may point to an existing scratch folder. The test never
sends a sequence or project data to a remote service.
"""
import base64
import json
import os
from pathlib import Path
import threading
import time
from unittest.mock import patch

from browser_smoke import QuietHandler, browser, server
from test_workflow import scripted


# Each scripted action has a separate expected representation and lighting.
# Start from the plain ChimeraX surface restored by the UI exercise below.
STYLE_CASES = (
    # Request, web action, resulting style, Mol* representation, outline, mesh
    ('切换到普通分子表面', '表面', '表面', 'molecular-surface', False, None),
    ('切换到球棍模型', '球棍', '球棍', 'ball-and-stick', False, None),
    ('切换到丝带', '丝带', '丝带', 'cartoon', False, None),
    ('切换到空间填充', '空间填充', '空间填充', 'spacefill', False, None),
    ('切换到线框', '线框', '线框', 'line', False, None),
    ('给当前线框加上插画描边', '插画描边', '线框', 'line', True, None),
    ('恢复标准光照', '标准光照', '线框', 'line', False, None),
    ('用带插画描边的空间填充', '空间填充插画描边', '空间填充', 'spacefill', True, None),
    ('切换到 ChimeraX 表面', 'ChimeraX 表面', 'ChimeraX 表面', 'chimerax-surface', False, 'plain'),
    ('切换到静电势着色', '静电势着色', '静电势着色', 'chimerax-surface', False, 'esp'),
    ('切回普通表面并加上插画描边', '插画描边', '表面', 'molecular-surface', True, None),
    ('保留表面，切回标准光照', '标准光照', '表面', 'molecular-surface', False, None),
    ('再切回静电势着色', '静电势着色', '静电势着色', 'chimerax-surface', False, 'esp'),
)


def model_stub(requests):
    actions = {text: action for text, action, *_ in STYLE_CASES}
    decide = None

    def complete(data, messages, **kwargs):
        nonlocal decide
        last = json.loads(messages[-1]['content'])
        if 'request' in last:
            query = last['request']
            requests.append((query, last['workspace']['viewer']['main_type']))
            decide = scripted(('pymol', 'view', actions[query]))
        return {'choices': [{'message': {'content': json.dumps(decide(messages))}}]}
    return complete


def exercise_styles(p, requests):
    for i, (text, action, style, kind, outline, mesh) in enumerate(STYLE_CASES, 1):
        previous = p.js('v.treeStatus().mainType')
        p.submit(text)
        assert len(requests) == i and requests[-1] == (text, previous), (text, requests)
        turn = p.js('bioFlow.turns().at(-1)')
        assert turn['query'] == text and turn['status'] == 'answer', turn
        assert len(turn['receipts']) == 1, turn
        receipt = turn['receipts'][0]
        assert receipt['ok'] and receipt['backend'] == 'pymol', receipt
        assert receipt['call'] == {'tool': 'view', 'args': [action]}, receipt
        assert receipt['executor']['surface'] == 'web', receipt
        result = receipt['result']
        lighting = '插画描边' if outline else '标准光照'
        assert (result['action'], result['style'], result['lighting']) == (action, style, lighting), receipt
        assert result['illustrative'] is outline, receipt
        assert result['main_type']==kind and result['outline'] is outline, receipt
        assert receipt['verification']=={'check':'molstar','main_type':kind,'outline':outline}, receipt
        p.js('v.ready()')
        state = p.js("""(() => {
            const {visible, mainType, outline} = v.treeStatus()
            return {visible, mainType, outline, mesh: v.appearance.cxSurface ?? null}
        })()""")
        assert state['visible'] and state['mainType'] == kind, (text, state)
        assert state['outline'] is outline and state['mesh'] == mesh, (text, state)
        print(f'PASS {i:02d} {action} → {style} · {lighting}', flush=True)


def exercise(p, requests):
    def shot(name):
        if os.environ.get('BIO_TEST_SCREENSHOTS'):
            time.sleep(.36)
            target = Path(os.environ['BIO_TEST_SCREENSHOTS']) / (name + '.png')
            target.write_bytes(base64.b64decode(p.call('Page.captureScreenshot', format='png')['data']))

    def check(mode):
        p.js('v.ready()')
        assert p.js("v.appearance.cxSurface===%s && v.treeStatus().type==='chimerax-surface'" % json.dumps(mode))

    p.socket.settimeout(85)
    p.call('Page.addScriptToEvaluateOnNewDocument', source="""
        const originalFetch = window.fetch
        window.submissions=0
        window.fetch=async (url,params={})=>{
          if (String(url).startsWith('https://api.esmatlas.com/')) {
            submissions++
            return new Response(samples[1])
          }
          if (new URL(url,location).origin!==location.origin)throw Error('External URLs disabled')
          return originalFetch(url,params)
        }
    """)
    p.call('Page.navigate', url='http://' + server.host + '/')
    p.wait("window.bioFlow?.enabled && window.bioScene && v.count===327 && v.fullViewer")
    p.js("""window.root=$('pv-native').shadowRoot
        window.nativeButton=i=>root.querySelectorAll('.bd-native-shortcuts button')[i]
        window.chooseStyle=name=>[...root.querySelectorAll('button')].find(b=>b.textContent.trim()===name).click()
        window.originalCanvas=v.getCanvas()
        v.ready()""")
    p.wait("nativeButton(1) && root.contains(originalCanvas)")
    assert p.js("idx===0 && model.value.startsWith('1CRN') && residues.size===46")
    assert p.js("Array.from(root.querySelectorAll('input')).some(i=>i.value==='1CRN')")
    shot('BioDesk-Full-Viewer')
    p.js("chooseStyle('空间填充')")
    p.wait("v.treeStatus().mainType==='spacefill'")
    p.js("nativeButton(0).click()")
    check('plain')
    shot('BioDesk-ChimeraX-Surface')
    p.js("nativeButton(1).click()")
    check('esp')
    shot('BioDesk-ChimeraX-ESP')
    before = p.js('v.getView()')
    x, y = p.js("(()=>{const r=v.getCanvas().getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()")
    p.call('Input.dispatchMouseEvent', type='mouseMoved', x=x, y=y)
    p.call('Input.dispatchMouseEvent', type='mousePressed', x=x, y=y, button='left', buttons=1, clickCount=1)
    for shift in (5, 19, 44, 78):
        p.call('Input.dispatchMouseEvent', type='mouseMoved', x=x+shift, y=y+shift/4, button='left', buttons=1)
        time.sleep(.1)
    p.call('Input.dispatchMouseEvent', type='mouseReleased', x=x+78, y=y+19, button='left', buttons=0, clickCount=1)
    time.sleep(.7)
    assert p.js('v.getView()')[4:] != before[4:]
    p.js("choose([4,5,6],false,false,false);v.ready()")
    p.click('#pv-tools')
    p.wait("v.fullViewer && chosen.size===3 && v.nativeSelection().length===3 && root.contains(originalCanvas)")
    assert p.js("!$('pv-extra-tools').hidden && !$('pv-compact') && !$('pv-full-viewer')")
    check('esp')
    p.js('clearPick();v.ready()')
    assert p.js("""(async()=>{
        window.saveCX=await bioScene.pack('molj')
        const entry=JSON.parse(new TextDecoder().decode(saveCX)).entries[0]
        return !entry.biodesk.display.partial && entry.biodesk.appearance.cxSurface==='esp' &&
          entry.snapshot.data.tree.transforms.some(t=>t.params?.type?.name==='molecular-surface')
    })()""")
    p.js("chooseStyle('表面')")
    p.wait("!viewerLayout.comparison.snapshot().busy")
    p.js('v.ready()')
    assert p.js("v.treeStatus().type==='molecular-surface'")
    p.js('bioScene.open(saveCX)')
    check('esp')
    p.js("nativeButton(0).click()")
    check('plain')
    p.click('#pv-close-tools')
    p.click('#pv-snapshots')
    p.wait("!$('pv-panel-snapshots').hidden")
    p.click('#pv-config')
    p.wait("!$('pv-panel-settings').hidden && !$('pv-skill') && $('pv-panel-snapshots').hidden")
    p.click('#pv-config')
    p.wait('v.fullViewer && root.contains(originalCanvas)')
    p.click('#pv-language')
    p.wait("document.documentElement.lang==='en' && nativeButton(1).textContent==='Electrostatics'")
    assert p.js("$('save').textContent.trim()==='Export PNG' && $('pv-language').getBoundingClientRect().right<=innerWidth")
    shot('BioDesk-Full-Viewer-EN')
    p.js("provider.value='local';provider.dispatchEvent(new Event('change'));true")
    p.wait("selectedModel()==='test'")
    exercise_styles(p, requests)
    p.js("chooseStyle('Surface')")
    p.wait("v.treeStatus().type==='molecular-surface'&&!v.appearance.cxSurface")
    p.js('nativeButton(1).click()')
    check('esp')
    p.click('#pv-compare')
    p.click('#pv-fold-open')
    p.click('#pv-fold-submit')
    assert p.js("submissions===0 && document.querySelector('.pv-fold').open")
    p.js("document.querySelector('.pv-fold textarea').value='GG';true")
    p.click('#pv-fold-submit')
    p.wait("submissions===1 && !document.querySelector('.pv-fold').open && v.representations>1")
    p.js("load(1);v.ready()")
    assert p.js("v.count===12 && v.representations>1")
    assert not p.errors, p.errors
    print('PASS full viewer, camera, shared selection, native styles, both ChimeraX modes, '
          'session, scripted commands, mock external response and independent reference.')


if __name__ == '__main__':
    with server.ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler) as http:
        server.host = server.workbench.HOST = f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever, daemon=True).start()
        try:
            requests = []
            with patch.dict(os.environ, BIODESK_TOOL_MODE='json'), \
                 patch.object(server, 'complete', model_stub(requests)), \
                 patch.object(server, 'catalog', return_value={'models':['test'], 'preferred':'test'}), browser() as page:
                exercise(page, requests)
        finally:
            http.shutdown()
