"""Frozen ten-coin early threshold comparison. No test or order authority."""
import gzip,hashlib,json,math,shutil,subprocess,sys,statistics
from pathlib import Path
from scanner.pilot_durable_escrow_v1 import SYMBOLS
from scanner.micro_sniper_threshold_shadow_v3 import PROFILES
from research.audit_micro_sniper_early_v3 import summary
R=Path('research/results/scalp_archive_dataset_v2')
F=Path('research/results/scalp_net_roi_dataset_v1')
O=Path('research/results/micro_sniper_early_v3')
DAY='2026-11-15'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,x):
 p=O/name;t=p.with_suffix('.tmp');t.write_text(json.dumps(x,indent=2,allow_nan=False));t.replace(p)
a=json.loads((R/'full_batch_status_v2.json').read_text())
b=json.loads((F/'batch_status.json').read_text())
assert a['completed']==a['expected']==310 and b['completed']==b['expected']==250
assert all(x['rc']==0 for x in a['results']+b['results'])
srcs={x['symbol']:x for x in a['results'] if x['day']==DAY}
fin={x['symbol']:x for x in b['results'] if x['day']==DAY}
assert set(srcs)==set(fin)==set(SYMBOLS)
code={str(p):sha(p) for p in map(Path,['research/audit_micro_sniper_early_v3.py','scanner/micro_sniper_threshold_shadow_v3.py','scanner/micro_sniper_signal_shadow_v1.py','scanner/scalp_net_roi_label_v1.py','scanner/pilot_tick_profit_shadow_v2.py','scanner/pilot_runtime_features_v1.py','research/build_scalp_archive_dataset_v2.py'])}
def verify(s):
 name=f'{s}-{DAY}.jsonl.gz';src=R/name;side=F/name;p=O/f'{s}-{DAY}.json'
 assert sha(src)==srcs[s]['dataset_sha256'] and sha(side)==fin[s]['payoff_sha256']
 data=json.loads(p.read_text())
 assert data['symbol']==s and data['day']==DAY and data['archive_sha256']==srcs[s]['archive_sha256'] and data['source_sha256']==sha(src)
 assert data['order_authorized'] is False and data['test_used'] is False
 old={};pay={}
 with gzip.open(src,'rt') as f:
  for e in map(json.loads,f):
   assert e['split']=='calibration' and e['symbol']==s
   k=e['minute'],e['direction'];assert k not in old;old[k]=e
 with gzip.open(side,'rt') as f:
  for e in map(json.loads,f):
   k=e['minute'],e['direction'];assert k in old and k not in pay and e['observed_ms']==old[k]['observed_ms'] and e['split']=='calibration'
   pay[k]=e['outcomes']['P2']
 assert set(old)==set(pay) and len(old)==data['baseline_verified']==srcs[s]['rows']
 seen=set()
 for e in data['results']:
  k=e['minute'],e['direction'];assert k not in seen;seen.add(k)
  assert e['direction'] in ('LONG','SHORT') and e['regime'] in (-1,1)
  assert math.isfinite(e['noise']) and e['noise']>0
  v=e['profiles'];assert v and set(v)<=set(PROFILES)
  if 'BASE' in v:
   ref=old.pop(k);assert ref['regime']==e['regime'] and ref['features']['noise']==e['noise']
   x=v['BASE'];assert x['observed_ms']==ref['observed_ms'] and x['seconds']==ref['features']['seconds']
   y=x['payoff'];z=pay[k];assert y['state']==z['state']
   if y['state']=='MEASURED':assert abs(y['roi']-z['roi'])<1e-9 and y['reason']==z['reason'] and y['exit_ms']==z['exit_ms']
  for p,x in v.items():
   ret,flow,cuts=PROFILES[p]
   assert x['seconds'] in cuts and x['ret']>=ret and x['flow']>=flow
   assert e['minute']+x['seconds']*1000<=x['observed_ms']<=e['minute']+x['seconds']*1000+3000
   y=x['payoff'];assert y['order_authorized'] is False and y['state'] in ('MEASURED','UNAVAILABLE')
   if y['state']=='MEASURED':
    assert math.isfinite(y['roi']) and abs(y['roi']-y['gross_roi']+.28)<1e-9
    assert x['observed_ms']+250<=y['entry_ms']<=y['trigger_ms']<y['exit_ms']
 assert not old
 return data
def stat(v):
 y=[x['payoff']['roi'] for x in v if x['payoff']['state']=='MEASURED']
 return dict(candidates=len(v),valid=len(y),mean=statistics.mean(y) if y else None,stress=statistics.mean(y)-.16 if y else None,wins=sum(x>0 for x in y),worst=min(y,default=None))
def extra(rows):
 out=summary(rows)
 for p in PROFILES:
  out[p]['new_only']=stat([e['profiles'][p] for e in rows if p in e['profiles'] and 'BASE' not in e['profiles']])
  out[p]['base_only']=stat([e['profiles']['BASE'] for e in rows if 'BASE' in e['profiles'] and p not in e['profiles']])
  pair=[e for e in rows if p in e['profiles'] and 'BASE' in e['profiles'] and all(e['profiles'][q]['payoff']['state']=='MEASURED' for q in ('BASE',p))]
  out[p]['paired_base']=stat([e['profiles']['BASE'] for e in pair])
  out[p]['paired_new']=stat([e['profiles'][p] for e in pair])
 return out
results=[];rows=[]
for s in SYMBOLS:
 r=dict(symbol=s)
 try:
  assert all(sha(Path(p))==h for p,h in code.items())
  assert shutil.disk_usage(O).free>2*1024**3
  p=O/f'{s}-{DAY}.json'
  if not p.exists():
   q=subprocess.run([sys.executable,'-u','research/audit_micro_sniper_early_v3.py','--symbol',s,'--day',DAY],capture_output=True,text=True,timeout=900)
   if q.returncode:raise RuntimeError(q.stderr[-2200:])
  d=verify(s);r.update(rc=0,sha256=sha(p),summary=extra(d['results']))
  rows.extend(dict(e,symbol=s) for e in d['results'])
 except Exception as e:r.update(rc=1,error=repr(e))
 results.append(r);save('batch_status_v3.json',dict(day=DAY,expected=len(SYMBOLS),completed=len(results),results=results,code_hashes=code,order_authorized=False))
 print('COIN',s,r['rc'],r.get('error','verified'),flush=True)
save('summary_v3.json',dict(day=DAY,complete=len(results)==len(SYMBOLS) and all(x['rc']==0 for x in results),aggregate=extra(rows),excluding_qnt=extra([e for e in rows if e['symbol']!='QNTUSDT']),by_strategy={f'{d}_{g}':extra([e for e in rows if e['direction']==d and e['regime']==g]) for d in ('LONG','SHORT') for g in (-1,1)},coins=results,order_authorized=False,test_used=False,notes='Same-day development calibration; V1 candidate geometry, nonneutral only. Overlapping candidates, timestamp and print-fill proxies, no portfolio. Stress extra .16 ROI. No V2 lifecycle gate.'))
print('DONE',len(results),sum(x['rc']==0 for x in results),flush=True)
