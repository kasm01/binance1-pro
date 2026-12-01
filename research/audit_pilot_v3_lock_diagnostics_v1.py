"""Exploratory diagnostics on all measured 15m immediate-entry candidates."""
import json,gzip,bisect,statistics,math
from pathlib import Path
from collections import Counter
from scipy.stats import spearmanr
R=Path('research/results')
x=json.load(open(R/'BINANCE1_PILOT_V3_TICK_OUTCOMES_20261125.json'))
key=lambda e:(e['symbol'],e['direction'],e['observed_ms'])
journal={key(e):e for e in (r['payload'] for r in map(json.loads,open(R/'pilot_shadow_runs/1795637622135_58e0140e.jsonl')) if r['event']=='CANDIDATE')}
data={}
for p in (R/'pilot_v3_tick_cache_20261125').glob('*.json.gz'):
 a=json.load(gzip.open(p,'rt'))['raw'];data[p.name.split('.')[0]]=([r[1] for r in a],[r[2] for r in a])
ladder=[(.60,.10),(.95,.15),(1.20,.15),(1.65,.20),(2,.20),(2.5,.20)]
def sim(path,levels):
 peak=0
 for j,(t,v) in enumerate(path):
  peak=max(peak,v);gb=next((g for a,g in reversed(levels) if peak>=a),None)
  if gb is not None and v<=peak-gb:return j,v-.42,'LOCK'
 return len(path)-1,path[-1][1]-.42,'TIME'
rows=[]
for e in x['events']:
 a=e['outcomes']['0'];z=a.get('horizons',{}).get('15',{})
 if z.get('state')!='MEASURED':continue
 t,p=data[e['symbol']];i=bisect.bisect_left(t,a['entry_t']);j=bisect.bisect_right(t,z['exit_t']);sg=1 if e['direction']=='LONG' else -1
 path=[(t[k]-a['entry_t'],sg*300*(p[k]/a['entry_price']-1)) for k in range(i,j)]
 idx,net,reason=sim(path,ladder);active=path[:idx+1];peak=max(v for t,v in active)
 first=next((k for k,(t,v) in enumerate(path) if v>=.6),None)
 q=journal[key(e)];ev=q['evidence'];m=q['micro'];b=ev['book_change'];ph=ev['phase'];mem=ev['memory']
 f=dict(extension=ph.get('extension5_partial_noise'),prior3=ph.get('prior3_noise'),warnings=mem.get('prior_warnings'),quality=m.get('quality'),micro_ret=m.get('ret_pct'),flow=m.get('flow'),retrace=m.get('retrace'),book_delta=b.get('directional_delta5'),book_imbalance=b.get('directional_imbalance5'),spread=b.get('spread_bps'))
 rows.append(dict(symbol=e['symbol'],direction=e['direction'],observed_ms=e['observed_ms'],phase=ph['state'],decision=q['decision']['state'],market=ev['market']['state'],net=net,baseline=path[-1][1]-.42,reason=reason,peak=peak,mae=min(v for t,v in active),full_mfe=max(v for t,v in path),arm_seconds=path[first][0]/1000 if first is not None else None,pre_arm_mae=min(v for t,v in path[:first+1]) if first is not None else None,exit_seconds=path[idx][0]/1000,early={str(s):next(v for t,v in reversed(path) if t<=s*1000) for s in (5,10,30,60)},features=f,alternatives={str(a):sim(path,[(a,g)])[1] for a,g in ladder}))
def stat(a):
 if not a:return {'n':0}
 w=[r['net'] for r in a if r['net']>0];l=[r['net'] for r in a if r['net']<=0]
 return dict(n=len(a),wins=len(w),losses=len(l),mean=statistics.mean(r['net'] for r in a),avgwin=statistics.mean(w) if w else None,avgloss=statistics.mean(l) if l else None,total=sum(r['net'] for r in a),peak_median=statistics.median(r['peak'] for r in a),mae_median=statistics.median(r['mae'] for r in a),arm_median=statistics.median([r['arm_seconds'] for r in a if r['arm_seconds'] is not None]) if any(r['arm_seconds'] is not None for r in a) else None)
w=[r for r in rows if r['net']>0];l=[r for r in rows if r['net']<=0]
assert (len(w),len(l))==(104,48)
print('ALL',stat(rows),'WINS',stat(w),'LOSSES',stat(l))
print('LOSS_TYPES',Counter((r['reason'],'ARMED' if r['peak']>=.6 else 'UNARMED') for r in l))
print('LOSS_MFE',Counter('NO_POS' if r['full_mfe']<=0 else 'BELOW_COST' if r['full_mfe']<=.42 else 'BELOW_ARM' if r['full_mfe']<.6 else 'ARMED' for r in l))
print('EARLY',[(s,statistics.median(r['early'][s] for r in w),statistics.median(r['early'][s] for r in l)) for s in ('5','10','30','60')])
print('PREARM',[(name,statistics.median([r['pre_arm_mae'] for r in a if r['pre_arm_mae'] is not None])) for name,a in [('win',w),('loss',l)]])
groups={}
for k in ('symbol','direction','phase','decision','market'):
 groups[k]={v:stat([r for r in rows if r[k]==v]) for v in sorted({r[k] for r in rows})}
 print(k,groups[k])
features={}
for k in rows[0]['features']:
 a=[r for r in rows if isinstance(r['features'][k],(float,int)) and math.isfinite(r['features'][k])]
 v=[r['features'][k] for r in a];ww=[r['features'][k] for r in a if r['net']>0];ll=[r['features'][k] for r in a if r['net']<=0]
 features[k]=dict(n=len(a),win=statistics.median(ww) if ww else None,loss=statistics.median(ll) if ll else None,rho=float(spearmanr(v,[r['net'] for r in a]).statistic) if len(set(v))>1 else None)
print('FEATURES',features)
# Fixed exploratory exclusions, evaluated on same sample, not validated.
rules={'no_extension':lambda r:r['phase']!='EXTENSION_CAUTION','no_repeat':lambda r:r['decision']!='REPEAT_CAUTION','no_extension_repeat':lambda r:r['phase']!='EXTENSION_CAUTION' and r['decision']!='REPEAT_CAUTION'}
exclusions={}
for k,fn in rules.items():
 a=[r for r in rows if fn(r)];exclusions[k]=stat(a);print('EXCLUSION',k,exclusions[k])
(R/'BINANCE1_PILOT_V3_LOCK_DIAGNOSTICS_20261125.json').write_text(json.dumps(dict(rows=rows,groups=groups,features=features,exclusions=exclusions,notes='Same 152 measured candidates; immediate print entry, 3x, 0.42 ROI point cost; no live authority; 45m prep not in journal; exploratory in-sample exclusions only.'),indent=2))
