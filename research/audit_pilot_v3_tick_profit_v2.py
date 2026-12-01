"""Chronological research-only admission replay. No exchange access.
Use all candidates, even those lacking a measured exit, without future-based admission.
Reserve symbol/side at observation; release only strictly after modeled exit."""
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
from scanner.pilot_tick_profit_shadow_v2 import TickProfit
prep={key(e):e['lookback'] for e in json.load(open(R/'BINANCE1_PILOT_V3_PREP_20261125.json'))['rows']}
def path_exit(e,lev,adaptive,validation,stop,latency):
 t,p=data[e['symbol']];start=e['observed_ms'];i=bisect.bisect_left(t,start+latency)
 if i==len(t) or t[i]-start>5000+latency:return dict(state='NO_ENTRY',release=start+5000+latency)
 entry=p[i];sg=1 if e['direction']=='LONG' else -1
 m=TickProfit(lev,prep[key(e)]['prior_noise_pct'],adaptive,validation,stop)
 j=bisect.bisect_right(t,t[i]+905000)
 for k in range(i,j):
  age=(t[k]-t[i])/1000
  if age>905:break
  reason=m.update(age,sg*100*lev*(p[k]/entry-1))
  if reason:
   z=max(k+1,bisect.bisect_left(t,t[k]+latency,k+1))
   if z<len(t) and t[z]-t[k]<=5000+latency:
    return dict(state='CLOSED',release=t[z],entry=t[i],roi=sg*100*lev*(p[z]/entry-1)-.14*lev,reason=reason)
   break
 return dict(state='UNRESOLVED',release=10**18,entry=t[i])
# P3 stricter episode admission: unknown origin allowed first, then only verified
# re-ignition or reversal; pending and repeat not independent opportunities.
def admit_episode(e,seen):
 q=journal[key(e)];s=e['symbol'];d=e['direction'];state=q['decision']['state']
 if state in ('REPEAT_CAUTION','REVERSAL_PENDING','EXTENSION_CAUTION'):return False
 if s not in seen:return state in ('ORIGIN_UNVERIFIED','REIGNITION_SHADOW','REVERSAL_SHADOW')
 return state in ('REIGNITION_SHADOW','REVERSAL_SHADOW') or (state=='ORIGIN_UNVERIFIED' and e['observed_ms']-seen[s][0]>=900000)
def run(lev,mode,adaptive,validation,stop,latency):
 active=[];seen={};closed=[];reject=Counter();peak=[0,0,0];accepted=[]
 for e in sorted(x['events'],key=lambda e:(e['observed_ms'],e['symbol'],e['direction'])):
  now=e['observed_ms'];active=[(q,z) for q,z in active if z['release']>=now]
  if mode!='P0' and any(q['symbol']==e['symbol'] for q,z in active):reject['SYMBOL_BUSY']+=1;continue
  if mode in ('P2','P3') and sum(q['direction']==e['direction'] for q,z in active)>=4:reject['SIDE_CAP']+=1;continue
  if mode=='P3' and not admit_episode(e,seen):reject['EPISODE']+=1;continue
  z=path_exit(e,lev,adaptive,validation,stop,latency)
  accepted.append(dict(symbol=e['symbol'],direction=e['direction'],observed_ms=now,**z))
  active.append((e,z))
  # Failed entry does not consume a movement episode, but reserves during wait.
  if z['state']!='NO_ENTRY':seen[e['symbol']]=(now,e['direction'])
  l=sum(q['direction']=='LONG' for q,z in active);s=len(active)-l
  peak=[max(peak[0],l),max(peak[1],s),max(peak[2],l+s)]
  if z['state']=='CLOSED':closed.append(z['roi'])
 n=len(closed)
 return dict(lev=lev,mode=mode,accepted=len(accepted),opened=sum(z['state']!='NO_ENTRY' for z in accepted),closed=n,unresolved=sum(z['state']=='UNRESOLVED' for z in accepted),no_entry=sum(z['state']=='NO_ENTRY' for z in accepted),wins=sum(v>0 for v in closed),losses=sum(v<=0 for v in closed),mean=statistics.mean(closed) if n else None,total=sum(closed),peak=peak,reject=dict(reject),events=accepted)

rows=[]
for lev in (2,3):
 for adaptive,validation,stop in ((False,0,None),(True,0,None),(False,0,2),(True,0,2),(False,10,2),(False,30,2),(False,60,2),(True,10,2),(True,30,2),(True,60,2)):
  for latency in (0,250):
   r=run(lev,'P3',adaptive,validation,stop,latency)
   r.update(adaptive=adaptive,validation=validation,stop=stop,latency=latency)
   v=[e['roi'] for e in r['events'] if e['state']=='CLOSED'];r['worst']=min(v) if v else None
   r['reasons']=dict(Counter(e['reason'] for e in r['events'] if e['state']=='CLOSED'))
   rows.append(r);print({k:v for k,v in r.items() if k not in ('events','reject','total','peak')},flush=True)
(R/'BINANCE1_PILOT_V3_TICK_PROFIT_V2_20261125.json').write_text(json.dumps(dict(rows=rows,notes='P3 all candidates; no AMMG live scores. Next trade print fills, 0/250ms modeled latency; 0.14% notional cost; same session exploratory, not independent; no orders.'),indent=2))
