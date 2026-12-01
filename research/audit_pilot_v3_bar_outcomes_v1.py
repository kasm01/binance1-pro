"""Preliminary closed-1m outcome proxy; no claim of tick-executable fills."""
import json,time,requests,statistics
from collections import defaultdict
from pathlib import Path
R=Path('research/results')
p=R/'pilot_shadow_runs/1795637622135_58e0140e.jsonl'
events=[x['payload'] for x in map(json.loads,p.open()) if x['event']=='CANDIDATE']
MS=60000;now=int(time.time()*1000);closed=now//MS*MS;data={};errors=[]
with requests.Session() as s:
 for sym in sorted({e['symbol'] for e in events}):
  start=min(e['observed_ms']//MS*MS for e in events if e['symbol']==sym)
  try:
   r=s.get('https://fapi.binance.com/fapi/v1/klines',params=dict(symbol=sym,interval='1m',startTime=start,endTime=closed-1,limit=100),timeout=10);r.raise_for_status()
   a=r.json();assert all(int(v[0])==start+i*MS and int(v[6])==int(v[0])+MS-1 for i,v in enumerate(a))
   data[sym]={int(v[0]):[float(v[k]) for k in (1,2,3,4)] for v in a if int(v[6])<closed}
   time.sleep(.25)
  except Exception as ex:
   errors.append([sym,str(ex)])
   if isinstance(ex,requests.HTTPError) and ex.response.status_code in (418,429):break
out=[]
for e in events:
 t=(e['observed_ms']//MS+1)*MS;d=data.get(e['symbol'],{});sg=1 if e['direction']=='LONG' else -1
 z=dict(symbol=e['symbol'],direction=e['direction'],observed_ms=e['observed_ms'],entry_ms=t,delay_ms=t-e['observed_ms'],phase=e['evidence']['phase']['state'],prior_warnings=e['evidence']['memory'].get('prior_warnings'),horizons={})
 for n in (1,3,5,10,15):
  end=t+n*MS
  if end>closed:z['horizons'][str(n)]={'state':'PENDING'};continue
  bars=[d.get(t+i*MS) for i in range(n)]
  if any(v is None for v in bars):z['horizons'][str(n)]={'state':'MISSING'};continue
  op=bars[0][0]
  gross=sg*100*(bars[-1][3]/op-1)
  z['horizons'][str(n)]=dict(state='MEASURED',net=gross-.14,mfe=max(0,max(sg*100*(v[1 if sg==1 else 2]/op-1) for v in bars)),mae=min(0,min(sg*100*(v[2 if sg==1 else 1]/op-1) for v in bars)))
 out.append(z)
def stats(a):
 z={}
 for n in (1,3,5,10,15):
  b=[e['horizons'][str(n)] for e in a if e['horizons'][str(n)]['state']=='MEASURED']
  z[str(n)]=dict(n=len(b),net=statistics.mean(v['net'] for v in b) if b else None,win=sum(v['net']>0 for v in b)/len(b) if b else None)
 return z
summary={'ALL':stats(out)}
for d in ('LONG','SHORT'):summary[d]=stats([e for e in out if e['direction']==d])
for phase in sorted({e['phase'] for e in out}):summary[phase]=stats([e for e in out if e['phase']==phase])
(R/'BINANCE1_PILOT_V3_BAR_OUTCOMES_20261125.json').write_text(json.dumps(dict(asof=now,summary=summary,events=out,errors=errors,notes='First subsequent minute open, closed bars only; variable delay, not tick fill. Overlapping events, pending late horizons. No order authority.',order_authorized=False),indent=2))
print('SYMBOLS',len(data),'ERRORS',errors,'MEDIAN_DELAY_MS',statistics.median(e['delay_ms'] for e in out))
for k,v in summary.items():print(k,[(n,a['n'],round(a['net'],4) if a['net'] is not None else None,round(a['win'],3) if a['win'] is not None else None) for n,a in v.items()])
