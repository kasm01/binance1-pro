"""Same-day fixed-threshold ablation, no test or order authority."""
import argparse,bisect,collections,datetime as dt,gzip,hashlib,json,math,statistics,zipfile
from pathlib import Path
from scanner.micro_sniper_threshold_shadow_v3 import geometry,passes,CUTS,PROFILES
from scanner.pilot_runtime_features_v1 import features
from scanner.scalp_net_roi_label_v1 import payoff
from research.build_scalp_archive_dataset_v2 import archive,split,H,DAY
R=Path('research/results/scalp_archive_dataset_v2');F=Path('research/results/scalp_net_roi_dataset_v1');O=Path('research/results/micro_sniper_early_v3')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def summary(rows):
 out={}
 for p in PROFILES:
  a=[e['profiles'][p] for e in rows if p in e['profiles']]
  v=[x['payoff']['roi'] for x in a if x['payoff']['state']=='MEASURED']
  both=[e for e in rows if 'BASE' in e['profiles'] and p in e['profiles']]
  pair=[e for e in both if all(e['profiles'][q]['payoff']['state']=='MEASURED' for q in ('BASE',p))]
  delta=[(e['profiles']['BASE']['observed_ms']-e['profiles'][p]['observed_ms'])/1000 for e in both]
  w=sum(x for x in v if x>0);l=-sum(x for x in v if x<0)
  out[p]=dict(candidates=len(a),valid=len(v),mean=statistics.mean(v) if v else None,stress=statistics.mean(v)-.16 if v else None,wins=sum(x>0 for x in v),pf=w/l if l else None,worst=min(v,default=None),first_1_3s=sum(x['seconds']<=3 for x in a),common=len(both),earlier=sum(x>0 for x in delta),same=sum(x==0 for x in delta),later=sum(x<0 for x in delta),mean_lead_s=statistics.mean(delta) if delta else None,paired=len(pair),paired_delta=statistics.mean([e['profiles'][p]['payoff']['roi']-e['profiles']['BASE']['payoff']['roi'] for e in pair]) if pair else None)
 return out
def run(s,day):
 O.mkdir(exist_ok=True);name=f'{s}-{day}.jsonl.gz';src=R/name;side=F/name
 a=json.loads((R/'full_batch_status_v2.json').read_text());b=json.loads((F/'batch_status.json').read_text())
 sm=next(x for x in a['results'] if x['symbol']==s and x['day']==day);fm=next(x for x in b['results'] if x['symbol']==s and x['day']==day)
 assert sm['rc']==fm['rc']==0 and sha(src)==sm['dataset_sha256'] and sha(side)==fm['payoff_sha256']
 old={}
 with gzip.open(src,'rt') as f:
  for e in map(json.loads,f):
   assert e['split']=='calibration';old[e['minute'],e['direction']]=e
 ref={}
 with gzip.open(side,'rt') as f:
  for e in map(json.loads,f):ref[e['minute'],e['direction']]=e['outcomes']['P2']
 raw=json.load(gzip.open(H/(s+'.json.gz'),'rt'))['raw'];start=int(raw[135][0]);end=start+30*DAY
 day_ms=int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
 bars={int(r[0]):i for i,r in enumerate(raw)}
 buf,digest=archive(s,day);assert digest==sm['archive_sha256']
 history=collections.deque();pending=collections.deque();results=[];counts=collections.Counter();last=None;cur=None;bucket=[];prev=None;seen=set()
 def process(t,rr,prior):
  if split(t,start,end)!='calibration' or t>=day_ms+DAY-16*60000 or prior is None or prior[1]>=t:return
  i=bars.get(t,0)
  if i<61:return
  contexts={}
  for d in ('LONG','SHORT'):
   try:c=features(raw[i-61:i],d,t)
   except ValueError:continue
   if c['regime']!=0:contexts[d]=c
  if not contexts:return
  first={d:{} for d in contexts};times=[v[1] for v in rr]
  for sec in CUTS:
   cut=t+sec*1000;k=bisect.bisect_left(times,cut)
   if k>=len(rr) or rr[k][1]>cut+3000:continue
   z=geometry([(v[1],v[2],v[3],v[4]) for v in rr[:k]],t,sec,True)
   for d in contexts:
    for p,(ret,flow,cuts) in PROFILES.items():
     if p not in first[d] and sec in cuts and passes(z[d],ret,flow):
      first[d][p]=dict(seconds=sec,observed_ms=rr[k][1],ret=z[d]['ret_pct'],flow=z[d]['flow'])
  for d,c in contexts.items():
   key=t,d;v=first[d];e=old.get(key)
   assert ('BASE' in v)==(e is not None),(key,'candidate parity')
   if e:
    assert v['BASE']['observed_ms']==e['observed_ms'] and v['BASE']['seconds']==e['features']['seconds']
    seen.add(key)
   if v:pending.append(dict(minute=t,direction=d,regime=c['regime'],noise=c['features']['noise'],profiles=v))
 def flush(t):
  while pending and max(v['observed_ms'] for v in pending[0]['profiles'].values())+317000<=t:
   e=pending.popleft();w=[v for _,rr in history for v in rr];cache={}
   for p,v in e['profiles'].items():
    obs=v['observed_ms']
    if obs not in cache:cache[obs]=payoff(w,obs,e['direction'],e['noise'],.75,300)
    v['payoff']=cache[obs]
    if p=='BASE':
     oldp=ref[e['minute'],e['direction']];new=v['payoff'];assert new['state']==oldp['state']
     if new['state']=='MEASURED':assert abs(new['roi']-oldp['roi'])<1e-9 and new['exit_ms']==oldp['exit_ms'] and new['reason']==oldp['reason']
   results.append(e)
 with zipfile.ZipFile(buf) as z:
  n=z.namelist()[0];assert z.getinfo(n).file_size<=1200*1024*1024
  with z.open(n) as f:
   for idx,line in enumerate(f):
    v=line.decode().strip().split(',')
    if idx==0 and v[0]=='agg_trade_id':continue
    assert v[0].isdigit() and len(v)==7
    r=(int(v[0]),int(v[5]),float(v[1]),float(v[2]),v[6].lower()=='true')
    assert v[6].lower() in ('true','false') and all(math.isfinite(x) and x>0 for x in r[2:4]) and day_ms<=r[1]<day_ms+DAY
    assert last is None or (r[0]==last[0]+1 and r[1]>=last[1])
    last=r;t=r[1]//60000*60000
    if cur is None:cur=t
    if t!=cur:
     history.append((cur,bucket));process(cur,bucket,prev);prev=bucket[-1];flush(t)
     while history and history[0][0]<t-8*60000:history.popleft()
     cur=t;bucket=[]
    bucket.append(r)
  if bucket:history.append((cur,bucket));process(cur,bucket,prev);flush(cur+60000)
 assert seen==set(old) and not pending
 out=dict(symbol=s,day=day,archive_sha256=digest,source_sha256=sha(src),baseline_verified=len(seen),summary=summary(results),results=results,order_authorized=False,test_used=False)
 p=O/f'{s}-{day}.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(out,allow_nan=False));tmp.replace(p)
 print('DONE',s,json.dumps(out['summary']),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--symbol',required=True);p.add_argument('--day',required=True);a=p.parse_args();run(a.symbol,a.day)
