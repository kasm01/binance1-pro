"""First observed micro event per symbol/minute/direction, public print proxies.
Independent fixed entries, not portfolio results. No signed endpoints or orders.
"""
import json,gzip,statistics as st,bisect,time,os,math
from collections import defaultdict,Counter
from pathlib import Path
import requests
R=Path('research/results')
P=R/'pilot_live_paper_runs/1795719129483_88ea8d14/events.jsonl'
D=R/'pilot_paper_micro_cache_v1';D.mkdir(exist_ok=True)
events={};scores={}
for x in map(json.loads,P.open()):
 z=x['payload']
 if x['event']=='MICRO_OBSERVATION':
  k=z['symbol'],z['minute'],z['direction']
  if k not in events or z['observed_ms']<events[k]['observed_ms']:events[k]=z
 if x['event']=='SCORE':scores[z['symbol'],z['t'],z['direction']]=z
groups=defaultdict(list)
for k,e in events.items():groups[k[0]].append(e)
DELAYS=(.25,10.25,30.25,60.25)
HORIZONS=(1,3,5,10,15)
def evaluate(e,raw):
 ts=[x[1] for x in raw];sg=1 if e['direction']=='LONG' else -1;out={}
 targets={str(d):e['observed_ms']+int(d*1000) for d in DELAYS}
 targets['CLOSE']=e['minute']+60250
 for key,target in targets.items():
  i=bisect.bisect_left(ts,target)
  if i==len(ts) or ts[i]-target>5000:continue
  entry=raw[i][2];h={}
  for n in HORIZONS:
   end=ts[i]+n*60000;j=bisect.bisect_left(ts,end+250,i)
   if j>=len(ts) or ts[j]>end+5250:continue
   path=[sg*200*(v[2]/entry-1) for v in raw[i:j+1]]
   h[str(n)]=dict(roi=path[-1]-.28,mfe=max(path),mae=min(path),exit_ms=ts[j])
  out[key]=dict(entry_ms=ts[i],entry=entry,h=h)
 return dict(symbol=e['symbol'],direction=e['direction'],minute=e['minute'],seconds=e['seconds'],observed_ms=e['observed_ms'],flow=e['flow'],quality=e['quality'],next_closed_model=scores.get((e['symbol'],e['minute']+60000,e['direction'])),outcomes=out)
def report(out,errors,calls):
 summary={}
 for label,rows in [('ALL',out),('LONG',[x for x in out if x['direction']=='LONG']),('SHORT',[x for x in out if x['direction']=='SHORT'])]:
  summary[label]={}
  for n in HORIZONS:
   common=[x for x in rows if all(str(n) in x['outcomes'].get(k,{}).get('h',{}) for k in ['0.25','10.25','30.25','60.25','CLOSE'])]
   summary[label][str(n)]={}
   for k in ['0.25','10.25','30.25','60.25','CLOSE']:
    a=[x['outcomes'][k]['h'][str(n)] for x in common]
    summary[label][str(n)][k]=dict(n=len(a),mean=st.mean(x['roi'] for x in a) if a else None,wins=sum(x['roi']>0 for x in a),mfe=st.mean(x['mfe'] for x in a) if a else None,mae=st.mean(x['mae'] for x in a) if a else None)
 result=dict(expected=len(events),measured_events=len(out),calls=calls,errors=errors,summary=summary,events=out,order_authorized=False,notes='Contiguous aggregate IDs; 250ms entry/exit delay; fixed 2x ROI cost .28 percentage points; next candle close comparator is scheduled boundary +250ms, not actual model signal; overlapping events, no book liquidity/fill guarantee.')
 p=R/'BINANCE1_PILOT_PAPER_MICRO_OUTCOMES_V2.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(result,indent=2));tmp.replace(p)
out=[];errors=[];calls=0
with requests.Session() as s:
 for sym,a in sorted(groups.items()):
  start=min(e['observed_ms'] for e in a)-10000;end=max(e['observed_ms'] for e in a)+16*60000+10000
  path=D/(sym+'.json.gz')
  try:
   if path.exists():
    obj=json.load(gzip.open(path,'rt'));assert obj['start']==start and obj['end']==end;raw=obj['raw']
   else:
    raw=[]
    for page in range(500):
     params=dict(symbol=sym,limit=1000)
     if raw:params['fromId']=raw[-1][0]+1
     else:params.update(startTime=start,endTime=end)
     r=s.get('https://fapi.binance.com/fapi/v1/aggTrades',params=params,timeout=15);calls+=1;r.raise_for_status()
     b=r.json()
     if not b and raw:
      # Same ID may be unavailable through fromId temporarily. Ask by time,
      # discard duplicates and insist on the exact next ID.
      for attempt in range(3):
       time.sleep(2)
       r=s.get('https://fapi.binance.com/fapi/v1/aggTrades',params=dict(symbol=sym,startTime=raw[-1][1],endTime=min(end+60000,raw[-1][1]+600000),limit=1000),timeout=15);calls+=1;r.raise_for_status()
       b=[v for v in r.json() if int(v['a'])>raw[-1][0]]
       if b:break
     if not b:raise ValueError('empty page after bounded fallback')
     x=[[int(v['a']),int(v['T']),float(v['p'])] for v in b]
     if raw and x[0][0]!=raw[-1][0]+1:raise ValueError('page gap')
     if any(y[0]!=v[0]+1 or y[1]<v[1] for v,y in zip(x,x[1:])):raise ValueError('trade gap')
     raw.extend(x)
     if raw[-1][1]>=end:break
     if int(r.headers.get('X-MBX-USED-WEIGHT-1M',0))>=750:time.sleep(61)
     else:time.sleep(.7)
    else:raise ValueError('page limit')
    if raw[0][1]>start+10000 or raw[-1][1]<end:raise ValueError('coverage')
    tmp=path.with_suffix('.tmp')
    with gzip.open(tmp,'wt') as f:json.dump(dict(start=start,end=end,raw=raw),f)
    tmp.replace(path)
   assert all(y[0]==v[0]+1 and y[1]>=v[1] for v,y in zip(raw,raw[1:]))
   assert all(math.isfinite(x[2]) and x[2]>0 for x in raw)
   out.extend(evaluate(e,raw) for e in a)
   print('COMPLETE',sym,len(raw),len(a),'calls',calls,flush=True)
  except Exception as ex:
   errors.append([sym,str(ex)]);print('ERROR',sym,str(ex),flush=True)
   if isinstance(ex,requests.HTTPError) and ex.response.status_code in (418,429):break
  finally:report(out,errors,calls)
print('DONE',len(out),len(events),errors,flush=True)
