"""Causal closed-minute scalar feature contract for historical model v1."""
import numpy as np
from scanner.pilot_model_package_v1 import FEATURES
from scanner.pilot_ignition_gate_v2 import classify
def features(raw,direction,close_ms):
 if direction not in ('LONG','SHORT') or len(raw)<61:raise ValueError('history')
 raw=raw[-61:]
 if any(int(r[0])!=close_ms-(61-i)*60000 or int(r[6])!=int(r[0])+59999 for i,r in enumerate(raw)):raise ValueError('bar alignment')
 o,h,l,c,q,b=np.array([[float(r[k]) for k in (1,2,3,4,7,10)] for r in raw]).T
 if not np.isfinite([o,h,l,c,q,b]).all() or np.any((o<=0)|(h<=0)|(l<=0)|(c<=0)|(q<0)|(b<0)|(b>q)|(h<np.maximum(o,c))|(l>np.minimum(o,c))) or np.any(q[-45:]<=0):raise ValueError('invalid bars')
 sg=1 if direction=='LONG' else -1
 def w(a,n,off=0):return a[len(a)-off-n:len(a)-off]
 def ret(n,off=0):return sg*100*(w(c,n,off)[-1]/w(o,n,off)[0]-1)
 def flow(n,off=0):return sg*(2*w(b,n,off).sum()/w(q,n,off).sum()-1)
 def eff(n,off=0):
  z=w(c,n,off);v=np.r_[sg*100*(z[0]/w(o,n,off)[0]-1),sg*100*(z[1:]/z[:-1]-1)]
  return v.sum()/max(abs(v).sum(),1e-12)
 noise=float(np.median(w(100*(h/l-1),40,5)));vol=float(w(q,5).mean()/np.median(w(q,40,5)))
 med60=float(np.median(w(q,60,1)))
 if noise<=0 or med60<=0 or not np.isfinite(vol):raise ValueError('invalid baseline')
 prior=ret(15,30)+ret(15,15)+ret(10,5);reg=1 if prior>=noise else -1 if prior<=-noise else 0
 den=max(noise,1e-9);clip=lambda x:np.clip(x,0,1);r5=ret(5);f5=flow(5)
 structure=.5*clip((eff(10,5)+1)/2)+.5*clip((eff(5)+1)/2) if reg==1 else .5*clip((f5-flow(10,5)+.2)/.8)+.5*clip((r5/den+1)/3)
 score=100*(.3*structure+.2*clip((f5+.2)/.6)+.2*clip((f5-flow(5,5)+.2)/.6)+.15*clip(vol/2)+.15*clip(1-max(0,r5/den-1)/3))
 level=max(w(h,10,1)) if sg==1 else min(w(l,10,1))
 br=sg*100*(c[-1]/level-1)/den;pr=ret(5,1)/den;fd=flow(1)-flow(5,1);v1=q[-1]/med60
 x=[ret(n) for n in (1,3,5,15,30,45)]+[flow(n) for n in (1,3,5,15,30,45)]+[score,vol,br,pr,fd,v1,noise]
 return dict(features=dict(zip(FEATURES,map(float,x))),regime=reg,ignition=classify(ret(1),flow(1),v1,br,pr,fd),r5=float(w(100*(h/l-1),5).mean()),r45=float(w(100*(h/l-1),45).mean()))
