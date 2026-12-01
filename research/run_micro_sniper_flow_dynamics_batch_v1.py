"""Verify and expand causal dynamic feature sidecars, no order authority."""
import json,hashlib,math,subprocess,sys,shutil,collections
from pathlib import Path
from scanner.micro_sniper_flow_dynamics_shadow_v1 import FEATURES
R=Path('research/results/micro_sniper_early_v3')
O=Path('research/results/micro_sniper_flow_dynamics_v1')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,a):
 p=O/name;t=p.with_suffix('.tmp');t.write_text(json.dumps(a,indent=2,allow_nan=False));t.replace(p)
m=json.loads((R/'summary_v3.json').read_text());assert m['complete'] and m['test_used'] is False and m['order_authorized'] is False
day=m['day'];assert day=='2026-11-15'
code={str(p):sha(p) for p in map(Path,['scanner/micro_sniper_flow_dynamics_shadow_v1.py','research/build_micro_sniper_flow_dynamics_v1.py','research/build_scalp_archive_dataset_v2.py'])}
def stats(rows):
 n=len(rows);v=[e['roi'] for e in rows if e['roi'] is not None]
 return dict(n=n,measured=len(v),mean=sum(v)/len(v) if v else None,wins=sum(x>0 for x in v))
def verify(r):
 s=r['symbol'];src=R/f'{s}-{day}.json';p=O/f'{s}-{day}.json'
 assert sha(src)==r['sha256'];a=json.loads(src.read_text());b=json.loads(p.read_text())
 assert b['symbol']==s and b['day']==day and b['source_sha256']==r['sha256'] and b['archive_sha256']==a['archive_sha256']
 assert b['test_used'] is False and b['order_authorized'] is False
 old={(e['minute'],e['direction']):e for e in a['results'] if 'ULTRA_EARLY' in e['profiles']}
 assert len(old)==len(b['rows'])==r['summary']['ULTRA_EARLY']['candidates']
 rows=[]
 for e in b['rows']:
  k=e['minute'],e['direction'];ref=old.pop(k);u=ref['profiles']['ULTRA_EARLY'];assert e['observed_ms']==u['observed_ms']
  f=e['features']
  if f is not None:
   assert set(f)==set(FEATURES) and all(math.isfinite(v) for v in f.values())
   assert f['prints']>=4 and f['notional']>0 and 0<=f['last_age_ms']<=500
   assert all(abs(f[k])<=1+1e-9 for k in ('flow_first','flow_second','last_flow','efficiency'))
   assert abs(f['flow_delta']-f['flow_second']+f['flow_first'])<1e-9
   assert abs(f['ret_delta']-f['ret_second']+f['ret_first'])<1e-9
  rows.append(dict(symbol=s,minute=e['minute'],direction=e['direction'],regime=ref['regime'],seconds=u['seconds'],available=f is not None,roi=u['payoff']['roi'] if u['payoff']['state']=='MEASURED' else None))
 assert not old and sum(e['available'] for e in rows)==b['valid']
 return rows,sha(p)
def summarize(rows):
 return {str(k):stats([e for e in rows if e['available']==k]) for k in (True,False)}
results=[];allrows=[]
for r in m['coins']:
 s=r['symbol'];x=dict(symbol=s)
 try:
  assert all(sha(Path(p))==h for p,h in code.items()) and shutil.disk_usage(O).free>2*1024**3
  p=O/f'{s}-{day}.json'
  if not p.exists():
   q=subprocess.run([sys.executable,'-u','research/build_micro_sniper_flow_dynamics_v1.py','--symbol',s],capture_output=True,text=True,timeout=600)
   if q.returncode:raise RuntimeError(q.stderr[-2000:])
  rows,digest=verify(r);allrows.extend(rows);x.update(rc=0,sha256=digest,coverage=summarize(rows))
 except Exception as e:x.update(rc=1,error=repr(e))
 results.append(x);save('batch_status_v1.json',dict(expected=10,completed=len(results),results=results,code_hashes=code,order_authorized=False))
 print('COIN',json.dumps(x),flush=True)
save('summary_v1.json',dict(complete=len(results)==10 and all(x['rc']==0 for x in results),source_summary_sha256=sha(R/'summary_v3.json'),day=day,aggregate=summarize(allrows),by_cut={str(c):summarize([e for e in allrows if e['seconds']==c]) for c in (1,2,3,5,10,15,20,30,36)},coins=results,order_authorized=False,test_used=False))
print('DONE',len(results),sum(x['rc']==0 for x in results),flush=True)
