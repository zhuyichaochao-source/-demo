"""Exercise the real panel and model bridge with a local ChimeraX transport fixture."""
from browser_chimerax import application, submit, wait


def exercise(page):
    page.js("""(()=>{
      const fetchLocal=window.fetch
      window.patches=[]
      window.selected=[]
      window.balls=0
      window.fetch=async(url,opts)=>{
        if(url!=='/chimerax')return fetchLocal(url,opts)
        const {id,patch={}}=JSON.parse(opts.body)
        if(patch.show_as||patch.color)patches.push(patch)
        if(patch.show_as&&patch.scope==='selected')balls=selected.length
        const summary={atoms:327,residues:46,chains:1,total:1,frame:1,selected:selected.length,
            style:'丝带',mode:'desktop',selected_ball_stick:balls}
        return new Response(JSON.stringify({id,summary,selected}))
      }
    })()""")
    page.js("bioChimeraX.join('local-fixture')")
    page.js("bioChimeraX.open()")
    wait(page,"$('cxPanel').open && $('cxSelectedBall').disabled")
    page.js("selected=[2,3];bioChimeraX.perform('cx_status',[])")
    wait(page,"!$('cxSelectedBall').disabled")
    page.click('#cxSelectedBall')
    wait(page,"bioChimeraX.context().selected_ball_stick===2 && $('cxBody').getAttribute('aria-busy')==='false'")
    assert page.js("patches")==[dict(show_as='球棍',scope='selected')]
    assert page.js("bioChimeraX.context().style")== '丝带'
    page.click('#cxClose')
    page.js('balls=0;patches=[];true')
    submit(page,'让 ChimeraX 选区显示为球棍，再染成蓝色',('cx_show_as','selected','球棍'),('cx_color','selected','蓝'))
    assert page.js('patches')==[dict(scope='selected',show_as='球棍'),dict(scope='selected',color='蓝')]
    receipt=page.js('bioFlow.turns().at(-1).receipts[0]')
    assert receipt['verification']==dict(check='chimerax-selection',style='球棍',affected=2),receipt
    assert not page.errors,page.errors
    print('PASS local ChimeraX panel, empty selection, selected-only action, model routing, receipt and color scope')


if __name__=='__main__':
    with application() as p:
        exercise(p)
