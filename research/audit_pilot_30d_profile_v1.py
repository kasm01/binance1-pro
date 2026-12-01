"""Fixed chronological train/holdout; bar-close prediction research only."""
import gzip,json
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score,average_precision_score
from scanner.pilot_signal_only_v1 import PILOT
R=Path('research/results');D=R/'pilot_public_1m_30d_20261125'
parts=[]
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
 parts.append((sym,np.column_stack(features).astype('float32'),future,ix,split))
print('FEATURES',len(names),'symbols',len(parts),flush=True)
results=[]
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
  results.append(z);print(json.dumps(z),flush=True)
(R/'BINANCE1_PILOT_30D_PROFILE_20261125.json').write_text(json.dumps(dict(rows=results,features=names,notes='15d train then 15d holdout, 15m purge; fixed top1% train score cutoff. Overlapping observations; next open proxy; no dedup, slippage not measured. Holdout previously inspected descriptively, not pristine. No trained artifact deployed.',order_authorized=False),indent=2))
