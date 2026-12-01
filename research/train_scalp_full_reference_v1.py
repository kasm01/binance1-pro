"""Full V2 archive / V1 candidate reference. Compact arrays, no test fitting.
Fixed hyperparameters. Earlier calibration for calibration, later for evaluation.
Not an executable strategy or production model.
"""
import gzip,hashlib,json,math,os
from pathlib import Path
import numpy as np
import joblib
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from research.train_scalp_multiclass_v1 import vector,SCHEMA,CLASSES,PROFILES as M,probs,metrics
from research.train_scalp_net_roi_v1 import fit,metric
from research.build_scalp_net_roi_dataset_v1 import PROFILES as P
R=Path('research/results/scalp_archive_dataset_v2')
F=Path('research/results/scalp_net_roi_dataset_v1')
O=Path('models/scalp_full_reference_v1')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(x,indent=2,allow_nan=False));t.replace(p)
def load():
 a=json.loads((R/'full_batch_status_v2.json').read_text());b=json.loads((F/'batch_status.json').read_text())
 assert a['expected']==a['completed']==310 and b['expected']==b['completed']==250
 assert all(x['rc']==0 for x in a['results']+b['results'])
 sources={(x['symbol'],x['day']):x for x in a['results']}
 financial={(x['symbol'],x['day']):x for x in b['results']}
 n=sum(x['rows'] for x in b['results'])
 X=np.empty((n,len(SCHEMA)),np.float32);T=np.empty(n,np.int64);Obs=np.empty(n,np.int64)
 G=np.empty(n,np.int8);S=np.empty(n,np.int8);Y=np.full((n,5),-1,np.int8);Z=np.full((n,5),np.nan,np.float64)
 i=0;seen=set();sealed=0
 for key,r in sources.items():
  s,d=key;name=f'{s}-{d}.jsonl.gz';src=R/name
  assert sha(src)==r['dataset_sha256']
  local={}
  with gzip.open(src,'rt') as f:
   for line in f:
    e=json.loads(line)
    if e['split']=='test':sealed+=1;continue
    assert e['split'] in ('train','calibration')
    k=e['symbol'],e['minute'],e['direction']
    assert k not in seen and e['symbol']==s
    assert e['regime'] in (-1,1) and e['direction'] in ('LONG','SHORT')
    seen.add(k);local[k]=i
    X[i]=vector(e);T[i]=e['minute'];Obs[i]=e['observed_ms'];S[i]=e['split']=='calibration'
    G[i]=2*(e['direction']=='SHORT')+(e['regime']==1)
    for j,p in enumerate(M):
     label=e['labels'][p]['state']
     if label in CLASSES:Y[i,j]=CLASSES.index(label)
     else:assert label=='UNAVAILABLE'
    i+=1
  if key not in financial:assert not local;continue
  p=F/name;m=json.loads(p.with_suffix('.meta.json').read_text())
  assert sha(p)==financial[key]['payoff_sha256']==m['payoff_sha256'] and m['source_sha256']==r['dataset_sha256'] and m['archive_sha256']==r['archive_sha256']
  assert m['test_included'] is False and m['order_authorized'] is False
  with gzip.open(p,'rt') as f:
   for line in f:
    e=json.loads(line);k=e['symbol'],e['minute'],e['direction'];ix=local.pop(k)
    assert e['observed_ms']==Obs[ix] and (e['split']=='calibration')==S[ix] and e['split'] in ('train','calibration')
    for j,pf in enumerate(P):
     v=e['outcomes'][pf]
     if v['state']=='MEASURED':
      assert math.isfinite(v['roi']);Z[ix,j]=v['roi']
     else:assert v['state']=='UNAVAILABLE'
  assert not local
 assert i==n==109885 and sealed==33835
 assert int((S==0).sum())==80092 and int((S==1).sum())==29793
 assert Obs[S==0].max()+917000<T[S==1].min()-61*60000
 assert int(np.isfinite(Z).sum())==487406
 return X,T,Obs,G,S,Y,Z,a,b,sealed
def main():
 O.mkdir(exist_ok=False)
 X,T,Obs,G,S,Y,Z,a,b,sealed=load()
 mid=(int(T[S==1].min())+int(T[S==1].max()))//2
 tr=S==0;ca=(S==1)&(T<mid-16*60000);ev=(S==1)&(T>=mid+61*60000)
 assert Obs[ca].max()+917000<T[ev].min()-61*60000
 manifest=dict(schema='full_reference_v1',candidate_version='V1 archive V2',features=SCHEMA,classes=CLASSES,source_rows=len(T),train_n=int(tr.sum()),cal_fit_n=int(ca.sum()),cal_eval_n=int(ev.sum()),sealed_test_rows=sealed,cal_mid_ms=mid,source_manifest_sha256=sha(R/'full_batch_status_v2.json'),financial_manifest_sha256=sha(F/'batch_status.json'),order_authorized=False,production_ready=False,test_labels_used=False,models=[],complete=False)
 print('DATA',len(T),int(tr.sum()),int(ca.sum()),int(ev.sum()),flush=True)
 def record(rec,pkg):
  p=O/rec['file'];joblib.dump(pkg,p);rec['sha256']=sha(p);manifest['models'].append(rec);save(O/'manifest.json',manifest);print(json.dumps(rec),flush=True)
 for g in range(4):
  d=('LONG','SHORT')[g//2];reg=(-1,1)[g%2];group=G==g
  for j,name in enumerate(M):
   a1=tr&group&(Y[:,j]>=0);a2=ca&group&(Y[:,j]>=0);a3=ev&group&(Y[:,j]>=0)
   y=Y[a1,j];cy=Y[a2,j];v=Y[a3,j]
   assert min(np.bincount(y,minlength=3))>=20 and len(v)>=300
   model=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=15,min_samples_leaf=50,l2_regularization=4,early_stopping=False,random_state=1).fit(X[a1],y)
   cal=None
   if min(np.bincount(cy,minlength=3))>=20:cal=LogisticRegression(C=1,max_iter=300).fit(np.log(np.clip(probs(model,X[a2]),1e-8,1)),cy)
   raw=probs(model,X[a3]);p=raw if cal is None else cal.predict_proba(np.log(np.clip(raw,1e-8,1)))
   base=np.tile(np.bincount(y,minlength=3)/len(y),(len(v),1))
   record(dict(kind='barrier',direction=d,regime=reg,profile=name,train_n=len(y),cal_n=len(cy),raw=metrics(v,raw),calibrated=metrics(v,p),baseline=metrics(v,base),calibrator_fitted=cal is not None,file=f'barrier_{d}_{reg}_{name}.joblib'),dict(model=model,calibrator=cal,features=SCHEMA,classes=CLASSES,order_authorized=False))
  for j,name in enumerate(P):
   a1=tr&group&np.isfinite(Z[:,j]);a2=ca&group&np.isfinite(Z[:,j]);a3=ev&group&np.isfinite(Z[:,j])
   y=Z[a1,j];cy=Z[a2,j];v=Z[a3,j];assert len(y)>=300 and len(v)>=100
   model,risk=fit(X[a1],y);p=model.predict(X[a3])
   tc=None
   rec=dict(kind='roi',direction=d,regime=reg,profile=name,train_n=len(y),cal_n=len(cy),model=metric(v,p),baseline=metric(v,np.full(len(v),y.mean())),tail_train_n=int((y<=-2).sum()),risk_fitted=risk is not None)
   if risk is not None:
    q=risk.predict_proba(X[a3])[:,1]
    if min(np.bincount((cy<=-2).astype(int),minlength=2))>=20:
     qc=np.clip(risk.predict_proba(X[a2])[:,1],1e-8,1-1e-8)
     tc=LogisticRegression(C=1,max_iter=300).fit(np.log(qc/(1-qc)).reshape(-1,1),cy<=-2)
    qq=np.clip(q,1e-8,1-1e-8);qcal=q if tc is None else tc.predict_proba(np.log(qq/(1-qq)).reshape(-1,1))[:,1]
    rec.update(tail_brier=float(brier_score_loss(v<=-2,q)),tail_cal_brier=float(brier_score_loss(v<=-2,qcal)),tail_baseline=float(brier_score_loss(v<=-2,np.full(len(v),(y<=-2).mean()))),tail_calibrated=tc is not None,tail_eval_n=int((v<=-2).sum()))
   mask=p>.16
   rec.update(positive_stress_pred_n=int(mask.sum()),positive_stress_realized_mean=float(v[mask].mean()-.16) if mask.any() else None,file=f'roi_{d}_{reg}_{name}.joblib')
   record(rec,dict(roi_model=model,tail_model=risk,tail_calibrator=tc,features=SCHEMA,order_authorized=False))
 assert len(manifest['models'])==40
 manifest['complete']=True;save(O/'manifest.json',manifest);print('DONE 40',flush=True)
if __name__=='__main__':main()
