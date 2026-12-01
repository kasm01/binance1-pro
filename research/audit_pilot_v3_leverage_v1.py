"""Leverage comparison on identical observed trade paths; no live orders."""
import json,gzip,bisect,statistics
from pathlib import Path
R=Path('research/results')
x=json.load(open(R/'BINANCE1_PILOT_V3_TICK_OUTCOMES_20261125.json'))
data={}
for p in (R/'pilot_v3_tick_cache_20261125').glob('*.json.gz'):
 a=json.load(gzip.open(p,'rt'))['raw'];data[p.name.split('.')[0]]=([r[1] for r in a],[r[2] for r in a])
ladder=[(.60,.10),(.95,.15),(1.20,.15),(1.65,.20),(2,.20),(2.5,.20)]
def sim(path,lev,levels,stop):
 peak=0
 for v in path:
  roi=v*lev;peak=max(peak,roi)
  gb=next((g for a,g in reversed(levels) if peak>=a),None)
  if stop is not None and roi<=-stop:return roi-.14*lev
  if gb is not None and roi<=peak-gb:return roi-.14*lev
 return path[-1]*lev-.14*lev
rows=[]
for h in (5,15):
 sample=[]
 for e in x['events']:
  a=e['outcomes']['0'];z=a.get('horizons',{}).get(str(h),{})
  if z.get('state')!='MEASURED':continue
  t,p=data[e['symbol']];i=bisect.bisect_left(t,a['entry_t']);j=bisect.bisect_right(t,z['exit_t']);sg=1 if e['direction']=='LONG' else -1
  sample.append([sg*100*(p[k]/a['entry_price']-1) for k in range(i,j)])
 for lev,mode in ((3,'REFERENCE'),(2,'SAME_ROI'),(2,'SAME_PRICE')):
  factor=lev/3 if mode=='SAME_PRICE' else 1
  for name,levels,stop in [('TIME',[],None),('ARM095',[ladder[1]],None),('HYBRID',ladder,None),('HYBRID_SL4',ladder,4)]:
   v=[sim(p,lev,[(a*factor,g*factor) for a,g in levels],stop*factor if stop else None) for p in sample]
   w=[a for a in v if a>0];l=[a for a in v if a<=0]
   z=dict(horizon=h,leverage=lev,mode=mode,scenario=name,n=len(v),wins=len(w),losses=len(l),mean=statistics.mean(v),worst=min(v),avgwin=statistics.mean(w) if w else None,avgloss=statistics.mean(l) if l else None)
   rows.append(z);print(z,flush=True)
(R/'BINANCE1_PILOT_V3_LEVERAGE_20261125.json').write_text(json.dumps(dict(rows=rows,notes='Identical trade-print paths; flat 0.14% notional cost; same margin ROI comparison; no portfolio or liquidation simulation; no live authority.',order_authorized=False),indent=2))
