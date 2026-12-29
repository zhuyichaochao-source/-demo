"""Optional replay of synthetic tasks with the actual browser table module."""
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

import workflow

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(os.environ.get('BIODESK_V2_SESSIONS',''))
# The bridge operates on numeric files only. Each call reparses its own fixture.
BRIDGE="""
global.window={}
require('./table_actions.js')
const {read,parseTable}=window.bioTables
const input=require('node:readline').createInterface({input:process.stdin})
input.on('line',s=>{
  const [backend,tool,args,data]=JSON.parse(s), name=args[0]
  try {
    const file={name,backend,...parseTable(name,data,backend)}
    console.log(JSON.stringify(read(file,tool,args)))
  }catch(e){console.log(JSON.stringify({ok:false,error:e.message}))}
})
"""


@unittest.skipUnless(shutil.which('node') and SOURCE.is_file(),'optional local V2 synthetic data and Node required')
class Replay(unittest.TestCase):
    def test_frame_joins_without_supplied_time(self):
        counts=dict(files_frame_log=0,files_step_frame=0,files_curve_peak=0)
        errors=[]
        with subprocess.Popen(['node','-e',BRIDGE],cwd=ROOT,stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True,encoding='utf-8') as proc, gzip.open(SOURCE) as stream:
            for bundle in map(json.loads,stream):
                group=bundle['group']
                if group not in counts:continue
                turn=bundle['turns'][0]
                messages=turn['messages']
                payload=json.loads(messages[1]['content'])
                query=payload['request']
                # Replay archived structured calls. For frame-based lookups use the
                # fixture's frame index as input and pass the live returned step on.
                actions=[json.loads(m['content']) for m in messages if m['role']=='assistant']
                if group=='files_frame_log':
                    name,at,_=actions[1]['call']['args']
                    rows=(line.split() for line in turn['setup']['files'][name].splitlines()
                          if line and not line.startswith(('#','@')))
                    frame,=[int(row[2]) for row in rows if float(row[0])==at]
                    query=f'用第 {frame} 帧的步号查日志温度。'
                    actions[1]['call']=dict(tool='lookup',args=[name,'frame',frame,'step'])
                def decide(_):
                    action=actions.pop(0)
                    if group=='files_frame_log' and received and 'call' in action:
                        action['call']['args'][1]=received[-1][1]['value']
                    return action
                context=dict(payload['workspace'],web_api=2)
                expected=[json.loads(m['content'])['receipt']['result'] for m in messages[2:]
                          if m['role']=='user' and 'receipt' in json.loads(m['content'])][-1]
                received=[]
                def exchange(backend,call):
                    args=call['args']
                    data=turn['setup']['files'][args[0]]
                    print(json.dumps([backend,call['tool'],args,data]),file=proc.stdin,flush=True)
                    reply=json.loads(proc.stdout.readline())
                    if reply['ok']:received.append((args[0],reply['result']))
                    return reply
                try:
                    event=workflow.run(dict(context=context,query=query),exchange,decide)
                    self.assertEqual(event['type'],'answer',event)
                    self.assertTrue(received,event)
                    name,result=received[-1]
                    self.assertEqual(name,expected['file'])
                    if isinstance(result,dict):
                        self.assertEqual(result['column'],expected['column'])
                        self.assertEqual(result['x'],expected['x'])
                        result=result['value']
                    self.assertEqual(result,expected['value'])
                    counts[group]+=1
                except (ValueError,AssertionError,KeyError) as exc:
                    if len(errors)<6:errors.append((query,str(exc)[:140]))
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=10),0)
        self.assertEqual(counts,dict.fromkeys(counts,250),errors)
