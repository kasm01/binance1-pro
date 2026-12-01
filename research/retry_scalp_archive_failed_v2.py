"""Retry failed shards after original writer exits; preserve V2 feature contract."""
import ast,hashlib,json,gzip,subprocess,sys,shutil,datetime as dt
from pathlib import Path
from research.build_scalp_archive_dataset_v2 import split,PROFILES
R=Path('research/results/scalp_archive_dataset_v2');p=R/'full_batch_status_v2.json'
a=json.loads(p.read_text())
assert a['completed']==a['expected']
assert subprocess.run(['systemctl','--user','is-active','--quiet','binance1-scalp-dataset-v2-full.service']).returncode!=0
for f,h in a['code_hashes'].items():assert hashlib.sha256(Path(f).read_bytes()).hexdigest()==h
for i,x in enumerate(a['results']):
 if x['rc']==0:continue
 if shutil.disk_usage(R).free<2*1024**3:break
 s,d=x['symbol'],x['day']
 try:
  r=subprocess.run([sys.executable,'-u','research/build_scalp_archive_dataset_v2.py','--symbol',s,'--day',d],capture_output=True,text=True,timeout=900)
  if r.returncode:raise RuntimeError(r.stderr[-1500:])
  f=R/f'{s}-{d}.jsonl.gz';m=json.loads(f.with_suffix('.meta.json').read_text())
  assert (m['symbol'],m['day'],m['start'],m['end'])==(s,d,a['start'],a['end']) and m['order_authorized'] is False
  seen=set()
  with gzip.open(f,'rt') as g:
   for l in g:
    e=json.loads(l);k=e['minute'],e['direction']
    assert e['symbol']==s and k not in seen and e['split']==split(e['minute'],a['start'],a['end']) and e['split'] is not None
    assert set(e['labels'])==set(PROFILES)
    assert dt.datetime.fromtimestamp(e['minute']/1000,dt.timezone.utc).date().isoformat()==d
    assert e['minute']+e['features']['seconds']*1000<=e['observed_ms']<=e['minute']+e['features']['seconds']*1000+3000
    for v in e['labels'].values():
     assert v['order_authorized'] is False
     if v['state']!='UNAVAILABLE':assert e['observed_ms']+250<=v['entry_ms']<=e['observed_ms']+5250
    seen.add(k)
  assert len(seen)==m['counts'].get('written',0)
  a['results'][i]=dict(symbol=s,day=d,rc=0,retried=True,rows=len(seen),archive_sha256=m['sha256'],dataset_sha256=hashlib.sha256(f.read_bytes()).hexdigest())
 except Exception as ex:
  a['results'][i]=dict(x,retry_error=repr(ex))
 q=p.with_suffix('.retry.tmp');q.write_text(json.dumps(a,indent=2));q.replace(p)
 print('RETRY',json.dumps(a['results'][i]),flush=True)
