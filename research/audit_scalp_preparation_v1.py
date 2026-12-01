"""Development-only preparation audit: candidate-conditioned P2 and all-minute opportunity proxy.
No test data used for fitting or scoring. No execution authority."""
import collections,gzip,hashlib,json,datetime as dt,math
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from scanner.pilot_runtime_features_v1 import features
from scanner.pilot_model_package_v1 import FEATURES
from research.build_scalp_archive_dataset_v2 import split,H,DAY
R=Path('research/results/scalp_archive_dataset_v2')
F=Path('research/results/scalp_net_roi_dataset_v1')
O=Path('research/results/BINANCE1_V562_PREPARATION_V1.json')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stat(y):
 return dict(n=len(y),mean=float(y.mean()) if len(y) else None,stress=float(y.mean()-.16) if len(y) else None,wins=int((y>0).sum()))
def save(p,x):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(x,indent=2,allow_nan=False));t.replace(p)
def main():
 a=json.loads((R/'full_batch_status_v2.json').read_text());b=json.loads((F/'batch_status.json').read_text())
 m=json.load(open('models/scalp_full_reference_v1/manifest.json'))
 assert m['source_manifest_sha256']==sha(R/'full_batch_status_v2.json') and m['financial_manifest_sha256']==sha(F/'batch_status.json')
 assert a['completed']==a['expected']==310 and b['completed']==b['expected']==250
 mid=m['cal_mid_ms'];start=a['start'];end=a['end'];fin={(x['symbol'],x['day']):x for x in b['results'] if x['rc']==0}
 groups=collections.defaultdict(list);candidate_keys=set()
 for r in a['results']:
  day=int(dt.datetime.fromisoformat(r['day']).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
  if day+DAY<=start+18*DAY or day>=start+24*DAY:continue
  s,d=r['symbol'],r['day'];name=f'{s}-{d}.jsonl.gz';p=R/name
  assert r['rc']==0 and sha(p)==r['dataset_sha256']
  local={}
  with gzip.open(p,'rt') as f:
   for e in map(json.loads,f):
    if e['split']!='calibration':continue
    t=e['minute'];part=0 if t<mid-16*60000 else 1 if t>=mid+61*60000 else None
    if part is None:continue
    k=t,e['direction'];local[k]=(e,part);candidate_keys.add((s,*k))
  if not local:continue
  p=F/name;assert sha(p)==fin[s,d]['payoff_sha256']
  with gzip.open(p,'rt') as f:
   for z in map(json.loads,f):
    k=z['minute'],z['direction']
    if k not in local:continue
    e,part=local.pop(k);assert e['observed_ms']==z['observed_ms']
    v=z['outcomes']['P2']
    if v['state']=='MEASURED':groups[e['direction'],e['regime']].append(([e['features'][k] for k in FEATURES],v['roi'],part))
  assert not local
 results=[]
 for (d,g),rr in sorted(groups.items()):
  X=np.asarray([r[0] for r in rr]);y=np.asarray([r[1] for r in rr]);part=np.asarray([r[2] for r in rr]);tr=part==0;ev=part==1
  model=HistGradientBoostingRegressor(max_iter=40,max_leaf_nodes=10,min_samples_leaf=70,l2_regularization=5,early_stopping=False,random_state=1).fit(X[tr],y[tr])
  p=model.predict(X[ev]);v=y[ev];score=X[:,FEATURES.index('prep_score')]
  bins=[dict(lo=lo,hi=hi,**stat(y[ev&(score>=lo)&(score<hi)])) for lo,hi in ((0,50),(50,60),(60,70),(70,80),(80,101))]
  cuts={k:float(np.quantile(score[tr],q)) for k,q in [('top10',.9),('top5',.95)]}
  rec=dict(direction=d,regime=g,fit_n=int(tr.sum()),eval=stat(v),rmse=float(np.sqrt(np.mean((v-p)**2))),baseline_rmse=float(np.sqrt(np.mean((v-y[tr].mean())**2))),bins=bins,prep_top={k:dict(cut=c,**stat(y[ev&(score>=c)])) for k,c in cuts.items()},positive_pred=stat(v[p>=.21]))
  results.append(rec);print('CONDITIONAL',json.dumps(rec),flush=True)
 save(O,dict(complete=False,conditional=results,order_authorized=False,test_used=False,notes='P2 outcomes conditional on V1 candidate; all-minute proxy separate'))
 # All eligible minutes, including no candidate. Proxy uses next minute's open at decision boundary
 # to five-minute close, no stop or ARM, not a fill. Exclude archive day tails consistently.
 allgroups=collections.defaultdict(list);coverage=collections.Counter()
 for s in sorted({x['symbol'] for x in a['results']}):
  raw=json.load(gzip.open(H/(s+'.json.gz'),'rt'))['raw']
  for i in range(61,len(raw)-4):
   t=int(raw[i][0])
   if split(t,start,end)!='calibration' or t%DAY>=DAY-16*60000:continue
   part=0 if t<mid-16*60000 else 1 if t>=mid+61*60000 else None
   if part is None:continue
   if any(int(raw[i+j][0])!=t+j*60000 or int(raw[i+j][6])!=t+j*60000+59999 for j in range(5)):coverage['future_gap']+=1;continue
   op=float(raw[i][1]);cl=float(raw[i+4][4])
   if not all(math.isfinite(v) and v>0 for v in (op,cl)):coverage['invalid_future']+=1;continue
   for d in ('LONG','SHORT'):
    try:z=features(raw[i-61:i],d,t)
    except ValueError:coverage['invalid_context']+=1;continue
    g=z['regime'];score=z['features']['prep_score'];roi=(1 if d=='LONG' else -1)*200*(cl/op-1)-.28
    allgroups[d,g].append((score,roi,part,(s,t,d) in candidate_keys))
  print('ALL_MINUTE',s,sum(map(len,allgroups.values())),flush=True)
 summary=[]
 for (d,g),rr in sorted(allgroups.items()):
  x=np.asarray(rr);fit=x[:,2]==0;ev=x[:,2]==1
  if not fit.any() or not ev.any():continue
  cut=float(np.quantile(x[fit,0],.95))
  def segment(mask):return dict(**stat(x[mask,1]),candidate_rate=float(x[mask,3].mean()) if mask.any() else None)
  summary.append(dict(direction=d,regime=g,baseline=segment(ev),top5=dict(cut=cut,**segment(ev&(x[:,0]>=cut))),prep50=segment(ev&(x[:,0]>=50)),no_candidate=segment(ev&(x[:,3]==0))))
 save(O,dict(complete=True,conditional=results,all_minute_proxy=summary,coverage=dict(coverage),order_authorized=False,test_used=False,notes='All-minute 2x open-to-5m-close proxy minus .28 ROI; no execution, no stops. Candidate-conditioned P2 separate. No neutral candidate labels.'))
 print('DONE',len(summary),flush=True)
if __name__=='__main__':main()
