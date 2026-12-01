"""Post-stop recovery and no-time-limit exit replay on frozen BASE admissions.
Observed horizon 30 min from entry; no forced liquidation at horizon.
Uses same-day verified archives, explicitly censors day-boundary cases.
"""
import collections,datetime as dt,hashlib,json,math,zipfile,bisect
from pathlib import Path
from scanner.scalp_balanced_protection_shadow_v1 import replay,LADDERS
from scanner.scalp_fixed_tp_shadow_v1 import fixed_payoff
from research.build_scalp_archive_dataset_v2 import archive,DAY
from research.audit_final_scalp_portfolio_v1 import simulate
R=Path('research/results/fixed_tp035_sixday_v1')
O=Path('research/results/balanced_protection_v1')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(x,allow_nan=False));t.replace(p)
def main():
 O.mkdir(exist_ok=True)
 a=json.loads((R/'summary.json').read_text());b=json.loads((R/'batch_status.json').read_text());c=json.loads((R/'frozen_config.json').read_text())
 assert a['complete'] and not a['order_authorized'] and b['completed']==b['expected']==70
 thresholds=c['thresholds'];results=[];status=[]
 code={str(p):sha(p) for p in map(Path,['research/audit_tp035_stop_recovery_v1.py','scanner/scalp_balanced_protection_shadow_v1.py','scanner/scalp_fixed_tp_shadow_v1.py','research/build_scalp_archive_dataset_v2.py'])}
 config=dict(source_summary_sha256=sha(R/'summary.json'),source_batch_sha256=sha(R/'batch_status.json'),code_hashes=code,window_s=1800,stop=.75,order_authorized=False)
 ch=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
 save(O/'config.json',dict(config,config_sha256=ch))
 for r in b['results']:
  s,d=r['symbol'],r['day'];p=R/f'{s}-{d}.json';q=O/p.name
  assert r['rc']==0 and sha(p)==r['sha256'];a1=json.loads(p.read_text());assert a1['config_sha256']==c['config_sha256']
  es=[e for e in a1['results'] if e['profile']=='BASE'];record=dict(symbol=s,day=d)
  try:
   if not es:v=dict(rows=[],config_sha256=ch)
   elif q.exists():
    v=json.loads(q.read_text());assert v['config_sha256']==ch
   else:
    assert all(sha(Path(k))==h for k,h in code.items())
    buf,digest=archive(s,d);assert digest==a1['archive_sha256']
    day=int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
    es.sort(key=lambda e:e['observed_ms']);windows=[(e['observed_ms'],e['observed_ms']+1817000,i) for i,e in enumerate(es)]
    buffers=[[] for e in es];last=None;active=[];j=0
    with zipfile.ZipFile(buf) as z:
     n=z.namelist()[0];assert z.getinfo(n).file_size<=1200*1024*1024
     with z.open(n) as f:
      for i,line in enumerate(f):
       x=line.decode().strip().split(',')
       if i==0 and x[0]=='agg_trade_id':continue
       assert len(x)==7 and x[0].isdigit() and x[6].lower() in ('true','false')
       t=(int(x[0]),int(x[5]),float(x[1]),float(x[2]),x[6].lower()=='true')
       assert day<=t[1]<day+DAY and all(math.isfinite(x) and x>0 for x in t[2:4])
       assert last is None or (t[0]==last[0]+1 and t[1]>=last[1]);last=t
       while j<len(windows) and windows[j][0]<=t[1]:active.append(windows[j]);j+=1
       active=[w for w in active if t[1]<=w[1]]
       for _,_,ix in active:buffers[ix].append(t)
    rr=[]
    for e,w in zip(es,buffers):
     old=e['payoff'];obs=e['observed_ms'];direction=e['direction']
     ref=fixed_payoff(w,obs,direction)
     assert old['state']==ref['state']
     if old['state']=='MEASURED':assert abs(old['roi']-ref['roi'])<1e-9 and old['exit_ms']==ref['exit_ms']
     outcomes={n:replay(w,obs,direction,l) for n,l in LADDERS.items()}
     outcomes['FIXED_NO_TIME']=replay(w,obs,direction,(),tp=.35)
     recovery=None
     if old['state']=='MEASURED' and old['reason']=='STOP':
      ts=[t[1] for t in w];end=old['entry_ms']+1800000;j=bisect.bisect_left(ts,end)
      if j<len(w) and ts[j]<=end+5000:
       sg=1 if direction=='LONG' else -1;entry=old['entry_price'];i=bisect.bisect_left(ts,old['exit_ms'])
       path=[(t[1],sg*200*(t[2]/entry-1)) for t in w[i:j+1]]
       if path:
        recovery=dict(peak=max(v for _,v in path),dip=min(v for _,v in path),first={str(k):next(((t-old['exit_ms'])/1000 for t,v in path if v>=k),None) for k in (0,.28,.35,.5,.8,1.)},by_horizon={str(h):dict(peak=max(v for t,v in path if t<=old['entry_ms']+h*1000),dip=min(v for t,v in path if t<=old['entry_ms']+h*1000)) for h in (300,600,900,1800) if path[0][0]<=old['entry_ms']+h*1000})
     rr.append(dict(symbol=s,day=e['day'],direction=direction,observed_ms=obs,regime=e['regime'],score=e['score'],baseline=old,outcomes=outcomes,recovery=recovery))
    v=dict(rows=rr,config_sha256=ch)
   save(q,v);results.extend(v['rows']);record.update(rc=0,n=len(v['rows']),sha256=sha(q))
  except Exception as e:record.update(rc=1,error=repr(e))
  status.append(record);save(O/'status.json',dict(expected=70,completed=len(status),results=status,order_authorized=False))
  print('SHARD',len(status),record,flush=True)
 assert all(r['rc']==0 for r in status)
 assert len(results)==257
 out={}
 for q in (.992,.995,.997):
  es=[e for e in results if e['score']>=thresholds[f"{e['direction']}_{e['regime']}_{q}"]]
  stops=[e for e in es if e['baseline']['state']=='MEASURED' and e['baseline']['reason']=='STOP'];rec=[e['recovery'] for e in stops if e['recovery'] is not None]
  report=dict(candidates=len(es),stop_count=len(stops),recovery_coverage=len(rec),recovered={str(k):sum(e['first'][str(k)] is not None for e in rec) for k in (0,.28,.35,.5,.8,1.)},by_horizon={str(h):dict(n=sum(str(h) in e['by_horizon'] for e in rec),target=sum(e['by_horizon'][str(h)]['peak']>=.35 for e in rec if str(h) in e['by_horizon'])) for h in (300,600,900,1800)},profiles={})
  for n in (*LADDERS,'FIXED_NO_TIME'):
   # Compare identical measurable rows. Censored rows retained separately, never called losses or closed.
   common=[e for e in es if e['baseline']['state']=='MEASURED' and e['outcomes'][n]['state']=='MEASURED']
   states=collections.Counter(e['outcomes'][n]['state'] for e in es)
   v=[dict(symbol=e['symbol'],day=e['day'],direction=e['direction'],observed_ms=e['observed_ms'],payoff=e['outcomes'][n]) for e in common]
   base=[dict(x,payoff=e['baseline']) for x,e in zip(v,common)]
   a2=simulate(v);b2=simulate(base);stress=simulate(v,.16)
   report['profiles'][n]=dict(states=dict(states),paired_n=len(common),baseline_net=b2['net'],net=a2['net'],wins=a2['wins'],losses=a2['losses'],opened=a2['counts'].get('opened',0),stress_net=stress['net'],reasons=a2['reasons'],rescued=sum(e['baseline']['roi']<0<e['outcomes'][n]['roi'] for e in common),spoiled=sum(e['outcomes'][n]['roi']<0<e['baseline']['roi'] for e in common))
  out[str(q)]=report;print('RESULT',q,json.dumps(report),flush=True)
 save(O/'summary.json',dict(complete=True,config=config,results=results,summary=out,order_authorized=False,scope='Post-holdout exploratory audit. 30-minute observation censoring; no forced time exit. Measured paired portfolio excludes censored/unavailable rows and does not reserve their slots; not full portfolio replay. Post-stop recovery is counterfactual, ignores intervening drawdown and actual exit. Same UTC archive only.'))
 print('DONE',flush=True)
if __name__=='__main__':main()
