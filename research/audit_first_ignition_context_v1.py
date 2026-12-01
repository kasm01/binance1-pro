"""Descriptive as-of context for all previously replayed micro candidates."""
import json,requests,time,statistics
from pathlib import Path
from collections import Counter
from scanner.shared_market_snapshot_v1 import parse_closed_klines
from scanner.scalp_preparation_shadow_v1 import inspect_preparation
from scanner.taker_flow_quality_shadow_v1 import assess_flow
R=Path('research/results');MS=60000
events=json.load(open(R/'BINANCE1_FIRST_IGNITION_20261125.json'))['results']
out=[];errors=[]
for sym in sorted({e['symbol'] for e in events}):
 es=[e for e in events if e['symbol']==sym]
 start=min(e['t']//MS*MS for e in es)-135*MS
 end=max(e['t']//MS*MS for e in es)
 try:
  r=requests.get('https://fapi.binance.com/fapi/v1/klines',params=dict(symbol=sym,interval='1m',startTime=start,endTime=end-1,limit=200),timeout=10)
  r.raise_for_status()
  bars=parse_closed_klines(r.json(),asof_ms=end)
  for e in es:
   t=e['t']//MS*MS; b=[x for x in bars if x['t']+MS<=t]
   if len(b)<90 or b[-1]['t']+MS!=t:raise ValueError('incomplete context')
   sg=1 if e['direction']=='LONG' else -1
   prep=inspect_preparation(sym,b,observed_at_ms=t)
   flow=assess_flow(b,e['direction'],observed_at_ms=t)
   ret={str(h):sg*100*(b[-1]['c']/b[-h-1]['c']-1) for h in (3,5,15,30,45)}
   mode='CONTINUATION' if ret['30']>=.35 else 'REVERSAL' if ret['30']<=-.35 else 'UNRESOLVED'
   row=dict(e,returns=ret,mode=mode,flow=flow['state'],prep=prep['state'],prep_aligned=prep.get('direction')==e['direction'])
   out.append(row);print(sym,e['direction'],e['state'],mode,flow['state'],round(ret['5'],3),row['prep_aligned'],round(e['net'],3),flush=True)
  time.sleep(.35)
 except Exception as ex:
  errors.append(str(ex))
  if isinstance(ex,requests.HTTPError) and ex.response.status_code in (418,429):break
summary={}
for name,p in [('CONTINUATION',lambda e:e['mode']=='CONTINUATION'),('REVERSAL',lambda e:e['mode']=='REVERSAL'),('UNRESOLVED',lambda e:e['mode']=='UNRESOLVED'),('PREP_ALIGNED',lambda e:e['prep_aligned']),('FLOW_SUPPORTIVE',lambda e:e['flow']=='FLOW_SUPPORTIVE'),('FLOW_OPPOSING',lambda e:e['flow']=='FLOW_OPPOSING')]:
 a=[e['net'] for e in out if p(e) and e['net'] is not None]
 summary[name]=dict(n=len(a),mean=statistics.mean(a) if a else None,wins=sum(v>0 for v in a))
print('SUMMARY',summary,'ERRORS',errors)
(R/'BINANCE1_FIRST_IGNITION_CONTEXT_20261125.json').write_text(json.dumps(dict(events=out,summary=summary,errors=errors,order_authorized=False),indent=2))
