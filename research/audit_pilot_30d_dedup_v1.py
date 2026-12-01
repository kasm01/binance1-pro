"""Fixed chronological train/holdout; bar-close prediction research only."""
import gzip,json
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score,average_precision_score
from scanner.pilot_signal_only_v1 import PILOT
R=Path('research/results');D=R/'pilot_public_1m_30d_20261125'
parts=[]; paths={}; events=[]; from collections import defaultdict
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
 paths[sym]=(o,h,l,c,int(raw[0][0]));parts.append((sym,np.column_stack(features).astype('float32'),future,ix,split))
print('FEATURES',len(names),'symbols',len(parts),flush=True)
results=[]
syms=np.concatenate([np.full(len(p[3]),p[0]) for p in parts]);indices=np.concatenate([p[3] for p in parts])
for direction,sg in [('LONG',1),('SHORT',-1)]:
 X=np.concatenate([p[1] for p in parts]);f=np.concatenate([p[2] for p in parts])*sg
 train=np.concatenate([p[3]<p[4]-15 for p in parts]);test=np.concatenate([p[3]>=p[4] for p in parts])
 mode=np.where(sg*X[:,names.index('ret45')]>=.3,'CONTINUATION',np.where(sg*X[:,names.index('ret45')]<=-.3,'REVERSAL','NEUTRAL'))
 y=f[:,2]>=1
 for regime in ('CONTINUATION','REVERSAL','NEUTRAL'):
  tr=train&(mode==regime);te=test&(mode==regime)
  model=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=15,min_samples_leaf=150,l2_regularization=3,early_stopping=False,random_state=1)
  model.fit(X[tr],y[tr]);pr=model.predict_proba(X[tr])[:,1];pt=model.predict_proba(X[te])[:,1]
  threshold=float(np.quantile(pr,.99));chosen=pt>=threshold
  baseline=X[te,names.index('range30')]
  z=dict(direction=direction,regime=regime,train_n=int(tr.sum()),test_n=int(te.sum()),base=float(y[te].mean()),auc=float(roc_auc_score(y[te],pt)),ap=float(average_precision_score(y[te],pt)),range_auc=float(roc_auc_score(y[te],baseline)),range_ap=float(average_precision_score(y[te],baseline)),threshold=threshold,selected=int(chosen.sum()))
  if chosen.any():
   z.update(precision=float(y[te][chosen].mean()),net=[float(v) for v in (f[te][chosen]-.14).mean(axis=0)])
  results.append(z)
  for sym,i,score in zip(syms[te][chosen],indices[te][chosen],pt[chosen]):
   o,h,l,c,start=paths[sym];entry=o[i+1];j=int(i)
   events.append(dict(symbol=str(sym),direction=direction,regime=regime,t=start+(j+1)*60000,score=float(score),gross=[float(sg*100*(c[j+k]/entry-1)) for k in (1,3,5,10,15)],mfe=float(max(0,np.max(sg*100*((h if sg==1 else l)[j+1:j+16]/entry-1)))),mae=float(min(0,np.min(sg*100*((l if sg==1 else h)[j+1:j+16]/entry-1))))))
  print(direction,regime,len(events),flush=True)

def dedup(rows,minutes,shared=False):
 last={};keep=[]
 for e in sorted(rows,key=lambda e:(e['t'],-e['score'],e['symbol'],e['direction'])):
  key=e['symbol'] if shared else (e['symbol'],e['direction'],e['regime'])
  if e['t']<last.get(key,0)+minutes*60000:continue
  last[key]=e['t'];keep.append(e)
 return keep
def stats(rows):
 if not rows:return dict(n=0)
 x=np.array([e['gross'] for e in rows]);net=x-.14
 return dict(n=len(rows),net=net.mean(0).tolist(),win=(net>0).mean(0).tolist(),mfe_median=float(np.median([e['mfe'] for e in rows])),mae_median=float(np.median([e['mae'] for e in rows])),mae_p10=float(np.quantile([e['mae'] for e in rows],.1)),cost_sensitivity_15={str(c):float((x[:,4]-c).mean()) for c in (.08,.14,.25,.4)})
summary=[]
for cd in (0,5,10,15):
 for shared in (False,True):
  keep=dedup(events,cd,shared)
  for d in ('LONG','SHORT'):
   for r in ('CONTINUATION','REVERSAL','NEUTRAL'):
    a=[e for e in keep if e['direction']==d and e['regime']==r]
    z=dict(cooldown=cd,shared=shared,direction=d,regime=r,**stats(a))
    if cd==15 and not shared:
     z['coins']={s:stats([e for e in a if e['symbol']==s]) for s in PILOT}
     z['days']={str(day):stats([e for e in a if (e['t']+10800000)//86400000==day]) for day in sorted({(e['t']+10800000)//86400000 for e in a})}
    summary.append(z)
    if not shared:print(cd,d,r,z['n'],[round(v,4) for v in z.get('net',[])],flush=True)
(R/'BINANCE1_PILOT_30D_DEDUP_20261125.json').write_text(json.dumps(dict(summary=summary,events=events,notes='Fixed prior model specs and train cutoff; per-symbol cooldown, shared variant uses highest score tie-break across separately calibrated models (exploratory). OHLC excursion bounds, not fill sequence. No live order authority.',order_authorized=False),indent=2))
