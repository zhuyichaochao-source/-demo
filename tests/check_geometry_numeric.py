"""Optional numerical cross-check. Requires NumPy and Node, no molecular software."""
from pathlib import Path
import json
import subprocess
import numpy as np

PROGRAM="""
global.window={}
require('./geometry.js')
const m=window.bioMath
const input=JSON.parse(require('fs').readFileSync(0,'utf8'))
const results=input.map(({a,b,axis,angle,pivot})=>{
  const editor=m.editor(m.dataset(a.map((_,i)=>({serial:i+1})),[a],'xyz'))
  editor.change('rotate',a.map((_,i)=>i),[axis.join(','),angle,pivot.join(',')],1,'current')
  return [m.measure('rmsd',a,b),m.measure('raw_rmsd',a,b),editor.data.frames[0]]
})
process.stdout.write(JSON.stringify(results))
"""


def main():
    rng=np.random.default_rng(3119)
    cases=[]
    expected=[]
    for j in range(512):
        n=[1,2,3,4,9,15,29,80][j%8]
        x=rng.normal(0,11,(n,3))
        if j%9==0:x[:,1:]=1
        c=rng.uniform(-25,25,3)
        axis=rng.normal(size=3)
        axis/=np.linalg.norm(axis)
        angle=float(rng.choice([0,90,180,-180,rng.uniform(-540,540)]))
        u,v,w=axis
        skew=np.array([[0,-w,v],[w,0,-u],[-v,u,0]])
        radians=np.deg2rad(angle)
        rotation=np.eye(3)+np.sin(radians)*skew+(1-np.cos(radians))*(skew@skew)
        rotated=(x-c)@rotation.T+c
        y=rotated+rng.uniform(-15,15,3)
        if j%3==0:y[:,1]*=-1
        if j%5==0:y+=rng.normal(0,0.25,(n,3))
        cases.append(dict(a=x.tolist(),b=y.tolist(),axis=axis.tolist(),angle=angle,pivot=c.tolist()))
        a,b=x-x.mean(0),y-y.mean(0)
        left,_,right=np.linalg.svd(a.T@b)
        fix=np.diag([1,1,np.sign(np.linalg.det(left@right))])
        residual=a@(left@fix@right)-b
        expected.append((np.linalg.norm(residual)/np.sqrt(n),np.linalg.norm(x-y)/np.sqrt(n),rotated))
    result=subprocess.run(['node','-e',PROGRAM],cwd=Path(__file__).resolve().parents[1],
                          input=json.dumps(cases),capture_output=True,text=True,check=True)
    observed=json.loads(result.stdout)
    assert len(observed)==len(expected)
    errors=np.array([[np.max(np.abs(np.asarray(a)-b)) for a,b in zip(actual,ref)]
                     for actual,ref in zip(observed,expected)])
    print('Cases:',len(cases),'maximum absolute errors (fit, raw, rotation):',errors.max(0))
    assert np.isfinite(errors).all() and np.max(errors)<1e-9


if __name__=='__main__':main()
