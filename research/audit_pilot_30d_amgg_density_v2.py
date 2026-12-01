"""Fixed chronological train/holdout; bar-close prediction research only."""
import gzip,json
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score,average_precision_score
from scanner.pilot_signal_only_v1 import PILOT
R=Path('research/results');D=R/'pilot_public_1m_30d_20261125'
from scanner.adaptive_market_gate_shadow_v1 import intensity_quantile,thresholds
from collections import Counter
parts=[]; timestamps=[]
for sym in PILOT:
 x=json.load(gzip.open(D/(sym+'.json.gz'),'rt'));raw=x['raw']
 a=np.array([[float(r[i]) for i in (1,2,3,4,7,10)] for r in raw]);o,h,l,c,q,b=a.T
 ix=np.arange(135,len(c)-16);split=len(c)-15*1440
 def roll(z,n):
  k=np.r_[0,np.cumsum(z)];return k[ix+1]-k[ix+1-n]
 features=[];names=[]
 def add(n,z):names.append(n);features.append(z)
 for n in (1,3,5,10,15,30,45):
  add('ret'+str(n),100*(c[ix]/c[ix-n]-1))
  add('flow'+str(n),2*roll(b,n)/np.maximum(roll(q,n),1e-12)-1)
  add('range'+str(n),roll(100*(h/l-1),n)/n)
 for n in (1,3,5,15):
  add('vol'+str(n),roll(q,n)/np.maximum(roll(q,45)*n/45,1e-12))
 for lo,hi in ((45,30),(30,15),(15,5)):
  add('phase'+str(lo),100*(c[ix-hi]/c[ix-lo]-1))
 # Entry at next open proxy, not at known closing print.
 entry=o[ix+1];future=np.column_stack([100*(c[ix+k]/entry-1) for k in (1,3,5,10,15)])
 timestamps.append(np.array([int(raw[i][0])+60000 for i in ix]));parts.append((sym,np.column_stack(features).astype('float32'),future,ix,split))
print('FEATURES',len(names),'symbols',len(parts),flush=True)

X=np.concatenate([p[1] for p in parts]); ix=np.concatenate([p[3] for p in parts])
times=np.concatenate(timestamps);syms=np.concatenate([np.full(len(p[3]),p[0]) for p in parts])
train=np.concatenate([p[3]<p[4]-5*1440-15 for p in parts]);cal=np.concatenate([(p[3]>=p[4]-5*1440)&(p[3]<p[4]-15) for p in parts]);test=np.concatenate([p[3]>=p[4] for p in parts])
get=lambda name:X[:,names.index(name)]
# Contemporaneous cross-sectional median of normalized activity, same closed bar.
ratio=get('range5')/np.maximum(get('range45'),1e-9)
market=np.tile(np.median(np.stack([p[1][:,names.index('range5')]/np.maximum(p[1][:,names.index('range45')],1e-9) for p in parts]),axis=0),len(parts))
systems={k:[] for k in 'ABCDE'};calibration=[];phases=Counter();fallback=Counter(); records=[]
qs=(.98,.99,.992,.995)
for direction,sg in [('LONG',1),('SHORT',-1)]:
 f=np.concatenate([p[2] for p in parts])*sg
 mode=np.where(sg*get('ret45')>=.3,'CONTINUATION',np.where(sg*get('ret45')<=-.3,'REVERSAL','NEUTRAL'))
 y=f[:,2]>=1
 for regime in ('CONTINUATION','REVERSAL','NEUTRAL'):
  tr=train&(mode==regime);te=test&(mode==regime)
  model=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=15,min_samples_leaf=150,l2_regularization=3,early_stopping=False,random_state=1)
  model.fit(X[tr],y[tr]);scores=np.full(len(X),np.nan)
  mask=mode==regime;scores[mask]=model.predict_proba(X[mask])[:,1]
  global_q=float(np.quantile(scores[tr],.99))
  for sym in PILOT:
   a=scores[tr&(syms==sym)];ids=np.flatnonzero((te|cal)&mask&(syms==sym))
   if len(a)<120:continue
   base={q:float(np.quantile(a,q)) for q in qs}
   calibration.append(dict(symbol=sym,direction=direction,regime=regime,n=len(a),base=base))
   # Update once per hour; only prior 24h observations, excluding current hour.
   history=np.flatnonzero(mask&(syms==sym)); ht=times[history]; hs=scores[history]
   prevhour=None
   for i in ids:
    hour=times[i]//3600000*3600000
    if hour!=prevhour:
     lo=np.searchsorted(ht,hour-86400000);hi=np.searchsorted(ht,hour)
     past=hs[lo:hi];roll={q:thresholds(a,past,q)[1] for q in qs};prevhour=hour
    if len(past)<120:fallback[direction+'_'+regime]+=1
    ext=abs(float(get('ret5')[i]))/max(float(get('range45')[i]),1e-9)
    q,phase=intensity_quantile(get('range5')[i],get('range45')[i],get('vol5')[i],ext,sg*get('flow5')[i],market[i]);phases[phase]+=1
    levels=dict(A=global_q,B=base[.99],C=roll[.99],D=base[q],E=roll[q])
    records.append(dict(symbol=sym,direction=direction,regime=regime,t=int(times[i]),score=float(scores[i]),ratios={k:float(scores[i]/max(level,1e-9)) for k,level in levels.items()},phase=phase,gross=f[i].tolist(),cal=bool(cal[i])))
  print('COMPLETE',direction,regime,len(records),flush=True)
def dedup(a,shared):
 last={};out=[]
 for e in sorted(a,key=lambda e:(e['t'],e['symbol'],e['direction'],e['regime'])):
  key=e['symbol'] if shared else (e['symbol'],e['direction'],e['regime'])
  if e['t']<last.get(key,0)+900000:continue
  last[key]=e['t'];out.append(e)
 return out
def stats(a):
 if not a:return dict(n=0)
 f=np.array([e['gross'] for e in a]);counts=Counter(e['symbol'] for e in a)
 return dict(n=len(a),net=(f-.14).mean(0).tolist(),win=((f-.14)>0).mean(0).tolist(),strong=float((f[:,2]>=1).mean()),coins=dict(counts),max_share=max(counts.values())/len(a))


from scanner.candidate_density_shadow_v1 import CandidateDensity
from itertools import groupby
prior=json.load(open(R/'BINANCE1_PILOT_30D_AMGG_MATCHED_20261125.json'))
multipliers={r['system']:r['multiplier'] for r in prior['rows']}
rows=[]
for k in 'ABCDE':
 m=multipliers[k]
 # Density history is raw pre-gate candidate pressure, identical for both arms.
 raw=sorted((e for e in records if e['ratios'][k]>=m),key=lambda e:(e['t'],e['symbol'],e['direction'],e['regime']))
 density=CandidateDensity(PILOT);filtered=[]
 for t,g in groupby(raw,key=lambda e:e['t']):
  a=list(g);z=density.observe_batch(t,[(e['symbol'],e['direction'],e['regime']) for e in a])
  for e in a:
   mult=z[(e['symbol'],e['direction'],e['regime'])]['threshold_multiplier']
   if not e['cal'] and e['ratios'][k]>=m*mult:filtered.append(e)
 # reset cooldown at holdout boundary as in original comparator
 base=dedup([e for e in raw if not e['cal']],True);new=dedup(filtered,True)
 for label,a in [('BASE',base),('DENSITY',new)]:
  z=dict(system=k,variant=label,**stats(a));rows.append(z)
  print('DENSITY_RESULT',k,label,z['n'],z.get('net'),z.get('max_share'),flush=True)
(R/'BINANCE1_PILOT_30D_AMGG_DENSITY_V2_20261125.json').write_text(json.dumps(dict(rows=rows,notes='Same fitted models, matched calibration multipliers. Fixed density penalty, strictly prior raw threshold-crossing candidates, no quota. Same inspected holdout; no live authority.',order_authorized=False),indent=2))
