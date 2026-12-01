"""Historical public archive print replay, fixed cohort, no exchange orders."""
import json,io,zipfile,requests,hashlib,datetime,bisect,math,statistics as st
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
from scanner.pilot_tick_profit_shadow_v2 import TickProfit
from scanner.pilot_runtime_features_v1 import features
import gzip
import os
from concurrent.futures import ThreadPoolExecutor
R=Path('research/results')
trades=json.loads((R/'BINANCE1_PILOT_C7_DURATION_V1.json').read_text())['trades']['STALL2']
diag=json.loads((R/'BINANCE1_PILOT_STOP_DIAGNOSTICS_V1.json').read_text())['profiles']['STALL2']['trades']
worst=sorted(diag,key=lambda t:t['roi'])[:6]
def day(t):return datetime.datetime.fromtimestamp(t/1000,datetime.timezone.utc).strftime('%Y-%m-%d')
def start(e):return int(e['id'].split(':')[0])
# Include all trades on the selected coin-days, not just the six losers.
keys={(e['symbol'],day(start(e))) for e in worst}
cohort=trades
# Partition by symbol and UTC entry day; keep full 15m coverage across midnight.
allkeys=sorted({(e['symbol'],day(start(e))) for e in cohort})
batch=int(os.environ.get('ASLM_BATCH','0'));size=12
chosen=set(allkeys[batch*size:(batch+1)*size])
cohort=[e for e in cohort if (e['symbol'],day(start(e))) in chosen]
print('BATCH',batch,'COHORT',len(cohort),'DAYS',len(chosen),flush=True)
groups=defaultdict(list)
for e in cohort:
 t=start(e);end=t+925000
 for d in {day(t),day(end)}:groups[e['symbol'],d].append((t,end))
cache=R/'pilot_aslm_archive_windows_full_v1';cache.mkdir(exist_ok=True)
streams=defaultdict(list);errors=[];sources=[]
with requests.Session() as s:
 for (sym,d),windows in sorted(groups.items()):
  path=cache/f'{sym}-{d}.json.gz'
  try:
   old=R/'pilot_aslm_archive_windows_v1'/path.name
   if not path.exists() and old.exists():
    obj=json.load(gzip.open(old,'rt'))
    if obj['windows']==[list(w) for w in windows]:
     import shutil
     shutil.copyfile(old,path)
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

arrays={}
for sym,stream in streams.items():
 arr=np.array([[r[1],r[2],r[2]*r[3],(-1 if r[4] else 1)*r[2]*r[3]] for r in stream],dtype=float)
 arrays[sym]=(arr[:,0].astype(np.int64).tolist(),arr[:,1],np.r_[0.,np.cumsum(arr[:,2])],np.r_[0.,np.cumsum(arr[:,3])])
def evaluate(e,stop,latency,checks=(),rule="ROI",flow_min=-.20,mom_min=-.10,micro=False):
 sym=e['symbol'];t=start(e);sg=1 if e['direction']=='LONG' else -1;raw,ts=hist[sym];i=bisect.bisect_left(ts,t)
 noise=features(raw[i-61:i],e['direction'],t)['features']['noise']
 stream=streams.get(sym,[]);times,prices,total,signed=arrays.get(sym,([],[],[],[]))
 j=bisect.bisect_left(times,t+latency)
 if j>=len(stream) or times[j]>t+latency+5000:return None
 entry=stream[j][2];entry_t=times[j];horizon=300 if e['regime']==1 else 900
 stop=stop[e['regime']] if isinstance(stop,dict) else stop
 m=TickProfit(2,noise,True,0,stop,horizon);peak=0.;low=0.
 end=bisect.bisect_right(times,entry_t+horizon*1000+5000)
 # Require continuous aggregate IDs throughout the necessary full horizon.
 if end<=j or times[end-1]<entry_t+horizon*1000 or any(stream[k][0]!=stream[k-1][0]+1 for k in range(j+1,end)):return None
 last_min=t;ci=0;early_info=None
 for k in range(j,end):
  aid,now,p,q,maker=stream[k];age=(now-entry_t)/1000;roi=sg*200*(p/entry-1);peak=max(peak,roi);low=min(low,roi)
  reason=m.update(age,roi)
  if not reason and micro and age<=10 and roi<=-.75:reason='MICRO_STOP'
  if not reason and ci<len(checks) and age>=checks[ci]:
   check=checks[ci]
   while ci<len(checks) and age>=checks[ci]:ci+=1
   # At first observed trade after scheduled check, use preceding 10s,
   # restricted to post-entry prints; do not include future same-ms IDs.
   lo=max(j,bisect.bisect_left(times,now-10000,j,k+1))
   count=k-lo+1;quote=float(total[k+1]-total[lo])
   flow=float(sg*(signed[k+1]-signed[lo])/quote) if quote>0 else 0.
   mom=float(sg*100*(p/prices[lo]-1))
   reliable=count>=5 and quote>0 and now-times[lo]>=min(5000,check*500)
   roi_bad=peak<m.levels[0][0] and roi<=-.30
   if rule=='ROI':bad=roi_bad
   elif rule=='AND':bad=roi_bad and reliable and flow<=flow_min and mom<=mom_min
   elif rule=='OR':bad=roi_bad and reliable and (flow<=flow_min or mom<=mom_min)
   elif rule=='FLOW':bad=roi_bad and reliable and flow<=flow_min
   elif rule=='MOM':bad=roi_bad and reliable and mom<=mom_min
   elif rule=='PROGRESS':bad=peak<m.levels[0][0] and roi<=.0 and reliable and flow<=flow_min and mom<=mom_min
   else:bad=False
   if bad:
    reason='EARLY';early_info=dict(check=check,flow=flow,momentum=mom,count=count,quote=quote,roi=roi,peak=peak)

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
   return dict(id=e['id'],symbol=sym,direction=e['direction'],original_roi=e['roi'],original_reason=e['reason'],roi=gross-.28,reason=reason,trigger_roi=roi,peak_roi=peak,mae=low,entry=entry,exit=stream[f][2],age=age,stop=stop,early_info=early_info,regime=e['regime'],entry_t=int(entry_t),exit_t=int(times[f]))
 return None

scenarios=[
 ('BASE',2,(), 'ROI',-.2,-.1,False),
 ('STOP075',.75,(), 'ROI',-.2,-.1,False),
 ('ROI20',2,(20,), 'ROI',-.2,-.1,False),
 ('HYBRID125_20',1.25,(20,), 'ROI',-.2,-.1,False),
 ('MICRO10_ROI20',2,(20,), 'ROI',-.2,-.1,True),
 ('MICRO10_AND20',2,(20,), 'AND',-.2,-.1,True),
 ('AND_REPEAT',2,(10,20,30,60), 'AND',-.2,-.1,False),
 ('REGIME_075_2',{1:.75,-1:2},(20,), 'ROI',-.2,-.1,False),
]
details={}
for name,stop,checks,rule,f,m,micro in scenarios:
 a=[v for e in cohort if (v:=evaluate(e,stop,250,checks,rule,f,m,micro)) is not None]
 details[name]=a;print('DONE',name,len(a),round(st.mean(x['roi'] for x in a),6) if a else None,flush=True)
common=set.intersection(*[{t['id'] for t in a} for a in details.values()])
base={t['id']:t for t in details['BASE']}
rows=[]
for name,a in details.items():
 a=[t for t in a if t['id'] in common]
 changes=[t for t in a if t['reason'] in ('EARLY','MICRO_STOP')]
 row=dict(name=name,n=len(a),wins=sum(t['roi']>0 for t in a),mean=st.mean(t['roi'] for t in a) if a else None,worst=min((t['roi'] for t in a),default=None),reasons=dict(Counter(t['reason'] for t in a)),improved=sum(t['roi']>base[t['id']]['roi']+1e-9 for t in a),worsened=sum(t['roi']<base[t['id']]['roi']-1e-9 for t in a),early_n=len(changes),early_improved=sum(t['roi']>base[t['id']]['roi']+1e-9 for t in changes),early_worsened=sum(t['roi']<base[t['id']]['roi']-1e-9 for t in changes),early_delta=sum(t['roi']-base[t['id']]['roi'] for t in changes),cont_mean=(st.mean(t['roi'] for t in a if t['regime']==1) if any(t['regime']==1 for t in a) else None),rev_mean=(st.mean(t['roi'] for t in a if t['regime']==-1) if any(t['regime']==-1 for t in a) else None))
 rows.append(row);print('COMMON',json.dumps(row),flush=True)
(R/f'BINANCE1_PILOT_ASLM_FULL_BATCH_{batch:02d}.json').write_text(json.dumps(dict(cohort=len(cohort),common=len(common),rows=rows,details=details,errors=errors,sources=sources,notes='Full historical STALL2 cohort partition, fixed entry cohort, 250ms both sides, first eligible subsequent trade price proxy, last 10s signed taker quote flow and price return, >=5 trades with span >= min(5s,check/2). No new data or portfolio claims. No orders.'),indent=2))
