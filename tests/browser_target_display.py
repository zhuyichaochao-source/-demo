"""Independent visual styles and animations in the native viewer, offline."""
import base64
import json
import math
import os
from pathlib import Path
import threading
import time
from unittest.mock import patch
from browser_smoke import QuietHandler, browser, server
from browser_references import read_scene, check_shift, ZERO
from test_workflow import scripted


def exercise(page,commands):
    page.call('Page.navigate', url='http://'+server.host+'/')
    page.wait("window.bioFlow?.enabled && v.fullViewer && v.count===327")
    page.js("v.ready()")
    page.js("""window.root=$('pv-native').shadowRoot
    window.bd=selector=>root.querySelector(selector)
    window.change=(el,val)=>{el.value=val;el.dispatchEvent(new Event('change',{bubbles:true}))}
    window.target=id=>change(bd('#bd-display-target'),id)
    window.control=id=>bd('[data-bd-value="'+id+'"]')
    window.row=id=>v.referenceState().structures.find(r=>r.id===id)
    window.snap=()=>{const c=v.capture();return c.getContext('2d').getImageData(0,0,c.width,c.height)}
    window.diffs=()=>{
      const {data,width,height}=snap(), changed=[0,0]
      for(let i=0;i<data.length;i+=4){
        if(Math.abs(data[i]-photo.data[i])+Math.abs(data[i+1]-photo.data[i+1])+Math.abs(data[i+2]-photo.data[i+2])>45)
          changed[(i/4)%width>=width/2?1:0]++
      }
      return changed
    }
    provider.value='local';provider.dispatchEvent(new Event('change'));true""")
    page.wait("selectedModel()==='test' && control('cartoon') && row('main').type==='cartoon'")
    def shot(name):
        if os.environ.get('BIO_TEST_SCREENSHOTS'):
            time.sleep(.4)
            data=page.call('Page.captureScreenshot',format='png',fromSurface=True)
            (Path(os.environ['BIO_TEST_SCREENSHOTS'])/(name+'.png')).write_bytes(base64.b64decode(data['data']))
    def wait():
        page.wait("!viewerLayout.comparison.snapshot().busy")
        err=page.js('viewerLayout.comparison.snapshot().error')
        assert not err,err
    def button(name):
        assert page.js("control('%s') && !control('%s').disabled"%(name,name)),name
        page.js("control('%s').click();true"%name)
        wait()
    def choose(name):
        page.js("target('%s');true"%name)
        page.wait("viewerLayout.comparison.target==='%s' && $('pv-structure-target').value==='%s'"%(name,name))
    def color(name):
        page.js("change(bd('#bd-display-color'),'%s');true"%name)
        wait()
    def run(text,tool,who,value):
        commands[text]=(tool,who,value)
        page.submit(text)
        turn=page.js('bioFlow.turns().at(-1)')
        assert turn['status']=='answer' and len(turn['receipts'])==1,turn
        r=turn['receipts'][0]
        assert r['ok'] and r['verification']['target']==who and r['result']['value']==value,r
    run('切换到普通丝带','structure_style','main','cartoon')
    if page.js("!!document.querySelector('.pv-expanded')"):page.click('#pv-chat')
    page.click('#pv-compare')
    page.js("$('pv-accession').value='1crn';true")
    page.click('.pv-reference button')
    page.wait("!$('pv-folder').disabled && bd('#bd-display-target')?.value==='ref1' && row('ref1')?.visible")
    def scope_options():
        menus=page.js("""[bd('#bd-display-target'),$('pv-structure-target'),$('pv-tools-target')]
          .map(el=>Array.from(el.options,o=>[o.value,o.text]))""")
        assert menus[0]==menus[1]==menus[2],menus
        return menus[0]
    choices=scope_options()
    assert [k for k,_ in choices]==['main','ref1','all'] and choices[-1][1]=='全部结构（2）',choices
    page.click('#pv-compare')
    page.wait("$('pv-panel-reference').hidden")
    time.sleep(.5)
    initial=read_scene(page)
    print('Initial',initial,flush=True)
    shot('check-target-start')
    assert page.js("Array.from(root.querySelectorAll('.bd-target-group')).every(g=>g.scrollWidth<=g.clientWidth+1)")
    color('orange')
    button('tube')
    assert page.js("row('ref1').type==='tube' && row('ref1').color==='orange'")
    assert initial['main']==read_scene(page)['main']
    button('dynamics')
    assert page.js("row('ref1').animation==='dynamics' && row('main').animation==='clear'")
    def pixel_test(what):
        time.sleep(.5)
        page.js("window.photo=snap();true")
        time.sleep(.7)
        changes=page.js("diffs()")
        print(what,changes,flush=True)
        assert changes[1]>150 and changes[0]<max(20,changes[1]*.008),changes
    pixel_test('dynamics')
    button('clear')
    view=page.js('v.getView()')
    button('spin')
    pixel_test('spin')
    assert math.dist(view,page.js('v.getView()'))<.01
    assert page.js("row('ref1').spinning && !row('main').spinning")
    button('stop-spin')
    button('uncertainty')
    assert page.js("row('ref1').animation==='uncertainty' && row('main').animation==='clear'")
    pixel_test('uncertainty')
    for style in ['ribbon','tube','spacefill','surface','backbone','putty','line','ball-and-stick','default','cartoon']:
        button(style)
        now=read_scene(page)
        assert now['ref1']['animation']=='uncertainty',now
        assert now['main']==initial['main'],(style,now)
        assert style=='default' or now['ref1']['type']==style,now
        check_shift(initial,now,'all',ZERO)
    print('PASS all ten representations preserve uncertainty and the untouched main model',flush=True)
    choose('main')
    button('ribbon')
    color('green')
    button('dynamics')
    assert page.js("row('main').type==='ribbon' && row('ref1').animation==='uncertainty'")
    choose('ref1')
    button('tube')
    color('orange')
    shot('BioDesk-Target-Display')
    page.click('#pv-language')
    page.wait("control('tube').textContent==='Tube' && bd('#bd-display-target').selectedOptions[0].text.includes('Structure 2')")
    assert scope_options()[-1]==['all','All structures (2)']
    shot('check-target-en')
    assert page.js("Array.from(root.querySelectorAll('.bd-target-group')).every(g=>g.scrollWidth<=g.clientWidth+1)")
    page.click('#pv-language')
    choose('all')
    button('spin')
    assert page.js("row('main').spinning && row('ref1').spinning")
    button('clear')
    assert page.js("v.referenceState().structures.every(r=>!r.spinning&&r.animation==='clear')")
    button('cartoon')
    assert page.js("v.referenceState().structures.every(r=>r.type==='cartoon')")
    choose('ref1')
    page.click('#pv-spin')
    page.wait("row('ref1').spinning && !row('main').spinning && !spin")
    page.click('#pv-spin')
    page.wait("!row('ref1').spinning")
    page.click('#pv-tools')
    page.wait("!$('pv-extra-tools').hidden && $('pv-tools-target').value==='ref1'")
    page.click('#pv-surface')
    page.wait("row('ref1').type==='surface' && row('main').type==='cartoon' && !viewerLayout.comparison.snapshot().busy")
    page.click('#pv-tools')
    run('对照 1 管状丝带','structure_style','ref1','tube')
    run('主结构按链上色','structure_color','main','chain-id')
    run('只让对照 1 自转','structure_animation','ref1','spin')
    run('只让主结构振动','structure_animation','main','dynamics')
    run('两份结构全部改为扁平丝带','structure_style','all','ribbon')
    assert page.js("row('main').animation==='dynamics' && row('ref1').spinning")
    run('所有结构停止动画','structure_animation','all','clear')
    assert not page.errors,page.errors
    check_shift(initial,read_scene(page),'all',ZERO)
    print('PASS individual and combined controls, both UI languages and model receipts',flush=True)
    page.click('#pv-compare')
    page.js("$('pv-accession').value='1crn';true")
    page.click('.pv-reference button')
    page.wait("!$('pv-folder').disabled && bd('#bd-display-target')?.value==='ref2' && row('ref2')?.visible")
    assert scope_options()[-1]==['all','全部结构（3）']
    page.click('#pv-compare')
    unchanged=page.js('v.referenceState().structures.slice(0,2)')
    for theme in ['structure-index','chain-id','secondary-structure','sequence-id','orange','green','purple','blue','red']:
        color(theme)
        assert page.js("row('ref2').color")==theme
    button('backbone')
    button('dynamics')
    assert page.js('v.referenceState().structures.slice(0,2)')==unchanged
    run('把对照 2 改成管状丝带','structure_style','ref2','tube')
    assert page.js("row('ref2').animation==='dynamics' && row('ref2').color==='red' && row('ref2').type==='tube'")
    assert page.js('v.referenceState().structures.slice(0,2)')==unchanged
    choose('main')
    color('purple')
    button('spin')
    choose('ref1')
    button('uncertainty')
    assert page.js("row('ref1').animation==='uncertainty' && row('main').spinning && row('ref2').animation==='dynamics'")
    choose('all')
    button('clear')
    assert page.js("v.referenceState().structures.every(r=>!r.spinning&&r.animation==='clear')")
    assert not page.errors,page.errors
    print('PASS third structure, nine color choices, independent motions and clearing all',flush=True)


if __name__=='__main__':
    commands={}
    decide=None
    def complete(data,messages,**kwargs):
        global decide
        payload=json.loads(messages[-1]['content'])
        if 'request' in payload:
            assert payload['workspace']['viewer']['structures'][0]['type']
            decide=scripted(('workspace',*commands[payload['request']]))
        return {'choices':[{'message':{'content':json.dumps(decide(messages))}}]}
    with server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.dict(os.environ,BIODESK_TOOL_MODE='json'),patch.object(server,'complete',complete), \
                 patch.object(server,'catalog',return_value={'models':['test'],'preferred':'test'}),browser() as page:
                exercise(page,commands)
        finally:
            http.shutdown()
