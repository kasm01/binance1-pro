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
from scanner.pilot_quality_shadow_v1 import score as v1
from scanner.pilot_quality_shadow_v2 import score as v2,preparation
prep={key(e):e["lookback"] for e in json.load(open(R/"BINANCE1_PILOT_V3_PREP_20261125.json"))["rows"]}
assert len(prep)==163
def run(lev,mode,minimum=0,weight=0):
 active=[];seen={};closed=[];reject=Counter();peak=[0,0,0];accepted=[]
 for e in sorted(x['events'],key=lambda e:(e['observed_ms'],e['symbol'],e['direction'])):
  now=e['observed_ms'];active=[(q,z) for q,z in active if z['release']>=now]
  if mode!='P0' and any(q['symbol']==e['symbol'] for q,z in active):reject['SYMBOL_BUSY']+=1;continue
  if mode in ('P2','P3','P4') and sum(q['direction']==e['direction'] for q,z in active)>=4:reject['SIDE_CAP']+=1;continue
  if mode in ('P3','P4') and not admit_episode(e,seen):reject['EPISODE']+=1;continue
  quality=v2(journal[key(e)],prep[key(e)],weight) if weight else v1(journal[key(e)])
  if mode=="P4" and (quality is None or quality<minimum):reject["QUALITY"]+=1;continue
  z=path_exit(e,lev)
  accepted.append(dict(symbol=e['symbol'],direction=e['direction'],observed_ms=now,**z))
  active.append((e,z))
  # Failed entry does not consume a movement episode, but reserves during wait.
  if z['state']!='NO_ENTRY':seen[e['symbol']]=(now,e['direction'])
  l=sum(q['direction']=='LONG' for q,z in active);s=len(active)-l
  peak=[max(peak[0],l),max(peak[1],s),max(peak[2],l+s)]
  if z['state']=='CLOSED':closed.append(z['roi'])
 n=len(closed)
 return dict(lev=lev,mode=mode,minimum=minimum,weight=weight,accepted=len(accepted),opened=sum(z['state']!='NO_ENTRY' for z in accepted),closed=n,unresolved=sum(z['state']=='UNRESOLVED' for z in accepted),no_entry=sum(z['state']=='NO_ENTRY' for z in accepted),wins=sum(v>0 for v in closed),losses=sum(v<=0 for v in closed),mean=statistics.mean(closed) if n else None,total=sum(closed),peak=peak,reject=dict(reject),events=accepted)


rows=[run(l,'P3') for l in (2,3)]+[run(l,'P4',m,w) for l in (2,3) for w in (0,.3,.5) for m in (70,75,80,85,90)]
for r in rows:print({k:v for k,v in r.items() if k not in ('events','reject')})
profiles=Counter(preparation(v)['regime'] for v in prep.values())
print('PROFILES',profiles)
(R/'BINANCE1_PILOT_V3_P4_V2_20261125.json').write_text(json.dumps(dict(rows=rows,profiles=profiles,notes='Closed-bar reconstruction; exploratory fixed preparation weights, no outcome input, same examined session, no independent validation, no model-score integration or live authority.',order_authorized=False),indent=2))
