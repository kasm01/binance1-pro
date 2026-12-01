"""Fixed gross TP, stop and time only. Trade-print execution proxy."""
from bisect import bisect_left
from math import isfinite
def fixed_payoff(rows,obs,direction,tp=.35,stop=.75,horizon=300,cost=.28,latency=250):
 out=dict(state='UNAVAILABLE',order_authorized=False)
 if direction not in ('LONG','SHORT') or not all(isfinite(x) and x>0 for x in (tp,stop,horizon,latency)) or cost<0 or not isfinite(cost):raise ValueError('config')
 ts=[r[1] for r in rows];i=bisect_left(ts,obs+latency)
 if i>=len(ts) or ts[i]>obs+latency+5000:return dict(out,reason='ENTRY_MISSING')
 j=bisect_left(ts,ts[i]+horizon*1000,i)
 if j>=len(ts) or ts[j]>ts[i]+horizon*1000+5000:return dict(out,reason='HORIZON_MISSING')
 if any(not isfinite(r[2]) or r[2]<=0 for r in rows[i:j+1]) or any(b[0]!=a[0]+1 or b[1]<a[1] for a,b in zip(rows[i:j],rows[i+1:j+1])):return dict(out,reason='BAD_TICKS')
 sg=1 if direction=='LONG' else -1;entry=rows[i][2];peak=low=0.
 for k in range(i,j+1):
  roi=sg*200*(rows[k][2]/entry-1);peak=max(peak,roi);low=min(low,roi)
  why='STOP' if roi<=-stop else 'TP' if roi>=tp else 'TIME' if k==j else None
  if why:
   f=bisect_left(ts,ts[k]+latency,k+1)
   if f>=len(ts) or ts[f]>ts[k]+latency+5000:return dict(out,reason='EXIT_MISSING')
   if any(b[0]!=a[0]+1 or b[1]<a[1] or not isfinite(b[2]) or b[2]<=0 for a,b in zip(rows[k:f],rows[k+1:f+1])):return dict(out,reason='EXIT_GAP')
   gross=sg*200*(rows[f][2]/entry-1)
   return dict(state='MEASURED',order_authorized=False,reason=why,roi=gross-cost,gross_roi=gross,entry_ms=ts[i],trigger_ms=ts[k],exit_ms=ts[f],entry_price=entry,exit_price=rows[f][2],trigger_roi=roi,mfe=peak,mae=low,cost=cost,exit_drift=gross-roi)
 return dict(out,reason='NO_TRIGGER')
