"""Same-day paired candidate replay, development only; no test period."""
import argparse,bisect,collections,datetime as dt,gzip,hashlib,json,math,zipfile
from pathlib import Path
from scanner.micro_sniper_signal_shadow_v2 import MicroSniper,CUTS
from scanner.pilot_runtime_features_v1 import features
from scanner.scalp_net_roi_label_v1 import payoff
from research.build_scalp_archive_dataset_v2 import archive,split,H,DAY
R=Path('research/results/scalp_archive_dataset_v2');O=Path('research/results/micro_sniper_v2_compare');O.mkdir(exist_ok=True)
def run(s,day):
 src=R/f'{s}-{day}.jsonl.gz';meta=json.loads(src.with_suffix('.meta.json').read_text())
 a=json.load(gzip.open(H/(s+'.json.gz'),'rt'))['raw'];start=int(a[135][0]);end=start+30*DAY
 day_ms=int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
 old={}
 with gzip.open(src,'rt') as f:
  for e in map(json.loads,f):
   if e['split'] not in ('train','calibration'):raise ValueError('test excluded')
   old[e['minute'],e['direction']]=e
 buf,digest=archive(s,day);assert digest==meta['sha256']
 bars={int(r[0]):i for i,r in enumerate(a)}
 engine=MicroSniper();counts=collections.Counter();pending=[];history=collections.deque();results=[];last=None;cur=None;bucket=[];prev=None
 def process(t,rr,prior):
  if split(t,start,end) not in ('train','calibration') or t>=day_ms+DAY-16*60000 or prior is None or prior[1]>=t:return
  i=bars.get(t,0)
  if i<61:return
  times=[v[1] for v in rr]
  for d in ('LONG','SHORT'):
   try:c=features(a[i-61:i],d,t);c['close_ms']=t
   except ValueError:continue
   first=None
   for sec in CUTS:
    cut=t+sec*1000;k=bisect.bisect_left(times,cut)
    verified=k<len(rr) and rr[k][1]<=cut+3000
    z=engine.observe(s,d,t,sec,[(v[1],v[2],v[3],v[4]) for v in rr[:k]] if verified else [],c,observed_ms=rr[k][1] if verified else cut,coverage_verified=verified)
    counts['phase:'+z['phase']]+=1
    if z.get('first_candidate') and first is None:first=dict(observed_ms=z['observed_ms'],noise=c['features']['noise'],seconds=sec,phase=z['phase'],regime=c['regime'])
   e=old.get((t,d))
   if e or first:
    v1=dict(observed_ms=e['observed_ms'],noise=e['features']['noise'],seconds=e['features']['seconds'],regime=e['regime']) if e else None
    pending.append(dict(minute=t,direction=d,v1=v1,v2=first))
 def flush(t):
  ready=[e for e in pending if max(v['observed_ms'] for v in (e['v1'],e['v2']) if v)+317000<=t]
  if not ready:return
  w=[v for _,rr in history for v in rr]
  for e in ready:
   for key in ('v1','v2'):
    v=e[key]
    if v:v['payoff']=payoff(w,v['observed_ms'],e['direction'],v['noise'],.75,300)
   results.append(e);pending.remove(e)
 with zipfile.ZipFile(buf) as z:
  n=z.namelist()[0]
  if z.getinfo(n).file_size>1200*1024*1024:raise ValueError('cap')
  with z.open(n) as f:
   for line in f:
    v=line.decode().strip().split(',')
    if not v[0].isdigit():continue
    r=(int(v[0]),int(v[5]),float(v[1]),float(v[2]),v[6].lower()=='true')
    if v[6].lower() not in ('true','false') or not all(math.isfinite(x) and x>0 for x in r[2:4]) or not day_ms<=r[1]<day_ms+DAY or (last and (r[0]!=last[0]+1 or r[1]<last[1])):raise ValueError('archive integrity')
    last=r;t=r[1]//60000*60000
    if cur is None:cur=t
    if t!=cur:
     history.append((cur,bucket));process(cur,bucket,prev);prev=bucket[-1];flush(t)
     while history and history[0][0]<t-8*60000:history.popleft()
     cur=t;bucket=[]
    bucket.append(r)
  if bucket:history.append((cur,bucket));process(cur,bucket,prev);flush(cur+60000)
 out=dict(symbol=s,day=day,archive_sha256=digest,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),counts=dict(counts),old_expected=len(old),tail_unavailable=len(pending),results=results,order_authorized=False)
 (O/f'{s}-{day}.json').write_text(json.dumps(out,allow_nan=False))
 print('DONE',s,len(results),len(old),len(pending),dict(counts),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--symbol',required=True);p.add_argument('--day',required=True);a=p.parse_args();run(a.symbol,a.day)
