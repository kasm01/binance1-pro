"""Frozen paired exit-profile calibration comparison; no test or order authority."""
import collections, gzip, hashlib, json, math, shutil, statistics, subprocess, sys
from pathlib import Path
from scanner.pilot_durable_escrow_v1 import SYMBOLS
from scanner.scalp_dynamic_profit_shadow_v3 import PROFILES
R=Path('research/results/scalp_archive_dataset_v2')
F=Path('research/results/scalp_net_roi_dataset_v1')
O=Path('research/results/scalp_dynamic_profit_v3')
DAY='2026-11-15'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,obj):
 p=O/name;t=p.with_suffix('.tmp');t.write_text(json.dumps(obj,indent=2,allow_nan=False));t.replace(p)
am=json.loads((R/'full_batch_status_v2.json').read_text())
fm=json.loads((F/'batch_status.json').read_text())
assert am['completed']==am['expected']==310 and fm['completed']==fm['expected']==250
assert all(x['rc']==0 for x in am['results']+fm['results'])
a={x['symbol']:x for x in am['results'] if x['day']==DAY}
b={x['symbol']:x for x in fm['results'] if x['day']==DAY}
code={str(p):sha(p) for p in map(Path,['research/audit_scalp_dynamic_profit_v3.py','scanner/scalp_dynamic_profit_shadow_v3.py','scanner/pilot_tick_profit_shadow_v2.py','research/build_scalp_archive_dataset_v2.py'])}
def verify(s):
 name=f'{s}-{DAY}.jsonl.gz';src=R/name;side=F/name;p=O/f'{s}-{DAY}.json'
 assert sha(src)==a[s]['dataset_sha256'] and sha(side)==b[s]['payoff_sha256']
 data=json.loads(p.read_text());assert data['symbol']==s and data['day']==DAY and data['archive_sha256']==a[s]['archive_sha256'] and data['order_authorized'] is False
 expected={}
 with gzip.open(side,'rt') as f:
  for e in map(json.loads,f):
   assert e['split']=='calibration' and e['symbol']==s
   k=e['minute'],e['direction'];assert k not in expected;expected[k]=e['outcomes']['P2']
 assert len(expected)==data['rows']==len(data['results'])
 for e in data['results']:
  k=e['minute'],e['direction'];old=expected.pop(k)
  assert set(e['profiles'])==set(PROFILES)
  v=e['profiles']['BASE'];assert v['state']==old['state']
  if old['state']=='MEASURED':assert abs(v['roi']-old['roi'])<1e-9 and v['reason']==old['reason'] and v['exit_ms']==old['exit_ms']
  for v in e['profiles'].values():
   assert v['state'] in ('MEASURED','UNAVAILABLE')
   if v['state']=='MEASURED':assert math.isfinite(v['roi']) and v['entry_ms']<=v['trigger_ms']<v['exit_ms']
 assert not expected
 return data
def summary(rows):
 common=[e for e in rows if all(v['state']=='MEASURED' for v in e['profiles'].values())]
 out={}
 for p in PROFILES:
  v=[e['profiles'][p] for e in common];y=[x['roi'] for x in v];w=sum(x for x in y if x>0);l=-sum(x for x in y if x<0)
  out[p]=dict(n=len(y),mean=statistics.mean(y) if y else None,stress=statistics.mean(y)-.16 if y else None,wins=sum(x>0 for x in y),losses=sum(x<0 for x in y),pf=w/l if l else None,worst=min(y,default=None),armed_then_loss=sum(x['armed'] and x['roi']<0 for x in v),armed=sum(x['armed'] for x in v),reasons=dict(collections.Counter(x['reason'] for x in v)))
 return out
results=[];rows=[]
for s in SYMBOLS:
 r=dict(symbol=s)
 try:
  assert all(sha(Path(p))==h for p,h in code.items())
  assert shutil.disk_usage(O).free>2*1024**3
  p=O/f'{s}-{DAY}.json'
  if not p.exists():
   q=subprocess.run([sys.executable,'-u','research/audit_scalp_dynamic_profit_v3.py','--symbol',s,'--day',DAY],capture_output=True,text=True,timeout=600)
   if q.returncode:raise RuntimeError(q.stderr[-1800:])
  d=verify(s);r.update(rc=0,rows=d['rows'],sha256=sha(p),summary=summary(d['results']))
  rows.extend(dict(e,symbol=s) for e in d['results'])
 except Exception as e:r.update(rc=1,error=repr(e))
 results.append(r);save('batch_status_v3.json',dict(day=DAY,expected=len(SYMBOLS),completed=len(results),results=results,code_hashes=code,order_authorized=False))
 print('COIN',json.dumps(r),flush=True)
save('summary_v3.json',dict(day=DAY,complete=len(results)==len(SYMBOLS) and all(x['rc']==0 for x in results),aggregate=summary(rows),excluding_qnt=summary([e for e in rows if e['symbol']!='QNTUSDT']),by_direction={d:summary([e for e in rows if e['direction']==d]) for d in ('LONG','SHORT')},by_regime={str(g):summary([e for e in rows if e['regime']==g]) for g in (-1,1)},coins=results,order_authorized=False,notes='Paired calibration only; overlapping entries, 2x P2, print fill proxy, stress subtracts .16 ROI without changing exits.'))
print('DONE',len(results),sum(x['rc']==0 for x in results),flush=True)
