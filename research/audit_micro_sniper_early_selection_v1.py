"""Chronological within-day exploratory selection using only information available
at the first ULTRA_EARLY observation. Future BASE membership is a label only."""
import collections,gzip,hashlib,json,math
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier,HistGradientBoostingRegressor
from sklearn.metrics import log_loss,roc_auc_score
from scanner.pilot_runtime_features_v1 import features
from scanner.pilot_model_package_v1 import FEATURES
from research.build_scalp_archive_dataset_v2 import H
R=Path('research/results/micro_sniper_early_v3')
O=Path('research/results/BINANCE1_V572_EARLY_SELECTION_V1.json')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stats(y):
 return dict(n=len(y),mean=float(y.mean()) if len(y) else None,stress=float(y.mean()-.16) if len(y) else None,wins=int((y>0).sum()))
def main():
 m=json.loads((R/'summary_v3.json').read_text());assert m['complete'] and not m['test_used']
 rows=[]
 for r in m['coins']:
  s=r['symbol'];p=R/f"{s}-{m['day']}.json";assert sha(p)==r['sha256']
  a=json.loads(p.read_text());assert not a['order_authorized']
  raw=json.load(gzip.open(H/(s+'.json.gz'),'rt'))['raw'];index={int(v[0]):i for i,v in enumerate(raw)}
  for e in a['results']:
   u=e['profiles'].get('ULTRA_EARLY')
   if u is None:continue
   t=e['minute'];i=index[t];c=features(raw[i-61:i],e['direction'],t)
   assert c['regime']==e['regime'] and c['features']['noise']==e['noise']
   b=e['profiles'].get('BASE')
   # Later BASE by observation timestamp, not price-only level crossing.
   label=int(b is not None and b['observed_ms']>u['observed_ms'])
   x=[c['features'][k] for k in FEATURES]+[u['seconds'],u['ret'],u['flow'],u['ret']/e['noise'],(u['observed_ms']-t)/1000]
   assert all(math.isfinite(v) for v in x)
   roi=u['payoff']['roi'] if u['payoff']['state']=='MEASURED' else np.nan
   rows.append((t,e['direction'],e['regime'],x,label,roi))
 assert len(rows)==9534
 mid=(min(r[0] for r in rows)+max(r[0] for r in rows))//2
 out=[]
 for d in ('LONG','SHORT'):
  for g in (-1,1):
   rr=[r for r in rows if r[1:3]==(d,g)]
   T=np.asarray([r[0] for r in rr]);X=np.asarray([r[3] for r in rr]);Y=np.asarray([r[4] for r in rr]);Z=np.asarray([r[5] for r in rr])
   tr=T<mid-16*60000;ev=T>=mid+61*60000
   assert tr.sum()>=100 and ev.sum()>=100 and len(set(Y[tr]))==2 and len(set(Y[ev]))==2
   model=HistGradientBoostingClassifier(max_iter=40,max_leaf_nodes=10,min_samples_leaf=60,l2_regularization=5,early_stopping=False,random_state=1).fit(X[tr],Y[tr])
   p=model.predict_proba(X)[:,1];base=float(Y[tr].mean())
   rec=dict(direction=d,regime=g,train=int(tr.sum()),eval=int(ev.sum()),auc=float(roc_auc_score(Y[ev],p[ev])),logloss=float(log_loss(Y[ev],p[ev],labels=[0,1])),baseline_logloss=float(log_loss(Y[ev],np.full(ev.sum(),base),labels=[0,1])),base_rate=float(Y[ev].mean()),all_roi=stats(Z[ev&np.isfinite(Z)]),thresholds=[])
   for q in (.80,.90,.95):
    cut=float(np.quantile(p[tr],q));sel=ev&(p>=cut)
    rec['thresholds'].append(dict(q=q,cut=cut,candidates=int(sel.sum()),later_rate=float(Y[sel].mean()) if sel.any() else None,roi=stats(Z[sel&np.isfinite(Z)])))
   tr2=tr&np.isfinite(Z);ev2=ev&np.isfinite(Z)
   r=HistGradientBoostingRegressor(max_iter=40,max_leaf_nodes=10,min_samples_leaf=60,l2_regularization=5,early_stopping=False,random_state=1).fit(X[tr2],Z[tr2])
   z=r.predict(X[ev2]);v=Z[ev2]
   rec.update(roi_rmse=float(np.sqrt(np.mean((z-v)**2))),roi_baseline_rmse=float(np.sqrt(np.mean((v-Z[tr2].mean())**2))),pred_positive=stats(v[z>=.21]))
   out.append(rec);print(json.dumps(rec),flush=True)
 report=dict(scope='single development day chronological split, 16m purge and 61m embargo; later BASE label uses future only as target; no independent validation',mid=mid,features=list(FEATURES)+['seconds','micro_ret','micro_flow','ret_noise','elapsed_observed'],models=out,test_used=False,order_authorized=False)
 p=O.with_suffix('.tmp');p.write_text(json.dumps(report,indent=2,allow_nan=False));p.replace(O)
 print('DONE',len(out),flush=True)
if __name__=='__main__':main()
