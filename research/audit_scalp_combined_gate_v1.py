"""Development-only gate admission audit on the late calibration partition.
No test labels, no invented book or residual evidence, no order permission.
This is not a complete portfolio replay.
"""
import collections,gzip,hashlib,json,math
from pathlib import Path
import joblib
import numpy as np
from research.train_scalp_multiclass_v1 import vector,SCHEMA
from scanner.scalp_expected_value_shadow_v1 import ProfileEvidence,decide
from scanner.scalp_liquidity_execution_guard_v1 import depth_guard
R=Path('research/results/scalp_archive_dataset_v2')
M=Path('models/scalp_full_reference_v1')
O=Path('research/results/BINANCE1_V56_COMBINED_GATE_AUDIT_V1.json')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 m=json.loads((M/'manifest.json').read_text())
 assert m['complete'] and len(m['models'])==40 and m['order_authorized'] is False and m['test_labels_used'] is False
 assert tuple(m['features'])==SCHEMA
 src=R/'full_batch_status_v2.json'
 assert sha(src)==m['source_manifest_sha256']
 a=json.loads(src.read_text());assert a['completed']==a['expected']==310
 models={}
 for x in m['models']:
  p=M/x['file'];assert sha(p)==x['sha256']
  if x['kind']!='roi':continue
  pkg=joblib.load(p);assert tuple(pkg['features'])==SCHEMA and pkg['order_authorized'] is False
  models[x['direction'],x['regime'],x['profile']]=(x,pkg)
 groups=collections.defaultdict(list);lo=m['cal_mid_ms']+61*60000
 for x in a['results']:
  assert x['rc']==0
  # Skip shards strictly outside late calibration dates by day bounds.
  import datetime as dt
  day=int(dt.datetime.fromisoformat(x['day']).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
  if day+86400000<=lo or day>=a['start']+24*86400000:continue
  p=R/f"{x['symbol']}-{x['day']}.jsonl.gz";assert sha(p)==x['dataset_sha256']
  with gzip.open(p,'rt') as f:
   for line in f:
    e=json.loads(line)
    if e['split']=='calibration' and e['minute']>=lo:
     groups[e['direction'],e['regime']].append(e)
 assert sum(map(len,groups.values()))==m['cal_eval_n']
 cnt=collections.Counter();reason=collections.Counter();per=collections.defaultdict(collections.Counter)
 for (direction,regime),rows in groups.items():
  X=np.asarray([vector(e) for e in rows],dtype=np.float32)
  pred={};tails={}
  for p in ('P1','P2','P3','P4','P5'):
   info,pkg=models[direction,regime,p];pred[p]=pkg['roi_model'].predict(X)
   # Only report calibrated tail estimates; never invent missing estimates.
   tails[p]=None
   if pkg['tail_model'] is not None and pkg['tail_calibrator'] is not None:
    q=np.clip(pkg['tail_model'].predict_proba(X)[:,1],1e-8,1-1e-8)
    tails[p]=pkg['tail_calibrator'].predict_proba(np.log(q/(1-q)).reshape(-1,1))[:,1]
  for i,e in enumerate(rows):
   evidence=[]
   for p in pred:
    x,_=models[direction,regime,p]
    evidence.append(ProfileEvidence(p,float(pred[p][i]),None if tails[p] is None else float(tails[p][i]),x['model']['n'],0,0.,x['baseline']['rmse'],x['model']['rmse'],False))
    # zero residual is only a neutral diagnostic placeholder: validated=False
    # prohibits selection. Calibration-day evidence not established.
   z=decide(evidence)
   assert z['order_authorized'] is False
   cnt['candidates']+=1;cnt['profile_evaluations']+=len(evidence)
   cnt['EV_'+z['state']]+=1
   per[e['symbol']]['candidates']+=1
   per[e['symbol']]['EV_'+z['state']]+=1
   for p in z['profiles']:
    reason.update(p['reasons'])
    if p['edge']>=.05:cnt['diagnostic_edge_above_floor']+=1
   # Book unavailable in archive. Check fail-closed independently.
   book=depth_guard([],[],direction=direction,quantity=1.,now_ms=e['observed_ms'],book_ms=0,sequence_verified=False)
   assert book['state']=='REJECT' and book['order_authorized'] is False
   cnt['LERG_'+book['reason']]+=1
   # AMMG, portfolio and exit not reached after EV rejection.
   if z['state']=='REJECT':cnt['downstream_not_reached']+=1
   else:raise RuntimeError('unexpected admission: no validated evidence')
 report=dict(scope='late calibration admission audit; V1 candidate reference; not full V2 replay',model_manifest_sha256=sha(M/'manifest.json'),counts=dict(cnt),profile_rejection_reasons=dict(reason),by_symbol={s:dict(v) for s,v in per.items()},amgg_evaluated=False,portfolio_evaluated=False,exit_evaluated=False,order_authorized=False,test_used=False)
 tmp=O.with_suffix('.tmp');tmp.write_text(json.dumps(report,indent=2));tmp.replace(O)
 print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
