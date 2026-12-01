"""Paired 24/36 feature comparison on identical eligible samples, development only."""
import gzip,hashlib,json,math
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier,HistGradientBoostingRegressor
from sklearn.metrics import roc_auc_score,log_loss
from scanner.pilot_runtime_features_v1 import features
from scanner.pilot_model_package_v1 import FEATURES
from scanner.micro_sniper_flow_dynamics_shadow_v1 import FEATURES as DYN
from research.build_scalp_archive_dataset_v2 import H
R=Path('research/results/micro_sniper_early_v3')
D=Path('research/results/micro_sniper_flow_dynamics_v1')
O=Path('research/results/BINANCE1_V574_FLOW_MODELS_V1.json')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stat(y):
 return dict(n=len(y),mean=float(y.mean()) if len(y) else None,stress=float(y.mean()-.16) if len(y) else None,wins=int((y>0).sum()))
def main():
 a=json.loads((R/'summary_v3.json').read_text());b=json.loads((D/'summary_v1.json').read_text())
 assert a['complete'] and b['complete'] and not a['test_used'] and not b['test_used'] and b['source_summary_sha256']==sha(R/'summary_v3.json')
 prev=json.load(open('research/results/BINANCE1_V572_EARLY_SELECTION_V1.json'));mid=prev['mid']
 rows=[];day=a['day']
 for s in a['coins']:
  sym=s['symbol'];p=R/f'{sym}-{day}.json';q=D/f'{sym}-{day}.json'
  assert sha(p)==s['sha256'] and sha(q)==next(x['sha256'] for x in b['coins'] if x['symbol']==sym)
  x=json.loads(p.read_text());y=json.loads(q.read_text());assert y['source_sha256']==sha(p) and x['archive_sha256']==y['archive_sha256'] and not x['order_authorized'] and not y['order_authorized']
  dyn={(e['minute'],e['direction']):e for e in y['rows']};assert len(dyn)==len(y['rows'])
  raw=json.load(gzip.open(H/(sym+'.json.gz'),'rt'))['raw'];idx={int(v[0]):i for i,v in enumerate(raw)}
  for e in x['results']:
   u=e['profiles'].get('ULTRA_EARLY')
   if u is None:continue
   t=e['minute'];d=e['direction'];g=e['regime'];f=dyn.pop((t,d));assert f['observed_ms']==u['observed_ms']
   c=features(raw[idx[t]-61:idx[t]],d,t);assert c['regime']==g and c['features']['noise']==e['noise']
   v=[c['features'][k] for k in FEATURES]+[u['seconds'],u['ret'],u['flow'],u['ret']/e['noise'],(u['observed_ms']-t)/1000]
   z=f['features'];w=[z[k] for k in DYN] if z is not None else [np.nan]*12
   target=e['profiles'].get('BASE');label=int(target is not None and target['observed_ms']>u['observed_ms'])
   roi=u['payoff']['roi'] if u['payoff']['state']=='MEASURED' else np.nan
   rows.append((t,d,g,v+w,label,roi,z is not None))
  assert not dyn
 assert len(rows)==9534 and sum(r[6] for r in rows)==4070
 records=[]
 for d in ('LONG','SHORT'):
  for g in (-1,1):
   rr=[r for r in rows if r[1:3]==(d,g)]
   T=np.asarray([r[0] for r in rr]);X=np.asarray([r[3] for r in rr]);Y=np.asarray([r[4] for r in rr]);Z=np.asarray([r[5] for r in rr]);A=np.asarray([r[6] for r in rr])
   tr=T<mid-16*60000;ev=T>=mid+61*60000
   rec=dict(direction=d,regime=g,train=int((tr&A).sum()),eval=int((ev&A).sum()),all_eval=int(ev.sum()),models={})
   for name,n,mask in [('paired24',24,A),('paired36',36,A),('all24',24,np.ones(len(rr),bool)),('all36_missing',36,np.ones(len(rr),bool))]:
    fit=tr&mask;test=ev&mask;assert len(set(Y[fit]))==len(set(Y[test]))==2
    clf=HistGradientBoostingClassifier(max_iter=40,max_leaf_nodes=10,min_samples_leaf=60,l2_regularization=5,early_stopping=False,random_state=1).fit(X[fit,:n],Y[fit])
    p=clf.predict_proba(X[:,:n])[:,1];base=float(Y[fit].mean())
    v=dict(auc=float(roc_auc_score(Y[test],p[test])),logloss=float(log_loss(Y[test],p[test],labels=[0,1])),baseline_logloss=float(log_loss(Y[test],np.full(test.sum(),base),labels=[0,1])),thresholds=[])
    for quant in (.8,.9,.95):
     cut=float(np.quantile(p[fit],quant));sel=test&(p>=cut)
     v['thresholds'].append(dict(q=quant,candidates=int(sel.sum()),later_rate=float(Y[sel].mean()) if sel.any() else None,roi=stat(Z[sel&np.isfinite(Z)])))
    fit2=fit&np.isfinite(Z);test2=test&np.isfinite(Z)
    reg=HistGradientBoostingRegressor(max_iter=40,max_leaf_nodes=10,min_samples_leaf=60,l2_regularization=5,early_stopping=False,random_state=1).fit(X[fit2,:n],Z[fit2])
    pred=reg.predict(X[test2,:n]);actual=Z[test2]
    v.update(rmse=float(np.sqrt(np.mean((pred-actual)**2))),baseline_rmse=float(np.sqrt(np.mean((Z[fit2].mean()-actual)**2))),positive=stat(actual[pred>=.21]))
    rec['models'][name]=v
   records.append(rec);print(json.dumps(rec),flush=True)
 out=dict(scope='same development day paired complete-case and all-sample missing-aware comparisons; no independent validation',models=records,mid=mid,test_used=False,order_authorized=False)
 p=O.with_suffix('.tmp');p.write_text(json.dumps(out,indent=2,allow_nan=False));p.replace(O)
 print('DONE',len(records),flush=True)
if __name__=='__main__':main()
