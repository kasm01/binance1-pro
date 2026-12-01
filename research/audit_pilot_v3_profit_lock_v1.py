"""All candidates, trade-print path replay. No order authority."""
import json,gzip,bisect,statistics
from pathlib import Path
R=Path('research/results')
x=json.load(open(R/'BINANCE1_PILOT_V3_TICK_OUTCOMES_20261125.json'))
D=R/'pilot_v3_tick_cache_20261125'
data={}
for p in D.glob('*.json.gz'):
 z=json.load(gzip.open(p,'rt'));a=z['raw'];data[p.name.split('.')[0]]=([r[1] for r in a],[r[2] for r in a])
ladder=[(.60,.10),(.95,.15),(1.20,.15),(1.65,.20),(2,.20),(2.5,.20)]
scenarios={'S0':([],None),'S1':([ladder[0]],None),'S2':([ladder[1]],None),'S3':([ladder[2]],None),'S4':([ladder[4]],None),'S5':(ladder,None),**{'S6_SL'+str(s):(ladder,s) for s in (1,1.5,2,3,4)}}
def simulate(path,levels,stop):
 peak=0.;armed=False
 for t,roi in path:
  peak=max(peak,roi)
  gb=next((g for a,g in reversed(levels) if peak>=a),None)
  if stop is not None and roi<=-stop:return roi-.42,'STOP'
  if gb is not None and roi<=peak-gb:return roi-.42,'LOCK'
 return path[-1][1]-.42,'TIME'
results=[]
for delay in (0,10,30,60):
 for h in (1,3,5,10,15):
  sample=[]
  for e in x['events']:
   a=e['outcomes'][str(delay)];z=a.get('horizons',{}).get(str(h),{})
   if z.get('state')!='MEASURED':continue
   t,p=data[e['symbol']];i=bisect.bisect_left(t,a['entry_t']);j=bisect.bisect_right(t,z['exit_t'])
   # Preserve exact first eligible print (same timestamp trades are ordered by aggregate ID).
   sg=1 if e['direction']=='LONG' else -1
   path=[(t[k],sg*300*(p[k]/a['entry_price']-1)) for k in range(i,j)]
   assert path and abs(path[-1][1]-3*z['gross_pct'])<1e-7
   sample.append((e,path))
  for name,(levels,stop) in scenarios.items():
   vals=[];reasons={};rescued=0;spoiled=0;losses=0
   for e,path in sample:
    baseline=path[-1][1]-.42
    v,reason=simulate(path,levels,stop);vals.append(v);reasons[reason]=reasons.get(reason,0)+1
    losses+=baseline<=0;rescued+=baseline<=0 and v>0;spoiled+=baseline>0 and v<=0
   if not vals:continue
   results.append(dict(delay=delay,horizon=h,scenario=name,n=len(vals),wins=sum(v>0 for v in vals),losses=sum(v<0 for v in vals),flat=sum(v==0 for v in vals),mean=statistics.mean(vals),total=sum(vals),median=statistics.median(vals),worst=min(vals),rescued=rescued,spoiled=spoiled,baseline_losses=losses,reasons=reasons))
(R/'BINANCE1_PILOT_V3_PROFIT_LOCK_20261125.json').write_text(json.dumps(dict(rows=results,notes='3x gross price ROI; flat 0.42 ROI point cost; trail activated by gross peak; highest armed tier GB; first observed crossing trade print, no ideal stop fill; no portfolio, orderbook execution, latency, or liquidation; common measured cohort within each delay/horizon; overlapping candidates; no live authority.',order_authorized=False),indent=2))
for r in results:
 if r['delay']==0 and r['horizon'] in (5,15):print(r)
