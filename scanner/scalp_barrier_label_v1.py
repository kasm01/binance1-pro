"""Offline first-passage label using contiguous aggregate trade IDs.
Gross leveraged ROI barriers; ARM reach is not realized profit.
"""
from math import isfinite
from bisect import bisect_left
from scanner.pilot_tick_profit_shadow_v2 import levels
def label(rows,observed_ms,direction,noise,stop,horizon,latency=250,cost=.28):
 if direction not in ('LONG','SHORT') or type(observed_ms)!=int or not all(isfinite(v) and v>0 for v in (noise,stop,horizon)) or latency<0 or cost<0:raise ValueError('label config')
 arm,gb=levels(2,noise,True)[0];arm=max(arm,cost+gb+.05)
 out=dict(state='UNAVAILABLE',arm=arm,stop=stop,horizon=horizon,order_authorized=False)
 if not rows:return out
 ts=[r[1] for r in rows];target=observed_ms+latency;i=bisect_left(ts,target)
 if i==len(rows) or ts[i]>target+5000:return dict(out,reason='ENTRY_MISSING')
 end=ts[i]+horizon*1000;j=bisect_left(ts,end,i)
 if j==len(rows) or ts[j]>end+5000:return dict(out,reason='HORIZON_MISSING')
 # Require complete ID coverage and valid prices, even for early hits.
 for k in range(i,j+1):
  a,t,p=rows[k][:3]
  if not isfinite(p) or p<=0 or (k>i and (a!=rows[k-1][0]+1 or t<ts[k-1])):return dict(out,reason='BAD_TICKS')
 sg=1 if direction=='LONG' else -1;entry=rows[i][2]
 for k in range(i,j+1):
  if ts[k]>end:break
  roi=sg*200*(rows[k][2]/entry-1)
  state='STOP_FIRST' if roi<=-stop else 'ARM_FIRST' if roi>=arm else None
  if state:return dict(out,state=state,entry_ms=ts[i],entry=entry,hit_ms=ts[k],hit_roi=roi)
 return dict(out,state='TIMEOUT',entry_ms=ts[i],entry=entry,hit_ms=None,hit_roi=None)
