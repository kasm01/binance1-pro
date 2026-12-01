"""Bounded sequential expansion of V2 pilot, no model fitting or order access."""
import datetime as dt, gzip, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
from collections import Counter
from scanner.pilot_durable_escrow_v1 import SYMBOLS
from research.build_scalp_archive_dataset_v2 import split, PROFILES
R=Path('research/results'); O=R/'scalp_archive_dataset_v2'
H=R/'pilot_public_1m_30d_20261125'
DAY=86400000
starts=[]
for s in SYMBOLS:
 with gzip.open(H/(s+'.json.gz'),'rt') as f:a=json.load(f)['raw']
 starts.append(int(a[135][0]))
assert len(set(starts))==1
start=starts[0];end=start+30*DAY
first=dt.datetime.fromtimestamp(start/1000,dt.timezone.utc).date()
last=dt.datetime.fromtimestamp((end-1)/1000,dt.timezone.utc).date()
days=[str(first+dt.timedelta(days=i)) for i in range((last-first).days+1)]
tasks=[(s,d) for d in days for s in SYMBOLS]
files=['research/build_scalp_archive_dataset_v2.py','scanner/movement_lifecycle_shadow_v2.py','scanner/scalp_barrier_label_v1.py','scanner/pilot_runtime_features_v1.py','scanner/micro_sniper_signal_shadow_v1.py','scanner/pilot_tick_profit_shadow_v2.py']
hashes={f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files}
def verify(s,d):
 p=O/f'{s}-{d}.jsonl.gz';m=p.with_suffix('.meta.json')
 if not p.exists() or not m.exists():return None
 meta=json.loads(m.read_text())
 assert (meta['symbol'],meta['day'],meta['start'],meta['end'])==(s,d,start,end)
 assert len(meta['sha256'])==64 and meta['order_authorized'] is False
 seen=set();n=0;states=Counter()
 with gzip.open(p,'rt') as f:
  for line in f:
   x=json.loads(line);t=x['minute'];k=(t,x['direction'])
   assert x['symbol']==s and k not in seen and x['split']==split(t,start,end) and x['split'] is not None
   assert dt.datetime.fromtimestamp(t/1000,dt.timezone.utc).date().isoformat()==d
   assert x['direction'] in ('LONG','SHORT') and x['regime'] in (-1,1)
   assert t+x['features']['seconds']*1000<=x['observed_ms']<=t+x['features']['seconds']*1000+3000
   assert set(x['labels'])==set(PROFILES)
   for name,v in x['labels'].items():
    assert v['order_authorized'] is False
    assert v['state'] in ('ARM_FIRST','STOP_FIRST','TIMEOUT','UNAVAILABLE')
    if v['state']!='UNAVAILABLE':
     assert x['observed_ms']+250<=v['entry_ms']<=x['observed_ms']+5250
     assert v['hit_ms'] is None or v['entry_ms']<=v['hit_ms']<=v['entry_ms']+v['horizon']*1000
    states[(name,v['state'])]+=1
   seen.add(k);n+=1
 assert n==meta['counts'].get('written',0)
 return dict(rows=n,archive_sha256=meta['sha256'],dataset_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
status=[];p=O/'full_batch_status_v2.json'
def save():
 q=p.with_suffix('.tmp')
 q.write_text(json.dumps(dict(expected=len(tasks),start=start,end=end,code_hashes=hashes,completed=len(status),results=status,order_authorized=False),indent=2))
 q.replace(p)
for s,d in tasks:
 if shutil.disk_usage(O).free<2*1024**3:
  print('STOP disk floor',flush=True);break
 try:
  v=verify(s,d)
  if v is not None:row=dict(symbol=s,day=d,rc=0,reused=True,**v)
  else:
   r=subprocess.run([sys.executable,'-u','research/build_scalp_archive_dataset_v2.py','--symbol',s,'--day',d],capture_output=True,text=True,timeout=180)
   if r.returncode:row=dict(symbol=s,day=d,rc=r.returncode,error=r.stderr[-1500:])
   else:
    v=verify(s,d)
    if v is None:raise ValueError('missing completed shard')
    row=dict(symbol=s,day=d,rc=0,reused=False,**v)
 except subprocess.TimeoutExpired:row=dict(symbol=s,day=d,rc=124,error='bounded task timeout')
 except Exception as ex:row=dict(symbol=s,day=d,rc=1,error=repr(ex))
 status.append(row);save()
 print(len(status),'/',len(tasks),json.dumps(row),flush=True)
 time.sleep(.3)
print('END',len(status),Counter(x['rc'] for x in status),sum(x.get('rows',0) for x in status),flush=True)
