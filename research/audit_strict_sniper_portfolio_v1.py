"""Fixed early-calibration quantiles, late-calibration portfolio comparison.
Exploratory, no sealed test, no order authorization."""
import collections,datetime as dt,gzip,json,hashlib
from pathlib import Path
import numpy as np
import joblib
from research.train_scalp_multiclass_v1 import vector,SCHEMA
from research.audit_final_scalp_portfolio_v1 import simulate
R=Path('research/results/scalp_archive_dataset_v2');F=Path('research/results/scalp_net_roi_dataset_v1');M=Path('models/scalp_full_reference_v1')
O=Path('research/results/BINANCE1_STRICT_SNIPER_PORTFOLIO_V1.json')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 a=json.loads((R/'full_batch_status_v2.json').read_text());b=json.loads((F/'batch_status.json').read_text());m=json.loads((M/'manifest.json').read_text())
 assert m['complete'] and not m['test_labels_used'] and not m['order_authorized']
 assert sha(R/'full_batch_status_v2.json')==m['source_manifest_sha256'] and sha(F/'batch_status.json')==m['financial_manifest_sha256']
 fin={(r['symbol'],r['day']):r for r in b['results'] if r['rc']==0}
 mid=m['cal_mid_ms'];groups=collections.defaultdict(list)
 for r in a['results']:
  day=int(dt.datetime.fromisoformat(r['day']).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
  if day+86400000<=a['start']+18*86400000 or day>=a['start']+24*86400000:continue
  s,d=r['symbol'],r['day'];name=f'{s}-{d}.jsonl.gz';p=R/name;f=F/name
  assert r['rc']==0 and sha(p)==r['dataset_sha256'] and sha(f)==fin[s,d]['payoff_sha256']
  local={}
  with gzip.open(p,'rt') as z:
   for e in map(json.loads,z):
    if e['split']!='calibration':continue
    t=e['minute'];part=0 if t<mid-16*60000 else 1 if t>=mid+61*60000 else None
    if part is not None:local[t,e['direction']]=(e,part)
  with gzip.open(f,'rt') as z:
   for v in map(json.loads,z):
    k=v['minute'],v['direction']
    if k not in local:continue
    e,part=local.pop(k);assert v['observed_ms']==e['observed_ms'] and v['split']=='calibration'
    # Istanbul-local day for reporting.
    localday=dt.datetime.fromtimestamp(e['observed_ms']/1000,dt.timezone(dt.timedelta(hours=3))).date().isoformat()
    groups[e['direction'],e['regime']].append((e,part,dict(symbol=s,day=localday,direction=e['direction'],observed_ms=e['observed_ms'],payoff=v['outcomes']['P2'])))
  assert not local
 assert sum(map(len,groups.values()))==m['cal_fit_n']+m['cal_eval_n']
 quantiles=(.98,.99,.992,.995,.997)
 selected=collections.defaultdict(list);thresholds={};all_eval=[]
 for (d,g),rr in groups.items():
  info=next(x for x in m['models'] if x['kind']=='roi' and x['direction']==d and x['regime']==g and x['profile']=='P2')
  p=M/info['file'];assert sha(p)==info['sha256'];pkg=joblib.load(p);assert tuple(pkg['features'])==SCHEMA and not pkg['order_authorized']
  X=np.asarray([vector(e) for e,_,_ in rr],np.float32);part=np.asarray([v[1] for v in rr]);pred=pkg['roi_model'].predict(X)
  assert np.isfinite(pred).all()
  for q in quantiles:
   cut=float(np.quantile(pred[part==0],q));thresholds[f'{d}_{g}_{q}']=cut
   for i,(_,z,row) in enumerate(rr):
    if z==1 and pred[i]>=cut:selected[f'Q{q}'].append(row)
  all_eval.extend(row for _,z,row in rr if z==1)
  for i,(_,z,row) in enumerate(rr):
   if z==1 and pred[i]>=.21:selected['ABS_0.21'].append(row)
 assert len(all_eval)==14834
 selected['UNFILTERED']=all_eval
 out={}
 days=sorted(set(e['day'] for e in all_eval))
 for name in ['UNFILTERED']+[f'Q{q}' for q in quantiles]+['ABS_0.21']:
  rows=selected[name];out[name]={}
  for mode,extra in [('normal',0),('stress',.16)]:
   r=simulate(rows,extra)
   # No daily hard cap: record actual opening counts, including partial days.
   c=collections.Counter(t['day'] for t in r['trades'])
   r['opens_by_local_day']={d:c[d] for d in days}
   out[name][mode]=r
   print(name,mode,json.dumps({k:v for k,v in r.items() if k not in ('trades','daily','reasons','by_direction')}),flush=True)
 report=dict(scope='late calibration only; P2 reference ROI model score quantiles fixed on early calibration; unvalidated ranking, EV gate bypassed for diagnostic only; no test data',thresholds=thresholds,profiles=out,order_authorized=False,test_used=False)
 p=O.with_suffix('.tmp');p.write_text(json.dumps(report,indent=2,allow_nan=False));p.replace(O)
 print('DONE',O,flush=True)
if __name__=='__main__':main()
