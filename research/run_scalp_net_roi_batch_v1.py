"""Bounded payoff expansion; only source shards verified by full batch manifest.
Test-period outcomes excluded. Never invokes order or account clients.
"""
import datetime as dt,gzip,hashlib,json,shutil,subprocess,sys,time
from pathlib import Path
from collections import Counter
from research.build_scalp_net_roi_dataset_v1 import PROFILES
R=Path('research/results/scalp_archive_dataset_v2')
O=Path('research/results/scalp_net_roi_dataset_v1')
status=json.loads((R/'full_batch_status_v2.json').read_text())
start=status['start'];cut=start+24*86400000
tasks=[x for x in status['results'] if x['rc']==0 and int(dt.datetime.fromisoformat(x['day']).replace(tzinfo=dt.timezone.utc).timestamp()*1000)<cut]
def verify(x):
 s,d=x['symbol'],x['day'];src=R/f'{s}-{d}.jsonl.gz'
 assert hashlib.sha256(src.read_bytes()).hexdigest()==x['dataset_sha256']
 p=O/src.name;m=p.with_suffix('.meta.json')
 if not p.exists() or not m.exists():return None
 a=json.loads(m.read_text())
 assert a['source_sha256']==x['dataset_sha256'] and a['archive_sha256']==x['archive_sha256']
 assert a['payoff_sha256']==hashlib.sha256(p.read_bytes()).hexdigest() and a['test_included'] is False and a['order_authorized'] is False
 keys={}
 with gzip.open(src,'rt') as f:
  for l in f:
   e=json.loads(l)
   if e['split'] in ('train','calibration'):keys[(e['minute'],e['direction'])]=(e['observed_ms'],e['split'])
 counts=Counter()
 with gzip.open(p,'rt') as f:
  for l in f:
   e=json.loads(l);assert e['symbol']==s and keys.pop((e['minute'],e['direction']))==(e['observed_ms'],e['split'])
   assert set(e['outcomes'])==set(PROFILES)
   for k,v in e['outcomes'].items():
    assert v['order_authorized'] is False and v['state'] in ('MEASURED','UNAVAILABLE')
    if v['state']=='MEASURED':
     assert e['observed_ms']+250<=v['entry_ms']<=v['trigger_ms']<v['exit_ms'] and v['exit_ms']<cut
     assert abs(v['roi']-(v['gross_roi']-v['cost']))<1e-9
    counts[k+':'+v['state']]+=1
 assert not keys and dict(counts)==a['valid']
 return dict(rows=a['rows'],payoff_sha256=a['payoff_sha256'],counts=dict(counts))
results=[]
for x in tasks:
 if shutil.disk_usage(O).free<2*1024**3:break
 s,d=x['symbol'],x['day'];r=dict(symbol=s,day=d)
 try:
  v=verify(x)
  if v is None:
   p=subprocess.run([sys.executable,'-u','research/build_scalp_net_roi_dataset_v1.py','--symbol',s,'--day',d],capture_output=True,text=True,timeout=300)
   if p.returncode:raise RuntimeError(p.stderr[-1200:])
   v=verify(x)
   if v is None:raise ValueError('missing sidecar')
  r.update(rc=0,**v)
 except Exception as e:r.update(rc=1,error=repr(e))
 results.append(r)
 q=O/'batch_status.tmp';q.write_text(json.dumps(dict(expected=len(tasks),source_snapshot=status['completed'],completed=len(results),results=results,order_authorized=False,test_included=False),indent=2));q.replace(O/'batch_status.json')
 print(len(results),len(tasks),json.dumps(r),flush=True);time.sleep(.3)
