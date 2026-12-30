"""Offline button inventory and interactive checks for the compiled BioDesk UI."""
import json
import math
import re
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from browser_smoke import browser, ROOT


class Static(SimpleHTTPRequestHandler):
    # No application endpoints, credentials or external software in this fixture.
    def send_head(self):
        if not re.fullmatch(r"/(?:index\.html|[a-zA-Z0-9_-]+\.(?:js|css))?", self.path.split('?')[0]):
            self.send_error(404)
            return None
        return super().send_head()

    def do_POST(self):
        self.send_error(405)

    def log_message(self, *args):
        pass


INSTRUMENT = r"""
window.routes = []
window.errorsDuringClicks = []
window.filePickers = []
window.downloads = []
window.addEventListener('error', e=>errorsDuringClicks.push(e.message))
window.addEventListener('unhandledrejection', e=>errorsDuringClicks.push(String(e.reason)))
const nativeAdd=EventTarget.prototype.addEventListener
const handlers=new WeakSet()
EventTarget.prototype.addEventListener=function(kind,fn,options){
    if(kind==='click'||kind==='submit')handlers.add(this)
    return nativeAdd.call(this,kind,fn,options)
}
window.hasAction=b=>!!(b.onclick||handlers.has(b)||b.form&&b.type==='submit'&&(b.form.onsubmit||handlers.has(b.form)))
window.addEventListener('click',e=>{
    if(e.target.matches('input[type=file]')){e.preventDefault();filePickers.push(e.target.id)}
    const a=e.target.closest('a')
    if(a){e.preventDefault();downloads.push(a.download)}
},true)
window.open=()=>null
const fetchAsset=window.fetch.bind(window)
window.fetch=async(path,opts)=>{
    if(String(path).startsWith("data:"))return fetchAsset(path,opts)
    const key=String(path).split('?')[0]
    const op=opts?.body&&typeof opts.body==='string'?JSON.parse(opts.body).op:''
    routes.push([key,op])
    const data=key==='/models'?{models:['example']}:key==='/simulation'?{jobs:[]}:key==='/tool'?{tools:{}}:{error:'Offline fixture'}
    return new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json'}})
}
"""


def wait_native(p):
    p.wait("window.viewerLayout && v.fullViewer && v.count===327 && $('pv-native').shadowRoot?.contains(v.getCanvas())")
    p.js("v.ready()")
    p.wait("v.getCanvas().clientWidth>0 && v.getCanvas().clientHeight>0")


def assert_camera(p, expected):
    # Mol* converts the native camera basis back to a quaternion. The same
    # orientation can use either sign, with small floating-point roundoff.
    actual=p.js("v.getView()")
    assert len(actual)==len(expected)==8
    assert all(math.isclose(a,b,abs_tol=1e-6) for a,b in zip(actual[:4],expected[:4])), (actual,expected)
    assert any(all(math.isclose(a,sign*b,abs_tol=1e-6) for a,b in zip(actual[4:],expected[4:]))
               for sign in (1,-1)), (actual,expected)


def open_state_tree(p):
    # Replacing the primary structure can return Mol* to its Home tab.
    p.js("""window.nativeRoot=$('pv-native').shadowRoot
        window.leftPanel=()=>nativeRoot.querySelector('.msp-left-panel-controls')
        window.nodes=()=>leftPanel().querySelectorAll('.msp-tree-row')
        window.treeToggle=()=>leftPanel()?.querySelector('.msp-left-panel-controls-buttons button:is([title="状态树"],[title="State Tree"])')
        true""")
    p.wait("!!treeToggle()")
    p.js("if(!nodes().length)treeToggle().click();true")
    p.wait("nodes().length>0")


def native_style(p,value):
    selector='#'+value if value.startswith('pv-') else '[data-bd-value="'+value+'"]'
    p.js("""(()=>{const b=$('pv-native').shadowRoot.querySelector(%s)
      if(!b||b.disabled)throw Error('Unavailable style '+%s)
      b.click();return true})()"""%(json.dumps(selector),json.dumps(value)))
    p.wait("!viewerLayout.comparison.snapshot().busy")
    p.js('v.ready()')
    if value in ('pv-outline','pv-normal'):
        p.wait("v.treeStatus().outline==="+str(value=='pv-outline').lower())


def show_tools(p):
    if p.js("$('pv-extra-tools').hidden"):
        p.click('#pv-tools')
    p.wait("""$('pv-tools').getAttribute('aria-expanded')==='true' && $('scope').getClientRects().length===1 && !$('styles') && !$('pv-tools-target')
        && $('pv-panel-settings').hidden && $('pv-panel-snapshots').hidden""")


def show_snapshots(p):
    if p.js("$('pv-panel-snapshots').hidden"):
        p.click('#pv-snapshots')
    p.wait("""$('pv-snapshots').getAttribute('aria-expanded')==='true' && $('bd-save-scene').getClientRects().length===1
        && $('pv-extra-tools').hidden && $('pv-panel-settings').hidden""")


def exercise(p):
    wait_native(p)
    p.wait("window.bioScene && window.bioSequence")
    original = (ROOT/'index.html').read_text()
    buttons = re.findall(r'<button\b[^>]*>',original,re.I)
    ids = [m.group(1) for tag in buttons if (m:=re.search(r'\bid="([^"]+)"',tag))]
    assert len(set(ids))==len(ids)
    inventory=p.js("""[...document.querySelectorAll('button')].map(b=>({
        id:b.id,label:b.getAttribute('aria-label')||b.title||b.textContent.trim(),action:hasAction(b),
        shown:!!b.getClientRects().length,disabled:b.disabled,context:b.parentElement.id||b.parentElement.className
    }))""")
    missing=set(ids)-{row['id'] for row in inventory}
    noaction=[row for row in inventory if not row['action']]
    unnamed=[row for row in inventory if row['shown'] and not row['label']]
    print('INVENTORY',len(buttons),'static buttons,',len(inventory),'mounted buttons',flush=True)
    print('MISSING',sorted(missing),'UNBOUND',noaction,'UNNAMED',unnamed,flush=True)
    assert not missing and not unnamed
    # A result owns the target frame of each extremum. Check their actions after calculating.
    assert all(row['id'] in ('geoMinimum','geoMaximum') and not row['shown'] and row['disabled'] for row in noaction)
    p.js("""window.tap=id=>{const el=$(id);if(!el||el.disabled)throw Error(id+' unavailable');el.click();return true}""")
    def click(name,expected):
        p.js('tap('+json.dumps(name)+')')
        p.wait(expected)
        assert not p.errors,p.errors
        print('OK',name,flush=True)
    assert p.js("$('deselect').disabled && $('selection').disabled && $('pv-show').hidden")
    assert p.js("""!$('pv-more') && !document.querySelector('.pv-pick,.pv-style') &&
        ![...document.querySelectorAll('.pv-tools summary')].some(el=>el.textContent.trim()==='组件')""")
    assert p.js("""$('pv-extra-tools').hidden && !$('pv-compact') && !$('pv-full-viewer') &&
        ['pv-tools','pv-snapshots','bd-data','desktopApps'].every(id=>$(id).closest('.pv-commands') && $(id).getClientRects().length) &&
        $('pv-config').closest('.pv-dock') && !$('pv-skill') && !$('pv-config').textContent.includes('Skill C')""")
    assert p.js("""$('pv-software').closest('details').open &&
        ['launch','tasks'].every(id=>$('pv-software').contains($(id))) &&
        ['linkMol','linkVmd','linkCx','mdOpen'].every(id=>$(id).closest('header').hidden && hasAction($(id)))""")
    show_tools(p)
    p.js("annotate([1]);v.ready()")
    click('deselect', "!v.hasNotes&&$('deselect').disabled")
    click('pv-native-open',"filePickers.at(-1)==='file'")
    click('pv-compare',"!$('pv-panel-reference').hidden")
    click('pv-folder',"filePickers.at(-1)==='' && !!document.querySelector('input[webkitdirectory]')")
    click('attach',"filePickers.at(-1)==='attachments'")
    show_snapshots(p)
    assert p.js("""['pv-bookmarks','bd-session-type','bd-save-scene','bd-load-scene'].every(id=>
        $('pv-panel-snapshots').contains($(id))) && $('bd-session-type').value==='molx'""")
    p.js("""$('bd-session-type').value='mvsx';
        $('bd-session-type').dispatchEvent(new Event('change',{bubbles:true}))""")
    p.wait("$('bd-session-type').value==='mvsx'")
    click('bd-load-scene',"filePickers.at(-1)===''")
    click('bd-save-scene',"downloads.includes('BioDesk.mvsx')")
    show_tools(p)
    p.wait("$('save').getClientRects().length && !$('save').disabled")
    click('save',"downloads.includes('BioDesk.png')")
    click('tasks', "!$('taskPanel').hidden && !!$('jobs').querySelector('button')")
    p.js("$('jobs').querySelector('details').open=true")
    p.click('#jobs button')
    p.wait("$('preview').open && $('download').download==='BioDesk.png' && $('img').naturalWidth>0")
    p.click('#preview button')
    p.wait("!$('preview').open")
    show_tools(p)
    click('tasks', "!$('taskPanel').hidden")
    click('tasksClear', "$('tasksClear').disabled && !$('jobs').querySelector('details')")
    click('tasksClose', "$('taskPanel').hidden")
    show_tools(p)
    p.click('details.pv-group:has(#pv-sequence) > summary')
    p.wait("$('pv-sequence').getClientRects().length")
    click('pv-sequence','seq.hidden')
    click('pv-sequence','!seq.hidden')
    click('pv-zoom-in',"parseInt($('zoomPct').textContent)>100")
    click('pv-zoom-out',"parseInt($('zoomPct').textContent)===100")
    click('pv-spin','spin')
    click('pv-spin','!spin')
    click('pv-home',"!spin&&$('zoomPct').textContent==='100%'")
    click('pv-close-tools',"$('pv-extra-tools').hidden")
    open_state_tree(p)
    p.js("""leftPanel().querySelector('button:is([title="全部移除"],[title="Remove All"])').click()""")
    p.wait("v.treeStatus().empty && !v.representations")
    show_tools(p)
    p.wait("!$('pv-show').hidden && $('save').disabled")
    p.click('#pv-show')
    p.wait("v.treeStatus().visible && $('focus').disabled && !$('save').disabled")
    p.js("choose([1,2]);v.ready()")
    before_focus=p.js("v.getView()")
    click('focus',"!$('focus').disabled && chosen.size===2")
    assert p.js("v.getView()")!=before_focus
    click('selection',"!$('selection').disabled && !$('popup').hidden && !!$('popup').querySelector('button')")
    p.js('clearTips()')
    click('ruler',"!ruling&&$('log').textContent.includes('Å')")
    click('deselect',"!chosen.size && $('selection').disabled && $('pv-show').hidden")
    p.js("hide([12]);localStyle([7],'line');scope.value='res';v.ready()")
    click('ruler',"ruling&&hiddenAtoms.has(12)&&overrides.get(7)==='line'&&scope.value==='res'")
    click('ruler',"!ruling&&hiddenAtoms.has(12)&&overrides.get(7)==='line'")
    click('pv-reset-overrides',"!overrides.size && hiddenAtoms.has(12) && !$('pv-show').hidden")
    click('pv-show',"!hiddenAtoms.size && $('pv-show').hidden && v.treeStatus().visible")
    p.js("dye([5],'#123456');choose([6]);v.ready()")
    assert p.js("$('dropColor').disabled")
    click('deselect',"!$('dropColor').disabled")
    click('dropColor','!dyes.size')
    click('undoColor',"dyes.get(5)==='#123456'")
    p.click('details.pv-group:has(#sampleEntry) > summary')
    p.wait("$('sampleEntry').getClientRects().length")
    click('sampleEntry',"$('sampleClose').closest('dialog').open")
    click('samplePdb',"downloads.includes('1CRN.pdb')")
    click('sampleClose',"!$('sampleClose').closest('dialog').open")
    click('pv-tools',"$('pv-extra-tools').hidden")
    click('bd-data',"$('dataDesk').open")
    p.click('#dataDesk .dataClose')
    p.wait("!$('dataDesk')?.open")
    assert p.js("$('desktopApps').textContent.trim()==='软件联动'")
    click('desktopApps',"$('connections').open")
    assert p.js("""!$('connections').querySelector('input[type=checkbox]') &&
        !['applySync','stopSync','syncHint','syncState','cxSync'].some(id=>$(id)) &&
        ['cxSend','cxReceive'].every(id=>hasAction($(id)))""")
    assert p.js("""['projectMol','projectVmd','projectCx'].every(id=>
        $('connections').contains($(id)) && $(id).getClientRects().length && hasAction($(id)))""")
    click('closeConnections',"!$('connections').open")
    click('help',"$('commandPalette').open")
    click('commandClose',"!$('commandPalette').open")
    click('historyBtn',"$('historyPanel').open")
    click('turnTab',"$('operationPane').hidden")
    click('operationTab',"!$('operationPane').hidden")
    click('historyClose',"!$('historyPanel').open")
    click('pv-config',"!$('pv-panel-settings').hidden && $('flowMode').textContent==='科研工作流'")
    p.js("provider.value='local';provider.onchange()")
    p.wait("selectedModel()==='example'")
    p.js("window.catalogCount=routes.filter(r=>r[0]==='/models').length")
    click('sync',"routes.filter(r=>r[0]==='/models').length===catalogCount+1 && selectedModel()==='example'")
    p.js("provider.value='rules';provider.onchange()")
    click('quickMode',"!window.bioFlow.enabled && $('attach').hidden && $('pv-skill-settings').hidden")
    click('flowMode',"window.bioFlow.enabled && !$('attach').hidden && !$('pv-skill-settings').hidden")
    show_tools(p)
    click('tasks',"!$('taskPanel').hidden")
    click('tasksClose',"$('taskPanel').hidden")
    show_tools(p)
    click('launch',"$('mdStudio').open&&$('mdAppsTab').getAttribute('aria-pressed')==='true'")
    p.wait("!$('mdRefresh').disabled")
    p.js("window.requestCount=routes.length")
    click('mdRefresh',"routes.length>requestCount && !$('mdRefresh').disabled")
    click('mdImport',"filePickers.at(-1)==='mdInput' && $('mdInput').accept.includes('.bdrun')")
    click('mdRunTab',"!$('mdRun').hidden && $('mdRunTab').getAttribute('aria-pressed')==='true'")
    click('mdFirstImport',"filePickers.at(-1)==='mdInput' && $('mdInput').accept.includes('.bdrun')")
    click('mdDemo',"$('mdDemo').getAttribute('aria-pressed')==='true'")
    click('mdCustom',"$('mdCustom').getAttribute('aria-pressed')==='true'")
    click('mdPickFiles',"filePickers.at(-1)==='mdUserFiles'")
    click('mdReplayTab',"$('mdReplayTab').getAttribute('aria-pressed')==='true'")
    click('mdChoose',"filePickers.at(-1)==='mdInput'")
    assert p.js("!$('mdInput').accept.includes('.bdrun') && $('mdInput').accept.includes('.dcd')")
    click('mdPickHistory',"!$('mdRun').hidden")
    click('mdAppsTab',"$('mdAppsTab').getAttribute('aria-pressed')==='true'")
    click('mdReturn',"!$('mdStudio').open && !$('workspace').hidden")
    click('import',"filePickers.at(-1)==='file'")
    p.js("window.requestCount=routes.length")
    click('refresh',"routes.length>requestCount")
    click('collapse',"$('workspace').hidden")
    show_tools(p)
    click('tasks',"!$('taskPanel').hidden")
    click('mdAllJobs',"$('mdStudio').open && !$('mdRun').hidden && $('taskPanel').hidden")
    click('mdClose',"!$('mdStudio').open")
    click('go',"document.activeElement===field")
    show_tools(p)
    native_style(p,'pv-outline')
    p.js("window.requestCount=routes.length")
    click('ray',"$('log').textContent.includes('导出当前视角 PNG') && routes.length===requestCount")
    native_style(p,'pv-normal')
    p.js("clearPick();v.ready()")
    click('geometryOpen',"!$('geometryPanel').hidden")
    click('geomMeasure',"$('geoMetric').value==='coordinates' && $('geoScope').value==='all'")
    click('geoCalculate',"!$('geoPages').hidden && $('geoPrev').disabled && !$('geoNext').disabled")
    click('geoNext',"!$('geoPrev').disabled")
    click('geoPrev',"$('geoPrev').disabled")
    click('geomSeries',"!$('geoDemo').hidden")
    click('geoDemo',"!$('geoPlot').hidden && hasAction($('geoMinimum')) && hasAction($('geoMaximum'))")
    for btn in ('geoMaximum','geoMinimum'):
        target=p.js(f"Number($('{btn}').querySelector('small').textContent.match(/[0-9]+/)[0])")
        click(btn,f"frameNo==={target-1} && Number($('geoSlider').value)==={target}")
    click('geomClose', "$('geometryPanel').hidden")
    show_tools(p)
    click('sampleEntry', "$('sampleDesk').open")
    click('sampleLoad', "!$('sampleDesk').open && frames.length===24 && !$('timeline').hidden")
    p.js("""mdStudio.display(mdFiles.validate({engine:'NAMD',title:'test',atoms:2,
        coords:new Float32Array([0,0,0,1,0,0,0,0,0,1,2,0,0,0,0,1,1,1]),
        rows:[[0,0,300,1,2,3],[1,.01,301,2,3,5],[2,.02,298,3,4,7]],
        pdb:samples[0].split('\\n').filter(s=>s.startsWith('ATOM  ')).slice(0,2).join('\\n')+'\\nEND\\n'}));true""")
    p.wait("!$('mdPlayback').hidden && !window.mdPlayer.context().playing")
    click('mdLow', "mdPlayer.index()===0 && $('mdPrev').disabled")
    click('mdNext', "mdPlayer.index()===1")
    click('mdPrev', "mdPlayer.index()===0")
    click('mdPeak', "mdPlayer.index()===1 && $('mdK').textContent==='301.00'")
    click('mdLoop', "$('mdLoop').getAttribute('aria-pressed')==='true'")
    click('mdPlay', "mdPlayer.context().playing")
    click('mdPlay', "!mdPlayer.context().playing")
    click('mdLoop', "$('mdLoop').getAttribute('aria-pressed')==='false'")
    click('mdReset', "mdPlayer.context().total===3")
    click('mdPdb', "downloads.includes('BioDesk.pdb')")
    click('mdDcd', "downloads.includes('BioDesk.dcd')")
    click('mdPortable', "downloads.includes('BioDesk.bdsim')")
    p.js("window.frameBefore=mdPlayer.index()")
    click('mdToMain', "!$('mdStudio').open && frames.length===3 && frameNo===frameBefore && atoms.length===2")
    p.js("""mdStudio.display(mdFiles.validate({engine:'XYZ',title:'single',atoms:1,
        coords:new Float32Array(3),rows:[[0,0,null,null,null,null]]}));true""")
    assert p.js("['mdPrev','mdPlay','mdNext','mdLoop','mdSpeed','mdSeek','mdToMain','mdToCx','mdToVmd'].every(id=>$(id).disabled)")
    click('mdAddPair',"filePickers.at(-1)==='mdInput' && !$('mdInput').accept.includes('.bdrun')")
    click('mdClose',"!$('mdStudio').open")
    assert p.js("!errorsDuringClicks.length"),p.js("errorsDuringClicks")
    print('PASS button inventory, file routes, camera, selections, distance, styles, dialogs, history and playback tabs')


if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),Static) as http:
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with browser() as page:
                page.call('Page.addScriptToEvaluateOnNewDocument',source=INSTRUMENT)
                page.call('Page.navigate',url=f'http://127.0.0.1:{http.server_port}/')
                exercise(page)
        finally:
            http.shutdown()
