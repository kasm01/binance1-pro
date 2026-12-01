"""Public aggTrade replay, one continuous sequence per symbol, bounded API.
Price-print proxies only; no order or Telegram authority."""
import gzip,json,time,requests,os,statistics
from pathlib import Path
from collections import Counter
from scanner.pilot_outcome_shadow_v1 import measure
R=Path('research/results')
P=R/'pilot_shadow_runs/1795637622135_58e0140e.jsonl'
D=R/'pilot_v3_tick_cache_20261125';D.mkdir(exist_ok=True)
events=[x['payload'] for x in map(json.loads,P.open()) if x['event']=='CANDIDATE']
out=[];errors=[];calls=0
with requests.Session() as s:
 for sym in sorted({e['symbol'] for e in events}):
  a=[e for e in events if e['symbol']==sym]
  start=min(e['observed_ms'] for e in a)-10000
  end=max(e['observed_ms'] for e in a)+16*60000+20000
  path=D/(sym+'.json.gz')
  try:
   if path.exists():
    z=json.load(gzip.open(path,'rt'));assert z['start']==start and z['end']==end
    raw=z['raw']
   else:
    raw=[]
    for page in range(250):
     params=dict(symbol=sym,limit=1000)
     if raw:params['fromId']=raw[-1][0]+1
     else:params.update(startTime=start,endTime=min(end,start+3599999))
     r=s.get('https://fapi.binance.com/fapi/v1/aggTrades',params=params,timeout=15);calls+=1
     r.raise_for_status()
     if int(r.headers.get('X-MBX-USED-WEIGHT-1M',0))>=900:raise RuntimeError('API_WEIGHT_STOP')
     b=r.json()
     if not b:raise ValueError('empty page before end')
     x=[[int(v['a']),int(v['T']),float(v['p'])] for v in b]
     if raw and x[0][0]!=raw[-1][0]+1:raise ValueError('gap')
     if any(y[0]!=v[0]+1 or y[1]<v[1] for v,y in zip(x,x[1:])):raise ValueError('page gap')
     raw.extend(x)
     if raw[-1][1]>=end:break
     time.sleep(.65)
    else:raise ValueError('page limit')
    assert raw[0][1]<=start+10000 and raw[-1][1]>=end
    tmp=path.with_suffix('.tmp')
    with gzip.open(tmp,'wt') as f:json.dump(dict(start=start,end=end,raw=raw),f)
    os.replace(tmp,path)
   rows=[(t,p) for _,t,p in raw]
   for e in a:
    out.append(dict(symbol=sym,direction=e['direction'],observed_ms=e['observed_ms'],phase=e['evidence']['phase']['state'],prior_warnings=e['evidence']['memory'].get('prior_warnings'),outcomes=measure(e,rows,rows[-1][0])))
   print('COMPLETE',sym,len(raw),len(a),'calls',calls,flush=True)
  except Exception as ex:
   errors.append([sym,str(ex)]);print('ERROR',sym,str(ex),flush=True)
   if 'API_WEIGHT_STOP' in str(ex) or (isinstance(ex,requests.HTTPError) and ex.response.status_code in (418,429)):break
def stats(rows):
 z={}
 for delay in (0,10,30,60):
  q={}
  for h in (1,3,5,10,15):
   b=[e['outcomes'][str(delay)].get('horizons',{}).get(str(h),{}) for e in rows]
   b=[v for v in b if v.get('state')=='MEASURED']
   q[str(h)]=dict(n=len(b),net=statistics.mean(v['net_pct'] for v in b) if b else None,win=sum(v['net_pct']>0 for v in b)/len(b) if b else None)
  z[str(delay)]=q
 return z
summary={'ALL':stats(out)}
for d in ('LONG','SHORT'):summary[d]=stats([e for e in out if e['direction']==d])
for phase in sorted({e['phase'] for e in out}):summary[phase]=stats([e for e in out if e['phase']==phase])
(R/'BINANCE1_PILOT_V3_TICK_OUTCOMES_20261125.json').write_text(json.dumps(dict(events=out,summary=summary,errors=errors,calls=calls,expected=len(events),notes='Trade print proxy, first at or after observed+delay; exit last print within 5s; contiguous aggregate IDs; overlap retained; cost 0.14%; no executable fill.',order_authorized=False),indent=2))
print('DONE',len(out),len(events),calls,errors,flush=True)
