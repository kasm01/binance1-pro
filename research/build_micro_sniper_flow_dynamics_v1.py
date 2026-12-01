"""Join verified early candidates to causal print prefixes. Calibration day only."""
import argparse,collections,datetime as dt,hashlib,json,math,zipfile
from pathlib import Path
from scanner.micro_sniper_flow_dynamics_shadow_v1 import dynamics
from research.build_scalp_archive_dataset_v2 import archive,DAY
R=Path('research/results/micro_sniper_early_v3')
O=Path('research/results/micro_sniper_flow_dynamics_v1')
def run(s):
 m=json.loads((R/'summary_v3.json').read_text());assert m['complete'] and not m['test_used']
 day=m['day'];assert day=='2026-11-15'
 p=R/f'{s}-{day}.json';h=hashlib.sha256(p.read_bytes()).hexdigest()
 assert h==next(x['sha256'] for x in m['coins'] if x['symbol']==s)
 d=json.loads(p.read_text());assert not d['order_authorized'] and not d['test_used']
 groups=collections.defaultdict(list)
 for e in d['results']:
  if 'ULTRA_EARLY' in e['profiles']:groups[e['minute']].append(e)
 buf,digest=archive(s,day);assert digest==d['archive_sha256']
 day_ms=int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
 rows=[];last=None;cur=None;bucket=[];seen=set()
 def process(t,b):
  for e in groups.get(t,[]):
   u=e['profiles']['ULTRA_EARLY'];cut=t+u['seconds']*1000
   x=dynamics(b,t,cut,e['direction'])
   k=t,e['direction'];assert k not in seen;seen.add(k)
   rows.append(dict(minute=t,direction=e['direction'],observed_ms=u['observed_ms'],features=x))
 with zipfile.ZipFile(buf) as z:
  n=z.namelist()[0];assert z.getinfo(n).file_size<=1200*1024*1024
  with z.open(n) as f:
   for i,line in enumerate(f):
    v=line.decode().strip().split(',')
    if i==0 and v[0]=='agg_trade_id':continue
    assert len(v)==7 and v[0].isdigit() and v[6].lower() in ('true','false')
    r=(int(v[0]),int(v[5]),float(v[1]),float(v[2]),v[6].lower()=='true')
    assert all(math.isfinite(x) and x>0 for x in r[2:4]) and day_ms<=r[1]<day_ms+DAY
    assert last is None or (r[0]==last[0]+1 and r[1]>=last[1])
    last=r;t=r[1]//60000*60000
    if cur!=t:
     if cur is not None:process(cur,bucket)
     cur=t;bucket=[]
    if t in groups and r[1]<t+36000:bucket.append(r)
  if cur is not None:process(cur,bucket)
 assert len(rows)==sum(map(len,groups.values()))
 O.mkdir(exist_ok=True)
 out=dict(symbol=s,day=day,source_sha256=h,archive_sha256=digest,rows=rows,valid=sum(e['features'] is not None for e in rows),test_used=False,order_authorized=False)
 p=O/f'{s}-{day}.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(out,allow_nan=False));tmp.replace(p)
 print('DONE',s,len(rows),out['valid'],flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--symbol',required=True);run(p.parse_args().symbol)
