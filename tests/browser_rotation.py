"""Reproduce the multi-turn 1CRN case with real web dispatch, without model APIs."""
from unittest.mock import patch
import json

import browser_smoke as smoke


GOAL='以我现在选中的原子为中心按照x轴旋转九十度'
ROTATION={'tool':'rotate','args':['all','x',90,'#238','current']}
SCOPE={'ask':'请指定旋转对象。','fields':['geo_scope']}
QUESTION={'ask':'将整个蛋白质以选中原子为中心绕 X 轴转 90 度？','fields':['confirmation'],
          'proposal':{'backend':'pymol','call':ROTATION}}


def model_stub():
    # The adapter sends pre-recorded decisions. It cannot edit browser state.
    decisions=iter([SCOPE,QUESTION,{'answer':'已执行'},
                    {'use':'pymol'},{'call':{'tool':'undo_transform','args':[]}},{'answer':'已撤销'},
                    SCOPE,QUESTION,{'use':'pymol'},{'call':ROTATION},{'answer':'已执行'},
                    QUESTION,QUESTION])
    def complete(data,messages,**kw):
        if 'context' not in data:
            return {'choices':[{'message':{'content':'[]'}}]}
        action=next(decisions)
        return {'model':'test','choices':[{'message':{'content':json.dumps(action)}}]}
    return complete


def exercise(page,folder,model):
    page.wait("window.bioFlow?.enabled && atoms.length===327")
    page.js("provider.value='local';provider.dispatchEvent(new Event('change'))")
    page.wait("selectedModel()==='test'")
    page.js("choose([atoms.findIndex(a=>a.serial===238)],false,false)")
    page.wait("bioGeometry.context().selected_serials[0]===238")
    def xyz():
        return page.js('atoms.map(a=>[a.x,a.y,a.z])')
    before=xyz()
    view=page.js("v.getView()")
    pivot=page.js("atoms.findIndex(a=>a.serial===238)")
    source=page.js("samples[idx]")
    for provider,button in [('local',True),('cloud',False)]:
        if provider=='cloud':
            page.js("provider.value='cloud';provider.dispatchEvent(new Event('change'))")
            page.wait("selectedModel()==='test'")
        page.submit(GOAL)
        page.submit('整个蛋白质')
        assert xyz()==before
        assert page.js("!$('pendingAction').hidden && $('pendingText').textContent.includes('#238')")
        if button:
            page.click('#confirmAction')
            page.wait("!$('go').disabled && $('pendingAction').hidden")
        else:
            page.submit('是的')
        last=page.js("bioFlow.turns().at(-1)")
        assert last['status']=='answer' and len(last['receipts'])==1,last
        row=last['receipts'][0]
        assert row['ok'] and row['call']==ROTATION and row['result']['atoms']==327,row
        args=[m.args for m in model.call_args_list if 'context' in m.args[0]][-1]
        data, messages = args
        history=json.loads(messages[1]['content'])['previous_question']
        assert history['query']=='整个蛋白质' and history['dialogue'][0]['query']==GOAL
        assert history.get('confirmed',False) is button and data['provider']==provider
        assert json.loads(messages[-2]['content'])['receipt']['ok']
        after=xyz()
        assert len(after)==len(before)==327 and after[pivot]==before[pivot]
        _,cy,cz=before[pivot]
        err=max(max(abs(a-x),abs(b-(cy-z+cz)),abs(c-(cz+y-cy)))
                for (a,b,c),(x,y,z) in zip(after,before))
        assert err<1e-9 and sum(v!=w for v,w in zip(before,after))==326,err
        assert page.js("v.getView()")==view and page.js("samples[idx]")==source
        print(provider, 'button' if button else 'typed', '1CRN whole-structure rotation passed, max error',err)
        if button:
            page.submit('撤销')
            assert xyz()==before
    page.submit(GOAL+'，先等我确认')
    page.click('#cancelAction')
    assert xyz()==after and page.js("$('pendingAction').hidden")
    page.submit(GOAL+'，先等我确认')
    page.js("choose([0],false,false)")
    calls=model.call_count
    page.click('#confirmAction')
    page.wait("$('pendingAction').hidden")
    assert model.call_count==calls and xyz()==after
    assert not page.errors
    print('Cancellation and selection change passed.')


if __name__=='__main__':
    with patch.object(smoke,'exercise',exercise),patch.object(smoke,'model_stub',model_stub):
        smoke.main()
