"""Fixed or monotonic trailing exits, no time-triggered exit. Research only.
A bounded observation window is censoring, never an artificial close.
"""
from bisect import bisect_left
from math import isfinite
LADDERS={
 'BALANCED':((.40,.07),(.50,.10),(.70,.12),(.95,.15),(1.20,.15),(1.65,.20),(2.,.20),(2.5,.20)),
 'EARLY':((.22,.07),(.35,.08),(.45,.10),(.60,.10),(.95,.15),(1.20,.15),(1.65,.20),(2.,.20),(2.5,.20)),
 'WIDER':((.50,.12),(.70,.15),(.95,.18),(1.20,.20),(1.65,.20),(2.,.25),(2.5,.25))
}
def replay(rows,obs,direction,ladder,stop=.75,tp=None,window_s=1800,cost=.28,latency=250):
 out=dict(state='UNAVAILABLE',order_authorized=False)
 if direction not in ('LONG','SHORT') or not all(isfinite(x) and x>0 for x in (stop,window_s,latency)) or not isfinite(cost) or cost<0:raise ValueError('config')
 ts=[r[1] for r in rows];i=bisect_left(ts,obs+latency)
 if i>=len(ts) or ts[i]>obs+latency+5000:return dict(out,reason='ENTRY_MISSING')
 j=bisect_left(ts,ts[i]+window_s*1000,i)
 if j>=len(ts) or ts[j]>ts[i]+window_s*1000+5000:return dict(out,reason='WINDOW_MISSING')
 if any(not isfinite(r[2]) or r[2]<=0 for r in rows[i:j+1]) or any(b[0]!=a[0]+1 or b[1]<a[1] for a,b in zip(rows[i:j],rows[i+1:j+1])):return dict(out,reason='BAD_TICKS')
 sg=1 if direction=='LONG' else -1;entry=rows[i][2];peak=low=0.;lock=None
 for k in range(i,j+1):
  roi=sg*200*(rows[k][2]/entry-1);peak=max(peak,roi);low=min(low,roi)
  gb=next((g for a,g in reversed(ladder) if peak>=a),None)
  if gb is not None:lock=max(peak-gb,lock) if lock is not None else peak-gb
  why='STOP' if roi<=-stop else 'TP' if tp is not None and roi>=tp else 'LOCK' if lock is not None and roi<=lock else None
  if why:
   f=bisect_left(ts,ts[k]+latency,k+1)
   if f>=len(ts) or ts[f]>ts[k]+latency+5000:return dict(out,reason='EXIT_MISSING')
   if any(b[0]!=a[0]+1 or b[1]<a[1] or not isfinite(b[2]) or b[2]<=0 for a,b in zip(rows[k:f],rows[k+1:f+1])):return dict(out,reason='EXIT_GAP')
   gross=sg*200*(rows[f][2]/entry-1)
   return dict(state='MEASURED',order_authorized=False,reason=why,roi=gross-cost,gross_roi=gross,entry_ms=ts[i],trigger_ms=ts[k],exit_ms=ts[f],trigger_roi=roi,mfe=peak,mae=low,lock=lock)
 return dict(state='OPEN_CENSORED',order_authorized=False,reason='OBSERVATION_END',entry_ms=ts[i],asof_ms=ts[j],mark_roi=roi-cost,mfe=peak,mae=low,lock=lock)
