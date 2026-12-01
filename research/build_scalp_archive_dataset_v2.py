"""Historical full coin-day micro replay. Public archive, streaming, bounded.
No live order authority. Chronological global splits and purged boundaries.
Archive timestamps simulate observation, not actual network receipt.
"""
import argparse,bisect,collections,csv,datetime as dt,gzip,hashlib,io,json,math,os,statistics,time,zipfile
from pathlib import Path
import requests
from scanner.pilot_runtime_features_v1 import features
from scanner.micro_sniper_signal_shadow_v1 import inspect
from scanner.scalp_barrier_label_v1 import label
from scanner.movement_lifecycle_shadow_v2 import Lifecycle,Evidence
from scanner.pilot_durable_escrow_v1 import SYMBOLS
R=Path('research/results');H=R/'pilot_public_1m_30d_20261125'
OUT=R/'scalp_archive_dataset_v2';OUT.mkdir(exist_ok=True)
PROFILES={'M1':(.75,60),'M2':(1.,180),'M3':(1.25,300),'M4':(2.,600),'M5':(2.,900)}
DAY=86400000
def split(t,start,end):
 # 18 days train, 6 calibration, 6 test; purge 16 minutes before boundaries,
 # embargo 61 minutes after boundaries (feature histories cannot cross splits).
 if not start<=t<end:return None
 for name,a,b in [('train',start,start+18*DAY),('calibration',start+18*DAY,start+24*DAY),('test',start+24*DAY,end)]:
  if a+61*60000<=t<b-16*60000:return name
 return None
def archive(s,day):
 url=f'https://data.binance.vision/data/futures/um/daily/aggTrades/{s}/{s}-aggTrades-{day}.zip'
 with requests.get(url,timeout=(10,30),stream=True) as r:
  r.raise_for_status();buf=io.BytesIO()
  for ch in r.iter_content(1024*1024):
   buf.write(ch)
   if buf.tell()>100*1024*1024:raise ValueError('compressed cap')
 digest=hashlib.sha256(buf.getbuffer()).hexdigest()
 r=requests.get(url+'.CHECKSUM',timeout=15);r.raise_for_status()
 if r.text.split()[0].lower()!=digest:raise ValueError('checksum')
 return buf,digest
def build(s,day,raw,start,end):
 day_ms=int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
 buf,digest=archive(s,day);bars={int(r[0]):i for i,r in enumerate(raw)}
 # Each candidate retains only its minute features and reference timestamp.
 # Keep a rolling 16-minute deque of minute lists; no whole-day Python tick array.
 pending=collections.deque();history=collections.deque();last=None;last_t=None;cur=None;bucket=[];lifecycle=Lifecycle();counts=collections.Counter()
 def process(t,rows,previous_tick):
  # Historical observation proxy: first print at/after each cutoff,
  # using only prints strictly before cutoff. No minute-end information in features.
  part=split(t,start,end)
  i=bars.get(t)
  if part is None or i is None or i<61 or t>=day_ms+DAY-16*60000:return
  if previous_tick is None or previous_tick[1]>=t:return
  if not rows:return
  times=[v[1] for v in rows]
  for d in ('LONG','SHORT'):
   try:z=features(raw[i-61:i],d,t)
   except ValueError:counts['invalid_context']+=1;continue
   if z['regime']==0:continue
   f=z['features'];previous=None
   for sec in (5,10,15,20,30,36):
    cut=t+sec*1000;k=bisect.bisect_left(times,cut)
    if k>=len(rows) or rows[k][1]>cut+3000:continue
    # No future same-ms records are used; event timestamp is only a simulated watermark.
    micro=inspect([(v[1],v[2],v[3],v[4]) for v in rows[:k]],t,sec,d,coverage_verified=True)
    if 'flow' not in micro:continue
    e=Evidence(cut,z['regime'],f['prep_score'],micro['ret_pct'],micro['flow'],(f['ret5']+micro['ret_pct'])/f['noise'],micro['quality'])
    phase=lifecycle.observe(s,d,e)
    delta=micro['flow']-previous['flow'] if previous else None
    ret_delta=micro['ret_pct']-previous['ret_pct'] if previous else None
    previous=micro
    if micro['state']!='MICRO_CANDIDATE':continue
    q=dict(f,seconds=sec,micro_ret=micro['ret_pct'],micro_flow=micro['flow'],micro_body=micro['body'],micro_retrace=micro['retrace'],micro_quality=micro['quality'],micro_count=micro['count'],flow_delta_micro=delta,momentum_delta_micro=ret_delta)
    pending.append(dict(symbol=s,direction=d,minute=t,observed_ms=rows[k][1],split=part,regime=z['regime'],phase=phase['state'],features=q))
    counts['candidates']+=1
    break
 def flush(t,writer):
  # Full future coverage for all horizons; contiguous IDs verified while reading.
  ready=[e for e in pending if e['observed_ms']+910000<=t]
  if not ready:return
  window=[v for _,a in history for v in a]
  for e in ready:
   e['labels']={k:label(window,e['observed_ms'],e['direction'],e['features']['noise'],stop,h) for k,(stop,h) in PROFILES.items()}
   writer.write(json.dumps(e,allow_nan=False,separators=(',',':'))+'\n');counts['written']+=1
   pending.remove(e)
 p=OUT/f'{s}-{day}.jsonl.gz';tmp=p.with_suffix('.tmp')
 try:
  with zipfile.ZipFile(buf) as z,gzip.open(tmp,'wt') as writer:
   name=z.namelist()[0]
   if z.getinfo(name).file_size>1200*1024*1024:raise ValueError('uncompressed cap')
   with z.open(name) as f:
    prev_tick=None
    for line in f:
     a=line.decode().strip().split(',')
     if not a[0].isdigit():continue
     v=(int(a[0]),int(a[5]),float(a[1]),float(a[2]),a[6].lower()=='true')
     if a[6].lower() not in ('true','false') or not all(math.isfinite(x) and x>0 for x in v[2:4]):raise ValueError('invalid print')
     if last is not None and (v[0]!=last+1 or v[1]<last_t):raise ValueError('archive gap')
     last,last_t=v[0],v[1];t=v[1]//60000*60000
     if not day_ms<=t<day_ms+DAY:raise ValueError('day mismatch')
     if cur is None:cur=t
     if t!=cur:
      history.append((cur,bucket));process(cur,bucket,prev_tick)
      prev_tick=bucket[-1];flush(t,writer)
      while history and history[0][0]<t-17*60000:history.popleft()
      cur=t;bucket=[]
     bucket.append(v)
    if bucket:history.append((cur,bucket));process(cur,bucket,prev_tick);flush(cur+60000,writer)
   if pending:counts['tail_unavailable']+=len(pending)
  tmp.replace(p)
  meta=dict(symbol=s,day=day,sha256=digest,counts=dict(counts),start=start,end=end,order_authorized=False,source='public aggTrade archive; timestamp observation proxy; no network latency evidence')
  p.with_suffix('.meta.json').write_text(json.dumps(meta,indent=2));return meta
 finally:
  if tmp.exists():tmp.unlink()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--symbol',required=True,choices=SYMBOLS);ap.add_argument('--day',required=True);a=ap.parse_args()
 obj=json.load(gzip.open(H/(a.symbol+'.json.gz'),'rt'));raw=obj['raw']
 start=int(raw[135][0]);end=start+30*DAY
 print('START',a.symbol,a.day,dt.datetime.fromtimestamp(start/1000,dt.timezone.utc),flush=True)
 print('RESULT',json.dumps(build(a.symbol,a.day,raw,start,end)),flush=True)
if __name__=='__main__':main()
