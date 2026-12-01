"""Development-only conditional payoff audit. Fit on early calibration, evaluate late.
M1/M4/M5 match P1/P4/P5; M2/M3 do not share both stop and horizon.
Never authorizes orders. No test labels."""
import collections,gzip,hashlib,json,datetime as dt
from pathlib import Path
import numpy as np
import joblib
from research.train_scalp_multiclass_v1 import vector,SCHEMA,CLASSES,probs
R=Path('research/results/scalp_archive_dataset_v2')
F=Path('research/results/scalp_net_roi_dataset_v1')
M=Path('models/scalp_full_reference_v1')
O=Path('research/results/BINANCE1_V561_BARRIER_EV_V1.json')
MATCH={'M1':'P1','M4':'P4','M5':'P5'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stat(y):
 return dict(n=len(y),mean=float(np.mean(y)) if len(y) else None,stress=float(np.mean(y)-.16) if len(y) else None,wins=int((y>0).sum()),worst=float(y.min()) if len(y) else None)
def main():
 m=json.loads((M/'manifest.json').read_text());a=json.loads((R/'full_batch_status_v2.json').read_text());b=json.loads((F/'batch_status.json').read_text())
 assert m['complete'] and m['test_labels_used'] is False and m['order_authorized'] is False
 assert sha(R/'full_batch_status_v2.json')==m['source_manifest_sha256'] and sha(F/'batch_status.json')==m['financial_manifest_sha256']
 assert a['completed']==a['expected']==310 and b['completed']==b['expected']==250
 fin={(x['symbol'],x['day']):x for x in b['results'] if x['rc']==0};groups=collections.defaultdict(list)
 start=a['start']+18*86400000;end=a['start']+24*86400000;mid=m['cal_mid_ms']
 for r in a['results']:
  day=int(dt.datetime.fromisoformat(r['day']).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
  if day+86400000<=start or day>=end:continue
  k=r['symbol'],r['day'];name=f'{k[0]}-{k[1]}.jsonl.gz';src=R/name
  assert r['rc']==0 and sha(src)==r['dataset_sha256']
  rows={}
  with gzip.open(src,'rt') as f:
   for e in map(json.loads,f):
    if e['split']!='calibration':continue
    t=e['minute'];part=0 if t<mid-16*60000 else 1 if t>=mid+61*60000 else None
    if part is not None:rows[e['minute'],e['direction']]=(e,part)
  if not rows:continue
  p=F/name;assert sha(p)==fin[k]['payoff_sha256']
  with gzip.open(p,'rt') as f:
   for z in map(json.loads,f):
    key=z['minute'],z['direction']
    if key not in rows:continue
    e,part=rows.pop(key);assert z['observed_ms']==e['observed_ms'] and z['split']=='calibration'
    groups[e['direction'],e['regime']].append((e,part,z['outcomes']))
  assert not rows
 assert sum(len(v) for v in groups.values())==m['cal_fit_n']+m['cal_eval_n']
 records=[]
 for x in m['models']:
  if x['kind']!='barrier' or x['profile'] not in MATCH:continue
  key=x['direction'],x['regime'];pf=MATCH[x['profile']];rows=groups[key]
  p=M/x['file'];assert sha(p)==x['sha256'];pkg=joblib.load(p)
  assert tuple(pkg['features'])==SCHEMA and pkg['order_authorized'] is False
  data=[]
  for e,part,out in rows:
   label=e['labels'][x['profile']]['state'];v=out[pf]
   if label in CLASSES and v['state']=='MEASURED':
    assert e['labels'][x['profile']]['entry_ms']==v['entry_ms']
    data.append((vector(e),CLASSES.index(label),v['roi'],part,e['minute']))
  X=np.asarray([v[0] for v in data],np.float32);y=np.asarray([v[1] for v in data]);roi=np.asarray([v[2] for v in data]);part=np.asarray([v[3] for v in data]);days=np.asarray([v[4]//86400000 for v in data])
  fit=part==0;ev=part==1
  assert fit.any() and ev.any()
  raw=probs(pkg['model'],X)
  # Existing calibrator fit uses early half only. Conditional means fit on early half.
  cal=pkg['calibrator'];q=raw if cal is None else cal.predict_proba(np.log(np.clip(raw,1e-8,1)))
  counts=[int((fit&(y==i)).sum()) for i in range(3)]
  if min(counts)<20:
   records.append(dict(direction=key[0],regime=key[1],profile=pf,state='INSUFFICIENT_CLASS',counts=counts));continue
  means=np.array([roi[fit&(y==i)].mean() for i in range(3)])
  pred=q@means;baseline=float(roi[fit].mean());v=roi[ev];pv=pred[ev]
  # fixed thresholds, not chosen by evaluation results.
  thresholds=[]
  for t in (0.,.16,.21):
   mask=ev&(pred>=t);thresholds.append(dict(threshold=t,**stat(roi[mask]),days=int(len(set(days[mask])))))
  # top probability quantile fixed on early calibration; not tuned on evaluation.
  cut=float(np.quantile(q[fit,0],.95));mask=ev&(q[:,0]>=cut)
  r=dict(direction=key[0],regime=key[1],profile=pf,state='MEASURED',fit_n=int(fit.sum()),eval_n=int(ev.sum()),class_counts=counts,class_means=dict(zip(CLASSES,map(float,means))),baseline_mean=baseline,rmse=float(np.sqrt(np.mean((v-pv)**2))),baseline_rmse=float(np.sqrt(np.mean((v-baseline)**2))),eval=stat(v),thresholds=thresholds,arm_top5=dict(cut=cut,**stat(roi[mask]),days=int(len(set(days[mask])))))
  records.append(r);print(json.dumps(r),flush=True)
 out=dict(scope='development late calibration only, matched barrier/payoff profiles; conditional class mean approximation, not validated EV',models=records,model_sha256=sha(M/'manifest.json'),test_used=False,order_authorized=False)
 t=O.with_suffix('.tmp');t.write_text(json.dumps(out,indent=2,allow_nan=False));t.replace(O)
 print('DONE',len(records),flush=True)
if __name__=='__main__':main()
