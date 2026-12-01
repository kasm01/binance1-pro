"""Historical public archive print replay, fixed cohort, no exchange orders."""
import json,io,zipfile,requests,hashlib,datetime,bisect,math,statistics as st
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
from scanner.pilot_tick_profit_shadow_v2 import TickProfit
from scanner.pilot_runtime_features_v1 import features
import gzip
R=Path('research/results')
trades=json.loads((R/'BINANCE1_PILOT_C7_DURATION_V1.json').read_text())['trades']['STALL2']
diag=json.loads((R/'BINANCE1_PILOT_STOP_DIAGNOSTICS_V1.json').read_text())['profiles']['STALL2']['trades']
worst=sorted(diag,key=lambda t:t['roi'])[:6]
def day(t):return datetime.datetime.fromtimestamp(t/1000,datetime.timezone.utc).strftime('%Y-%m-%d')
def start(e):return int(e['id'].split(':')[0])
# Include all trades on the selected coin-days, not just the six losers.
keys={(e['symbol'],day(start(e))) for e in worst}
cohort=[e for e in trades if (e['symbol'],day(start(e))) in keys]
groups=defaultdict(list)
for e in cohort:
 t=start(e);end=t+925000
 for d in {day(t),day(end)}:groups[e['symbol'],d].append((t,end))
cache=R/'pilot_aslm_archive_windows_v1';cache.mkdir(exist_ok=True)
streams=defaultdict(list);errors=[];sources=[]
with requests.Session() as s:
 for (sym,d),windows in sorted(groups.items()):
  path=cache/f'{sym}-{d}.json.gz'
  try:
   if path.exists():
    obj=json.load(gzip.open(path,'rt'))
    if obj['windows']!=[list(w) for w in windows]:raise ValueError('cache window mismatch')
    rows=obj['rows'];digest=obj['sha256']
   else:
    url=f'https://data.binance.vision/data/futures/um/daily/aggTrades/{sym}/{sym}-aggTrades-{d}.zip'
    with s.get(url,timeout=(8,20),stream=True) as r:
     r.raise_for_status();buf=io.BytesIO();size=0
     for ch in r.iter_content(1024*1024):
      size+=len(ch)
      if size>60*1024*1024:raise ValueError('archive size cap')
      buf.write(ch)
    digest=hashlib.sha256(buf.getvalue()).hexdigest()
    ck=s.get(url+'.CHECKSUM',timeout=10);ck.raise_for_status()
    if ck.text.split()[0].lower()!=digest:raise ValueError('checksum mismatch')
    rows=[];prev=None;prev_t=None
    with zipfile.ZipFile(buf) as z:
     name=z.namelist()[0]
     if z.getinfo(name).file_size>750*1024*1024:raise ValueError('uncompressed cap')
     with z.open(name) as f:
      for line in f:
       a=line.decode().strip().split(',')
       if not a[0].isdigit():continue
       aid=int(a[0]);t=int(a[5])
       if prev is not None and (aid!=prev+1 or t<prev_t):raise ValueError('noncontiguous archive')
       prev=aid;prev_t=t
       if any(lo<=t<=hi for lo,hi in windows):rows.append([aid,t,float(a[1]),float(a[2]),a[6].lower()=='true'])
    tmp=path.with_suffix('.tmp')
    with gzip.open(tmp,'wt') as f:json.dump(dict(windows=windows,rows=rows,sha256=digest),f)
    tmp.replace(path)
   streams[sym].extend(rows);sources.append(dict(symbol=sym,day=d,rows=len(rows),sha256=digest));print('ARCHIVE',sym,d,len(rows),flush=True)
  except Exception as ex:errors.append(dict(symbol=sym,day=d,error=str(ex)));print('ERROR',sym,d,str(ex),flush=True)
for sym in streams:streams[sym].sort(key=lambda x:(x[1],x[0]))
hist={}
for sym in {e['symbol'] for e in cohort}:
 raw=json.load(gzip.open(R/'pilot_public_1m_30d_20261125'/f'{sym}.json.gz','rt'))['raw']
 hist[sym]=(raw,[int(x[0]) for x in raw])
def evaluate(e,stop,latency,early=0,adaptive_stop=False):
 sym=e['symbol'];t=start(e);sg=1 if e['direction']=='LONG' else -1;raw,ts=hist[sym];i=bisect.bisect_left(ts,t)
 noise=features(raw[i-61:i],e['direction'],t)['features']['noise']
 stream=streams[sym];times=[x[1] for x in stream]
 j=bisect.bisect_left(times,t+latency)
 if j>=len(stream) or times[j]>t+latency+5000:return None
 entry=stream[j][2];entry_t=times[j];horizon=300 if e['regime']==1 else 900
 stop=max(.75,min(3,stop*noise/.20)) if adaptive_stop else stop
 m=TickProfit(2,noise,True,0,stop,horizon);peak=0.;low=0.
 end=bisect.bisect_right(times,entry_t+horizon*1000+5000)
 # Require continuous aggregate IDs throughout the necessary full horizon.
 if end<=j or times[end-1]<entry_t+horizon*1000 or any(stream[k][0]!=stream[k-1][0]+1 for k in range(j+1,end)):return None
 last_min=t;fired=False
 for k in range(j,end):
  aid,now,p,q,maker=stream[k];age=(now-entry_t)/1000;roi=sg*200*(p/entry-1);peak=max(peak,roi);low=min(low,roi)
  reason=m.update(age,roi)
  if not reason and early and not fired and age>=early:
   fired=True
   if peak<m.levels[0][0] and roi<=-.30:reason='EARLY'
  # Preserve STALL2 closed-minute rule at the first print after boundary,
  # with the last two fully closed candles and the latest causal print ROI.
  boundary=now//60000*60000
  if not reason and boundary>last_min and e['regime']==1 and age>=120:
   ix=bisect.bisect_left(ts,boundary)
   if ix>=3 and ts[ix-1]+60000==boundary:
    w=raw[ix-2:ix];qq=sum(float(r[7]) for r in w);bb=sum(float(r[10]) for r in w)
    flow=sg*(2*bb/max(qq,1e-12)-1);mom=sg*100*(float(raw[ix-1][4])/float(raw[ix-3][4])-1)
    if peak<m.levels[0][0] and roi<=.28 and flow<=0 and mom<=0:reason='STALL'
  last_min=boundary
  if reason:
   f=max(k+1,bisect.bisect_left(times,now+latency,k+1))
   if f>=len(stream) or times[f]>now+latency+5000:return None
   gross=sg*200*(stream[f][2]/entry-1)
   return dict(id=e['id'],symbol=sym,direction=e['direction'],original_roi=e['roi'],original_reason=e['reason'],roi=gross-.28,reason=reason,trigger_roi=roi,peak_roi=peak,mae=low,entry=entry,exit=stream[f][2],age=age,stop=stop)
 return None
rows=[];details={}
for stop in (.75,1,1.25,1.5,1.75,2,2.5,3):
 for latency in (0,250):
  a=[v for e in cohort if (v:=evaluate(e,stop,latency)) is not None]
  key=f'{stop}:{latency}';details[key]=a
  if a:
   row=dict(stop=stop,latency=latency,n=len(a),expected=len(cohort),wins=sum(x['roi']>0 for x in a),mean=st.mean(x['roi'] for x in a),baseline=st.mean(x['original_roi'] for x in a),worst=min(x['roi'] for x in a),reasons=dict(Counter(x['reason'] for x in a)));rows.append(row);print('GRID',row,flush=True)
for early in (5,10,20,30,60):
 a=[v for e in cohort if (v:=evaluate(e,2,250,early)) is not None];details[f'early:{early}']=a
 if a:
  row=dict(early=early,stop=2,latency=250,n=len(a),wins=sum(x['roi']>0 for x in a),mean=st.mean(x['roi'] for x in a),baseline=st.mean(x['original_roi'] for x in a),worst=min(x['roi'] for x in a),reasons=dict(Counter(x['reason'] for x in a)));rows.append(row);print('EARLY',row,flush=True)
a=[v for e in cohort if (v:=evaluate(e,2,250,adaptive_stop=True)) is not None];details['adaptive']=a
if a:
 row=dict(adaptive=True,n=len(a),wins=sum(x['roi']>0 for x in a),mean=st.mean(x['roi'] for x in a),baseline=st.mean(x['original_roi'] for x in a),worst=min(x['roi'] for x in a),reasons=dict(Counter(x['reason'] for x in a)));rows.append(row);print('ADAPTIVE',row,flush=True)
(R/'BINANCE1_PILOT_ASLM_TICK_V1.json').write_text(json.dumps(dict(cohort=len(cohort),sources=sources,errors=errors,rows=rows,details=details,notes='Adversarial selected coin-days containing six worst historical stops, includes all STALL2 trades on those days. Fixed historical entries, no portfolio rerun; aggTrade price proxy, no executable fill. Cost .28 ROI. No real orders.'),indent=2))
print('DONE',len(cohort),len(sources),errors,flush=True)
