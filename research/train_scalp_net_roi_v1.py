"""Research-only ROI and tail risk estimation. Chronological splits, no test labels."""
import argparse,gzip,hashlib,json,math
from pathlib import Path
from collections import Counter
import numpy as np
import joblib
from sklearn.ensemble import HistGradientBoostingRegressor,HistGradientBoostingClassifier
from sklearn.metrics import mean_absolute_error,mean_squared_error,brier_score_loss
from research.train_scalp_multiclass_v1 import vector,SCHEMA
from research.build_scalp_net_roi_dataset_v1 import PROFILES
R=Path('research/results/scalp_archive_dataset_v2')
O=Path('research/results/scalp_net_roi_dataset_v1')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load():
 a=json.loads((O/'batch_status.json').read_text())
 result=[];seen=set()
 for r in a['results']:
  if r['rc']:continue
  name=f"{r['symbol']}-{r['day']}.jsonl.gz"
  src=R/name;p=O/name;m=json.loads(p.with_suffix('.meta.json').read_text())
  assert sha(src)==m['source_sha256'] and sha(p)==r['payoff_sha256']==m['payoff_sha256']
  assert m['test_included'] is False and m['order_authorized'] is False
  def key(x):return x['symbol'],x['minute'],x['direction']
  with gzip.open(src,'rt') as f:
   x={key(e):e for e in map(json.loads,f) if e['split'] in ('train','calibration')}
  with gzip.open(p,'rt') as f:
   for e in map(json.loads,f):
    k=key(e);z=x.pop(k)
    assert k not in seen and z['observed_ms']==e['observed_ms'] and z['split']==e['split']
    seen.add(k)
    result.append(dict(z,payoffs=e['outcomes']))
  assert not x
 return result,a
def fit(X,y):
 # Preserve severe losses, do not winsorize.
 model=HistGradientBoostingRegressor(max_iter=60,max_leaf_nodes=15,min_samples_leaf=70,l2_regularization=5,early_stopping=False,random_state=1).fit(X,y)
 tail=(y<=-2.).astype(int)
 risk=None
 if min(np.bincount(tail,minlength=2))>=20:
  risk=HistGradientBoostingClassifier(max_iter=40,max_leaf_nodes=10,min_samples_leaf=70,l2_regularization=5,early_stopping=False,random_state=1).fit(X,tail)
 return model,risk
def metric(y,p):
 return dict(n=len(y),mae=float(mean_absolute_error(y,p)),rmse=float(mean_squared_error(y,p)**.5),mean=float(y.mean()),pred_mean=float(p.mean()))
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--smoke',action='store_true');args=ap.parse_args()
 rows,status=load()
 if args.smoke:
  # Early train days only, chronological engineering smoke. Never use calibration/test.
  rows=[x for x in rows if x['split']=='train']
  times=sorted(set(x['minute'] for x in rows));mid=times[len(times)*2//3]
  tr=[x for x in rows if x['minute']<mid-16*60000]
  va=[x for x in rows if x['minute']>=mid+61*60000]
 else:
  a=json.loads((R/'full_batch_status_v2.json').read_text())
  assert a['completed']==a['expected'] and all(r['rc']==0 for r in a['results'])
  assert status['completed']==status['expected'] and all(r['rc']==0 for r in status['results'])
  expected=0
  for r in a['results']:
   with gzip.open(R/f"{r['symbol']}-{r['day']}.jsonl.gz",'rt') as f:
    expected+=sum(json.loads(l)['split'] in ('train','calibration') for l in f)
  assert expected==len(rows),'missing financial coverage'
  tr=[x for x in rows if x['split']=='train'];va=[x for x in rows if x['split']=='calibration']
 assert tr and va
 assert max(x['observed_ms'] for x in tr)+917000<min(x['minute'] for x in va)-61*60000
 print('SPLIT',len(tr),len(va),flush=True)
 out=Path('models/scalp_net_roi_v1_'+('smoke' if args.smoke else 'research'));out.mkdir(exist_ok=True)
 metrics=[]
 for d in ('LONG','SHORT'):
  for reg in (-1,1):
   for profile in PROFILES:
    def get(r):
     z=[x for x in r if x['direction']==d and x['regime']==reg and x['payoffs'][profile]['state']=='MEASURED']
     return np.array([vector(x) for x in z]),np.array([x['payoffs'][profile]['roi'] for x in z])
    X,y=get(tr);V,v=get(va)
    if len(y)<300 or len(v)<100:
     print('SKIP',d,reg,profile,len(y),len(v),flush=True);continue
    m,risk=fit(X,y);p=m.predict(V)
    rec=dict(direction=d,regime=reg,profile=profile,train_n=len(y),model=metric(v,p),baseline=metric(v,np.full(len(v),y.mean())),tail_n=int((y<=-2).sum()),risk_fitted=risk is not None)
    if risk is not None:
     q=risk.predict_proba(V)[:,1];rec['tail_brier']=float(brier_score_loss(v<=-2,q));rec['tail_baseline']=float(brier_score_loss(v<=-2,np.full(len(v),(y<=-2).mean())))
    # Fixed descriptive criterion, not a tuned threshold; no order eligibility.
    eligible=p>.16
    rec['positive_stress_pred_n']=int(eligible.sum())
    rec['positive_stress_realized_mean']=float(v[eligible].mean()-.16) if eligible.any() else None
    f=out/f'{d}_{reg}_{profile}.joblib'
    joblib.dump(dict(roi_model=m,tail_model=risk,features=SCHEMA,order_authorized=False),f)
    rec.update(file=f.name,sha256=sha(f));metrics.append(rec);print(json.dumps(rec),flush=True)
 manifest=dict(mode='smoke' if args.smoke else 'research',features=SCHEMA,order_authorized=False,production_ready=False,test_used=False,source_rows=len(rows),models=metrics)
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False))
 print('DONE',len(metrics),flush=True)
if __name__=='__main__':main()
