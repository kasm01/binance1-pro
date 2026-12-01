import json,time,requests
from pathlib import Path
from scanner.pilot_outcome_shadow_v1 import measure
R=Path('research/results');src=json.load(open(R/'BINANCE1_PILOT_LIVE_SMOKE_20261125.json'))
s=requests.Session();out=[];calls=0;errors=[]
now=int(time.time()*1000)-2000
for c in src['candidates']:
 sym=c['symbol'];start=c['observed_ms'];end=min(now,start+16*60000+10000);raw=[];next_id=None
 try:
  for _ in range(20):
   params={'symbol':sym,'limit':1000}
   if next_id is None:params.update(startTime=start,endTime=end)
   else:params['fromId']=next_id
   calls+=1;r=s.get('https://fapi.binance.com/fapi/v1/aggTrades',params=params,timeout=10);r.raise_for_status()
   a=r.json()
   if not a:break
   if raw and a[0]['a']!=raw[-1]['a']+1:raise ValueError('trade gap')
   if any(y['a']!=x['a']+1 for x,y in zip(a,a[1:])):raise ValueError('trade gap in page')
   raw.extend(a);next_id=a[-1]['a']+1
   time.sleep(.3)
   if a[-1]['T']>=end or len(a)<1000:break
  else:raise ValueError('page cap')
  rows=[(x['T'],float(x['p'])) for x in raw if start<=x['T']<=end]
  # conservative coverage: observed last print, not wall clock.
  z=measure(c,rows,rows[-1][0] if rows else 0)
  out.append(dict(symbol=sym,direction=c['direction'],observed_ms=start,prints=len(rows),outcomes=z))
  print(sym,len(rows),[(d,[(h,round(v['net_pct'],4) if v['state']=='MEASURED' else v['state']) for h,v in q.get('horizons',{}).items()]) for d,q in z.items()],flush=True)
 except Exception as ex:
  errors.append((sym,str(ex)));print('ERROR',sym,str(ex),flush=True)
  if isinstance(ex,requests.HTTPError) and ex.response.status_code in (418,429):break
(R/'BINANCE1_PILOT_LIVE_OUTCOMES_20261125.json').write_text(json.dumps(dict(asof=now,calls=calls,events=out,errors=errors,order_authorized=False,cost_pct=.14),indent=2))
print('DONE',calls,errors,flush=True)
