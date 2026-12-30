"""Offline 1CRN comparison, using the folder picker and scripted workspace calls."""
import base64
import json
import math
import os
from pathlib import Path
import threading
import time
from unittest.mock import patch

from browser_smoke import QuietHandler, browser, server
from test_workflow import scripted


ZERO = (0, 0, 0)


def model_stub(commands, requests):
    decide = None

    def complete(data, messages, **kwargs):
        nonlocal decide
        last = json.loads(messages[-1]['content'])
        if 'request' in last:
            text = last['request']
            viewer=last['workspace']['viewer']
            assert [item['id'] for item in viewer['structures']]==['main','ref1']
            assert viewer['active_target']=='ref1'
            requests.append(text)
            decide = scripted(('workspace', *commands[text]))
        return {'choices': [{'message': {'content': json.dumps(decide(messages))}}]}
    return complete


def read_scene(page):
    page.js('v.ready()')
    items = page.js('v.referenceState().structures')
    assert len(items) == 2 and {s['id'] for s in items} == {'main', 'ref1'}, items
    for item in items:
        assert item['label'] and type(item['visible']) is bool, item
        for key in ('center', 'offset'):
            assert len(item[key]) == 3 and all(map(math.isfinite, item[key])), item
    return {item['id']: item for item in items}


def check_shift(before, after, target, vector):
    for name, old in before.items():
        new = after[name]
        delta = vector if target in (name, 'all') else ZERO
        assert old['label'] == new['label'] and old['visible'] == new['visible'], new
        for field in ('offset', 'center'):
            expected = [a + b for a, b in zip(old[field], delta)]
            assert math.dist(expected, new[field]) < .01, (name, field, expected, new)


def exercise(page, commands, requests):
    page.call('Page.addScriptToEvaluateOnNewDocument', source="""
        const localFetch = window.fetch
        window.fetch = (url, ...args) => {
            const u = new URL(url instanceof Request ? url.url : url, location)
            if (/^https?:/.test(u.protocol) && u.origin !== location.origin)
                throw Error('External requests disabled')
            return localFetch(url, ...args)
        }
    """)
    page.call('Page.navigate', url='http://' + server.host + '/')
    page.wait("window.bioFlow?.enabled && v.fullViewer && v.count===327")
    page.js('v.ready()')
    assert page.js("idx===0 && model.value.startsWith('1CRN') && residues.size===46")
    page.js("provider.value='local';provider.dispatchEvent(new Event('change'));true")
    page.wait("selectedModel()==='test'")

    # The two source coordinate sets are identical. Only the scene transforms
    # can make the two copies appear side by side.
    folder = page.profile / 'comparison'
    folder.mkdir()
    source = page.js('samples[0]')
    (folder / '1CRN.pdb').write_text(source, encoding='utf-8')
    page.click('#pv-compare')
    page.wait("!$('pv-panel-reference').hidden")
    picker = '#pv-panel-reference input[webkitdirectory]'
    page.js("""window.folderRequested=false
        document.querySelector('#pv-panel-reference input[webkitdirectory]').addEventListener('click', e=>{
            e.preventDefault()
            window.folderRequested=true
        },{once:true});true""")
    page.click('#pv-folder')
    assert page.js('window.folderRequested')
    root = page.call('DOM.getDocument')['root']['nodeId']
    node = page.call('DOM.querySelector', nodeId=root, selector=picker)['nodeId']
    page.call('DOM.setFileInputFiles', nodeId=node, files=[str(folder)])
    page.wait("!$('pv-panel-reference').hidden && !$('pv-folder').disabled && "
              "v.referenceState().structures.length===2 && $('pv-structure-target').value==='ref1'")
    initial = read_scene(page)
    assert all(item['visible'] for item in initial.values()), initial
    assert math.dist(initial['main']['center'], initial['ref1']['center']) > 1, initial
    assert page.js('v.representations>1 && idx===0')
    print('PASS two identical 1CRN inputs are separated after folder import', flush=True)
    if os.environ.get('BIO_TEST_SCREENSHOTS'):
        time.sleep(.6)
        shot = page.call('Page.captureScreenshot', format='png', fromSurface=True)
        target = Path(os.environ['BIO_TEST_SCREENSHOTS']) / 'BioDesk-References.png'
        target.write_bytes(base64.b64decode(shot['data']))

    def choose(target):
        page.js("""(() => {
            const selector=$('pv-structure-target')
            selector.value=%s
            selector.dispatchEvent(new Event('change',{bubbles:true}))
        })()""" % json.dumps(target))
        page.wait("$('pv-structure-target').value===" + json.dumps(target))

    def click_idle(selector):
        page.wait("!$('pv-separate').disabled")
        page.click(selector)
        page.wait("!$('pv-separate').disabled")

    # Also check the manual controls before exercising the model bridge.
    assert page.js("+$('pv-move-step').value===5")
    page.js("""window.itemById=id=>v.referenceState().structures.find(s=>s.id===id)
        window.centerGap=()=>Math.hypot(...itemById('main').center.map((x,i)=>x-itemById('ref1').center[i]))
        true""")
    # A canvas drag should move the selected copy in screen space, without
    # accidentally rotating the camera or changing the primary coordinates.
    click_idle('#pv-ref-drag')
    page.wait("$('pv-ref-drag').getAttribute('aria-pressed')==='true'")
    original = read_scene(page)
    view = page.js('v.getView()')
    x,y = page.js('(()=>{const r=v.getCanvas().getBoundingClientRect();return [r.x+r.width*.67,r.y+r.height*.5]})()')
    # Pan by exactly the CSS pointer displacement at the camera target plane.
    # A single mousemove used to be discarded as the start of the gesture.
    x,y=round(x),round(y)
    for path in [[(50,-25)], [(-18,9),(-32,16),(-50,25)]]:
        anchor=page.js('v.referenceCameraTarget()')
        page.call('Input.dispatchMouseEvent',type='mousePressed',x=x,y=y,button='middle',buttons=4,clickCount=1)
        for dx,dy in path:
            page.call('Input.dispatchMouseEvent',type='mouseMoved',x=x+dx,y=y+dy,button='middle',buttons=4)
        page.call('Input.dispatchMouseEvent',type='mouseReleased',x=x+dx,y=y+dy,button='middle',buttons=0,clickCount=1)
        page.wait(f"""(()=>{{
            const target=v.referenceCameraTarget(), delta=v.dragVector(target,{dx},{dy})
            return Math.hypot(...target.map((v,i)=>v+delta[i]-{json.dumps(anchor)}[i]))<.001
        }})()""")
    assert math.dist(view[:3],page.js('v.getView().slice(0,3)'))<.001
    assert math.dist(view[3:],page.js('v.getView().slice(3)'))<.001
    check_shift(original,read_scene(page),'all',ZERO)
    page.js("v.setView("+json.dumps(view)+");v.ready()")
    page.call('Input.dispatchMouseEvent',type='mousePressed',x=x,y=y,button='left',buttons=1,clickCount=1)
    page.call('Input.dispatchMouseEvent',type='mouseMoved',x=x+40,y=y-25,button='left',buttons=1)
    page.call('Input.dispatchMouseEvent',type='mouseReleased',x=x+40,y=y-25,button='left',buttons=0,clickCount=1)
    page.wait("itemById('ref1').offset[1]>.1 && !$('pv-separate').disabled")
    moved=read_scene(page)
    assert moved['ref1']['center'][0]>original['ref1']['center'][0]+.1,moved
    assert math.dist(moved['main']['center'],original['main']['center'])<.01
    assert math.dist(view[4:],page.js('v.getView().slice(4)'))<.001
    click_idle('#pv-ref-drag')
    click_idle('#pv-separate')
    print('PASS targeted canvas drag without camera rotation', flush=True)
    for name, dx in [('plus', 5), ('minus', -5)]:
        before = read_scene(page)
        expected = before['ref1']['offset'][0] + dx
        click_idle('#pv-move-x-' + name)
        page.wait(f"Math.abs(itemById('ref1').offset[0]-({expected}))<.01")
        check_shift(before, read_scene(page), 'ref1', (dx, 0, 0))
    choose('main')
    click_idle('#pv-ref-visible')
    page.wait("!itemById('main').visible && itemById('ref1').visible")
    click_idle('#pv-ref-visible')
    page.wait("itemById('main').visible && itemById('ref1').visible")
    click_idle('#pv-ref-focus')
    choose('all')
    click_idle('#pv-ref-reset')
    page.wait('centerGap()<.1')
    click_idle('#pv-separate')
    page.wait('centerGap()>1')
    choose('ref1')
    print('PASS manual targeting, ±5 Å translation, visibility, reset and separation', flush=True)

    def run(text, tool, *args):
        commands[text] = (tool, *args)
        count = len(requests)
        page.submit(text)
        turn = page.js('bioFlow.turns().at(-1)')
        assert requests[count:] == [text] and turn['query'] == text, (requests, turn)
        assert turn['status'] == 'answer' and len(turn['receipts']) == 1, turn
        receipt = turn['receipts'][0]
        assert receipt['ok'] and receipt['backend'] == 'workspace', receipt
        assert receipt['verification']['check']=='molstar-structures' and receipt['verification']['target']==args[0],receipt
        assert receipt['call'] == {'tool': tool, 'args': list(args)}, receipt
        return read_scene(page)

    state = read_scene(page)
    for text, target, vector in (
        ('只把对照结构平移 3、-2、1 Å', 'ref1', (3, -2, 1)),
        ('只把主结构平移 -4、1、2 Å', 'main', (-4, 1, 2)),
        ('把两个结构一起平移 2、3、-5 Å', 'all', (2, 3, -5)),
    ):
        moved = run(text, 'structure_move', target, *vector)
        check_shift(state, moved, target, vector)
        state = moved
        print('PASS structure_move', target, vector, flush=True)

    reset = run('仅复位对照结构', 'structure_action', 'ref1', 'reset')
    check_shift(state, reset, 'ref1', [-n for n in state['ref1']['offset']])
    together = run('复位全部结构', 'structure_action', 'all', 'reset')
    assert all(math.dist(item['offset'], ZERO) < .01 for item in together.values()), together
    assert math.dist(together['main']['center'], together['ref1']['center']) < .1, together
    apart = run('将两个结构重新分开显示', 'structure_action', 'all', 'separate')
    assert math.dist(apart['main']['center'], apart['ref1']['center']) > 1, apart
    print('PASS reset one, reset both and separate identical structures', flush=True)

    hidden = run('隐藏对照结构', 'structure_action', 'ref1', 'hide')
    assert hidden['main']['visible'] and not hidden['ref1']['visible'], hidden
    shown = run('重新显示对照结构', 'structure_action', 'ref1', 'show')
    check_shift(apart, shown, 'all', ZERO)
    focused = run('把视角聚焦到主结构', 'structure_action', 'main', 'focus')
    check_shift(shown, focused, 'all', ZERO)
    time.sleep(.5)
    main_target = page.js('v.getView().slice(0,3)')
    focused = run('把视角聚焦到对照结构', 'structure_action', 'ref1', 'focus')
    check_shift(shown, focused, 'all', ZERO)
    page.wait("Math.hypot(...v.getView().slice(0,3).map((x,i)=>x-" + json.dumps(main_target) + "[i]))>1")
    check_shift(shown, run('聚焦所有结构', 'structure_action', 'all', 'focus'), 'all', ZERO)
    assert page.js('samples[0]') == source
    assert not page.errors, page.errors
    print('PASS hide, show, focus and preserve source coordinates', flush=True)
    page.js("v.controlStructure('main','move',[4,0,0])")
    before=read_scene(page)
    page.js("run('球棍',true)")
    page.wait("v.treeStatus().mainType==='ball-and-stick'")
    check_shift(before,read_scene(page),'all',ZERO)
    page.js("run('丝带',true)")
    page.wait("v.treeStatus().mainType==='cartoon'")
    check_shift(before,read_scene(page),'all',ZERO)
    print('PASS presentation changes preserve both positions',flush=True)
    page.click('#pv-language')
    page.wait("document.documentElement.lang==='en'")
    if page.js("$('pv-panel-reference').hidden"):
        page.click('#pv-compare')
    page.wait("$('pv-structure-target').selectedOptions[0].text.includes('Structure 2')")
    page.click('#pv-auto-separate')
    page.js("$('pv-accession').value='1crn';true")
    page.click('.pv-reference button')
    page.wait("v.referenceState().structures.length===3 && !$('pv-folder').disabled")
    extra=page.js('v.referenceState().structures')
    assert extra[-1]['id']=='ref2' and math.dist(extra[-1]['offset'],ZERO)<.001,extra
    assert page.js("$('pv-structure-target').value==='ref2'")
    click_idle('#pv-separate')
    page.wait("itemById('ref2').center[0]>itemById('ref1').center[0]+1")
    assert page.js("itemById('ref1').center[0]>itemById('main').center[0]+1")
    assert not page.errors,page.errors
    print('PASS offline accession, third structure, English labels, original positions and separation',flush=True)


if __name__ == '__main__':
    commands, requests = {}, []
    with server.ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler) as http:
        server.host = server.workbench.HOST = f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever, daemon=True).start()
        try:
            with patch.dict(os.environ, BIODESK_TOOL_MODE='json'), \
                 patch.object(server, 'complete', model_stub(commands, requests)), \
                 patch.object(server, 'catalog', return_value={'models': ['test'], 'preferred': 'test'}), \
                 browser() as page:
                exercise(page, commands, requests)
        finally:
            http.shutdown()
