"""Calibration-only missed opportunity envelope, not trade PnL.
Future OHLC extremes are labels only. No inference from intrabar ordering."""
import collections,gzip,json,hashlib,math
from pathlib import Path
import numpy as np
from research.build_scalp_archive_dataset_v2 import H,split,DAY
from scanner.pilot_runtime_features_v1 import features
R=Path('research/results/scalp_archive_dataset_v2')
O=Path('research/results/BINANCE1_V563_MISSED_EXCURSION_V1.json')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 a=json.loads((R/'full_batch_status_v2.json').read_text())
 m=json.load(open('models/scalp_full_reference_v1/manifest.json'))
 assert sha(R/'full_batch_status_v2.json')==m['source_manifest_sha256']
 assert a['completed']==a['expected']==310 and all(x['rc']==0 for x in a['results'])
 start,end=a['start'],a['end'];mid=m['cal_mid_ms'];lo=mid+61*60000
 keys=set()
 import datetime as dt
 for r in a['results']:
  day=int(dt.datetime.fromisoformat(r['day']).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
  if day+DAY<=lo or day>=start+24*DAY:continue
  p=R/f"{r['symbol']}-{r['day']}.jsonl.gz";assert sha(p)==r['dataset_sha256']
  with gzip.open(p,'rt') as f:
   for e in map(json.loads,f):
    if e['split']=='calibration' and e['minute']>=lo:keys.add((e['symbol'],e['minute'],e['direction']))
 groups=collections.defaultdict(collections.Counter);coverage=collections.Counter()
 for s in sorted({x['symbol'] for x in a['results']}):
  raw=json.load(gzip.open(H/(s+'.json.gz'),'rt'))['raw']
  for i in range(61,len(raw)-4):
   t=int(raw[i][0])
   if t<lo or split(t,start,end)!='calibration' or t%DAY>=DAY-16*60000:continue
   w=raw[i:i+5]
   if any(int(v[0])!=t+j*60000 or int(v[6])!=t+j*60000+59999 for j,v in enumerate(w)):coverage['gap']+=1;continue
   op=float(w[0][1]);h=[float(v[2]) for v in w];l=[float(v[3]) for v in w]
   if not all(math.isfinite(v) and v>0 for v in [op]+h+l) or any(x<y for x,y in zip(h,l)):coverage['invalid']+=1;continue
   for d in ('LONG','SHORT'):
    try:z=features(raw[i-61:i],d,t)
    except ValueError:coverage['invalid_context']+=1;continue
    has=(s,t,d) in keys
    # Classify direction relative to prior regime, not using future prices.
    for g in [(d,str(z['regime']),str(has)),('ALL','ALL',str(has))]:
     c=groups[g];c['n']+=1
     fav=[200*(x/op-1) for x in h] if d=='LONG' else [200*(1-x/op) for x in l]
     adv=[200*(1-x/op) for x in l] if d=='LONG' else [200*(x/op-1) for x in h]
     for target in (.49,.75,1.,1.5,2.):
      hit=next((j for j,v in enumerate(fav) if v>=target),None)
      stop=next((j for j,v in enumerate(adv) if v>=.75),None)
      k=str(target)
      if hit is not None:
       c[k+':hit']+=1
       if hit==0:c[k+':first_minute']+=1
       if stop is None or hit<stop:c[k+':target_before_stop_minute']+=1
       elif hit==stop:c[k+':ambiguous']+=1
       else:c[k+':stop_before_target_minute']+=1
  print('COIN',s,flush=True)
 out=dict(scope='late calibration OHLC excursion envelope; candidate flag retrospective, never used as entry; ideal boundary open, no fills',cost_roi=.28,stress_extra=.16,stop_gross_roi=.75,groups=[dict(direction=k[0],regime=k[1],candidate=k[2]=='True',counts=dict(v)) for k,v in groups.items()],coverage=dict(coverage),test_used=False,order_authorized=False)
 p=O.with_suffix('.tmp');p.write_text(json.dumps(out,indent=2));p.replace(O)
 print('DONE',json.dumps([x for x in out['groups'] if x['direction']=='ALL']),flush=True)
if __name__=='__main__':main()
