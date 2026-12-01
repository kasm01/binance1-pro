"""Research-only payoff sidecars joined to immutable candidate shards.
No test-day outcomes during development; full test requires a separate protocol.
"""
import argparse,bisect,collections,gzip,hashlib,json,math,os,zipfile
from pathlib import Path
from research.build_scalp_archive_dataset_v2 import archive
from scanner.scalp_net_roi_label_v1 import payoff
from scanner.pilot_durable_escrow_v1 import SYMBOLS
R=Path('research/results/scalp_archive_dataset_v2')
O=Path('research/results/scalp_net_roi_dataset_v1');O.mkdir(exist_ok=True)
PROFILES={'P1':(.75,60),'P2':(.75,300),'P3':(1.25,300),'P4':(2.,600),'P5':(2.,900)}
def run(s,day):
 p=R/f'{s}-{day}.jsonl.gz';meta=json.loads(p.with_suffix('.meta.json').read_text())
 source_hash=hashlib.sha256(p.read_bytes()).hexdigest()
 a=[json.loads(x) for x in gzip.open(p,'rt')]
 assert len(a)==meta['counts'].get('written',0)
 # Do not inspect test outcomes or use future labels as input features.
 a=[x for x in a if x['split'] in ('train','calibration')]
 assert all(x['symbol']==s for x in a)
 a.sort(key=lambda x:x['observed_ms'])
 pending=collections.deque(a);rows=collections.deque();counts=collections.Counter();valid=collections.Counter()
 dest=O/f'{s}-{day}.jsonl.gz';tmp=dest.with_suffix('.tmp')
 buf,digest=archive(s,day);assert digest==meta['sha256']
 last=None;last_t=None
 def write(e,window,writer):
  f=e['features'];outcomes={k:payoff(window,e['observed_ms'],e['direction'],f['noise'],stop,h) for k,(stop,h) in PROFILES.items()}
  record=dict(symbol=s,minute=e['minute'],direction=e['direction'],observed_ms=e['observed_ms'],split=e['split'],outcomes=outcomes)
  writer.write(json.dumps(record,allow_nan=False,separators=(',',':'))+'\n')
  counts['written']+=1
  for k,v in outcomes.items():valid[k+':'+v['state']]+=1
 try:
  with zipfile.ZipFile(buf) as z,gzip.open(tmp,'wt') as writer:
   name=z.namelist()[0]
   if z.getinfo(name).file_size>1200*1024*1024:raise ValueError('uncompressed cap')
   with z.open(name) as f:
    for line in f:
     v=line.decode().strip().split(',')
     if not v[0].isdigit():continue
     row=(int(v[0]),int(v[5]),float(v[1]))
     if not math.isfinite(row[2]) or row[2]<=0 or (last is not None and (row[0]!=last+1 or row[1]<last_t)):raise ValueError('archive continuity')
     last,last_t=row[:2];rows.append(row)
     # Maximum entry wait +15m horizon + horizon wait + exit wait < 916s.
     while pending and pending[0]['observed_ms']+917000<=row[1]:
      e=pending.popleft();write(e,list(rows),writer)
     keep=pending[0]['observed_ms'] if pending else row[1]
     while rows and rows[0][1]<keep-1000:rows.popleft()
    while pending:write(pending.popleft(),list(rows),writer)
  assert counts['written']==len(a)
  tmp.replace(dest)
  info=dict(symbol=s,day=day,rows=len(a),valid=dict(valid),source_sha256=source_hash,archive_sha256=digest,payoff_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),profiles=PROFILES,order_authorized=False,test_included=False)
  m=dest.with_suffix('.meta.json');t=m.with_suffix('.tmp');t.write_text(json.dumps(info,indent=2));t.replace(m)
  print('RESULT',json.dumps(info),flush=True)
 finally:
  if tmp.exists():tmp.unlink()
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--symbol',required=True,choices=SYMBOLS);ap.add_argument('--day',required=True);a=ap.parse_args();run(a.symbol,a.day)
