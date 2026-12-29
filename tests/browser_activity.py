"""Offline end-to-end checks for operation references. Uses the browser_smoke harness."""
import base64
import json
import os
from pathlib import Path
import threading
import time
from unittest.mock import patch

from browser_smoke import browser,server,QuietHandler
from test_workflow import scripted


def include_contract(messages):
    """Simulate a model browsing old actions before operating on the original atoms."""
    start=json.loads(messages[1]['content'])
    ctx=start['workspace']
    assert ctx['operation_count']>8 and len(ctx['recent_operations'])==8
    assert not any(e['action']=='color' for e in ctx['recent_operations'])
    assert 'operations' not in ctx['shared'].get('web',{})
    raw=json.dumps(messages)
    assert 'NEVER_SEND' not in raw and 'ATOM      1 ' not in raw and 'indices' not in raw
    last=json.loads(messages[-1]['content'])
    if 'workspace' in last:return {'use':'pymol'}
    if 'dispatch' in last:
        assert 'operation_history' in last['interfaces']
        return {'call':{'tool':'operation_history','args':[ctx['recent_operations'][0]['id']]}}
    result=last['receipt']
    assert result['ok'],result
    if 'items' in result['result']:
        row=next(e for e in result['result']['items'] if e['action']=='color')
        assert row['count']==4 and row['color']=='蓝' and 'ids' not in row
        return {'call':{'tool':'show_as','args':[row['target'],'spheres']}}
    assert result['result']['count']==4
    return {'answer':'已改成球体'}


def model_stub(data,messages,**_):
    return {'choices':[{'message':{'content':json.dumps(include_contract(messages))}}]}


def screenshot(p,name,width,height):
    folder=os.getenv('BIO_TEST_SCREENSHOTS')
    if not folder:return
    p.call('Emulation.setDeviceMetricsOverride',width=width,height=height,deviceScaleFactor=1,mobile=False)
    time.sleep(.2)
    raw=p.call('Page.captureScreenshot',format='png')['data']
    (Path(folder)/name).write_bytes(base64.b64decode(raw))
    assert p.js("$('historyPanel').scrollWidth<=$('historyPanel').clientWidth")
    p.call('Emulation.clearDeviceMetricsOverride')


def exercise(p,model):
    def submit(request,step=None,*,error=None):
        # The fixture supplies only the model decision. Validate the actual
        # browser/host receipt as well as the resulting scene below.
        assert not model.called
        decide=scripted(step) if step else scripted(ask='operation')
        receipts=[]
        def complete(data,messages,**_):
            last=json.loads(messages[-1]['content'])
            if 'receipt' in last:receipts.append(last['receipt'])
            return {'choices':[{'message':{'content':json.dumps(decide(messages))}}]}
        model.side_effect=complete
        result=p.submit(request)
        assert model.called,result
        assert len(receipts)==int(step is not None),result
        if step:
            assert receipts[0]['ok'] is (error is None),receipts
            if error:assert error in receipts[0]['error'],receipts
        model.reset_mock()
        model.side_effect=model_stub
        return result

    p.wait("window.bioFlow?.enabled && document.readyState==='complete'")
    p.js("provider.value='local';provider.dispatchEvent(new Event('change'))")
    p.wait("selectedModel()==='test'")
    p.js("load(1)")
    p.click('#sequence button')
    p.click('#swatches button[title="染成蓝色"]')
    assert p.js("recommendations.snapshot().options.some(o=>o.id==='followColor')")
    p.click('#sequence button:last-of-type')
    p.click('#sequence button:nth-of-type(2)')
    before=p.js('[...chosen]')
    group=p.js("deskActivity.archive().find(e=>e.action==='color')")
    assert group['count']==4 and group['color']=='蓝'
    answer=submit('把刚才染色的那组原子改成球棍',('pymol','show_as',group['target'],'sticks'))
    assert p.js('[...overrides.keys()]')==[0,1,2,3],answer
    assert p.js('[...chosen]')==before
    assert p.js("deskActivity.archive().at(-1).by==='agent'")
    submit('把刚才染成蓝色的那些原子隐藏',('pymol','hide',group['target']))
    assert p.js('[...hiddenAtoms]')==[0,1,2,3]
    hidden=p.js("deskActivity.archive().findLast(e=>e.action==='hide')")
    submit('把刚才隐藏的原子显示出来',('pymol','show',hidden['target']))
    assert p.js('hiddenAtoms.size')==0
    p.click('#historyBtn')
    p.wait("$('historyPanel').open && !$('operationPane').hidden")
    screenshot(p,'desktop.png',1380,930)
    screenshot(p,'mobile.png',390,844)
    p.click('#operationList button[aria-label="引用操作 '+group['target']+'"]')
    assert p.js('field.value')=='聚焦操作 '+group['target']+' 的原子'
    assert p.js('[...chosen]')==before
    answer=submit('选中操作 '+group['target']+' 的原子',('pymol','restore_selection',group['target']))
    assert p.js('[...chosen]')==[0,1,2,3],answer
    # Atom serial #2, historical action #2 and the current selection are distinct.
    p.click('#sequence button:last-of-type')
    assert group['id']==2
    answer=submit('把 #2 染成绿色',('pymol','color','serial:#2','绿'))
    assert p.js("[...dyes].filter(([i,c])=>c===colors.绿).map(a=>a[0])")==[1],answer
    assert p.js('[...chosen]')==[8,9,10,11]
    answer=submit('把操作 #2 的原子染成蓝色',('pymol','color',group['target'],'蓝'))
    assert p.js("[...dyes].filter(([i,c])=>c===colors.蓝).map(a=>a[0])")==[0,1,2,3],answer
    assert p.js('[...chosen]')==[8,9,10,11]
    p.js('choose([1,9],false,false);distance(atoms[1],atoms[9]);choose([8],false,false)')
    pair=p.js("deskActivity.archive().findLast(e=>e.action==='measure')")
    submit('把刚才测距的两个原子染成红色',('pymol','color',pair['target'],'红'))
    assert p.js("[...dyes].filter(([i,c])=>c===colors.红).map(a=>a[0])")==[1,9]
    assert p.js('[...chosen]')==[8]
    p.js("choose([7],false,false)")
    color=p.js("deskActivity.archive().findLast(e=>e.action==='color').color")
    submit('把当前选区染成和刚才一样的颜色',('pymol','color','selected',color))
    assert p.js("dyes.get(7)===colors.红")
    before=p.js('deskActivity.archive().length')
    submit('继续')
    assert p.js('deskActivity.archive().length')==before
    assert not model.called
    print('PASS manual selection → dye → two different selections → history → style / hide / show / recall / measure / same color',flush=True)

    p.js("analysisDesk.demo()")
    p.js("analysisDesk.point(3)")
    p.js("frame(5)")
    point=p.js("deskActivity.archive().findLast(e=>e.action==='point')")
    result=submit('回到刚才点击的曲线对应帧',('vmd','frame',point['frame']))
    assert p.js('frameNo')==3,result
    assert not p.js("deskActivity.archive().some(e=>e.id==="+str(group['id'])+")")
    result=submit('聚焦操作 '+group['target']+' 的原子',('pymol','focus',group['target']),error='找不到')
    assert '找不到' in result,result
    assert p.js('frameNo')==3
    # The independent player displays an initial structure followed by frames 1–3.
    fake="""mdStudio.show('Replay');mdPlayer.set(mdFiles.validate({engine:'NAMD',title:'NEVER_SEND',
        initial:true,atoms:1,coords:new Float32Array(12),rows:[[0,0,null,null,null,null],[5,.01,100,-4,1,-3],
        [10,.02,118,-4,2,-2],[15,.03,91,-4,.5,-3.5]]}));true"""
    p.js(fake)
    p.click('#mdPeak')
    p.click('#mdClose')
    info=p.js('deskActivity.player()')
    assert info['frame']==2 and info['temperature_K']==118 and info['time_ps']==.02
    result=submit('读取独立回放当前帧的温度',('vmd','player_info',info['version']))
    assert '118 K' in result and '0.02 ps' in result,result
    record=p.js("deskActivity.archive().find(e=>e.action==='peak')")
    submit('回放面板跳到第 0 帧',('vmd','player_frame',info['version'],0))
    assert p.js("mdPlayer.index()===0&&$('mdStudio').open")
    p.click('#mdClose')
    jump=('vmd','player_frame',record['version'],record['frame'])
    submit('回到操作 #'+str(record['id'])+' 对应的帧',jump)
    assert p.js('mdPlayer.index()===2 && frameNo===3')
    p.click('#mdClose')
    p.js(fake)
    p.click('#mdClose')
    assert p.js('deskActivity.player().version')!=record['version']
    result=submit('回到操作 #'+str(record['id'])+' 对应的帧',jump,error='独立回放已切换')
    assert '独立回放已切换' in result and p.js('mdPlayer.index()===3'),result
    print('PASS curve → frame, independent replay frame 0, temperature, stale trajectory rejection',flush=True)

    p.js("load(1)")
    p.click('#sequence button')
    p.click('#swatches button[title="染成蓝色"]')
    p.js('for(let i=0;i<12;i++)choose([i%2+8],false,false)')
    assert not model.called
    answer=p.submit('对之前染色的原子改用球体显示')
    assert '已改成球体' in answer,answer
    assert p.js('overrides.size===4 && [0,1,2,3].every(i=>overrides.get(i)==="sphere") && chosen.has(9)')
    print('PASS model browses older entries, then applies style to exactly the original four atoms',flush=True)
    p.click('#historyBtn')
    p.click('#clearOperations')
    assert p.js('deskActivity.archive().length===0')
    p.click('#operationEnabled')
    p.click('#historyClose')
    p.js('choose([3],false,false)')
    assert p.js("!deskActivity.enabled && !deskActivity.archive().length")
    p.click('#historyBtn')
    p.click('#operationTab')
    p.click('#operationEnabled')
    p.click('#historyClose')
    p.js('for(let n=0;n<70;n++)choose([n%4],false,false)')
    assert p.js('deskActivity.archive().length===64')
    p.click('#clear')
    assert p.js('deskActivity.archive().length===0')
    p.js("choose([1,3],false,false);provider.value='rules';provider.dispatchEvent(new Event('change'))")
    assert p.js('deskActivity.archive().length===0')
    assert not p.errors,p.errors
    print('PASS disable, erase, cap, conversation clear and provider isolation',flush=True)


def main():
    with server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.object(server,'catalog',return_value={'models':['test']}), \
                 patch.object(server,'complete',side_effect=model_stub) as model, browser() as p:
                p.call('Page.navigate',url='http://'+server.host+'/')
                exercise(p,model)
        finally:http.shutdown()


if __name__=='__main__':main()
