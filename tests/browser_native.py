"""Chromium integration test: native tool wire format and a lost receipt reply.

A fake provider replaces only the remote HTTP connection. The browser, host,
OpenAI-compatible request builder and all local operations use product code.
"""
import json
import threading
from unittest.mock import patch

import browser_smoke as smoke
from test_native_tools import FakeProvider, call, response

server=smoke.server


def exercise(page,model):
    page.wait("window.bioFlow?.enabled && atoms.length===327")
    page.js("provider.value='local';provider.dispatchEvent(new Event('change'))")
    page.wait("selectedModel()==='test'")
    page.js("choose([atoms.findIndex(a=>a.serial===238)],false,false)")
    page.wait("bioGeometry.context().selected_serials[0]===238")
    # Drop a successful receipt POST after the server returned the next action.
    # Retrying the same nonce must not execute that action twice.
    page.js("""window.rawNativeFetch=window.fetch
      window.lostReplies=0
      window.fetch=async function(url,opts){
        const reply=await rawNativeFetch.call(window,url,opts)
        if(!window.lostReplies && String(url).endsWith('/workflow') &&
            opts?.body && JSON.parse(opts.body).receipt){
          window.lostReplies++
          await reply.text()
          throw Error('simulated lost response')
        }
        return reply
      }""")
    page.submit('以当前选中的原子为中心，把整个结构绕 X 轴转 90 度。然后将选中的原子改为蓝色。')
    turn=page.js('bioFlow.turns().at(-1)')
    assert turn['status']=='answer',turn
    assert page.js('window.lostReplies')==1
    assert len(model.requests)==3
    assert turn['inference']['protocol']=='native' and turn['inference']['usage']['total_tokens']==81
    assert page.js('bioGeometry.context().undo_depth')==1
    assert page.js('dyes.get(atoms.findIndex(a=>a.serial===238))===colors.蓝')
    assert page.js("!sessionStorage.getItem('biodesk.tool-progress.v2')")
    rot,color=turn['receipts']
    assert [rot['call_id'],color['call_id']]==['rotation','paint']
    assert rot['verification']['atoms']==327 and rot['verification']['max_error_A']<1e-9
    assert color['verification']=={'check':'atom_state','atoms':1}
    for step,request in zip((rot,color),model.requests[1:]):
        message=request['messages'][-1]
        assert message['role']=='tool' and message['tool_call_id']==step['call_id']
        receipt=json.loads(message['content'])['receipt']
        assert receipt['executor']['surface']=='web' and 'PyMOL' not in receipt['executor']['engine']
    print('Native transport and lost-response recovery passed. Verified 327 coordinates and one atom color.')


def main():
    model=FakeProvider(
        response(None,call('rotation','pymol__rotate',scope='all',axis='x',angle_deg=90,
                           center='#238',frames='current')),
        response(None,call('paint','pymol__color',scope='selected',color='蓝')),
        response('已旋转，已染色。'))
    with server.ThreadingHTTPServer(('127.0.0.1',0),smoke.QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.object(server,'catalog',return_value={'models':['test']}), \
                    patch.object(server,'connection',return_value=(model,{},'/v1')),smoke.browser() as page:
                page.call('Page.navigate',url='http://'+server.host+'/')
                exercise(page,model)
        finally:
            http.shutdown()


if __name__=='__main__':
    main()
