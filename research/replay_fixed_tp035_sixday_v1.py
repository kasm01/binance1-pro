"""Frozen six-day historical holdout replay. No orders or model refitting.
Early features recomputed at actual simulated observation; old P2 score is
a ranking proxy, not a calibrated prediction of fixed-TP returns.
"""
import collections,datetime as dt,gzip,hashlib,json,math,zipfile,bisect
from pathlib import Path
import numpy as np,joblib
from scanner.micro_sniper_threshold_shadow_v3 import geometry,passes,CUTS
from scanner.pilot_runtime_features_v1 import features
from scanner.movement_lifecycle_shadow_v2 import Lifecycle,Evidence
from scanner.scalp_fixed_tp_shadow_v1 import fixed_payoff
from research.train_scalp_multiclass_v1 import vector,SCHEMA
from research.build_scalp_archive_dataset_v2 import archive,split,H,DAY
from research.audit_final_scalp_portfolio_v1 import simulate
R=Path('research/results/scalp_archive_dataset_v2');M=Path('models/scalp_full_reference_v1')
I=Path('research/results/BINANCE1_STRICT_SNIPER_PORTFOLIO_V1.json')
O=Path('research/results/fixed_tp035_sixday_v1')
QUANTS=(.992,.995,.997)
PROFILES={'BASE':(.10,(5,10,15,20,30,36)),'FAST':(.10,CUTS),'EARLY075':(.075,CUTS)}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(x,allow_nan=False));t.replace(p)
def run_day(s,d,digest_expected,start,end,raw,models,thresholds):
 day=int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
 buf,digest=archive(s,d);assert digest==digest_expected
 idx={int(r[0]):i for i,r in enumerate(raw)}
 engines={p:Lifecycle() for p in PROFILES}
 hist=collections.deque();pending=[];results=[];counts=collections.Counter()
 last=None;cur=None;bucket=[];prev=None
 # Batch model predictions over each group of ready candidates, then replay
 # only candidates passing at least the least strict frozen quantile.
 def process(t,rr,prior):
  if split(t,start,end)!='test' or t>=day+DAY-16*60000 or prior is None or prior[1]>=t:return
  i=idx.get(t,0)
  if i<61:return
  times=[r[1] for r in rr];contexts={}
  for d1 in ('LONG','SHORT'):
   try:c=features(raw[i-61:i],d1,t)
   except ValueError:counts['invalid_context']+=1;continue
   if c['regime']!=0:contexts[d1]=c
  if not contexts:return
  geoms={}
  for sec in CUTS:
   cut=t+sec*1000;k=bisect.bisect_left(times,cut)
   if k>=len(rr) or times[k]>cut+3000:continue
   geoms[sec]=(times[k],geometry([(v[1],v[2],v[3],v[4]) for v in rr[:k]],t,sec,True))
  for d1,c in contexts.items():
   f=c['features'];g=c['regime']
   for p,(ret,cuts) in PROFILES.items():
    previous=None
    for sec in cuts:
     if sec not in geoms:continue
     obs,z=geoms[sec];m=z[d1]
     if 'flow' not in m:continue
     phase=engines[p].observe(s,d1,Evidence(t+sec*1000,g,f['prep_score'],m['ret_pct'],m['flow'],(f['ret5']+m['ret_pct'])/f['noise'],m['quality']))
     fd=m['flow']-previous['flow'] if previous else None;rd=m['ret_pct']-previous['ret_pct'] if previous else None
     previous=m
     if not passes(m,ret,.20):continue
     counts[p+':candidates']+=1
     q=dict(f,seconds=sec,micro_ret=m['ret_pct'],micro_flow=m['flow'],micro_body=m['body'],micro_retrace=m['retrace'],micro_quality=m['quality'],micro_count=m['count'],flow_delta_micro=fd,momentum_delta_micro=rd)
     e=dict(symbol=s,minute=t,direction=d1,regime=g,observed_ms=obs,phase=phase['state'],features=q)
     pending.append(dict(profile=p,minute=t,observed_ms=obs,direction=d1,regime=g,seconds=sec,vector=vector(e)))
     break
 def flush(t):
  ready=[e for e in pending if e['observed_ms']+317000<=t]
  if not ready:return
  by=collections.defaultdict(list)
  for e in ready:by[e['direction'],e['regime']].append(e)
  selected=[]
  for (d1,g),es in by.items():
   v=models[d1,g].predict(np.asarray([e['vector'] for e in es],np.float32))
   for e,score in zip(es,v):
    assert math.isfinite(score)
    if score>=thresholds[f'{d1}_{g}_0.992']:
     e['score']=float(score);selected.append(e)
  if selected:
   w=[v for _,rr in hist for v in rr]
   for e in selected:
    e.pop('vector')
    e['symbol']=s;e['day']=dt.datetime.fromtimestamp(e['observed_ms']/1000,dt.timezone(dt.timedelta(hours=3))).date().isoformat()
    e['payoff']=fixed_payoff(w,e['observed_ms'],e['direction'])
    results.append(e)
  ids={id(e) for e in ready};pending[:]=[e for e in pending if id(e) not in ids]
 with zipfile.ZipFile(buf) as z:
  n=z.namelist()[0];assert z.getinfo(n).file_size<=1200*1024*1024
  with z.open(n) as f:
   for i,line in enumerate(f):
    v=line.decode().strip().split(',')
    if i==0 and v[0]=='agg_trade_id':continue
    assert len(v)==7 and v[0].isdigit() and v[6].lower() in ('true','false')
    r=(int(v[0]),int(v[5]),float(v[1]),float(v[2]),v[6].lower()=='true')
    assert day<=r[1]<day+DAY and all(math.isfinite(x) and x>0 for x in r[2:4])
    assert last is None or (r[0]==last[0]+1 and r[1]>=last[1]);last=r
    t=r[1]//60000*60000
    if cur is None:cur=t
    if t!=cur:
     hist.append((cur,bucket));process(cur,bucket,prev);prev=bucket[-1];flush(t)
     # Flush before evicting; if long gap, older pending records become unavailable.
     while hist and hist[0][0]<t-8*60000:hist.popleft()
     cur=t;bucket=[]
    bucket.append(r)
  if bucket:hist.append((cur,bucket));process(cur,bucket,prev);flush(cur+60000)
 assert not pending
 return dict(symbol=s,day=d,archive_sha256=digest,counts=dict(counts),results=results,order_authorized=False)
def main():
 O.mkdir(exist_ok=True)
 a=json.loads((R/'full_batch_status_v2.json').read_text());m=json.loads((M/'manifest.json').read_text());prior=json.loads(I.read_text())
 assert a['completed']==a['expected']==310 and m['complete'] and not m['test_labels_used'] and not prior['test_used']
 assert sha(R/'full_batch_status_v2.json')==m['source_manifest_sha256']
 thresholds=prior['thresholds'];models={};hashes={}
 for d in ('LONG','SHORT'):
  for g in (-1,1):
   e=next(x for x in m['models'] if x['kind']=='roi' and x['profile']=='P2' and x['direction']==d and x['regime']==g)
   p=M/e['file'];assert sha(p)==e['sha256'];pkg=joblib.load(p);assert tuple(pkg['features'])==SCHEMA and not pkg['order_authorized']
   models[d,g]=pkg['roi_model'];hashes[str(p)]=sha(p)
 start,end=a['start'],a['end'];lo=start+24*DAY
 tasks=[]
 for r in a['results']:
  day=int(dt.datetime.fromisoformat(r['day']).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
  if day+DAY>lo and day<end:assert r['rc']==0;tasks.append(r)
 assert len(tasks)==70
 code={str(p):sha(p) for p in map(Path,['research/replay_fixed_tp035_sixday_v1.py','scanner/scalp_fixed_tp_shadow_v1.py','scanner/micro_sniper_threshold_shadow_v3.py','scanner/movement_lifecycle_shadow_v2.py','scanner/pilot_runtime_features_v1.py','scanner/micro_sniper_signal_shadow_v1.py'])}
 config=dict(start=lo,end=end,threshold_source_sha256=sha(I),model_hashes=hashes,code_hashes=code,thresholds=thresholds,profiles=PROFILES,order_authorized=False,model_refit=False)
 config_hash=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
 save(O/'frozen_config.json',dict(config,config_sha256=config_hash))
 rows=[];status=[];counts=collections.Counter();raw=None;prev=None
 for r in tasks:
  s,d=r['symbol'],r['day'];p=O/f'{s}-{d}.json';record=dict(symbol=s,day=d)
  try:
   assert all(sha(Path(k))==v for k,v in code.items())
   if s!=prev:raw=json.load(gzip.open(H/(s+'.json.gz'),'rt'))['raw'];prev=s
   if p.exists():
    v=json.loads(p.read_text());assert v['config_sha256']==config_hash and v['archive_sha256']==r['archive_sha256']
   else:
    v=run_day(s,d,r['archive_sha256'],start,end,raw,models,thresholds);v['config_sha256']=config_hash;save(p,v)
   counts.update(v['counts']);rows.extend(v['results']);record.update(rc=0,selected=len(v['results']),sha256=sha(p))
  except Exception as exc:
   record.update(rc=1,error=repr(exc))
  status.append(record);save(O/'batch_status.json',dict(expected=len(tasks),completed=len(status),results=status,counts=dict(counts),order_authorized=False))
  print('SHARD',len(status),len(tasks),record,flush=True)
 assert all(x['rc']==0 for x in status)
 out={}
 for p in PROFILES:
  for q in QUANTS:
   name=f'{p}_Q{q}';sel=[e for e in rows if e['profile']==p and e['score']>=thresholds[f"{e['direction']}_{e['regime']}_{q}"]]
   out[name]={}
   for mode,extra in [('normal',0),('stress',.16)]:
    v=simulate(sel,extra);c=collections.Counter(x['day'] for x in v['trades']);v['opens_by_local_day']=dict(sorted(c.items()));out[name][mode]=v
    print(name,mode,json.dumps({k:x for k,x in v.items() if k not in ('trades','daily','by_direction')}),flush=True)
 save(O/'summary.json',dict(complete=True,config=config,counts=dict(counts),profiles=out,order_authorized=False,notes='Holdout dates previously available in raw/source archive; no holdout fitting. Frozen old P2 ranking applied to changed early geometry and TP: distribution shift. No hard daily cap, no EV/LERG gate. Retrospective missing outcomes excluded; tick prints not executable quotes. Stress posthoc. Partial Istanbul boundary dates.'))
 print('DONE',flush=True)
if __name__=='__main__':main()
