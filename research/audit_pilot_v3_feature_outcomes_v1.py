"""Exploratory feature/outcome join; no fitted gate, no production authority."""
import json,statistics,math
from pathlib import Path
from collections import Counter
from scipy.stats import spearmanr
R=Path('research/results')
p=R/'pilot_shadow_runs/1795637622135_58e0140e.jsonl'
events=[x['payload'] for x in map(json.loads,p.open()) if x['event']=='CANDIDATE']
x=json.load(open(R/'BINANCE1_PILOT_V3_TICK_OUTCOMES_20261125.json'))
key=lambda e:(e['symbol'],e['direction'],e['observed_ms'])
lookup={key(e):e for e in x['events']}
assert len(lookup)==len(x['events'])
features={'micro_quality':('micro','quality'),'micro_flow':('micro','flow'),'micro_ret':('micro','ret_pct'),'retrace':('micro','retrace'),'body':('micro','body'),'count':('micro','count'),'prior3_noise':('evidence','phase','prior3_noise'),'extension':('evidence','phase','extension5_partial_noise'),'partial_return':('evidence','phase','partial_return_pct'),'warnings':('evidence','memory','prior_warnings'),'book_imbalance':('evidence','book_change','directional_imbalance5'),'book_delta':('evidence','book_change','directional_delta5'),'spread':('evidence','book_change','spread_bps'),'depth':('evidence','book_change','depth10'),'market_relative':('evidence','market','relative_pct'),'market_median':('evidence','market','peer_median_pct')}
def val(e,path):
 for k in path:
  if not isinstance(e,dict):return None
  e=e.get(k)
 return e if isinstance(e,(int,float)) and math.isfinite(e) else None
rows=[]
for e in events:
 a=lookup.get(key(e))
 if not a:continue
 f={n:val(e,p) for n,p in features.items()}
 # Market relative/median and partial return semantics: leave native as recorded.
 rows.append(dict(symbol=e['symbol'],direction=e['direction'],observed_ms=e['observed_ms'],phase=e['evidence']['phase']['state'],market=e['evidence']['market']['state'],decision=e['decision']['state'],features=f,outcomes=a['outcomes']))
def outcome(e,d,h):
 z=e['outcomes'][str(d)].get('horizons',{}).get(str(h),{})
 return z if z.get('state')=='MEASURED' else None
def stats(a,d,h):
 b=[outcome(e,d,h) for e in a];b=[v for v in b if v]
 if not b:return dict(n=0)
 return dict(n=len(b),net=statistics.mean(v['net_pct'] for v in b),win=sum(v['net_pct']>0 for v in b)/len(b),mfe=statistics.median(v['mfe_pct'] for v in b),mae=statistics.median(v['mae_pct'] for v in b))
report={}
for h in (5,15):
 a=[e for e in rows if outcome(e,0,h)]
 w=[e for e in a if outcome(e,0,h)['net_pct']>0];l=[e for e in a if outcome(e,0,h)['net_pct']<=0]
 z={'all':stats(a,0,h),'wins':len(w),'losses':len(l),'features':{},'groups':{}}
 for n in features:
  b=[e for e in a if e['features'][n] is not None]
  vw=[e['features'][n] for e in w if e['features'][n] is not None];vl=[e['features'][n] for e in l if e['features'][n] is not None]
  rho=None
  if len(b)>=10 and len({e['features'][n] for e in b})>1:
   rho=float(spearmanr([e['features'][n] for e in b],[outcome(e,0,h)['net_pct'] for e in b]).statistic)
  z['features'][n]=dict(n=len(b),win_median=statistics.median(vw) if vw else None,loss_median=statistics.median(vl) if vl else None,rho=rho)
 for k in ('phase','market','decision','direction','symbol'):
  z['groups'][k]={v:stats([e for e in a if e[k]==v],0,h) for v in sorted({e[k] for e in a})}
 report[str(h)]=z
 print('HORIZON',h,z['all'],'W/L',len(w),len(l))
 for n,v in sorted(z['features'].items(),key=lambda x:abs(x[1]['rho'] or 0),reverse=True):print(n,v)
 print('GROUPS',z['groups'])
paired={}
for h in (1,3,5,10,15):
 a=[e for e in rows if all(outcome(e,d,h) for d in (0,10,30,60))]
 paired[str(h)]={str(d):stats(a,d,h) for d in (0,10,30,60)}
print('PAIRED',paired)
(R/'BINANCE1_PILOT_V3_FEATURE_OUTCOMES_20261125.json').write_text(json.dumps(dict(coverage=len(rows),report=report,paired=paired,notes='Single 30m session; overlapping candidates; exploratory unadjusted associations, not causal or validated. Native signed features retained. No post-cutoff latest book fields used. Full 45m prep not journaled.',order_authorized=False),indent=2))
