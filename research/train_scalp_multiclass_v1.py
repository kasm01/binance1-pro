"""Research-only chronological multiclass model; test labels sealed during fitting."""
import argparse, gzip, hashlib, json, math, os
from collections import Counter
from pathlib import Path
import numpy as np
import joblib
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss, accuracy_score, brier_score_loss
from scanner.pilot_model_package_v1 import FEATURES
R=Path('research/results/scalp_archive_dataset_v2')
CLASSES=('ARM_FIRST','STOP_FIRST','TIMEOUT')
PROFILES=('M1','M2','M3','M4','M5')
PHASES=('PREPARATION','PRE_ARM','IGNITION','EXPANSION','EXHAUSTION','REVERSAL')
NUMERIC=tuple(FEATURES)+('seconds','micro_ret','micro_flow','micro_body','micro_retrace','micro_quality','micro_count','flow_delta_micro','momentum_delta_micro')
SCHEMA=NUMERIC+tuple('phase_'+p for p in PHASES)
def vector(x):
 f=x['features'];z=[]
 for k in NUMERIC:
  v=f[k]
  if v is None:
   if k not in ('flow_delta_micro','momentum_delta_micro'):raise ValueError('unexpected missing '+k)
   z.append(np.nan)
  else:
   if not math.isfinite(v):raise ValueError('nonfinite')
   z.append(float(v))
 if x['phase'] not in PHASES:raise ValueError('phase')
 return z+[float(x['phase']==p) for p in PHASES]
def load(mode):
 if mode=='pilot':
  files=[p for p in sorted(R.glob('*.jsonl.gz')) if any(d in p.name for d in ('2026-11-03','2026-11-15'))]
  if len(files)!=20:raise ValueError('pilot coverage')
 else:
  a=json.loads((R/'full_batch_status_v2.json').read_text())
  if a['completed']!=a['expected'] or any(x['rc'] for x in a['results']):raise ValueError('incomplete full coverage')
  files=[]
  for x in a['results']:
   p=R/f"{x['symbol']}-{x['day']}.jsonl.gz"
   if hashlib.sha256(p.read_bytes()).hexdigest()!=x['dataset_sha256']:raise ValueError('shard changed')
   files.append(p)
 rows=[];seen=set();sealed=0
 for p in files:
  with gzip.open(p,'rt') as f:
   for line in f:
    x=json.loads(line)
    if x['split']=='test':sealed+=1;continue
    if x['split'] not in ('train','calibration'):raise ValueError('split')
    k=x['symbol'],x['minute'],x['direction']
    if k in seen:raise ValueError('duplicate')
    seen.add(k);rows.append(x)
 if max(x['observed_ms'] for x in rows if x['split']=='train')+915000>=min(x['minute'] for x in rows if x['split']=='calibration')-61*60000:raise ValueError('split leakage')
 return rows,files,sealed
def probs(model,X):
 p=model.predict_proba(X)
 if tuple(model.classes_)!=(0,1,2):raise ValueError('class coverage')
 return p
def metrics(y,p):
 return dict(n=len(y),log_loss=float(log_loss(y,p,labels=[0,1,2])),accuracy=float(accuracy_score(y,p.argmax(1))),brier={CLASSES[i]:float(brier_score_loss(y==i,p[:,i])) for i in range(3)})
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--mode',choices=('pilot','full'),required=True);a=ap.parse_args()
 rows,files,sealed=load(a.mode)
 out=Path('models')/('scalp_multiclass_v1_'+a.mode);out.mkdir(exist_ok=True)
 manifest=dict(schema='scalp.multiclass.v1',mode=a.mode,features=SCHEMA,classes=CLASSES,sklearn=sklearn.__version__,order_authorized=False,production_ready=False,test_labels_used=False,sealed_test_rows=sealed,files=len(files),models=[])
 for d in ('LONG','SHORT'):
  for reg in (-1,1):
   for name in PROFILES:
    parts=[]
    for split in ('train','calibration'):
     r=[x for x in rows if x['direction']==d and x['regime']==reg and x['split']==split and x['labels'][name]['state'] in CLASSES]
     X=np.asarray([vector(x) for x in r],dtype=float);y=np.asarray([CLASSES.index(x['labels'][name]['state']) for x in r])
     if len(y)<300 or min(Counter(y).get(i,0) for i in range(3))<20:raise ValueError((d,reg,name,split,'insufficient labels',Counter(y)))
     parts.append((X,y,r))
    (X,y,tr),(C,cy,cr)=parts
    # Fixed hyperparameters, not selected from calibration or test scores.
    model=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=15,min_samples_leaf=50,l2_regularization=4,early_stopping=False,random_state=1).fit(X,y)
    raw=probs(model,C)
    # Pilot has one calibration day: use raw probabilities only; no fit-and-report calibration optimism.
    # Full mode: earlier calibration half for probability fitting; later half for evaluation.
    cal=None;ix=np.arange(len(cy))
    if a.mode=='full':
     lo=min(x['minute'] for x in cr);hi=max(x['minute'] for x in cr);mid=(lo+hi)//2
     fit=np.array([x['minute']<mid-16*60000 for x in cr]);val=np.array([x['minute']>=mid+61*60000 for x in cr])
     if min(Counter(cy[fit]).get(i,0) for i in range(3))<20 or val.sum()<300:raise ValueError('calibration coverage')
     cal=LogisticRegression(C=1,max_iter=300).fit(np.log(np.clip(raw[fit],1e-8,1)),cy[fit])
     ix=np.flatnonzero(val)
    pred=raw[ix] if cal is None else cal.predict_proba(np.log(np.clip(raw[ix],1e-8,1)))
    baseline=np.tile(np.bincount(y,minlength=3)/len(y),(len(ix),1))
    info=dict(direction=d,regime=reg,profile=name,train_n=len(y),cal_n=len(cy),eval_n=len(ix),raw=metrics(cy[ix],raw[ix]),calibrated=metrics(cy[ix],pred),baseline=metrics(cy[ix],baseline),calibrator_fitted=cal is not None)
    p=out/f'{d}_{reg}_{name}.joblib';joblib.dump(dict(model=model,calibrator=cal,features=SCHEMA,classes=CLASSES,order_authorized=False),p)
    info.update(file=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest());manifest['models'].append(info)
    print(json.dumps(info),flush=True)
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False))
 print('DONE',len(manifest['models']),flush=True)
if __name__=='__main__':main()
