"""Fixed first micro candidate cohort; causal print exit proxies, no trading."""
import json,gzip,bisect,statistics as st,math
from pathlib import Path
from collections import Counter,defaultdict
from scanner.pilot_tick_profit_shadow_v2 import TickProfit
R=Path('research/results')
P=R/'pilot_live_paper_runs/1795719129483_88ea8d14/events.jsonl'
events={};scores={}
for x in map(json.loads,P.open()):
 z=x['payload']
 if x['event']=='MICRO_OBSERVATION':
  k=z['symbol'],z['minute'],z['direction']
  if k not in events or z['observed_ms']<events[k]['observed_ms']:events[k]=z
 if x['event']=='SCORE':scores[z['symbol'],z['t'],z['direction']]=z
profiles={'FIXED5':(None,False,False,False),'A':(2,True,False,False),'B':(1.25,True,False,True),'C':(2,True,True,True),'EARLY_LOCK':(1.25,True,False,True)}
def eval_one(e,raw,ts,noise,profile,delay,horizon):
 stop,lock,micro,early=profiles[profile];sg=1 if e['direction']=='LONG' else -1
 target=e['observed_ms']+delay+250;i=bisect.bisect_left(ts,target)
 if i>=len(ts) or ts[i]>target+5000:return None
 entry=raw[i][2];start=ts[i];end=start+horizon*60000
 j=bisect.bisect_left(ts,end)
 # Common full horizon coverage, even if early exit.
 if j>=len(ts) or ts[j]>end+5000:return None
 m=TickProfit(2,noise,True,0,stop,horizon*60)
 if profile=='EARLY_LOCK':m.levels=tuple((max(.28+g+.05,a*.8),g*.8) for a,g in m.levels)
 if not lock:m.levels=()
 checked=False;low=0.
 for k in range(i,j+1):
  age=(ts[k]-start)/1000;roi=sg*200*(raw[k][2]/entry-1);low=min(low,roi)
  why=m.update(age,roi)
  if not why and micro and age<=10 and roi<=-.75:why='MICRO_STOP'
  if not why and early and age>=20 and not checked:
   checked=True
   if m.peak<m.levels[0][0] and roi<=-.30:why='EARLY'
  if why:
   f=bisect.bisect_left(ts,ts[k]+250,k+1)
   if f>=len(ts) or ts[f]>ts[k]+5250:return None
   return dict(roi=sg*200*(raw[f][2]/entry-1)-.28,peak=m.peak,mae=low,reason=why,age=age)
def stats(a):
 return dict(n=len(a),mean=st.mean(x['roi'] for x in a) if a else None,wins=sum(x['roi']>0 for x in a),worst=min((x['roi'] for x in a),default=None),reasons=dict(Counter(x['reason'] for x in a)))
details=[];missing=Counter()
for (sym,t,d),e in sorted(events.items()):
 path=R/'pilot_paper_micro_cache_v1'/(sym+'.json.gz')
 if not path.exists():missing['CACHE']+=1;continue
 # Use prior closed minute model noise, never next closed candle.
 prior=scores.get((sym,t,d))
 if not prior or not math.isfinite(prior['noise']) or prior['noise']<=0:missing['PRIOR_CONTEXT']+=1;continue
 obj=json.load(gzip.open(path,'rt'));raw=obj['raw'];ts=[x[1] for x in raw]
 if any(b[0]!=a[0]+1 or b[1]<a[1] for a,b in zip(raw,raw[1:])):raise ValueError('gap')
 row=dict(symbol=sym,minute=t,direction=d,seconds=e['seconds'],flow=e['flow'],quality=e['quality'],prior_armed=prior['armed'],prior_score_ratio=prior['score']/max(prior['threshold'],1e-12),regime=prior['regime'],noise=prior['noise'],results={})
 for delay in (0,10000):
  for h in (3,5,10,15):
   for p in profiles:
    r=eval_one(e,raw,ts,prior['noise'],p,delay,h)
    if r is not None:row['results'][f'{delay}:{h}:{p}']=r
 details.append(row)
summary={}
for delay in (0,10000):
 for h in (3,5,10,15):
  prefix=f'{delay}:{h}:'
  common=[x for x in details if all(prefix+p in x['results'] for p in profiles)]
  summary[prefix]={p:stats([x['results'][prefix+p] for x in common]) for p in profiles}
  print('COMMON',prefix,json.dumps(summary[prefix]),flush=True)
# descriptive, no optimization; compare wins/losses for predeclared B/5min/early.
key='0:5:B';groups={}
for name,subset in [('ALL',details),('LONG',[x for x in details if x['direction']=='LONG']),('SHORT',[x for x in details if x['direction']=='SHORT']),('ARMED',[x for x in details if x['prior_armed']]),('NOT_ARMED',[x for x in details if not x['prior_armed']]),('CONT',[x for x in details if x['regime']==1]),('REV',[x for x in details if x['regime']==-1])]:
 a=[x for x in subset if key in x['results']];groups[name]=stats([x['results'][key] for x in a])
 for win in (True,False):
  b=[x for x in a if (x['results'][key]['roi']>0)==win]
  groups[name]['win' if win else 'loss']=dict(n=len(b),**{f:st.mean(x[f] for x in b) if b else None for f in ('seconds','flow','quality','prior_score_ratio','noise')})
print('GROUPS',json.dumps(groups),flush=True)
(R/'BINANCE1_PILOT_MICRO_PROFIT_V1.json').write_text(json.dumps(dict(expected=len(events),context_eligible=len(details),missing=dict(missing),profiles=profiles,summary=summary,groups=groups,details=details,order_authorized=False,notes='Print proxies, 250ms both sides, 2x, .28 ROI cost, overlapping independent events; prior closed context only. No D flow profile: cached tick quantity/maker absent. No STALL2; fixed horizon comparisons.'),indent=2))
