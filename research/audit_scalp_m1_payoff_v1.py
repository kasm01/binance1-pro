"""Pilot calibration-day payoff research only; no test-day access.
First subsequent trade proxies with 250ms latency, 2x, fixed .28 ROI cost.
No executable liquidity, no portfolio capacity, no order authority.
"""
import argparse,bisect,collections,gzip,hashlib,json,math,statistics as st,zipfile
from pathlib import Path
import joblib,numpy as np
from research.train_scalp_multiclass_v1 import vector,SCHEMA,probs
from research.build_scalp_archive_dataset_v2 import archive
from scanner.pilot_tick_profit_shadow_v2 import TickProfit
from scanner.pilot_durable_escrow_v1 import SYMBOLS
R=Path('research/results/scalp_archive_dataset_v2')
OUT=Path('research/results/scalp_m1_payoff_pilot_v1');OUT.mkdir(exist_ok=True)
MODELS=Path('models/scalp_multiclass_v1_pilot')
DAY='2026-11-15'
def evaluate(e,rows,ts,horizon,stop=.75):
 target=e['observed_ms']+250;i=bisect.bisect_left(ts,target)
 if i>=len(rows) or ts[i]>target+5000:return None
 end=ts[i]+horizon*1000;j=bisect.bisect_left(ts,end,i)
 if j>=len(rows) or ts[j]>end+5000:return None
 if any(rows[k][0]!=rows[k-1][0]+1 for k in range(i+1,j+1)):return None
 m=TickProfit(2,e['features']['noise'],True,0,stop,horizon)
 sg=1 if e['direction']=='LONG' else -1;entry=rows[i][2]
 for k in range(i,j+1):
  roi=sg*200*(rows[k][2]/entry-1)
  why=m.update((ts[k]-ts[i])/1000,roi)
  if why:
   f=bisect.bisect_left(ts,ts[k]+250,k+1)
   if f>=len(rows) or ts[f]>ts[k]+5250:return None
   gross=sg*200*(rows[f][2]/entry-1)
   return dict(roi=gross-.28,reason=why,entry_ms=ts[i],exit_ms=ts[f],peak=m.peak)
 return None
def run(s):
 p=R/f'{s}-{DAY}.jsonl.gz';meta=json.loads(p.with_suffix('.meta.json').read_text())
 a=[json.loads(x) for x in gzip.open(p,'rt')]
 assert all(x['split']=='calibration' and x['symbol']==s for x in a)
 manifest=json.loads((MODELS/'manifest.json').read_text());assert manifest['order_authorized'] is False and tuple(manifest['features'])==SCHEMA
 for d in ('LONG','SHORT'):
  for reg in (-1,1):
   group=[x for x in a if x['direction']==d and x['regime']==reg]
   if not group:continue
   info=next(x for x in manifest['models'] if x['direction']==d and x['regime']==reg and x['profile']=='M1')
   path=MODELS/info['file'];assert hashlib.sha256(path.read_bytes()).hexdigest()==info['sha256']
   model=joblib.load(path);assert model['order_authorized'] is False
   pr=probs(model['model'],np.array([vector(x) for x in group]))
   for x,v in zip(group,pr):x['prob']=list(map(float,v))
 a.sort(key=lambda x:x['observed_ms']);pending=collections.deque(a)
 buf,digest=archive(s,DAY);assert digest==meta['sha256']
 rows=collections.deque();results=[];last=None;last_t=None
 with zipfile.ZipFile(buf) as z:
  name=z.namelist()[0]
  if z.getinfo(name).file_size>1200*1024*1024:raise ValueError('archive cap')
  with z.open(name) as f:
   for line in f:
    v=line.decode().strip().split(',')
    if not v[0].isdigit():continue
    row=(int(v[0]),int(v[5]),float(v[1]))
    if not math.isfinite(row[2]) or row[2]<=0 or (last is not None and (row[0]!=last+1 or row[1]<last_t)):raise ValueError('archive continuity')
    last,last_t=row[:2];rows.append(row)
    while pending and pending[0]['observed_ms']+316000<=row[1]:
     e=pending.popleft();w=list(rows);ts=[x[1] for x in w]
     results.append(dict(symbol=s,direction=e['direction'],regime=e['regime'],observed_ms=e['observed_ms'],prob=e['prob'],outcomes={str(h):evaluate(e,w,ts,h) for h in (60,300)}))
    keep=pending[0]['observed_ms'] if pending else row[1]
    while rows and rows[0][1]<keep-1000:rows.popleft()
 result=dict(symbol=s,day=DAY,expected=len(a),results=results,tail_missing=len(pending),archive_sha256=digest,order_authorized=False)
 p=OUT/(s+'.json');tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(result,allow_nan=False));tmp.replace(p)
 print('DONE',s,len(results),len(a),'valid',[(h,sum(x['outcomes'][str(h)] is not None for x in results)) for h in (60,300)],flush=True)
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--symbol',choices=SYMBOLS,required=True);run(ap.parse_args().symbol)
