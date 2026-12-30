"""Exercise the actual workbench and store. Inspect mocked model inputs only."""
import base64
import json
import os
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch
from browser_smoke import browser, QuietHandler, server
import desk_hub
import skill_profiles

DOCUMENT=(Path(__file__).resolve().parents[1]/'.agents/skills/bio-research-workflow/SKILL.md').read_text('utf8')
BUNDLED='【网页与选区】'+DOCUMENT.split('\n## 网页与选区\n',1)[1].split('\n## ',1)[0].strip()


def check(p,home,seen):
    p.socket.settimeout(55)
    def ready():
        p.wait("window.bioSkills && window.bioFlow?.enabled && v.fullViewer && !$('bd-skill-upload').disabled")
        p.js('v.ready()')
        assert not p.js("document.body.innerText.includes('Skill C') || !!$('pv-skill') || !!$('bd-skill-select')")
    def show():
        if p.js("$('pv-panel-settings').hidden"):
            p.click('#pv-config')
        p.wait("!$('pv-panel-settings').hidden && !$('bd-skill-upload').disabled")
    def shot(name):
        if not os.getenv('BIO_TEST_SCREENSHOTS'):return
        img=p.call('Page.captureScreenshot',format='png',fromSurface=True)
        (Path(os.environ['BIO_TEST_SCREENSHOTS'])/(name+'.png')).write_bytes(base64.b64decode(img['data']))
    def upload(filename,data,valid=True):
        doc=home/filename
        doc.write_text(data,encoding='utf8')
        p.call('Page.setInterceptFileChooserDialog',enabled=True)
        p.click('#bd-skill-upload')
        root=p.call('DOM.getDocument')['root']['nodeId']
        el=p.call('DOM.querySelector',nodeId=root,selector='#bd-skill-file')['nodeId']
        p.call('DOM.setFileInputFiles',nodeId=el,files=[str(doc)])
        p.call('Page.setInterceptFileChooserDialog',enabled=False)
        if valid:
            p.wait("$('bd-skill-editor').open && !$('bd-skill-save').disabled")
            assert p.js("$('bd-skill-name').value")==doc.stem
            assert p.js("$('bd-skill-text').value")==data
        else:
            p.wait("!$('bd-skill-editor').open && $('bd-skill-status').textContent.includes('UTF-8')")
    def expect(profile=None):
        if p.js("!$('pv-panel-settings').hidden"):
            p.click('#pv-config')
        n=len(seen)
        p.submit('列出工作区的基本信息')
        assert len(seen)==n+1 and seen[-1]==(profile is None,profile),[len(seen),n]
        assert not p.js("JSON.stringify(bioFlow.turns()).includes('先总结结果')")
    def save():
        p.click('#bd-skill-save')
        p.wait("!$('bd-skill-editor').open && !$('bd-skill-upload').disabled")
    p.call('Page.navigate',url='http://'+server.host+'/#workspace='+p.workspace)
    ready()
    show()
    p.wait("$('bd-skill-upload').textContent==='上传 Skill'")
    assert p.js("$('bd-skill-edit').hidden && $('bd-skill-current').hidden && !$('bd-skill-text').value")
    assert p.js("$('flowMode').textContent==='科研工作流'")
    p.click('#quickMode')
    p.wait("$('pv-skill-settings').hidden && !bioFlow.enabled")
    p.click('#flowMode')
    p.wait("!$('pv-skill-settings').hidden && bioFlow.enabled")
    p.js("provider.value='local';provider.dispatchEvent(new Event('change'));true")
    p.wait("selectedModel()==='test'")
    shot('BioDesk-Skills')
    expect()
    show()
    upload('invalid.md','   ',False)
    data='# 汇报格式\n先总结结果，再列出主要数值和单位。'
    upload('组会汇报.md',data)
    assert p.js("$('bd-skill-delete').hidden")
    save()
    p.wait("$('bd-skill-current').textContent==='组会汇报'")
    p.click('#bd-skill-edit')
    p.wait("$('bd-skill-editor').open")
    body=data+'\n用一句话说明局限，区分实测与推断。'
    p.js("$('bd-skill-text').value="+json.dumps(body)+";$('bd-skill-text').dispatchEvent(new Event('input',{bubbles:true}));true")
    shot('BioDesk-Skill-Editor')
    save()
    print('PASS hidden default, real bundled prompt, invalid file, upload, edit and save',flush=True)
    p.call('Page.reload',ignoreCache=True)
    ready()
    show()
    p.wait("$('bd-skill-current').textContent==='组会汇报'")
    p.js("provider.value='local';provider.dispatchEvent(new Event('change'));true")
    p.wait("selectedModel()==='test'")
    expect(dict(name='组会汇报',text=body))
    show()
    upload('第二版.txt','请使用短句。')
    p.click('#bd-skill-cancel')
    assert p.js("$('bd-skill-current').textContent==='组会汇报'")
    upload('第二版.txt','请使用短句。')
    save()
    assert len(skill_profiles.request(dict(op='list'))['profiles'])==1
    expect(dict(name='第二版',text='请使用短句。'))
    print('PASS reload, cancel, replacement without mixing instructions, no skill in chat history',flush=True)
    p.click('#pv-language')
    p.wait("document.documentElement.lang==='en'")
    show()
    p.wait("$('bd-skill-upload').textContent==='Replace file'")
    p.click('#bd-skill-edit')
    p.wait("$('bd-skill-editor').open")
    assert p.js("$('bd-skill-text').value")=='请使用短句。'
    state=skill_profiles.request(dict(op='list'))
    skill_profiles.request(dict(op='save',revision=state['revision'],id=state['active'],name='新版本',text='按表格列出。'))
    p.click('#bd-skill-save')
    p.wait("$('bd-skill-save').textContent==='Confirm replacement' && !$('bd-skill-error').hidden")
    assert p.js("$('bd-skill-text').value")=='请使用短句。'
    p.click('#bd-skill-cancel')
    p.wait("$('bd-skill-current').textContent==='新版本'")
    p.click('#bd-skill-edit')
    p.wait("$('bd-skill-editor').open")
    p.click('#bd-skill-delete')
    assert p.js("$('bd-skill-editor').open")
    p.click('#bd-skill-delete')
    p.wait("!$('bd-skill-editor').open && $('bd-skill-current').hidden && $('bd-skill-upload').textContent==='Upload skill'")
    expect()
    assert not p.errors,p.errors
    print('PASS English UI, concurrent change, confirmed removal, restored original prompt',flush=True)


if __name__=='__main__':
    records=[]
    def complete(data,messages,**kwargs):
        records.append((BUNDLED in messages[0]['content'],json.loads(messages[-1]['content']).get('user_skill')))
        return {'choices':[{'message':{'content':json.dumps({'answer':'ok'})}}]}
    with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,BIODESK_HOME=folder,BIODESK_TOOL_MODE='json'), \
            server.ThreadingHTTPServer(('127.0.0.1',0),QuietHandler) as http:
        server.host=server.workbench.HOST=f'127.0.0.1:{http.server_port}'
        http.desk=desk_hub.Workspace()
        threading.Thread(target=http.serve_forever,daemon=True).start()
        try:
            with patch.object(server,'complete',complete), \
                    patch.object(server,'catalog',return_value={'models':['test'],'preferred':'test'}),browser() as page:
                page.workspace=http.desk.secret
                check(page,Path(folder),records)
        finally:
            http.desk.exchange({'op':'exit'})
            http.shutdown()
