"""Frozen ten-coin same-day comparison; no tuning, no order authority."""
import collections,gzip,hashlib,json,math,statistics as st,subprocess,sys,shutil
from pathlib import Path
from scanner.pilot_durable_escrow_v1 import SYMBOLS
R=Path('research/results/scalp_archive_dataset_v2')
O=Path('research/results/micro_sniper_v2_compare')
DAY='2026-11-15'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest=json.loads((R/'full_batch_status_v2.json').read_text())
assert manifest['completed']==manifest['expected']==310
sources={x['symbol']:x for x in manifest['results'] if x['day']==DAY and x['rc']==0}
assert set(sources)==set(SYMBOLS)
code={str(p):sha(p) for p in map(Path,['research/compare_micro_sniper_v2_v1.py','scanner/micro_sniper_signal_shadow_v2.py','scanner/micro_sniper_signal_shadow_v1.py','scanner/scalp_net_roi_label_v1.py','scanner/pilot_tick_profit_shadow_v2.py','scanner/pilot_runtime_features_v1.py'])}
def verify(s):
 p=O/f'{s}-{DAY}.json';src=R/f'{s}-{DAY}.jsonl.gz';m=sources[s]
 assert sha(src)==m['dataset_sha256']
 a=json.loads(p.read_text())
 assert a['symbol']==s and a['day']==DAY and a['order_authorized'] is False and a['source_sha256']==m['dataset_sha256'] and a['archive_sha256']==m['archive_sha256']
 assert a['tail_unavailable']==0
 old={}
 with gzip.open(src,'rt') as f:
  for e in map(json.loads,f):
   assert e['split']=='calibration'
   old[e['minute'],e['direction']]=e['observed_ms']
 assert len(old)==a['old_expected']==m['rows']
 seen=set()
 for e in a['results']:
  k=e['minute'],e['direction'];assert k not in seen and (e['v1'] or e['v2']);seen.add(k)
  if e['v1']:assert old.pop(k)==e['v1']['observed_ms']
  for v in (e['v1'],e['v2']):
   if not v:continue
   assert v['seconds'] in (5,10,15,20,30,36)
   assert e['minute']+v['seconds']*1000<=v['observed_ms']<=e['minute']+v['seconds']*1000+3000
   x=v['payoff'];assert x['order_authorized'] is False
   if x['state']=='MEASURED':assert math.isfinite(x['roi']) and abs(x['roi']-x['gross_roi']+.28)<1e-9 and v['observed_ms']+250<=x['entry_ms']<=x['trigger_ms']<x['exit_ms']
   else:assert x['state']=='UNAVAILABLE'
 assert not old
 return a
def stats(v):
 w=sum(x for x in v if x>0);l=-sum(x for x in v if x<0)
 return dict(n=len(v),mean=st.mean(v) if v else None,wins=sum(x>0 for x in v),losses=sum(x<0 for x in v),zeros=sum(x==0 for x in v),pf=w/l if l else None,worst=min(v,default=None))
def summarize(rows):
 out={}
 for k in ('v1','v2'):
  a=[e[k] for e in rows if e[k]]
  v=[x['payoff']['roi'] for x in a if x['payoff']['state']=='MEASURED']
  out[k]=dict(candidates=len(a),base=stats(v),stress=stats([x-.16 for x in v]))
 common=[e for e in rows if e['v1'] and e['v2']]
 paired=[e for e in common if all(e[k]['payoff']['state']=='MEASURED' for k in ('v1','v2'))]
 out['common']=dict(n=len(common),paired=len(paired),earlier=sum(e['v2']['observed_ms']<e['v1']['observed_ms'] for e in common),equal=sum(e['v2']['observed_ms']==e['v1']['observed_ms'] for e in common),later=sum(e['v2']['observed_ms']>e['v1']['observed_ms'] for e in common),v1=stats([e['v1']['payoff']['roi'] for e in paired]),v2=stats([e['v2']['payoff']['roi'] for e in paired]))
 for k,j in [('v1','v2'),('v2','v1')]:
  a=[e[k] for e in rows if e[k] and not e[j]]
  out[k+'_only']=dict(candidates=len(a),base=stats([x['payoff']['roi'] for x in a if x['payoff']['state']=='MEASURED']))
 return out
def save(name,x):
 p=O/name;t=p.with_suffix('.tmp');t.write_text(json.dumps(x,indent=2,allow_nan=False));t.replace(p)
results=[];allrows=[]
for s in SYMBOLS:
 r=dict(symbol=s)
 try:
  assert all(sha(Path(p))==h for p,h in code.items())
  if shutil.disk_usage(O).free<2*1024**3:raise ValueError('disk floor')
  p=O/f'{s}-{DAY}.json'
  if not p.exists():
   q=subprocess.run([sys.executable,'-u','research/compare_micro_sniper_v2_v1.py','--symbol',s,'--day',DAY],capture_output=True,text=True,timeout=600)
   if q.returncode:raise RuntimeError(q.stderr[-1500:])
  a=verify(s);r.update(rc=0,sha256=sha(p),summary=summarize(a['results']))
  allrows.extend(dict(e,symbol=s) for e in a['results'])
 except Exception as e:r.update(rc=1,error=repr(e))
 results.append(r)
 save('batch_status_v1.json',dict(day=DAY,expected=len(SYMBOLS),completed=len(results),results=results,code_hashes=code,order_authorized=False))
 print('COIN',s,r['rc'],r.get('summary',r.get('error')),flush=True)
 if s=='QNTUSDT':print('QNT verified',flush=True)
save('summary_v1.json',dict(day=DAY,complete=len(results)==len(SYMBOLS) and all(x['rc']==0 for x in results),aggregate=summarize(allrows),excluding_qnt=summarize([e for e in allrows if e['symbol']!='QNTUSDT']),coins=results,order_authorized=False,notes='Development calibration day only; overlapping candidates, print-based fill proxies, no portfolio or live execution. Stress subtracts extra .16 ROI without changing exits.'))
print('DONE',len(results),sum(x['rc']==0 for x in results),flush=True)
