"""Research-only gross ROI exit variants, no orders. P2 comparison."""
from math import isfinite
from collections import deque
from bisect import bisect_left
from scanner.pilot_tick_profit_shadow_v2 import levels
PROFILES=('BASE','EARLY','WIDE','REGIME','FLOW_TIGHT')
class DynamicProfit:
 def __init__(self,noise,regime,profile,cost=.28,stop=.75,horizon=300):
  if profile not in PROFILES or regime not in (-1,0,1) or not isfinite(cost) or cost<0:raise ValueError('config')
  self.profile=profile;self.cost=cost;self.stop=stop;self.horizon=horizon
  a=levels(2,noise,True)
  factor,gbf=(.8,.8) if profile=='EARLY' else (1,1.5) if profile=='WIDE' else (.8,.8) if profile=='REGIME' and regime==-1 else (1,1)
  self.levels=tuple((max(cost+g*gbf+.05,arm*factor),g*gbf) for arm,g in a)
  self.peak=0.;self.low=0.;self.last=-1;self.lock=None;self.armed=False;self.done=False
  self.history=deque();self.buy=0.;self.sell=0.
 def update(self,t,roi,notional=0.,signed=0.):
  if self.done or t<self.last or not all(isfinite(v) for v in (t,roi,notional,signed)) or notional<0 or abs(signed)>notional+1e-9:raise ValueError('tick')
  self.last=t;self.peak=max(self.peak,roi);self.low=min(self.low,roi)
  if self.profile=='FLOW_TIGHT':
   self.history.append((t,roi,notional,signed));self.buy+=signed;self.sell+=notional
   while self.history and self.history[0][0]<t-5:
    _,_,q,f=self.history.popleft();self.buy-=f;self.sell-=q
  g=next((g for a,g in reversed(self.levels) if self.peak>=a),None)
  if g is not None:
   self.armed=True
   if self.profile=='FLOW_TIGHT' and self.history and t-self.history[0][0]>=4 and self.sell>0 and self.buy/self.sell<=-.20 and roi<self.history[0][1]:g*=.65
   floor=self.peak-g
   # BASE is exact existing engine. Others never loosen an earned floor.
   self.lock=floor if self.profile=='BASE' or self.lock is None else max(self.lock,floor)
  reason='STOP' if roi<=-self.stop else 'LOCK' if self.lock is not None and roi<=self.lock else 'TIME' if t>=self.horizon else None
  self.done=reason is not None
  return reason
def compare(rows,observed,direction,noise,regime,latency=250,cost=.28):
 ts=[r[1] for r in rows];i=bisect_left(ts,observed+latency)
 def missing(why):return {p:dict(state='UNAVAILABLE',reason=why) for p in PROFILES}
 if i>=len(ts) or ts[i]>observed+latency+5000:return missing('ENTRY_MISSING')
 end=ts[i]+300000;j=bisect_left(ts,end,i)
 if j>=len(ts) or ts[j]>end+5000:return missing('HORIZON_MISSING')
 sg=1 if direction=='LONG' else -1;entry=rows[i][2]
 engines={p:DynamicProfit(noise,regime,p,cost) for p in PROFILES};out={}
 for k in range(i,j+1):
  _,t,px,q,m=rows[k];roi=sg*200*(px/entry-1);n=px*q
  for p in tuple(engines):
   eng=engines[p];why=eng.update((t-ts[i])/1000,roi,n,sg*n*(-1 if m else 1))
   if why:
    f=bisect_left(ts,t+latency,k+1)
    if f>=len(ts) or ts[f]>t+latency+5000:out[p]=dict(state='UNAVAILABLE',reason='EXIT_MISSING')
    else:
     gross=sg*200*(rows[f][2]/entry-1)
     out[p]=dict(state='MEASURED',reason=why,roi=gross-cost,entry_ms=ts[i],trigger_ms=t,exit_ms=ts[f],peak=eng.peak,armed=eng.armed,trigger_roi=roi,lock=eng.lock)
    del engines[p]
  if not engines:break
 for p in engines:out[p]=dict(state='UNAVAILABLE',reason='NO_TRIGGER')
 return out
