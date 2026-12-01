"""Replay deduplicated observed windows, both directions, no future selection."""
import json,gzip,bisect,statistics
from pathlib import Path
from collections import Counter
from scanner.micro_sniper_signal_shadow_v1 import inspect
from scanner.first_ignition_guard_v1 import FirstIgnition
R=Path('research/results');MS=60000
src=json.load(open(R/'BINANCE1_MICRO_SNIPER_TELEGRAM_20261125.json'))
by={}
for e in src['events']:
 t=e['t']//MS*MS
 p=R/f"MICRO_RAW_{e['symbol']}_{t}.json.gz"
 by.setdefault(e['symbol'],[]).append((t-5*MS,t+7*MS,json.load(gzip.open(p,'rt'))))
results=[]
for sym,windows in by.items():
 # SSV overlap must match exactly; retain duplicate prints within original window
 windows.sort()
 start,end,rows=windows[0]
 for a,b,r in windows[1:]:
  assert a<=end
  assert [x for x in rows if a<=x[0]<end]==[x for x in r if a<=x[0]<end]
  rows.extend(x for x in r if x[0]>=end);end=max(end,b)
 times=[r[0] for r in rows];g=FirstIgnition()
 for minute in range(start,end-6*MS+1,MS):
  chunk=rows[bisect.bisect_left(times,minute):bisect.bisect_left(times,minute+MS)]
  # First candidate per minute regardless of direction
  for sec in (5,10,15,20,30,36):
   a=next((v for d in ('LONG','SHORT') if (v:=inspect(chunk,minute,sec,d,coverage_verified=True))['state']=='MICRO_CANDIDATE'),None)
   if a is None:continue
   t=a['close_ms'];state=g.observe(sym,a)['state'];sg=1 if a['direction']=='LONG' else -1
   j=bisect.bisect_left(times,t+30000);k=bisect.bisect_left(times,t+330000)
   net=None
   if j<len(rows) and k<len(rows) and times[j]-t-30000<=10000 and times[k]-t-330000<=10000:net=sg*100*(rows[k][1]/rows[j][1]-1)-.14
   results.append(dict(symbol=sym,t=t,direction=a['direction'],state=state,net=net))
   break
summary={}
for state in ['ALL','WARMUP','FIRST_IGNITION','REPEAT_SUPPRESSED','REVERSAL_PENDING']:
 a=[r['net'] for r in results if r['net'] is not None and (state=='ALL' or r['state']==state)]
 summary[state]=dict(n=len(a),mean=statistics.mean(a) if a else None,wins=sum(x>0 for x in a))
print('STATES',Counter(r['state'] for r in results),'SUMMARY',summary)
for r in results:print(r)
(R/'BINANCE1_FIRST_IGNITION_20261125.json').write_text(json.dumps(dict(results=results,summary=summary,quiet_ms=180000,order_authorized=False,telegram_ready=False),indent=2))
