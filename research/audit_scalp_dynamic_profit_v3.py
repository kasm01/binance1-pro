"""Paired calibration-only P2 exit comparison, verified archive and baseline parity."""
import argparse,bisect,collections,gzip,hashlib,json,math,statistics as st,zipfile
from pathlib import Path
from research.build_scalp_archive_dataset_v2 import archive
from scanner.scalp_dynamic_profit_shadow_v3 import compare,PROFILES
R=Path('research/results/scalp_archive_dataset_v2');F=Path('research/results/scalp_net_roi_dataset_v1');O=Path('research/results/scalp_dynamic_profit_v3')
def run(s,day):
 O.mkdir(exist_ok=True);name=f'{s}-{day}.jsonl.gz';src=R/name;side=F/name
 meta=json.loads(src.with_suffix('.meta.json').read_text());m=json.loads(side.with_suffix('.meta.json').read_text())
 assert hashlib.sha256(src.read_bytes()).hexdigest()==m['source_sha256']
 assert hashlib.sha256(side.read_bytes()).hexdigest()==m['payoff_sha256']
 assert m['archive_sha256']==meta['sha256'] and m['test_included'] is False
 a={}
 with gzip.open(src,'rt') as f:
  for e in map(json.loads,f):
   assert e['split']=='calibration';a[e['minute'],e['direction']]=e
 pending=[]
 with gzip.open(side,'rt') as f:
  for e in map(json.loads,f):
   k=e['minute'],e['direction'];z=a.pop(k);assert z['observed_ms']==e['observed_ms']
   pending.append((z,e['outcomes']['P2']))
 assert not a
 pending=collections.deque(sorted(pending,key=lambda x:x[0]['observed_ms']))
 buf,digest=archive(s,day);assert digest==meta['sha256']
 rows=collections.deque();last=None;out=[]
 def process():
  e,b=pending.popleft();z=compare(list(rows),e['observed_ms'],e['direction'],e['features']['noise'],e['regime'])
  v=z['BASE'];assert v['state']==b['state'],(e['minute'],e['direction'],v,b)
  if b['state']=='MEASURED':
   assert abs(v['roi']-b['roi'])<1e-9 and v['reason']==b['reason'] and v['exit_ms']==b['exit_ms']
  out.append(dict(minute=e['minute'],direction=e['direction'],regime=e['regime'],profiles=z))
 with zipfile.ZipFile(buf) as z:
  n=z.namelist()[0];assert z.getinfo(n).file_size<=1200*1024*1024
  with z.open(n) as f:
   for line in f:
    v=line.decode().strip().split(',')
    if not v[0].isdigit():continue
    r=(int(v[0]),int(v[5]),float(v[1]),float(v[2]),v[6].lower()=='true')
    assert v[6].lower() in ('true','false') and all(math.isfinite(x) and x>0 for x in r[2:4])
    assert last is None or (r[0]==last[0]+1 and r[1]>=last[1])
    last=r;rows.append(r)
    while pending and pending[0][0]['observed_ms']+317000<=r[1]:process()
    keep=pending[0][0]['observed_ms'] if pending else r[1]
    while rows and rows[0][1]<keep-1000:rows.popleft()
   while pending:process()
 common=[e for e in out if all(v['state']=='MEASURED' for v in e['profiles'].values())]
 summary={}
 for p in PROFILES:
  v=[e['profiles'][p] for e in common];a=[x['roi'] for x in v]
  summary[p]=dict(n=len(a),mean=st.mean(a) if a else None,stress=st.mean(a)-.16 if a else None,wins=sum(x>0 for x in a),worst=min(a,default=None),armed_then_loss=sum(x['armed'] and x['roi']<0 for x in v),reasons=dict(collections.Counter(x['reason'] for x in v)))
 p=O/f'{s}-{day}.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(dict(symbol=s,day=day,archive_sha256=digest,rows=len(out),common=len(common),summary=summary,results=out,order_authorized=False),allow_nan=False));tmp.replace(p)
 print('DONE',s,len(out),len(common),json.dumps(summary),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--symbol',required=True);p.add_argument('--day',required=True);a=p.parse_args();run(a.symbol,a.day)
