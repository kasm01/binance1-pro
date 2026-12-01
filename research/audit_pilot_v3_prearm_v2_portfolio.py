import json,time,requests,collections,statistics
from pathlib import Path
from scanner.movement_lookback_v1 import inspect_lookback
from scanner.pilot_prearm_shadow_v2 import PreArm
R=Path('research/results');p=R/'pilot_shadow_runs/1795637622135_58e0140e.jsonl'
j=list(map(json.loads,p.open()));obs=[r['payload'] for r in j if r['event']=='OBSERVATION'];cand=[r['payload'] for r in j if r['event']=='CANDIDATE']
lo=min(e['t']//60000*60000 for e in obs);hi=max(e['t']//60000*60000 for e in obs)
syms=sorted({e['symbol'] for e in obs});cache={}
for sym in syms:
 start=lo-90*60000
 r=requests.get('https://fapi.binance.com/fapi/v1/klines',params=dict(symbol=sym,interval='1m',startTime=start,endTime=hi-1,limit=150),timeout=15);r.raise_for_status()
 if int(r.headers.get('X-MBX-USED-WEIGHT-1M',0))>=900:raise RuntimeError('API_WEIGHT_STOP')
 raw=r.json();assert len(raw)==(hi-start)//60000
 bars=[dict(t=int(v[0]),o=float(v[1]),h=float(v[2]),l=float(v[3]),c=float(v[4]),quote_volume=float(v[7]),taker_buy_quote_volume=float(v[10])) for v in raw]
 assert all(b['t']==start+i*60000 for i,b in enumerate(bars))
 for t in range(lo-45*60000,hi+1,60000):
  i=(t-start)//60000
  for d in ('LONG','SHORT'):cache[sym,d,t]=inspect_lookback(bars[i-45:i],t,d)
 time.sleep(.3)
print('COVERAGE',len(obs),len(cand),len(cache),flush=True)
key=lambda e:(e['symbol'],e['direction'],e['observed_ms'])
diag={key(e):e for e in json.load(open(R/'BINANCE1_PILOT_V3_LOCK_DIAGNOSTICS_20261125.json'))['rows']}
import json,gzip,bisect,statistics
from pathlib import Path
from collections import Counter
R=Path('research/results')
x=json.load(open(R/'BINANCE1_PILOT_V3_TICK_OUTCOMES_20261125.json'))
key=lambda e:(e['symbol'],e['direction'],e['observed_ms'])
journal={key(e):e for e in (r['payload'] for r in map(json.loads,open(R/'pilot_shadow_runs/1795637622135_58e0140e.jsonl')) if r['event']=='CANDIDATE')}
assert len(journal)==len(x['events'])==163
data={}
for p in (R/'pilot_v3_tick_cache_20261125').glob('*.json.gz'):
 a=json.load(gzip.open(p,'rt'))['raw'];data[p.name.split('.')[0]]=([r[1] for r in a],[r[2] for r in a])
ladder=[(.60,.10),(.95,.15),(1.20,.15),(1.65,.20),(2,.20),(2.5,.20)]
def path_exit(e,lev):
 t,p=data[e['symbol']];start=e['observed_ms'];i=bisect.bisect_left(t,start)
 if i==len(t) or t[i]-start>5000:return dict(state='NO_ENTRY',release=start+5000)
 end=t[i]+900000;entry=p[i];sg=1 if e['direction']=='LONG' else -1;peak=0.
 j=bisect.bisect_right(t,end)
 for k in range(i,j):
  v=sg*100*lev*(p[k]/entry-1);peak=max(peak,v)
  gb=next((g for a,g in reversed(ladder) if peak>=a),None)
  if gb is not None and v<=peak-gb:return dict(state='CLOSED',release=t[k],entry=t[i],roi=v-.14*lev,reason='LOCK')
 # Time exit first print at or after deadline, not a retrospectively selected fill.
 if j and j<len(t):
  k=bisect.bisect_left(t,end)
  if k<len(t) and t[k]-end<=5000:return dict(state='CLOSED',release=t[k],entry=t[i],roi=sg*100*lev*(p[k]/entry-1)-.14*lev,reason='TIME')
 return dict(state='UNRESOLVED',release=10**18,entry=t[i])
# P3 stricter episode admission: unknown origin allowed first, then only verified
# re-ignition or reversal; pending and repeat not independent opportunities.
def admit_episode(e,seen):
 q=journal[key(e)];s=e['symbol'];d=e['direction'];state=q['decision']['state']
 if state in ('REPEAT_CAUTION','REVERSAL_PENDING','EXTENSION_CAUTION'):return False
 if s not in seen:return state in ('ORIGIN_UNVERIFIED','REIGNITION_SHADOW','REVERSAL_SHADOW')
 return state in ('REIGNITION_SHADOW','REVERSAL_SHADOW') or (state=='ORIGIN_UNVERIFIED' and e['observed_ms']-seen[s][0]>=900000)
def run(lev,mode,allowed):
 active=[];seen={};closed=[];reject=Counter();peak=[0,0,0];accepted=[]
 for e in sorted(x['events'],key=lambda e:(e['observed_ms'],e['symbol'],e['direction'])):
  if key(e) not in allowed:reject["PREARM"]+=1;continue
  now=e['observed_ms'];active=[(q,z) for q,z in active if z['release']>=now]
  if mode!='P0' and any(q['symbol']==e['symbol'] for q,z in active):reject['SYMBOL_BUSY']+=1;continue
  if mode in ('P2','P3') and sum(q['direction']==e['direction'] for q,z in active)>=4:reject['SIDE_CAP']+=1;continue
  if mode=='P3' and not admit_episode(e,seen):reject['EPISODE']+=1;continue
  z=path_exit(e,lev)
  accepted.append(dict(symbol=e['symbol'],direction=e['direction'],observed_ms=now,**z))
  active.append((e,z))
  # Failed entry does not consume a movement episode, but reserves during wait.
  if z['state']!='NO_ENTRY':seen[e['symbol']]=(now,e['direction'])
  l=sum(q['direction']=='LONG' for q,z in active);s=len(active)-l
  peak=[max(peak[0],l),max(peak[1],s),max(peak[2],l+s)]
  if z['state']=='CLOSED':closed.append(z['roi'])
 n=len(closed)
 return dict(lev=lev,mode=mode,accepted=len(accepted),opened=sum(z['state']!='NO_ENTRY' for z in accepted),closed=n,unresolved=sum(z['state']=='UNRESOLVED' for z in accepted),no_entry=sum(z['state']=='NO_ENTRY' for z in accepted),wins=sum(v>0 for v in closed),losses=sum(v<=0 for v in closed),mean=statistics.mean(closed) if n else None,total=sum(closed),peak=peak,reject=dict(reject),events=accepted)

results=[]
for th in (40,50,55):
 for grace in (0,3):
  machine=PreArm(th,grace=grace);states={}
  for t in range(lo-45*60000,hi+1,60000):
   for sym in syms:
    for d in ('LONG','SHORT'):states[sym,d,t]=machine.update(sym,d,t,cache[sym,d,t])
  for lead in (5,15,30):
   allowed=set()
   for e in cand:
    a=states[e['symbol'],e['direction'],e['t']//60000*60000]
    if a and a['state']=='ARMED' and a['lead_minutes']>=lead:allowed.add(key(e))
   for lev in (2,3):
    r=run(lev,'P3',allowed);r.update(threshold=th,grace=grace,lead=lead,candidates=len(allowed));results.append(r)
    print({k:v for k,v in r.items() if k not in ('events','reject')},flush=True)
(R/'BINANCE1_PILOT_V3_PREARM_V2_PORTFOLIO_20261125.json').write_text(json.dumps(dict(rows=results,notes='Same inspected session; armed at trigger, weak memory only, P3 admission, no capital model or live authority.'),indent=2))
