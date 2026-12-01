"""Research-only causal payoff labels; gross ROI barriers, net fill proxy."""
from bisect import bisect_left
from math import isfinite
from scanner.pilot_tick_profit_shadow_v2 import TickProfit
def payoff(rows,observed_ms,direction,noise,stop,horizon,latency=250,cost=.28):
 if direction not in ('LONG','SHORT') or type(observed_ms)!=int or type(latency)!=int or latency<1 or not all(isfinite(v) and v>0 for v in (noise,stop,horizon)) or not isfinite(cost) or cost<0:raise ValueError('configuration')
 out=dict(state='UNAVAILABLE',order_authorized=False)
 if not rows:return dict(out,reason='NO_PRINTS')
 ts=[r[1] for r in rows]
 if any(b<a for a,b in zip(ts,ts[1:])):return dict(out,reason='TIME_ORDER')
 i=bisect_left(ts,observed_ms+latency)
 if i>=len(ts) or ts[i]>observed_ms+latency+5000:return dict(out,reason='ENTRY_MISSING')
 end=ts[i]+horizon*1000;j=bisect_left(ts,end,i)
 if j>=len(ts) or ts[j]>end+5000:return dict(out,reason='HORIZON_MISSING')
 def valid(k):
  return isfinite(rows[k][2]) and rows[k][2]>0 and (k==i or rows[k][0]==rows[k-1][0]+1)
 if not all(valid(k) for k in range(i,j+1)):return dict(out,reason='BAD_TICKS')
 sg=1 if direction=='LONG' else -1;entry=rows[i][2];m=TickProfit(2,noise,True,0,stop,horizon)
 # Match barrier cost floor for non-default transaction cost.
 m.levels=tuple((max(a,cost+g+.05),g) for a,g in m.levels)
 low=0.
 for k in range(i,j+1):
  roi=sg*200*(rows[k][2]/entry-1);low=min(low,roi)
  why=m.update((ts[k]-ts[i])/1000,roi)
  if not why:continue
  f=bisect_left(ts,ts[k]+latency,k+1)
  if f>=len(ts) or ts[f]>ts[k]+latency+5000:return dict(out,reason='EXIT_MISSING')
  if not all(valid(v) for v in range(k+1,f+1)):return dict(out,reason='EXIT_GAP')
  gross=sg*200*(rows[f][2]/entry-1)
  # Pre-trigger excursion and fill-time excursion are explicitly different.
  path=[sg*200*(rows[v][2]/entry-1) for v in range(k+1,f+1)]
  return dict(state='MEASURED',order_authorized=False,reason=why,roi=gross-cost,gross_roi=gross,entry_ms=ts[i],trigger_ms=ts[k],exit_ms=ts[f],entry_price=entry,trigger_price=rows[k][2],exit_price=rows[f][2],trigger_roi=roi,trigger_mfe=m.peak,trigger_mae=low,mfe=max([m.peak]+path),mae=min([low]+path),stop_overshoot=max(0,-stop-roi) if why=='STOP' else None,exit_drift=gross-roi,hold_ms=ts[f]-ts[i],latency_ms=ts[f]-ts[k],cost=cost)
 return dict(out,reason='NO_TRIGGER')
