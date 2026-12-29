"""Optional real-browser geometry checks. Same environment as browser_smoke.py."""
import json
from pathlib import Path
from unittest.mock import patch

import browser_smoke as smoke
from test_workflow import scripted


def geometry_model():
    """Script tool choices only. Follow-up values come from actual browser receipts."""
    def pymol(*args):
        return scripted(('pymol', *args))

    def vmd(*args):
        return scripted(('vmd', *args))

    plans = iter([
        pymol('translate','B',2,0,0,'current'),
        pymol('measure_geometry','distance','#2,#10'),
        pymol('undo_transform'),
        pymol('rotate','B','z',90,'origin','current'),
        pymol('turn','y',30),
        scripted(ask='confirmation'),
        vmd('trajectory_stats','current','rmsd','all',1,0,1),
        vmd('atom_rmsf','current','all',1,0,1,0),
        vmd('frame_xyz','current',5,2),
        vmd('atom_rmsf','current','selected',2,6,0,0),
        'align', 'row', 'stale',
        pymol('pdb_distance','motion.xyz',1,2,2),
        vmd('frame_xyz','motion.xyz',8,2),
        vmd('frame_xyz','motion.xyz',2,2),
        'jump',
        vmd('trajectory_stats','current','distance','#1,#3',1,0,1),
        'ties',
        pymol('translate','#2',1,2,0,'all'),
        pymol('reset_coordinates'),
    ])
    decide = mode = None

    def complete(data,messages,**_):
        nonlocal decide,mode
        last=json.loads(messages[-1]['content'])
        if 'request' in last:
            mode=next(plans)
            decide=mode
            previous=last['workspace'].get('previous_geometry')
            if mode in ('align','row','ties'):
                args=previous['args'].copy()
                if mode=='align':
                    assert previous['tool']=='atom_rmsf' and args[1:5]==['selected',2,6,0]
                    args[4]=3
                decide=vmd(previous['tool'],*args)
            elif mode=='stale':
                assert previous=={'stale':True},previous
                decide=scripted(ask='scope',text='上次测量的范围已变化，请重新指定。')
            elif mode=='jump':
                decide=vmd('trajectory_stats','current','distance','#1,#2',1,0,1)
        if 'receipt' in last and mode in ('row','ties','jump'):
            r=last['receipt']['result']
            if mode=='row':
                atom=r['atoms'][1]
                action={'answer':f"第 {r['start']}–{r['end']} 帧，第 2 项为 #{atom['serial']}，RMSF {atom['value']} Å"}
            elif mode=='ties':
                tied=[str(i) for i,x in enumerate(r['values'],r['start']) if x==r['max']]
                action={'answer':'最大值对应第 '+'、'.join(tied)+' 帧'}
            else:
                action={'call':{'tool':'frame','args':[r['max_frame']]}}
                mode=None
        else:
            action=decide(messages)
        return {'choices':[{'message':{'content':json.dumps(action)}}]}
    return complete


def exercise(page,folder,complete):
    page.wait("document.readyState==='complete' && window.bioFlow?.enabled && window.geometryUI")
    page.js("provider.value='local';provider.dispatchEvent(new Event('change'))")
    page.wait("selectedModel()==='test'")
    page.js("model.selectedIndex=1;model.dispatchEvent(new Event('change'));choose([1,9],false,false)")
    def last_tool(answer):
        step=page.js("""(() => {
            const trace=$('log').lastElementChild.previousElementSibling
            if(!trace?.classList.contains('trace'))return null
            return JSON.parse(trace.querySelector('details pre').textContent)
        })()""")
        assert step and step['receipt']['ok'],(step,answer)
        return step['call']['tool']
    initial=page.js("({coords:atoms.map(a=>[a.x,a.y,a.z]),view:v.getView(),pdb:samples[idx]})")
    assert initial['coords'][9]==[0,5,0]
    answer=page.submit("把 B 链沿模型 X 轴平移 2 Å，镜头固定")
    assert last_tool(answer)=='translate',answer
    assert page.js("atoms[9].x===2 && atoms[1].x===0 && chosen.size===2")
    assert page.js("v.getView()")==initial['view']
    assert page.js("samples[idx]")==initial['pdb']
    read=page.submit("查看 #2,#10 的距离")
    assert '5.385165' in read,read
    page.submit("撤销上次坐标变换")
    assert page.js("atoms.map(a=>[a.x,a.y,a.z])")==initial['coords']
    page.submit("把 B 链绕 Z 轴旋转 90°，以原点为中心")
    assert page.js("Math.abs(atoms[9].x+5)<1e-8 && Math.abs(atoms[9].y)<1e-8")
    assert page.js("v.getView()")==initial['view']
    page.click('#geometryOpen')
    page.click('#geoUndo')
    assert page.js("!bioGeometry.dirty")
    page.submit('把镜头绕 Y 轴转 30 度')
    assert page.js("v.getView()")!=initial['view']
    assert page.js("atoms.map(a=>[a.x,a.y,a.z])")==initial['coords']
    page.submit('把选区平移 (9,0,0)，等我确认')
    page.click('#geoApply')
    page.click('#confirmAction')
    page.wait("!$('go').disabled")
    assert page.js("atoms[9].x===1 && atoms[1].x===1 && $('log').lastElementChild.textContent.includes('已变化')")
    page.click('#geoReset')
    page.click('#geomSeries')
    page.click('#geoDemo')
    page.wait("!$('geoPlot').hidden && frames.length===7")
    page.click('#geoMaximum')
    page.wait("frameNo===3 && $('geoCursor').textContent.includes('7 Å')")
    page.js("window.copies=[];saveFile=(blob,name)=>blob.text().then(text=>copies.push({name,text}))")
    page.click('#geoCSV')
    page.wait("copies.length===1")
    csv=page.js('copies[0].text')
    assert '4,7\n' in csv and len(csv.splitlines())==8,csv
    page.click('#geomTransform')
    page.js("$('geoScope').value='B';$('geoScope').dispatchEvent(new Event('change'));$('geoY').value='2';$('geoX').value='0'")
    page.click('#geoApply')
    assert page.js("atoms[9].y===9")
    page.js("window.analysisDesk.jump(3)")
    assert page.js("atoms[9].y===6.1")
    page.js("window.analysisDesk.jump(4)")
    assert page.js("atoms[9].y===9")
    page.click('#geoPDB');page.click('#geoXYZ')
    page.wait('copies.length===3')
    assert page.js("bioMath.parse('out.pdb',copies.find(c=>c.name.endsWith('pdb')).text).frames[3][9][1]===9")
    assert page.js("bioMath.parse('out.xyz',copies.find(c=>c.name.endsWith('xyz')).text).frames[3][9][1]===9")
    page.click('#geoReset')
    assert page.js("atoms[9].y===7")
    page.click('#geomClose')
    answer=page.submit('分析当前轨迹全部原子相对第 1 帧的叠合 RMSD')
    assert last_tool(answer)=='trajectory_stats' and '刚体叠合' in answer,answer
    page.js("document.querySelector('#log .reportLink:last-child').click()")
    page.wait("!$('geoPlot').hidden && $('geoMetric').value==='rmsd'")
    page.click('#geomClose')
    before=page.js('JSON.stringify(atoms.map(a=>[a.x,a.y,a.z]))')
    answer=page.submit('计算当前轨迹全部原子相对第 1 帧的叠合 RMSF')
    assert last_tool(answer)=='atom_rmsf' and '逐原子 RMSF' in answer,answer
    page.js("Array.from(document.querySelectorAll('#log .reportLink')).at(-1).click()")
    page.wait("!$('geoPlot').hidden && $('geoMetric').value==='rmsf'")
    page.click('#geoMaximum')
    assert page.js("frameNo===3 && $('geoCursor').textContent.startsWith('#')")
    page.click('#geoCSV')
    page.wait('copies.length===4')
    assert page.js("copies.at(-1).text.startsWith('serial,rmsf_angstrom,reference_frame')")
    assert page.js('JSON.stringify(atoms.map(a=>[a.x,a.y,a.z]))')==before
    page.click('#geomTransform')
    page.js("$('geoScope').value='all';$('geoScope').dispatchEvent(new Event('change'));$('geoMethod').value='center_coordinates';$('geoMethod').dispatchEvent(new Event('change'))")
    page.click('#geoApply')
    assert page.js("bioMath.center(atoms.map(bioMath.xyz)).every(n=>Math.abs(n)<1e-8)")
    page.click('#geoUndo')
    assert page.js('JSON.stringify(atoms.map(a=>[a.x,a.y,a.z]))')==before
    page.js("$('geoMethod').value='align_coordinates';$('geoMethod').dispatchEvent(new Event('change'));$('geoRange').value='all'")
    page.click('#geoApply')
    assert page.js("bioGeometry.dirty && frameNo===3")
    page.click('#geoUndo')
    assert page.js('JSON.stringify(atoms.map(a=>[a.x,a.y,a.z]))')==before
    page.click('#geomClose')
    page.submit('不切帧，读取第 5 帧 #2 的位置')
    assert page.js('frameNo===3')
    page.js("choose([0,1,4,9],false,false)")
    answer=page.submit('求当前轨迹选区第 2 至 6 帧的未叠合 RMSF')
    assert last_tool(answer)=='atom_rmsf' and '未叠合' in answer,answer
    answer=page.submit('同一范围，先叠合到第 3 帧再算 RMSF')
    assert last_tool(answer)=='atom_rmsf' and '叠合到第 3 帧' in answer and '2–6' in answer,answer
    answer=page.submit('刚才的 RMSF 第 2 行是多少')
    assert '第 2 项为 #2，RMSF' in answer and '2–6' in answer,answer
    assert '第 2 项为 #2，RMSF' in page.js("$('log').lastElementChild.innerText")
    page.js("choose([1,2,3],false,false)")
    answer=page.submit('沿用上次范围，再算未叠合 RMSF')
    assert '上次测量' in answer and '已变化' in answer,answer
    xyz=Path(folder)/'motion.xyz'
    xyz.write_text('3\nA\nC 0 0 0\nO 1 0 0\nN 0 1 1\n3\nB\nC 0 0 0\nO 3 0 0\nN 0 1 1\n')
    page.upload(xyz)
    result=page.submit('查 motion.xyz 第 2 帧原子 1 和 2 的距离')
    assert last_tool(result)=='pdb_distance' and '3 Å' in result,result
    result=page.submit('读 motion.xyz 第 8 帧 #2 的坐标')
    assert '帧号须为 1 至 2 的整数' in result,result
    failure=page.js("JSON.parse($('log').lastElementChild.previousElementSibling.querySelector('details.failure pre').textContent)")
    assert failure['call']=={'tool':'frame_xyz','args':['motion.xyz',8,2]}
    assert not failure['receipt']['ok'] and failure['receipt']['error'] in result
    result=page.submit('那就在末帧读同一个原子吧')
    assert last_tool(result)=='frame_xyz' and 'motion.xyz' in result,result
    assert page.js("frameNo===3")
    node=page.call("DOM.getDocument")["root"]["nodeId"]
    selector=page.call("DOM.querySelector",nodeId=node,selector="#file")
    page.call("DOM.setFileInputFiles",nodeId=selector['nodeId'],files=[str(xyz)])
    page.wait("frames.length===2 && atoms.length===3 && frameNo===0")
    assert page.js("atoms[0].serial===1 && !bioGeometry.dirty")
    answer=page.submit('计算当前轨迹 #1,#2 的逐帧距离，跳到最大值帧')
    assert "最大 3 Å" in answer and page.js("frameNo===1 && atoms[1].x===3"),answer
    page.submit('计算当前轨迹 #1,#3 的逐帧距离')
    answer=page.submit('哪些帧并列最大')
    assert '最大值对应第 1、2 帧' in page.js("$('log').lastElementChild.innerText"),answer
    page.submit('把 #2 所有帧的原子坐标平移 (1,2,0)')
    assert page.js('atoms[1].x===4 && atoms[1].y===2')
    page.js('window.analysisDesk.jump(1)')
    assert page.js('atoms[1].x===2 && atoms[1].y===2')
    page.submit('恢复原始坐标')
    assert page.js('atoms[1].x===1 && atoms[1].y===0')
    assert not page.errors,page.errors
    assert len({id(call.args[1]) for call in complete.call_args_list})==21
    print('Browser geometry passed: atom edits, camera, stale approval, centering, alignment, RMSF, statistics, picking, PDB/XYZ/CSV, attachment isolation and XYZ playback.')


if __name__=='__main__':
    with patch.object(smoke,'exercise',exercise), patch.object(smoke,'model_stub',geometry_model):
        smoke.main()
