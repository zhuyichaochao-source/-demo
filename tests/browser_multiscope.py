"""Exercise a noncontiguous selection of two of three local 1CRN structures."""
import math
import threading
from http.server import ThreadingHTTPServer

from browser_buttons import INSTRUMENT, Static, wait_native
from browser_smoke import browser


def exercise(page):
    wait_native(page)
    page.js("""window.scopeRoot=$('pv-native').shadowRoot
        window.bd=selector=>scopeRoot.querySelector(selector)
        window.scopeState=()=>viewerLayout.comparison.snapshot()
        window.checkedIds=()=>Array.from(scopeRoot.querySelectorAll('#bd-scope-group input:checked'),b=>b.value)
        window.selectValue=(el,value)=>{el.value=value;el.dispatchEvent(new Event('change',{bubbles:true}))}
        true""")
    page.click('#pv-compare')
    for ref in ('ref1','ref2'):
        page.js("$('pv-accession').value='1crn';true")
        page.click('.pv-reference button')
        page.wait(f"!$('pv-folder').disabled && bd('#bd-display-target').value==='{ref}' && !scopeState().busy")
    page.click('#pv-compare')
    page.wait("$('pv-panel-reference').hidden && !!bd('#bd-scope-group')")

    def scene():
        return {r['id']:r for r in page.js('v.referenceState().structures')}

    def scope(target):
        page.wait(f"""[bd('#bd-display-target'),$('pv-structure-target')].every(s=>s.value==='{target}') &&
            scopeState().target==='{target}' && !scopeState().busy""")
        expected=['main','ref1','ref2'] if target=='all' else target.split(',')
        assert page.js('checkedIds()')==expected
        assert page.js('scopeState().selected.map(r=>r.id)')==expected

    initial=scene()
    group='main,ref2'
    scope('ref2')
    page.js("bd('#bd-scope-group > summary').click()")
    page.wait("bd('#bd-scope-group').open")
    page.js("bd('#bd-scope-group input[value=main]').click()")
    scope(group)
    page.click('#pv-language')
    page.wait("bd('#bd-scope-group summary').textContent.includes('Select multiple')")
    scope(group)
    page.click('#pv-language')
    page.wait("bd('#bd-scope-group summary').textContent.includes('多选结构')")
    scope(group)
    print('PASS non-adjacent selection across both scope menus and language changes',flush=True)

    def check(**expected):
        scope(group)
        assert not page.js('scopeState().error'),page.js('scopeState().error')
        rows=scene()
        assert rows['ref1']==initial['ref1'],rows
        for name in group.split(','):
            for key,value in expected.items():
                assert rows[name][key]==value,(name,key,value,rows[name])
        return rows

    def button(value):
        selector=f'[data-bd-value="{value}"]'
        page.wait(f"bd('{selector}') && !bd('{selector}').disabled")
        page.js(f"bd('{selector}').click()")

    button('tube')
    check(type='tube')
    page.js("selectValue(bd('#bd-display-color'),'orange')")
    check(type='tube',color='orange')
    button('dynamics')
    check(animation='dynamics')
    button('clear')
    check(animation='clear')
    print('PASS subset style, color and animation leave the middle copy untouched',flush=True)

    page.click('#pv-compare')
    page.wait("!$('pv-panel-reference').hidden")
    assert page.js("+$('pv-move-step').value===5")
    page.click('#pv-move-x-plus')
    moved=check(type='tube',color='orange')
    for name in group.split(','):
        for key in ('offset','center'):
            start=initial[name][key]
            assert math.dist(moved[name][key],[start[0]+5,*start[1:]])<.01,moved[name]
    for visible in (False,True):
        page.click('#pv-ref-visible')
        check(visible=visible)
    page.js("selectValue($('pv-structure-target'),'ref1')")
    scope('ref1')
    page.js("selectValue(bd('#bd-display-target'),'all')")
    scope('all')
    assert not page.js('errorsDuringClicks'),page.js('errorsDuringClicks')
    assert not page.errors,page.errors
    print('PASS subset translation and visibility, then single and all targets',flush=True)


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
